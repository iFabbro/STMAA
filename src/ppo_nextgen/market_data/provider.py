"""Provider-neutral request and adapter contracts for PPO NextGen market data."""

from dataclasses import dataclass
from datetime import date, datetime, timezone
from hashlib import sha256
from typing import Literal, Protocol


def _validate_symbols(symbols: tuple[str, ...]) -> None:
    if not isinstance(symbols, tuple) or not symbols:
        raise ValueError("symbols must be a non-empty tuple")
    if any(not isinstance(symbol, str) or not symbol.strip() for symbol in symbols):
        raise ValueError("symbols must contain non-empty strings")
    normalized = [symbol.strip().upper() for symbol in symbols]
    if len(normalized) != len(set(normalized)):
        raise ValueError("symbols must be unique")


def _validate_date_range(start_date: date, end_date_exclusive: date) -> None:
    for name, value in (
        ("start_date", start_date),
        ("end_date_exclusive", end_date_exclusive),
    ):
        if not isinstance(value, date) or isinstance(value, datetime):
            raise ValueError(f"{name} must be a date")
    if end_date_exclusive <= start_date:
        raise ValueError("end_date_exclusive must be after start_date")


def _validate_text(value: str, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")


@dataclass(frozen=True, slots=True)
class DailyBarsRequest:
    """Exact request parameters for one daily, raw OHLCV acquisition."""

    symbols: tuple[str, ...]
    start_date: date
    end_date_exclusive: date
    feed: str
    timeframe: Literal["1Day"] = "1Day"
    adjustment: Literal["raw"] = "raw"

    def __post_init__(self) -> None:
        _validate_symbols(self.symbols)
        _validate_date_range(self.start_date, self.end_date_exclusive)
        _validate_text(self.feed, "feed")
        if self.timeframe != "1Day":
            raise ValueError("only 1Day timeframe is supported")
        if self.adjustment != "raw":
            raise ValueError("only raw adjustment is supported")


@dataclass(frozen=True, slots=True)
class CorporateActionsRequest:
    """Exact request parameters for corporate-action history acquisition."""

    symbols: tuple[str, ...]
    start_date: date
    end_date_exclusive: date
    feed: str

    def __post_init__(self) -> None:
        _validate_symbols(self.symbols)
        _validate_date_range(self.start_date, self.end_date_exclusive)
        _validate_text(self.feed, "feed")


@dataclass(frozen=True, slots=True)
class RawProviderPayload:
    """Immutable provider response bytes with retrieval and integrity metadata."""

    provider: str
    feed: str
    adapter_version: str
    retrieved_at_utc: datetime
    payload: bytes

    def __post_init__(self) -> None:
        _validate_text(self.provider, "provider")
        _validate_text(self.feed, "feed")
        _validate_text(self.adapter_version, "adapter_version")
        if (
            not isinstance(self.retrieved_at_utc, datetime)
            or self.retrieved_at_utc.tzinfo is None
            or self.retrieved_at_utc.utcoffset() != timezone.utc.utcoffset(
                self.retrieved_at_utc
            )
        ):
            raise ValueError("retrieved_at_utc must be timezone-aware UTC")
        if not isinstance(self.payload, bytes) or not self.payload:
            raise ValueError("payload must be non-empty bytes")

    @property
    def sha256(self) -> str:
        return sha256(self.payload).hexdigest()

    @property
    def byte_length(self) -> int:
        return len(self.payload)


class MarketDataProvider(Protocol):
    """Provider adapter contract; implementations must not normalize raw payloads."""

    @property
    def provider_id(self) -> str:
        """Stable provider identifier used in provenance metadata."""
        ...

    @property
    def adapter_version(self) -> str:
        """Version of the adapter implementation."""
        ...

    def fetch_daily_bars(self, request: DailyBarsRequest) -> RawProviderPayload:
        """Return the exact raw response for the requested daily bars."""
        ...

    def fetch_corporate_actions(
        self, request: CorporateActionsRequest
    ) -> RawProviderPayload:
        """Return the exact raw response for the requested corporate actions."""
        ...
