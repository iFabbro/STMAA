"""Regression tests for endpoint-specific Alpaca market-data feeds."""
from types import SimpleNamespace

import pandas as pd
import pytest

from src.data.alpaca_feed import (
    AlpacaFeed,
    EXECUTION_MAX_AGE_SECONDS,
    QUOTE_MAX_AGE_SECONDS,
)
from src.data.market_data_contract import DATA_FEED, DATA_QUOTE_FEED


def test_historical_model_feed_is_consolidated_sip():
    assert DATA_FEED == "sip"


def test_latest_quote_feed_is_delayed_sip():
    assert DATA_QUOTE_FEED == "delayed_sip"


def test_historical_end_uses_twenty_minute_cutoff_before_session_open():
    now = pd.Timestamp("2026-11-03T14:26:00Z")
    actual = pd.Timestamp(AlpacaFeed._historical_request_end(now))
    assert actual == now - pd.Timedelta(minutes=20)


def test_historical_end_excludes_in_progress_daily_bar():
    now = pd.Timestamp("2026-11-03T15:00:00Z")
    actual = pd.Timestamp(AlpacaFeed._historical_request_end(now))
    session_start = pd.Timestamp("2026-11-03T00:00:00").tz_localize(
        "America/New_York"
    ).tz_convert("UTC")
    assert actual == session_start - pd.Timedelta(seconds=1)


def test_historical_end_excludes_daily_bar_during_post_close_finalization():
    session_start = pd.Timestamp("2026-11-11T05:00:00Z")
    expected_end = session_start - pd.Timedelta(seconds=1)

    for value in ("2026-11-11T21:00:27Z", "2026-11-11T21:19:59Z"):
        now = pd.Timestamp(value)
        actual = pd.Timestamp(AlpacaFeed._historical_request_end(now))
        assert actual == expected_end
        latest_session = AlpacaFeed._latest_completed_nyse_session_date(actual)
        assert latest_session.isoformat() == "2026-11-10"


def test_historical_end_includes_session_at_twenty_minute_post_close_boundary():
    now = pd.Timestamp("2026-11-11T21:20:00Z")
    actual = pd.Timestamp(AlpacaFeed._historical_request_end(now))
    assert actual == now - pd.Timedelta(minutes=20)
    latest_session = AlpacaFeed._latest_completed_nyse_session_date(actual)
    assert latest_session.isoformat() == "2026-11-11"


def test_historical_end_includes_completed_session_after_delay():
    now = pd.Timestamp("2026-11-03T21:30:00Z")
    actual = pd.Timestamp(AlpacaFeed._historical_request_end(now))
    assert actual == now - pd.Timedelta(minutes=20)

def test_historical_request_uses_sip():
    feed = object.__new__(AlpacaFeed)
    captured = {}

    dates = pd.to_datetime(
        ["2018-01-02T05:00:00Z", "2018-01-03T05:00:00Z", "2018-01-04T05:00:00Z"],
        utc=True,
    )
    index = pd.MultiIndex.from_arrays(
        [["AAPL"] * len(dates), dates], names=["symbol", "timestamp"]
    )
    frame = pd.DataFrame(
        {
            "open": [10.0, 11.0, 12.0],
            "high": [11.0, 12.0, 13.0],
            "low": [9.0, 10.0, 11.0],
            "close": [10.5, 11.5, 12.5],
            "volume": [100.0, 110.0, 120.0],
        },
        index=index,
    )

    class Client:
        def get_stock_bars(self, request):
            captured["feed"] = getattr(request.feed, "value", request.feed)
            return SimpleNamespace(df=frame)

    feed.client = Client()
    feed.get_historical_ohlcv(["AAPL"], "2018-01-02", "2018-01-05")
    assert captured["feed"] == "sip"


def test_latest_quote_request_uses_delayed_sip():
    feed = object.__new__(AlpacaFeed)
    captured = {}

    class Client:
        def get_stock_latest_quote(self, request):
            captured["feed"] = getattr(request.feed, "value", request.feed)
            return {}

    feed.client = Client()
    feed._get_prev_close = lambda tickers, quote_timestamps=None: {}
    feed.get_latest_quotes(["AAPL"])
    assert captured["feed"] == "delayed_sip"


