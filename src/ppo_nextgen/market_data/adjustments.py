"""Causal feature-track price normalization from known split events."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone

from .models import BarRecord, CorporateAction
from .validation import validate_bar, validate_corporate_action


@dataclass(frozen=True, slots=True)
class CausalFeatureOHLCV:
    """Split-normalized historical feature values; never an execution-price record."""

    instrument_id: str
    session_date: date
    open: float
    high: float
    low: float
    close: float
    volume: float
    split_factor: float
    source_row_sha256: str
    as_of_utc: datetime


def causal_feature_ohlcv(
    bar: BarRecord,
    actions: Sequence[CorporateAction],
    decision_time_utc: datetime,
) -> CausalFeatureOHLCV:
    """Normalize a historical bar using only split events effective and known at t.

    Raw BarRecord values remain immutable and are the only permitted execution track.
    Cash dividends remain ledger events and do not adjust this feature price series.
    """
    if not isinstance(decision_time_utc, datetime) or decision_time_utc.tzinfo is None:
        raise ValueError("decision_time_utc must be timezone-aware UTC")
    if decision_time_utc.utcoffset() != timezone.utc.utcoffset(decision_time_utc):
        raise ValueError("decision_time_utc must be expressed in UTC")
    validate_bar(bar)
    if bar.available_at_utc > decision_time_utc:
        raise ValueError("bar is not available at decision_time_utc")
    if not isinstance(actions, Sequence) or isinstance(actions, (str, bytes)):
        raise ValueError("actions must be a sequence")

    split_factor = 1.0
    unsupported = {
        "spin_off", "merger", "symbol_change", "delisting",
        "special_distribution",
    }
    for action in actions:
        validate_corporate_action(action)
        if action.instrument_id != bar.instrument_id:
            continue
        if (
            action.effective_at_utc > decision_time_utc
            or action.available_at_utc > decision_time_utc
        ):
            continue
        if action.event_type in unsupported:
            raise ValueError(
                f"unsupported corporate action blocks feature track: {action.event_type}"
            )
        if action.event_type in {"split", "reverse_split"}:
            if action.ex_date is not None and bar.session_date < action.ex_date:
                split_factor *= action.ratio

    if not math.isfinite(split_factor) or split_factor <= 0:
        raise ValueError("cumulative split factor is invalid")
    return CausalFeatureOHLCV(
        instrument_id=bar.instrument_id,
        session_date=bar.session_date,
        open=bar.open / split_factor,
        high=bar.high / split_factor,
        low=bar.low / split_factor,
        close=bar.close / split_factor,
        volume=bar.volume * split_factor,
        split_factor=split_factor,
        source_row_sha256=bar.source_row_sha256,
        as_of_utc=decision_time_utc,
    )
