"""AlpacaFeed – dati storici (bars) e snapshot live via alpaca-py.

Sostituisce tutti i mock presenti in trade.py e hub.py.
Compatibile con la pipeline DataProcessor esistente.
Il feed dati è definito da DATA_FEED nel market-data contract; la latenza
non è assunta come costante e dipende dal feed configurato.
"""
import logging
import os
import time
from datetime import timedelta
from typing import List, Optional

import requests
from urllib3.util import Timeout as Urllib3Timeout

import numpy as np
import pandas as pd
import pandas_market_calendars as mcal

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest, StockLatestQuoteRequest
from alpaca.data.timeframe import TimeFrame, TimeFrameUnit

try:
    from src.data.market_data_contract import (
        DATA_ADJUSTMENT, DATA_FEED, DATA_QUOTE_FEED, market_data_contract, market_data_fingerprint,
    )
    from src.data.feature_engineering import calculate_features
except ModuleNotFoundError:
    from data.market_data_contract import (
        DATA_ADJUSTMENT, DATA_FEED, DATA_QUOTE_FEED, market_data_contract, market_data_fingerprint,
    )
    from data.feature_engineering import calculate_features

_DAILY_TIMEFRAME = TimeFrame(1, TimeFrameUnit.Day)

logger = logging.getLogger(__name__)

# Monitoring and execution use separate, explicit quote-quality contracts.
# Monitoring accommodates delayed SIP; execution remains capped at five minutes.
QUOTE_MAX_AGE_SECONDS = float(os.getenv("STMAA_QUOTE_MAX_AGE_SECONDS", "1200"))
QUOTE_FUTURE_TOLERANCE_SECONDS = float(os.getenv("STMAA_QUOTE_FUTURE_TOLERANCE_SECONDS", "5"))
EXECUTION_MAX_AGE_SECONDS = 300.0
EXECUTION_FUTURE_TOLERANCE_SECONDS = 30.0
QUOTE_WIDE_SPREAD_PCT = float(os.getenv("STMAA_QUOTE_WIDE_SPREAD_PCT", "2.0"))

if (
    QUOTE_MAX_AGE_SECONDS <= 0
    or QUOTE_FUTURE_TOLERANCE_SECONDS < 0
    or EXECUTION_MAX_AGE_SECONDS <= 0
    or EXECUTION_FUTURE_TOLERANCE_SECONDS < 0
    or QUOTE_WIDE_SPREAD_PCT <= 0
):
    raise ValueError("STMAA quote-quality thresholds must be positive (future tolerances may be zero)")


# Six bounded attempts allow brief DNS/network interruptions to recover.
# The maximum configured sleep between attempts is 0.5 + 1 + 2 + 4 + 8 = 15.5s.
MAX_TRANSIENT_API_ATTEMPTS = 6
TRANSIENT_API_BACKOFF_SECONDS = 0.5
MARKET_DATA_CONNECT_TIMEOUT_SECONDS = 5.0
MARKET_DATA_READ_TIMEOUT_SECONDS = 15.0
MARKET_DATA_REQUEST_TIMEOUT_SECONDS = 20.0


class _MarketDataTimeoutSession(requests.Session):
    """Apply total, connect and read timeouts to Alpaca SDK REST requests.

    alpaca-py's historical client does not expose a request-timeout constructor
    option; its REST client delegates to this requests.Session instance.
    """

    def __init__(self) -> None:
        super().__init__()
        self.deadline: float | None = None

    def set_deadline(self, deadline: float | None) -> None:
        self.deadline = deadline

    def request(self, method, url, **kwargs):
        if "timeout" not in kwargs:
            remaining = (
                None if self.deadline is None else self.deadline - time.monotonic()
            )
            if remaining is not None and remaining <= 0:
                raise requests.exceptions.Timeout(
                    "Market-data outage recovery deadline expired"
                )
            kwargs["timeout"] = Urllib3Timeout(
                total=(
                    MARKET_DATA_REQUEST_TIMEOUT_SECONDS
                    if remaining is None
                    else remaining
                ),
                connect=(
                    MARKET_DATA_CONNECT_TIMEOUT_SECONDS
                    if remaining is None
                    else min(MARKET_DATA_CONNECT_TIMEOUT_SECONDS, remaining)
                ),
                read=(
                    MARKET_DATA_READ_TIMEOUT_SECONDS
                    if remaining is None
                    else min(MARKET_DATA_READ_TIMEOUT_SECONDS, remaining)
                ),
            )
        return super().request(method, url, **kwargs)