def test_latest_quote_request_can_select_realtime_iex_for_execution():
    feed = object.__new__(AlpacaFeed)
    captured = {}

    class Client:
        def get_stock_latest_quote(self, request):
            captured["feed"] = getattr(request.feed, "value", request.feed)
            return {}

    feed.client = Client()
    feed._get_prev_close = lambda tickers, quote_timestamps=None: {}
    feed.get_latest_quotes(
        ["AAPL"], feed="iex", now=pd.Timestamp("2026-12-04T15:00:00Z")
    )
    assert captured["feed"] == "iex"


def _quote_feed(quotes, now, tickers=None, feed_name=None):
    feed = object.__new__(AlpacaFeed)

    class Client:
        def get_stock_latest_quote(self, request):
            return quotes

    feed.client = Client()
    feed._get_prev_close = lambda tickers, quote_timestamps=None: {}
    requested_tickers = list(quotes) if tickers is None else list(tickers)
    return feed.get_latest_quotes(
        requested_tickers, now=pd.Timestamp(now), feed=feed_name
    )


def test_quote_quality_accepts_delayed_sip_age_within_twenty_minutes():
    result = _quote_feed({"AAPL": SimpleNamespace(
        bid_price=99.9, ask_price=100.1,
        timestamp=pd.Timestamp("2026-11-09T14:45:00Z"))},
        "2026-11-09T15:00:00Z")["AAPL"]
    assert result["quality_status"] == "ok"
    assert result["quote_age_seconds"] == 900
    assert result["price"] == 100.0


def test_quote_quality_flags_stale_without_changing_mid_price():
    result = _quote_feed({"AAPL": SimpleNamespace(
        bid_price=99.9, ask_price=100.1,
        timestamp=pd.Timestamp("2026-11-09T14:39:59Z"))},
        "2026-11-09T15:00:00Z")["AAPL"]
    assert result["quality_status"] == "stale"
    assert result["price"] == 100.0


def test_quote_quality_flags_small_clock_skew_but_keeps_quote():
    result = _quote_feed({"AAPL": SimpleNamespace(
        bid_price=99.9, ask_price=100.1,
        timestamp=pd.Timestamp("2026-11-09T15:00:02Z"))},
        "2026-11-09T15:00:00Z")["AAPL"]
    assert result["quality_status"] == "clock_skew"
    assert result["price"] == 100.0


def test_quote_quality_flags_materially_future_timestamp():
    result = _quote_feed({"AAPL": SimpleNamespace(
        bid_price=99.9, ask_price=100.1,
        timestamp=pd.Timestamp("2026-11-09T15:00:06Z"))},
        "2026-11-09T15:00:00Z")["AAPL"]
    assert result["quality_status"] == "future_timestamp"


def test_quote_quality_reports_wide_spread_without_rejecting_price():
    result = _quote_feed({"AAPL": SimpleNamespace(
        bid_price=98.0, ask_price=102.0,
        timestamp=pd.Timestamp("2026-11-09T14:59:00Z"))},
        "2026-11-09T15:00:00Z")["AAPL"]
    assert result["quality_status"] == "wide_spread"
    assert result["spread_pct"] == 4.0
    assert result["price"] == 100.0


def test_quote_quality_rejects_naive_timestamp_as_invalid():
    result = _quote_feed({"AAPL": SimpleNamespace(
        bid_price=99.9, ask_price=100.1,
        timestamp=pd.Timestamp("2026-11-09T15:00:00"))},
        "2026-11-09T15:00:00Z")["AAPL"]
    assert result["quality_status"] == "invalid"
    assert result["price"] == 0.0


def test_quote_quality_rejects_non_finite_bid_or_ask():
    result = _quote_feed({"AAPL": SimpleNamespace(
        bid_price=float("inf"), ask_price=100.1,
        timestamp=pd.Timestamp("2026-11-09T15:00:00Z"))},
        "2026-11-09T15:00:00Z")["AAPL"]
    assert result["quality_status"] == "invalid"
    assert result["price"] == 0.0


