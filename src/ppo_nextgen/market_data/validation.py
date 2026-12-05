"""Fail-closed validation for canonical PPO NextGen market data."""
import math
import re
from collections.abc import Sequence
from datetime import date, datetime, timezone
from numbers import Real
from zoneinfo import ZoneInfo

from .calendar import nyse_session_bounds
from .models import BarRecord, CorporateAction

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_ALLOWED_AVAILABILITY = {"provider_observed", "policy_conservative"}
_ALLOWED_STATUSES = {"tradable", "non_tradable"}
_ALLOWED_ADJUSTMENTS = {"raw"}
_ALLOWED_ACTIONS = {
    "split", "reverse_split", "dividend", "spin_off",
    "merger", "symbol_change", "delisting", "special_distribution",
}
_DAILY_TIMEFRAME = "1Day"
_EXCHANGE_TIMEZONE = ZoneInfo("America/New_York")


def _require_utc(value: datetime, field: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError(f"{field} must be timezone-aware")
    if value.utcoffset() != timezone.utc.utcoffset(value):
        raise ValueError(f"{field} must be expressed in UTC")


def _require_text(value: str, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")


def _require_hash(value: str, field: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise ValueError(f"{field} must be a lowercase SHA-256 hex digest")


def _require_number(value: Real, field: str, *, positive: bool = False) -> None:
    if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
        raise ValueError(f"{field} must be a finite number")
    if positive and value <= 0:
        raise ValueError(f"{field} must be positive")
    if not positive and value < 0:
        raise ValueError(f"{field} must be non-negative")


def validate_bar(record: BarRecord) -> None:
    """Reject malformed, ambiguous, or temporally unsafe OHLCV records."""
    if not isinstance(record, BarRecord):
        raise ValueError("record must be a BarRecord")

    for field in (
        "instrument_id", "provider_symbol", "exchange", "currency",
        "asset_type", "provider", "feed", "timeframe", "adjustment", "status",
    ):
        _require_text(getattr(record, field), field)

    if not _CURRENCY_RE.fullmatch(record.currency):
        raise ValueError("currency must be a 3-letter uppercase code")
    if record.timeframe != _DAILY_TIMEFRAME:
        raise ValueError("only 1Day timeframe is accepted")

    if not isinstance(record.session_date, date) or isinstance(record.session_date, datetime):
        raise ValueError("session_date must be a date")

    for field in (
        "provider_bar_timestamp_utc", "session_open_at_utc",
        "session_close_at_utc", "available_at_utc", "retrieved_at_utc",
    ):
        _require_utc(getattr(record, field), field)

    expected_bounds = nyse_session_bounds(record.session_date)
    if expected_bounds is None:
        raise ValueError("session_date is not an NYSE trading session")
    if (record.session_open_at_utc, record.session_close_at_utc) != expected_bounds:
        raise ValueError("session boundaries do not match NYSE calendar")

    provider_timestamp = record.provider_bar_timestamp_utc
    if provider_timestamp.astimezone(_EXCHANGE_TIMEZONE).date() != record.session_date:
        raise ValueError("provider_bar_timestamp_utc does not belong to session_date")
    if provider_timestamp > record.session_close_at_utc:
        raise ValueError("provider_bar_timestamp_utc is after session close")
    if not (
        record.session_open_at_utc < record.session_close_at_utc
        <= record.available_at_utc <= record.retrieved_at_utc
    ):
        raise ValueError("bar timestamps must be causally available")

    if not isinstance(record.availability_basis, str) or record.availability_basis not in _ALLOWED_AVAILABILITY:
        raise ValueError("availability_basis is unknown")
    if not isinstance(record.status, str) or record.status not in _ALLOWED_STATUSES:
        raise ValueError("status is unknown")
    if record.adjustment not in _ALLOWED_ADJUSTMENTS:
        raise ValueError("only raw adjustment is accepted")

    _require_hash(record.source_row_sha256, "source_row_sha256")

    for field in ("open", "high", "low", "close"):
        _require_number(getattr(record, field), field, positive=True)
    _require_number(record.volume, "volume")

    if record.high < max(record.open, record.close, record.low):
        raise ValueError("high violates OHLC invariants")
    if record.low > min(record.open, record.close, record.high):
        raise ValueError("low violates OHLC invariants")


def validate_bar_batch(records: Sequence[BarRecord]) -> None:
    """Validate bars and require unique, strictly ordered instrument/session keys."""
    if not isinstance(records, Sequence) or isinstance(records, (str, bytes)):
        raise ValueError("records must be a sequence of BarRecord")

    seen: set[tuple[str, date, str]] = set()
    previous_key: tuple[str, date, str] | None = None

    for record in records:
        validate_bar(record)
        key = (record.instrument_id, record.session_date, record.timeframe)
        if key in seen:
            raise ValueError("duplicate bar for instrument/session/timeframe")
        if previous_key is not None and key < previous_key:
            raise ValueError(
                "bar records must be ordered by instrument/session/timeframe"
            )
        seen.add(key)
        previous_key = key


def validate_corporate_action(action: CorporateAction) -> None:
    """Validate a sourced corporate-action event without assuming its accounting."""
    if not isinstance(action, CorporateAction):
        raise ValueError("action must be a CorporateAction")

    for field in ("instrument_id", "event_type", "source"):
        _require_text(getattr(action, field), field)

    if action.event_type not in _ALLOWED_ACTIONS:
        raise ValueError("unsupported corporate-action type")

    _require_utc(action.effective_at_utc, "effective_at_utc")
    _require_utc(action.available_at_utc, "available_at_utc")
    if not isinstance(action.availability_basis, str) or action.availability_basis not in _ALLOWED_AVAILABILITY:
        raise ValueError("availability_basis is unknown")
    if action.announcement_at_utc is not None:
        _require_utc(action.announcement_at_utc, "announcement_at_utc")
        if action.available_at_utc < action.announcement_at_utc:
            raise ValueError("available_at_utc precedes announcement")
    _require_hash(action.source_sha256, "source_sha256")

    for field in ("ex_date", "pay_date"):
        value = getattr(action, field)
        if value is not None and (
            not isinstance(value, date) or isinstance(value, datetime)
        ):
            raise ValueError(f"{field} must be a date or None")

    if action.amount is not None:
        _require_number(action.amount, "amount")
    if action.ratio is not None:
        _require_number(action.ratio, "ratio", positive=True)
    if action.currency is not None:
        _require_text(action.currency, "currency")
        if not _CURRENCY_RE.fullmatch(action.currency):
            raise ValueError("currency must be a 3-letter uppercase code")

    if action.event_type in {"split", "reverse_split"}:
        if action.ratio is None or action.ex_date is None:
            raise ValueError("split actions require ratio and ex_date")
        if action.event_type == "split" and action.ratio <= 1:
            raise ValueError("split ratio must be greater than 1")
        if action.event_type == "reverse_split" and action.ratio >= 1:
            raise ValueError("reverse_split ratio must be between 0 and 1")

    elif action.event_type in {"dividend", "special_distribution"}:
        if action.amount is None or action.currency is None or action.ex_date is None:
            raise ValueError("distribution actions require amount, currency and ex_date")
        if action.amount <= 0:
            raise ValueError("distribution amount must be positive")

    elif action.event_type == "spin_off" and action.ex_date is None:
        raise ValueError("spin_off requires ex_date")



def select_bars_available_at(
    records: Sequence[BarRecord], decision_time_utc: datetime
) -> tuple[BarRecord, ...]:
    """Expose only completed bars whose availability time is no later than t."""
    _require_utc(decision_time_utc, "decision_time_utc")
    validate_bar_batch(records)
    return tuple(
        record for record in records
        if record.available_at_utc <= decision_time_utc
    )


def select_causal_corporate_actions(
    actions: Sequence[CorporateAction], decision_time_utc: datetime
) -> tuple[CorporateAction, ...]:
    """Expose only events both effective and observable by decision time t."""
    _require_utc(decision_time_utc, "decision_time_utc")
    if not isinstance(actions, Sequence) or isinstance(actions, (str, bytes)):
        raise ValueError("actions must be a sequence")
    for action in actions:
        validate_corporate_action(action)
    selected = (
        action for action in actions
        if action.effective_at_utc <= decision_time_utc
        and action.available_at_utc <= decision_time_utc
    )
    return tuple(sorted(
        selected,
        key=lambda item: (
            item.instrument_id, item.effective_at_utc, item.event_type,
            item.source_sha256,
        ),
    ))