class TransientMarketDataError(ConnectionError):
    """A market-data transport failure after bounded retries."""

    def __init__(self, message: str, *, attempts: int) -> None:
        super().__init__(message)
        self.attempts = attempts


class AlpacaFeed:
    """Client dati di mercato reali via alpaca-py.

    Usato da PaperTradingBot.get_market_data() e da hub.py
    per prezzi live al posto dei np.random.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_secret: Optional[str] = None,
    ):
        self.api_key = api_key or os.getenv("ALPACA_API_KEY", "")
        self.api_secret = api_secret or os.getenv("ALPACA_API_SECRET", "")

        if not self.api_key or not self.api_secret:
            raise ValueError(
                "ALPACA_API_KEY e ALPACA_API_SECRET devono essere impostati nel .env"
            )

        self.client = StockHistoricalDataClient(
            api_key=self.api_key,
            secret_key=self.api_secret,
        )
        # alpaca-py currently exposes its requests session as _session but has
        # no public timeout option for historical REST calls.
        self.client._session = _MarketDataTimeoutSession()
        logger.info("✅ AlpacaFeed inizializzato (alpaca-py)")

    def set_request_deadline(self, deadline: float | None) -> None:
        """Bound the current request/retry cycle by a monotonic deadline."""
        session = self.client._session
        set_deadline = getattr(session, "set_deadline", None)
        if not callable(set_deadline):
            raise RuntimeError("Alpaca market-data session cannot enforce deadlines")
        set_deadline(deadline)

    # ------------------------------------------------------------------
    # Dati storici (bars giornalieri)
    # ------------------------------------------------------------------

    @staticmethod
    def _historical_request_end(now=None):
        """Return a SIP-safe end bound, excluding an in-progress daily bar."""
        current = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now)
        if current.tzinfo is None:
            current = current.tz_localize("UTC")
        current = current.tz_convert("UTC")
        cutoff = current - pd.Timedelta(minutes=20)
        ny_date = current.tz_convert("America/New_York").date().isoformat()
        schedule = mcal.get_calendar("NYSE").schedule(
            start_date=ny_date, end_date=ny_date
        )
        if not schedule.empty:
            market_open = pd.Timestamp(schedule.iloc[0]["market_open"]).tz_convert("UTC")
            market_close = pd.Timestamp(schedule.iloc[0]["market_close"]).tz_convert("UTC")
            finalization_end = market_close + pd.Timedelta(minutes=20)
            if market_open <= current < finalization_end:
                # Alpaca's daily-bar end bound includes a bar stamped exactly
                # at the session's midnight UTC-converted boundary. Keep excluding
                # the current session through the 20-minute post-close finalization
                # window so the requested bars match the latest completed session.
                session_start = pd.Timestamp(ny_date).tz_localize(
                    "America/New_York"
                ).tz_convert("UTC")
                return (session_start - pd.Timedelta(seconds=1)).to_pydatetime()
        return cutoff.to_pydatetime()

    @staticmethod
    def _latest_completed_nyse_session_date(now=None):
        """Return the most recent fully completed NYSE session date."""
        current = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now)
        if current.tzinfo is None:
            current = current.tz_localize("UTC")
        current = current.tz_convert("UTC")
        calendar = mcal.get_calendar("NYSE")
        start = (current - pd.Timedelta(days=14)).date().isoformat()
        end = current.date().isoformat()
        schedule = calendar.schedule(start_date=start, end_date=end)
        if schedule.empty:
            raise RuntimeError("AlpacaFeed: NYSE calendar has no recent sessions")
        completed = schedule[schedule["market_close"] <= current]
        if completed.empty:
            raise RuntimeError("AlpacaFeed: no completed NYSE session available")
        return completed.index[-1].date()

    @classmethod
    def _validate_daily_history(cls, ticker: str, ticker_bars: pd.DataFrame, latest_session):
        """Reject incomplete or invalid daily bars across the full indicator history."""
        if ticker_bars.index.has_duplicates:
            raise RuntimeError(f"AlpacaFeed: duplicate daily bars for {ticker}")

        fields = ("Open", "High", "Low", "Close", "Volume")
        missing_fields = [field for field in fields if field not in ticker_bars.columns]
        if missing_fields:
            raise RuntimeError(
                f"AlpacaFeed: missing daily OHLCV fields for {ticker}: {', '.join(missing_fields)}"
            )
        values = ticker_bars.loc[:, fields].apply(pd.to_numeric, errors="coerce")
        invalid_rows = ~values.notna().all(axis=1)
        if invalid_rows.any():
            first_bad_index = values.index[invalid_rows][0]
            if first_bad_index == values.index[-1]:
                raise RuntimeError(
                    f"AlpacaFeed: invalid latest daily OHLCV values for {ticker}"
                )
            raise RuntimeError(
                f"AlpacaFeed: incomplete daily OHLCV bar for {ticker} at {first_bad_index.date()}"
            )
        numeric = values.to_numpy(dtype=float)
        finite_rows = pd.Series(
            np.isfinite(numeric).all(axis=1), index=values.index
        )
        if not finite_rows.all():
            first_bad_index = finite_rows.index[~finite_rows][0]
            if first_bad_index == values.index[-1]:
                raise RuntimeError(
                    f"AlpacaFeed: invalid latest daily OHLCV values for {ticker}"
                )
            raise RuntimeError(
                f"AlpacaFeed: non-finite daily OHLCV bar for {ticker} at {first_bad_index.date()}"
            )
        prices = values[["Open", "High", "Low", "Close"]]
        invalid_prices = (prices <= 0).any(axis=1)
        invalid_volume = values["Volume"] < 0
        invalid_range = (
            (values["High"] < values["Low"])
            | (values["Low"] > values["Open"])
            | (values["Low"] > values["Close"])
            | (values["High"] < values["Open"])
            | (values["High"] < values["Close"])
        )
        invalid = invalid_prices | invalid_volume | invalid_range
        if invalid.any():
            first_bad_index = invalid.index[invalid][0]
            if first_bad_index == values.index[-1]:
                raise RuntimeError(
                    f"AlpacaFeed: invalid latest daily OHLCV values for {ticker}"
                )
            raise RuntimeError(
                f"AlpacaFeed: invalid daily OHLCV values for {ticker} at {first_bad_index.date()}"
            )

        calendar = mcal.get_calendar("NYSE")
        first_date = ticker_bars.index[0].date()
        schedule = calendar.schedule(
            start_date=first_date.isoformat(), end_date=latest_session.isoformat()
        )
        expected = {stamp.date() for stamp in schedule.index}
        observed_dates = [stamp.date() for stamp in ticker_bars.index]
        observed = set(observed_dates)

        # A daily feed must contain exactly one observation per exchange session.
        # Exact timestamp duplicates are caught above; this also catches two bars
        # stamped at different times on the same session date.
        duplicate_sessions = sorted(
            session_date
            for session_date in observed
            if observed_dates.count(session_date) > 1
        )
        if duplicate_sessions:
            raise RuntimeError(
                f"AlpacaFeed: multiple daily bars for {ticker} on "
                f"{duplicate_sessions[0]}"
            )

        non_session_dates = sorted(observed - expected)
        if non_session_dates:
            raise RuntimeError(
                f"AlpacaFeed: daily bars for {ticker} fall outside NYSE sessions: "
                f"{non_session_dates[0]} ({len(non_session_dates)} non-session date(s))"
            )

        missing_sessions = sorted(expected - observed)
        if missing_sessions:
            raise RuntimeError(
                f"AlpacaFeed: missing NYSE daily bars for {ticker}: "
                f"{missing_sessions[0]} ({len(missing_sessions)} missing session(s))"
            )

    def get_historical_ohlcv(self, tickers: List[str], start_date: str, end_date: str) -> pd.DataFrame:
        """Fetch contract-compliant adjusted daily OHLCV for model training.

        end_date is exclusive, matching the training CLI date-range contract.
        Unlike get_bars(), this method does not require the requested range to end
        at the latest session; it validates every expected NYSE session in range.
        """
        if not tickers or len(set(tickers)) != len(tickers):
            raise ValueError("tickers must contain unique symbols")
        start = pd.Timestamp(start_date)
        end = pd.Timestamp(end_date)
        if start.tzinfo is None:
            start = start.tz_localize("UTC")
        if end.tzinfo is None:
            end = end.tz_localize("UTC")
        if start >= end:
            raise ValueError("start_date must be earlier than exclusive end_date")

        request = StockBarsRequest(
            symbol_or_symbols=tickers,
            timeframe=_DAILY_TIMEFRAME,
            start=start.to_pydatetime(),
            end=end.to_pydatetime(),
            limit=None,
            feed=DATA_FEED,
            adjustment=DATA_ADJUSTMENT,
        )
        response = self.client.get_stock_bars(request)
        raw = response.df
        if raw.empty:
            raise RuntimeError("AlpacaFeed: no historical OHLCV bars returned")

        frame = raw.reset_index()
        frame.rename(columns={
            "symbol": "Symbol", "timestamp": "Date", "open": "Open",
            "high": "High", "low": "Low", "close": "Close", "volume": "Volume",
        }, inplace=True)
        frame["Date"] = pd.to_datetime(frame["Date"], utc=True).dt.tz_localize(None)
        calendar = mcal.get_calendar("NYSE")
        expected_schedule = calendar.schedule(
            start_date=start.date().isoformat(),
            end_date=(end - pd.Timedelta(days=1)).date().isoformat(),
        )
        expected = {stamp.date() for stamp in expected_schedule.index}
        output = {}
        for ticker in tickers:
            ticker_frame = frame[frame["Symbol"] == ticker].sort_values("Date")
            if ticker_frame.empty:
                raise RuntimeError(f"AlpacaFeed: no historical bars returned for {ticker}")
            observed_dates = ticker_frame["Date"].dt.date.tolist()
            if len(observed_dates) != len(set(observed_dates)):
                raise RuntimeError(f"AlpacaFeed: duplicate historical session for {ticker}")
            observed = set(observed_dates)
            if observed != expected:
                missing = sorted(expected - observed)
                unexpected = sorted(observed - expected)
                raise RuntimeError(
                    f"AlpacaFeed: historical session mismatch for {ticker}; "
                    f"missing={missing[:3]}, unexpected={unexpected[:3]}"
                )
            values = ticker_frame.set_index("Date")[["Open", "High", "Low", "Close", "Volume"]]
            values = values.apply(pd.to_numeric, errors="coerce")
            numeric = values.to_numpy(dtype=float)
            if not np.isfinite(numeric).all() or (values[["Open", "High", "Low", "Close"]] <= 0).any().any() or (values["Volume"] < 0).any():
                raise RuntimeError(f"AlpacaFeed: invalid historical OHLCV values for {ticker}")
            invalid_range = (
                (values["High"] < values["Low"])
                | (values["Low"] > values["Open"])
                | (values["Low"] > values["Close"])
                | (values["High"] < values["Open"])
                | (values["High"] < values["Close"])
            )
            if invalid_range.any():
                raise RuntimeError(f"AlpacaFeed: inconsistent historical OHLC prices for {ticker}")
            for field in values.columns:
                output[(field, ticker)] = values[field]
        result = pd.DataFrame(output)
        result.columns = pd.MultiIndex.from_tuples(result.columns, names=["field", "symbol"])
        return result.sort_index()

    @staticmethod
    def _calculate_features(frame: pd.DataFrame) -> pd.DataFrame:
        """Use the canonical versioned feature implementation for inference."""
        return calculate_features(frame)

    def _request_stock_bars_with_retry(self, request) -> pd.DataFrame:
        """Retry only transient transport failures; never retry data/contract errors."""
        self._last_get_bars_retry_count = 0
        last_transport_error = None
        for attempt in range(1, MAX_TRANSIENT_API_ATTEMPTS + 1):
            session = getattr(self.client, "_session", None)
            deadline = getattr(session, "deadline", None)
            if deadline is not None and time.monotonic() >= deadline:
                raise TransientMarketDataError(
                    "Alpaca market-data outage recovery deadline expired",
                    attempts=max(1, attempt - 1),
                ) from last_transport_error
            try:
                return self.client.get_stock_bars(request).df
            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as exc:
                last_transport_error = exc
                if attempt >= MAX_TRANSIENT_API_ATTEMPTS:
                    logger.error(
                        "Alpaca get_stock_bars transport failed after %s attempts: %s",
                        attempt,
                        exc,
                    )
                    raise TransientMarketDataError(
                        "Alpaca market-data transport unavailable after "
                        f"{attempt} attempts",
                        attempts=attempt,
                    ) from exc
                delay = min(
                    TRANSIENT_API_BACKOFF_SECONDS * (2 ** (attempt - 1)),
                    8.0,
                )
                session = getattr(self.client, "_session", None)
                deadline = getattr(session, "deadline", None)
                if deadline is not None:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TransientMarketDataError(
                            "Alpaca market-data outage recovery deadline expired",
                            attempts=attempt,
                        ) from exc
                    delay = min(delay, remaining)
                self._last_get_bars_retry_count = attempt
                logger.warning(
                    "Transient Alpaca get_stock_bars failure (%s/%s); retrying in %.2fs: %s",
                    attempt,
                    MAX_TRANSIENT_API_ATTEMPTS,
                    delay,
                    exc,
                )
                time.sleep(delay)
        raise AssertionError("unreachable retry loop")

    def get_bars(
        self,
        tickers: List[str],
        days: int = 100,
        timeframe: TimeFrame = _DAILY_TIMEFRAME,
    ) -> pd.DataFrame:
        """Scarica barre OHLCV giornaliere conformi al contratto di inferenza."""
        if timeframe != _DAILY_TIMEFRAME:
            raise ValueError(
                "AlpacaFeed inference contract requires timeframe=1Day; "
                "other timeframes require a versioned contract change and model retraining"
            )
        if isinstance(days, bool) or not isinstance(days, int) or days <= 0:
            raise ValueError("days must be a positive integer")
        if not isinstance(tickers, (list, tuple)) or not tickers:
            raise ValueError("tickers must be a non-empty sequence of unique symbols")
        if any(not isinstance(ticker, str) or not ticker.strip() for ticker in tickers):
            raise ValueError("tickers must contain non-empty symbol strings")
        if len(set(tickers)) != len(tickers):
            raise ValueError("tickers must contain unique symbols")

        end = self._historical_request_end()
        latest_completed_session = self._latest_completed_nyse_session_date(end)
        # Request enough calendar history for the requested trading sessions plus
        # the 20-observation rolling-feature warm-up, including holiday/weekend slack.
        calendar_days = int(np.ceil(days * 1.5)) + 30
        start = end - timedelta(days=calendar_days)

        request = StockBarsRequest(
            symbol_or_symbols=tickers,
            timeframe=_DAILY_TIMEFRAME,
            start=start,
            end=end,
            limit=None,
            feed=DATA_FEED,  # Versioned contract: consolidated SIP historical bars
            adjustment=DATA_ADJUSTMENT,
        )

        logger.info(f"⬇️  Scaricamento bars per {tickers} (ultimi {days}gg)…")
        bars = self._request_stock_bars_with_retry(request)

        if bars.empty:
            raise RuntimeError("AlpacaFeed: nessuna barra ricevuta da Alpaca.")

        # Multi-index (symbol, timestamp) → pivot per ticker
        bars = bars.reset_index()
        bars.rename(
            columns={
                "open": "Open",
                "high": "High",
                "low": "Low",
                "close": "Close",
                "volume": "Volume",
                "timestamp": "Date",
                "symbol": "Symbol",
            },
            inplace=True,
        )
        bars["Date"] = pd.to_datetime(bars["Date"], utc=True).dt.tz_localize(None)
        bars = bars.set_index("Date")

        # Never silently build a partial multi-asset feature matrix: a missing
        # symbol can otherwise produce target weights from incomplete observations.
        for ticker in tickers:
            ticker_bars = bars[bars["Symbol"] == ticker].sort_index()
            if ticker_bars.empty:
                raise RuntimeError(f"AlpacaFeed: no market bars received for {ticker}")
            if timeframe == _DAILY_TIMEFRAME:
                expected_session = latest_completed_session
                latest_date = ticker_bars.index[-1].date()
                if latest_date != expected_session:
                    raise RuntimeError(
                        f"AlpacaFeed: stale daily bars for {ticker}; "
                        f"latest observation {latest_date}, expected {expected_session}"
                    )
                self._validate_daily_history(ticker, ticker_bars, expected_session)
                latest = ticker_bars.iloc[-1]
                try:
                    close = float(latest["Close"])
                    high = float(latest["High"])
                    low = float(latest["Low"])
                    volume = float(latest["Volume"])
                except (TypeError, ValueError) as exc:
                    raise RuntimeError(
                        f"AlpacaFeed: invalid latest daily bar for {ticker}"
                    ) from exc
                if (
                    not all(pd.notna(value) and value == value for value in (close, high, low, volume))
                    or min(close, high, low) <= 0
                    or volume < 0
                    or high < low
                    or not (low <= close <= high)
                ):
                    raise RuntimeError(
                        f"AlpacaFeed: invalid latest daily OHLCV values for {ticker}"
                    )

        # Build a shared index before adding ticker columns. This keeps all
        # symbols aligned even when their first available observation differs.
        shared_index = pd.DatetimeIndex(
            sorted(bars.index.unique()), name=bars.index.name
        )
        result = pd.DataFrame(index=shared_index)
        required_features = ("Open", "Close", "RSI", "MACD", "BB_middle", "ATR")
        feature_columns = []
        for ticker in tickers:
            sub = bars[bars["Symbol"] == ticker][["Open", "Close", "High", "Low", "Volume"]].copy()
            sub = sub.sort_index()
            result[f"Open_{ticker}"] = sub["Open"]
            result[f"Close_{ticker}"] = sub["Close"]

            indicators = self._calculate_features(sub)
            for feature in ("RSI", "MACD", "BB_middle", "ATR"):
                result[f"{feature}_{ticker}"] = indicators[feature].reindex(result.index)
            feature_columns.extend(f"{feature}_{ticker}" for feature in required_features)

        numeric_features = result.loc[:, feature_columns].apply(
            pd.to_numeric, errors="coerce"
        )
        complete_rows = np.isfinite(numeric_features.to_numpy(dtype=float)).all(axis=1)
        if not complete_rows.any():
            raise RuntimeError(
                "AlpacaFeed: insufficient history to produce complete strategy features"
            )

        first_complete = int(np.flatnonzero(complete_rows)[0])
        if not complete_rows[first_complete:].all():
            raise RuntimeError(
                "AlpacaFeed: non-finite strategy features found after indicator warm-up"
            )

        # Discard only the leading indicator warm-up rows, then retain the
        # requested number of complete, synchronized observations.
        result = result.loc[complete_rows].tail(days).copy()
        if len(result) < days:
            raise RuntimeError(
                "AlpacaFeed: insufficient complete strategy history; "
                f"received {len(result)} rows, required {days}"
            )

        # Carry the exact feature/provider contract with the final inference frame.
        # Fingerprinting after warm-up filtering binds the metadata to the exact
        # finite frame that PPO will consume.
        result.attrs["market_data_contract"] = market_data_contract()
        result.attrs["market_data_fingerprint"] = market_data_fingerprint(result)
        logger.info(f"Bars pronte: {len(result)} righe, {len(tickers)} tickers")
        return result

    # ------------------------------------------------------------------
    # Snapshot live (prezzi correnti per hub.py)
    # ------------------------------------------------------------------

    def get_latest_quotes(self, tickers: List[str], now=None, feed=None) -> dict:
        """Return quote telemetry with separate monitoring and execution decisions.

        Monitoring freshness accommodates delayed SIP (default 1,200 seconds).
        Execution eligibility is stricter: age <= 300 seconds, timestamp no more
        than 30 seconds in the future, and spread <= the configured 2% threshold.
        Monitoring flags remain descriptive and never override execution eligibility.
        The optional now argument exists for deterministic tests.
        """
        selected_feed = DATA_QUOTE_FEED if feed is None else feed
        if selected_feed not in {"sip", "iex", "delayed_sip"}:
            raise ValueError(f"Unsupported stock quote feed: {selected_feed!r}")
        # Execution explicitly requests IEX and creates regular-hours DAY orders.
        # Do not query IEX outside the NYSE core session: overnight quotes use
        # separate feeds, and a queued DAY order must not be priced from them.
        if selected_feed == "iex":
            current_time = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now)
            if current_time.tzinfo is None:
                raise ValueError("quote validation time must be timezone-aware")
            current_time = current_time.tz_convert("UTC")
            session_date = current_time.tz_convert("America/New_York").date().isoformat()
            schedule = mcal.get_calendar("NYSE").schedule(
                start_date=session_date, end_date=session_date
            )
            if schedule.empty:
                session_open = session_close = None
            else:
                session_open = pd.Timestamp(schedule.iloc[0]["market_open"]).tz_convert("UTC")
                session_close = pd.Timestamp(schedule.iloc[0]["market_close"]).tz_convert("UTC")
            if (
                session_open is None
                or not session_open <= current_time < session_close
            ):
                return {
                    ticker: {
                        "price": 0.0,
                        "change_pct": 0.0,
                        "timestamp": None,
                        "quote_age_seconds": None,
                        "spread": None,
                        "spread_pct": None,
                        "quality_status": "unavailable",
                        "quality_flags": ["unavailable", "outside_regular_session"],
                        "quote_validation_reason": "iex_feed_outside_regular_session",
                        "monitoring_max_age_seconds": QUOTE_MAX_AGE_SECONDS,
                        "execution_max_age_seconds": EXECUTION_MAX_AGE_SECONDS,
                        "execution_max_spread_pct": QUOTE_WIDE_SPREAD_PCT,
                        "execution_eligible": False,
                        "execution_status": "outside_regular_session",
                    }
                    for ticker in tickers
                }

        request = StockLatestQuoteRequest(symbol_or_symbols=tickers, feed=selected_feed)
        try:
            quotes = self.client.get_stock_latest_quote(request)
        except Exception as e:
            logger.error(f"Errore get_latest_quotes: {e}")
            return {
                ticker: {
                    "price": 0.0,
                    "change_pct": 0.0,
                    "timestamp": None,
                    "quote_age_seconds": None,
                    "spread": None,
                    "spread_pct": None,
                    "quality_status": "unavailable",
                    "quality_flags": ["unavailable"],
                    "monitoring_max_age_seconds": QUOTE_MAX_AGE_SECONDS,
                    "execution_max_age_seconds": EXECUTION_MAX_AGE_SECONDS,
                    "execution_max_spread_pct": QUOTE_WIDE_SPREAD_PCT,
                    "execution_eligible": False,
                    "execution_status": "quote_unavailable",
                }
                for ticker in tickers
            }

        result = {}
        for ticker in tickers:
            q = quotes.get(ticker)
            if q is None:
                result[ticker] = {
                    "price": 0.0, "change_pct": 0.0, "timestamp": None,
                    "quote_age_seconds": None, "spread": None, "spread_pct": None,
                    "quality_status": "missing", "quality_flags": ["missing"],
                    "quote_validation_reason": "symbol_missing_from_quote_response",
                    "monitoring_max_age_seconds": QUOTE_MAX_AGE_SECONDS,
                    "execution_max_age_seconds": EXECUTION_MAX_AGE_SECONDS,
                    "execution_max_spread_pct": QUOTE_WIDE_SPREAD_PCT,
                    "execution_eligible": False,
                    "execution_status": "quote_unavailable",
                }
                continue
            try:
                raw_bid = getattr(q, "bid_price", None)
                raw_ask = getattr(q, "ask_price", None)
                quote_time = getattr(q, "timestamp", None)
                if raw_bid is None:
                    raise ValueError("missing_bid")
                if raw_ask is None:
                    raise ValueError("missing_ask")
                bid = float(raw_bid)
                ask = float(raw_ask)
                if not np.isfinite(bid):
                    raise ValueError("non_finite_bid")
                if not np.isfinite(ask):
                    raise ValueError("non_finite_ask")
                if bid <= 0:
                    raise ValueError("non_positive_bid")
                if ask <= 0:
                    raise ValueError("non_positive_ask")
                if ask < bid:
                    raise ValueError("crossed_market")
                if quote_time is None:
                    raise ValueError("missing_timestamp")
                parsed_timestamp = pd.Timestamp(quote_time)
                if parsed_timestamp.tzinfo is None:
                    raise ValueError("naive_timestamp")
                parsed_timestamp = parsed_timestamp.tz_convert("UTC")
                current_time = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now)
                if current_time.tzinfo is None:
                    raise ValueError("validation time must be timezone-aware")
                current_time = current_time.tz_convert("UTC")
                age_seconds = (current_time - parsed_timestamp).total_seconds()
                mid = (ask + bid) / 2
                spread = ask - bid
                spread_pct = (spread / mid) * 100
                flags = []
                if age_seconds > QUOTE_MAX_AGE_SECONDS:
                    flags.append("stale")
                if age_seconds < -QUOTE_FUTURE_TOLERANCE_SECONDS:
                    flags.append("future_timestamp")
                elif age_seconds < 0:
                    flags.append("clock_skew")
                if spread_pct > QUOTE_WIDE_SPREAD_PCT:
                    flags.append("wide_spread")
                status = next(
                    (
                        candidate
                        for candidate in (
                            "future_timestamp", "stale", "wide_spread", "clock_skew"
                        )
                        if candidate in flags
                    ),
                    "ok",
                )
                timestamp = parsed_timestamp.isoformat()
                result[ticker] = {
                    "price": round(mid, 6),
                    "change_pct": 0.0,
                    "timestamp": timestamp,
                    "quote_age_seconds": round(age_seconds, 3),
                    "spread": round(spread, 6),
                    "spread_pct": round(spread_pct, 4),
                    "quality_status": status,
                    "quality_flags": flags,
                }
            except (AttributeError, TypeError, ValueError, OverflowError) as exc:
                reason = str(exc) or type(exc).__name__
                logger.warning("Invalid latest quote for %s: %s", ticker, reason)
                result[ticker] = {
                    "price": 0.0, "change_pct": 0.0, "timestamp": None,
                    "quote_age_seconds": None, "spread": None, "spread_pct": None,
                    "quality_status": "invalid",
                    "quality_flags": ["invalid", reason],
                    "quote_validation_reason": reason,
                }

        # Publish a separate fail-closed execution decision for every quote.
        # Keep quality_status as the backward-compatible monitoring status.
        for _ticker, quote in result.items():
            age_seconds = quote.get("quote_age_seconds")
            spread_pct = quote.get("spread_pct")
            execution_status = "eligible"
            if quote.get("quality_status") in {"missing", "unavailable", "invalid"}:
                execution_status = "quote_unavailable"
            elif age_seconds is None or not np.isfinite(float(age_seconds)):
                execution_status = "invalid_age"
            elif float(age_seconds) > EXECUTION_MAX_AGE_SECONDS:
                execution_status = "stale"
            elif float(age_seconds) < -EXECUTION_FUTURE_TOLERANCE_SECONDS:
                execution_status = "future_timestamp"
            elif spread_pct is None or not np.isfinite(float(spread_pct)) or float(spread_pct) < 0:
                execution_status = "invalid_spread"
            elif float(spread_pct) > QUOTE_WIDE_SPREAD_PCT:
                execution_status = "wide_spread"
            quote["monitoring_max_age_seconds"] = QUOTE_MAX_AGE_SECONDS
            quote["execution_max_age_seconds"] = EXECUTION_MAX_AGE_SECONDS
            quote["execution_max_spread_pct"] = QUOTE_WIDE_SPREAD_PCT
            quote["execution_eligible"] = execution_status == "eligible"
            quote["execution_status"] = execution_status

        # Tenta di arricchire con variazione % usando barre intraday
        try:
            prev = self._get_prev_close(
                tickers,
                quote_timestamps={
                    ticker: result[ticker]["timestamp"] for ticker in tickers
                },
            )
            for ticker in tickers:
                if ticker in prev and prev[ticker] > 0:
                    cur = result[ticker]["price"]
                    result[ticker]["change_pct"] = round(
                        (cur - prev[ticker]) / prev[ticker] * 100, 2
                    )
        except Exception as e:
            logger.warning(f"change_pct non disponibile: {e}")

        return result

    def _get_prev_close(self, tickers: List[str], quote_timestamps=None) -> dict:
        end = self._historical_request_end()
        start = end - timedelta(days=5)
        request = StockBarsRequest(
            symbol_or_symbols=tickers,
            timeframe=TimeFrame(1, TimeFrameUnit.Day),
            start=start,
            end=end,
            feed=DATA_FEED,
            adjustment=DATA_ADJUSTMENT,
        )
        try:
            bars = self.client.get_stock_bars(request).df.reset_index()
        except Exception:
            return {}
        bars.rename(columns={"symbol": "Symbol", "close": "Close"}, inplace=True)
        result = {}
        quote_timestamps = quote_timestamps or {}
        for ticker in tickers:
            ticker_bars = bars[bars["Symbol"] == ticker]
            sub = ticker_bars["Close"]
            if not sub.empty:
                last_bar_date = pd.to_datetime(
                    ticker_bars["timestamp"].iloc[-1], utc=True
                ).tz_convert("America/New_York").date()
                quote_timestamp = quote_timestamps.get(ticker)
                quote_date = (
                    pd.Timestamp(quote_timestamp).tz_convert("America/New_York").date()
                    if quote_timestamp is not None
                    else None
                )
                # Compare the delayed quote's session with the latest returned
                # daily bar. If they match, that bar is today's close and the
                # prior close is the penultimate bar; otherwise use the latest
                # bar as the previous close.
                position = -2 if quote_date == last_bar_date else -1
                if len(sub) >= abs(position):
                    result[ticker] = float(sub.iloc[position])
        return result