def test_monitoring_and_execution_quote_contracts_are_separate():
    result = _quote_feed(
        {"AAPL": SimpleNamespace(
            bid_price=99.9, ask_price=100.1,
            timestamp=pd.Timestamp("2026-11-09T14:45:00Z"))},
        "2026-11-09T15:00:00Z",
    )["AAPL"]

    assert QUOTE_MAX_AGE_SECONDS == 1200
    assert EXECUTION_MAX_AGE_SECONDS == 300
    assert result["quality_status"] == "ok"
    assert result["monitoring_max_age_seconds"] == 1200
    assert result["execution_max_age_seconds"] == 300
    assert result["execution_eligible"] is False
    assert result["execution_status"] == "stale"


def test_execution_contract_accepts_quote_at_300_second_boundary():
    result = _quote_feed(
        {"AAPL": SimpleNamespace(
            bid_price=99.9, ask_price=100.1,
            timestamp=pd.Timestamp("2026-11-09T14:55:00Z"))},
        "2026-11-09T15:00:00Z",
    )["AAPL"]

    assert result["execution_eligible"] is True
    assert result["execution_status"] == "eligible"


def test_execution_contract_rejects_spread_above_two_percent():
    result = _quote_feed(
        {"AAPL": SimpleNamespace(
            bid_price=98.0, ask_price=102.0,
            timestamp=pd.Timestamp("2026-11-09T14:59:00Z"))},
        "2026-11-09T15:00:00Z",
    )["AAPL"]

    assert result["quality_status"] == "wide_spread"
    assert result["execution_eligible"] is False
    assert result["execution_status"] == "wide_spread"


def test_iex_execution_quote_is_blocked_outside_regular_session_without_provider_call():
    feed = object.__new__(AlpacaFeed)
    provider_calls = []

    class Client:
        def get_stock_latest_quote(self, request):
            provider_calls.append(request)
            return {}

    feed.client = Client()
    result = feed.get_latest_quotes(
        ["AAPL"],
        now=pd.Timestamp("2026-12-04T07:25:56Z"),
        feed="iex",
    )["AAPL"]

    assert provider_calls == []
    assert result["execution_eligible"] is False
    assert result["execution_status"] == "outside_regular_session"
    assert result["quote_validation_reason"] == "iex_feed_outside_regular_session"


def test_missing_symbol_quote_returns_complete_fail_closed_contract():
    feed = object.__new__(AlpacaFeed)

    class Client:
        def get_stock_latest_quote(self, request):
            return {}

    feed.client = Client()
    feed._get_prev_close = lambda tickers, quote_timestamps=None: {}
    result = feed.get_latest_quotes(
        ["AAPL"], now=pd.Timestamp("2026-11-09T15:00:00Z"), feed="iex"
    )["AAPL"]

    assert result["quality_status"] == "missing"
    assert result["quote_validation_reason"] == "symbol_missing_from_quote_response"
    assert result["execution_eligible"] is False
    assert result["execution_status"] == "quote_unavailable"
    assert result["execution_max_age_seconds"] == EXECUTION_MAX_AGE_SECONDS


def test_invalid_quote_exposes_specific_validation_reason_and_stays_blocked():
    result = _quote_feed(
        {"AAPL": SimpleNamespace(
            bid_price=0.0, ask_price=100.1,
            timestamp=pd.Timestamp("2026-11-09T14:59:00Z"))},
        "2026-11-09T15:00:00Z",
    )["AAPL"]

    assert result["quality_status"] == "invalid"
    assert result["quote_validation_reason"] == "non_positive_bid"
    assert result["execution_eligible"] is False
    assert result["execution_status"] == "quote_unavailable"


QUOTE_TEST_SYMBOLS = ("AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META")


