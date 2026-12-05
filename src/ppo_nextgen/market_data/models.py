"""Canonical, provider-neutral market-data records for PPO NextGen."""
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal


AvailabilityBasis = Literal["provider_observed", "policy_conservative"]
BarStatus = Literal["tradable", "non_tradable"]
BarAdjustment = Literal["raw"]
CorporateActionType = Literal[
    "split", "reverse_split", "dividend", "spin_off",
    "merger", "symbol_change", "delisting", "special_distribution",
]


@dataclass(frozen=True, slots=True)
class BarRecord:
    instrument_id: str
    provider_symbol: str
    exchange: str
    currency: str
    asset_type: str
    session_date: date
    provider_bar_timestamp_utc: datetime
    session_open_at_utc: datetime
    session_close_at_utc: datetime
    available_at_utc: datetime
    retrieved_at_utc: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    provider: str
    feed: str
    timeframe: str
    adjustment: BarAdjustment
    source_row_sha256: str
    availability_basis: AvailabilityBasis
    status: BarStatus


@dataclass(frozen=True, slots=True)
class CorporateAction:
    instrument_id: str
    event_type: CorporateActionType
    effective_at_utc: datetime
    source: str
    source_sha256: str
    available_at_utc: datetime
    availability_basis: AvailabilityBasis
    announcement_at_utc: datetime | None = None
    ex_date: date | None = None
    pay_date: date | None = None
    amount: float | None = None
    currency: str | None = None
    ratio: float | None = None