@pytest.mark.parametrize("ticker", QUOTE_TEST_SYMBOLS, ids=QUOTE_TEST_SYMBOLS)
@pytest.mark.parametrize(
    (
        "bid",
        "ask",
        "timestamp",
        "expected_quality",
        "expected_execution",
        "expected_eligible",
        "expected_reason",
    ),
    [
        pytest.param(
            99.9, 100.1, "2026-11-09T14:59:00Z",
            "ok", "eligible", True, None, id="valid-quote",
        ),
        pytest.param(
            None, 100.1, "2026-11-09T14:59:00Z",
            "invalid", "quote_unavailable", False, "missing_bid", id="missing-bid",
        ),
        pytest.param(
            99.9, None, "2026-11-09T14:59:00Z",
            "invalid", "quote_unavailable", False, "missing_ask", id="missing-ask",
        ),
        pytest.param(
            0.0, 100.1, "2026-11-09T14:59:00Z",
            "invalid", "quote_unavailable", False, "non_positive_bid", id="non-positive-bid",
        ),
        pytest.param(
            99.9, float("inf"), "2026-11-09T14:59:00Z",
            "invalid", "quote_unavailable", False, "non_finite_ask", id="non-finite-ask",
        ),
        pytest.param(
            float("nan"), 100.1, "2026-11-09T14:59:00Z",
            "invalid", "quote_unavailable", False, "non_finite_bid", id="non-finite-bid",
        ),
        pytest.param(
            99.9, 0.0, "2026-11-09T14:59:00Z",
            "invalid", "quote_unavailable", False, "non_positive_ask", id="non-positive-ask",
        ),
        pytest.param(
            99.9, 100.1, None,
            "invalid", "quote_unavailable", False, "missing_timestamp", id="missing-timestamp",
        ),
        pytest.param(
            99.9, 100.1, "2026-11-09T14:54:59Z",
            "ok", "stale", False, None, id="execution-stale",
        ),
        pytest.param(
            98.0, 102.0, "2026-11-09T14:59:00Z",
            "wide_spread", "wide_spread", False, None, id="excessive-spread",
        ),
    ],
)
def test_quote_validation_contract_for_each_universe_symbol(
    ticker,
    bid,
    ask,
    timestamp,
    expected_quality,
    expected_execution,
    expected_eligible,
    expected_reason,
):
    quote = SimpleNamespace(
        bid_price=bid,
        ask_price=ask,
        timestamp=None if timestamp is None else pd.Timestamp(timestamp),
    )
    result = _quote_feed(
        {ticker: quote},
        "2026-11-09T15:00:00Z",
        tickers=[ticker],
    )[ticker]

    assert result["quality_status"] == expected_quality
    assert result["execution_status"] == expected_execution
    assert result["execution_eligible"] is expected_eligible
    if expected_reason is not None:
        assert result["quote_validation_reason"] == expected_reason
    if expected_eligible:
        assert result["price"] == 100.0
    else:
        assert result["execution_eligible"] is False


@pytest.mark.parametrize("failure_mode", ["missing", "invalid"])
def test_multi_symbol_quote_response_isolated_per_symbol(failure_mode):
    now = "2026-11-09T15:00:00Z"
    quotes = {}
    expected_prices = {}
    for index, ticker in enumerate(QUOTE_TEST_SYMBOLS):
        mid = 100.0 + index * 10.0
        expected_prices[ticker] = mid
        quotes[ticker] = SimpleNamespace(
            bid_price=mid - 0.1,
            ask_price=mid + 0.1,
            timestamp=pd.Timestamp("2026-11-09T14:59:00Z"),
        )

    failing_ticker = "MSFT"
    if failure_mode == "missing":
        quotes.pop(failing_ticker)
    else:
        quotes[failing_ticker] = SimpleNamespace(
            bid_price=0.0,
            ask_price=expected_prices[failing_ticker] + 0.1,
            timestamp=pd.Timestamp("2026-11-09T14:59:00Z"),
        )

    result = _quote_feed(quotes, now, tickers=QUOTE_TEST_SYMBOLS)

    assert set(result) == set(QUOTE_TEST_SYMBOLS)
    assert result[failing_ticker]["execution_eligible"] is False
    assert result[failing_ticker]["execution_status"] == "quote_unavailable"
    if failure_mode == "missing":
        assert result[failing_ticker]["quality_status"] == "missing"
        assert (
            result[failing_ticker]["quote_validation_reason"]
            == "symbol_missing_from_quote_response"
        )
    else:
        assert result[failing_ticker]["quality_status"] == "invalid"
        assert result[failing_ticker]["quote_validation_reason"] == "non_positive_bid"

    for ticker in QUOTE_TEST_SYMBOLS:
        if ticker == failing_ticker:
            continue
        assert result[ticker]["quality_status"] == "ok"
        assert result[ticker]["execution_status"] == "eligible"
        assert result[ticker]["execution_eligible"] is True
        assert result[ticker]["price"] == expected_prices[ticker]

