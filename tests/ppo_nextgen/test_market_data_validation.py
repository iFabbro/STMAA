from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from ppo_nextgen.market_data.models import BarRecord, CorporateAction
from ppo_nextgen.market_data.validation import (
    validate_bar,
    validate_bar_batch,
    validate_corporate_action,
    select_bars_available_at,
    select_causal_corporate_actions,
)

def test_bar_selection_excludes_unavailable_same_session_data(valid_bar):
    assert select_bars_available_at(
        [valid_bar], valid_bar.available_at_utc - timedelta(seconds=1)
    ) == ()
    assert select_bars_available_at(
        [valid_bar], valid_bar.available_at_utc
    ) == (valid_bar,)


def test_bar_selection_requires_utc_decision_time(valid_bar):
    with pytest.raises(ValueError, match="timezone-aware"):
        select_bars_available_at(
            [valid_bar], valid_bar.available_at_utc.replace(tzinfo=None)
        )


def test_corporate_action_selection_excludes_future_effective_event(valid_split):
    decision_before_effective = valid_split.effective_at_utc - timedelta(seconds=1)
    assert select_causal_corporate_actions(
        [valid_split], decision_before_effective
    ) == ()


def test_corporate_action_selection_requires_both_effective_and_available_time(
    valid_split,
):
    decision_time = valid_split.effective_at_utc
    assert select_causal_corporate_actions(
        [valid_split], decision_time
    ) == (valid_split,)


def test_corporate_action_selection_rejects_naive_decision_time(valid_split):
    with pytest.raises(ValueError, match="timezone-aware"):
        select_causal_corporate_actions(
            [valid_split], valid_split.effective_at_utc.replace(tzinfo=None)
        )


UTC = timezone.utc
T = datetime(2026, 1, 5, 21, 0, tzinfo=UTC)


@pytest.fixture
def valid_bar():
    return BarRecord(
        instrument_id="US0378331005",
        provider_symbol="AAPL",
        exchange="NASDAQ",
        currency="USD",
        asset_type="equity",
        session_date=date(2026, 1, 5),
        provider_bar_timestamp_utc=T,
        session_open_at_utc=T - timedelta(hours=6, minutes=30),
        session_close_at_utc=T,
        available_at_utc=T + timedelta(minutes=15),
        retrieved_at_utc=T + timedelta(minutes=20),
        open=250.0, high=255.0, low=248.0, close=253.0,
        volume=1_000_000,
        provider="alpaca",
        feed="sip",
        timeframe="1Day",
        adjustment="raw",
        source_row_sha256="a" * 64,
        availability_basis="policy_conservative",
        status="tradable",
    )


def test_valid_bar_passes(valid_bar):
    validate_bar(valid_bar)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("high", 247.0),
        ("low", 256.0),
        ("close", float("nan")),
        ("volume", -1.0),
        ("source_row_sha256", "invalid"),
    ],
)
def test_invalid_values_fail_closed(valid_bar, field, value):
    with pytest.raises(ValueError):
        validate_bar(replace(valid_bar, **{field: value}))


def test_naive_timestamp_rejected(valid_bar):
    with pytest.raises(ValueError, match="timezone-aware"):
        validate_bar(replace(valid_bar, available_at_utc=T.replace(tzinfo=None)))


def test_bar_not_available_at_close_rejected(valid_bar):
    with pytest.raises(ValueError, match="causally available"):
        validate_bar(replace(valid_bar, available_at_utc=T - timedelta(seconds=1)))


def test_retrieval_before_availability_rejected(valid_bar):
    with pytest.raises(ValueError, match="causally available"):
        validate_bar(replace(valid_bar, retrieved_at_utc=T))


def test_unknown_availability_basis_rejected(valid_bar):
    with pytest.raises(ValueError, match="availability_basis"):
        validate_bar(replace(valid_bar, availability_basis="inferred"))


@pytest.fixture
def valid_split():
    return CorporateAction(
        instrument_id="US0378331005",
        event_type="split",
        effective_at_utc=T + timedelta(days=1),
        available_at_utc=T + timedelta(minutes=5),
        availability_basis="policy_conservative",
        announcement_at_utc=T,
        ex_date=date(2026, 1, 6),
        source="alpaca",
        source_sha256="b" * 64,
        ratio=4.0,
    )


def test_valid_corporate_action_passes(valid_split):
    validate_corporate_action(valid_split)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("event_type", "unknown"),
        ("instrument_id", ""),
        ("source_sha256", "invalid"),
        ("effective_at_utc", T.replace(tzinfo=None)),
        ("announcement_at_utc", T.replace(tzinfo=None)),
        ("amount", -1.0),
        ("ratio", 0.0),
        ("currency", ""),
        ("ex_date", "2026-01-06"),
        ("pay_date", "2026-01-10"),
    ],
)
def test_invalid_corporate_action_fields_fail_closed(valid_split, field, value):
    with pytest.raises(ValueError):
        validate_corporate_action(replace(valid_split, **{field: value}))


def test_wrong_nyse_session_open_rejected(valid_bar):
    with pytest.raises(ValueError, match="session boundaries"):
        validate_bar(replace(valid_bar, session_open_at_utc=T - timedelta(hours=6)))


def test_nyse_holiday_rejected(valid_bar):
    with pytest.raises(ValueError, match="not an NYSE trading session"):
        validate_bar(replace(valid_bar, session_date=date(2026, 1, 1)))


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("status", "halted", "status"),
        ("adjustment", "all", "raw adjustment"),
    ],
)
def test_bar_rejects_unsupported_status_and_adjustment(valid_bar, field, value, message):
    with pytest.raises(ValueError, match=message):
        validate_bar(replace(valid_bar, **{field: value}))


def test_corporate_action_availability_must_follow_announcement(valid_split):
    with pytest.raises(ValueError, match="precedes announcement"):
        validate_corporate_action(
            replace(valid_split, available_at_utc=T - timedelta(seconds=1))
        )


def test_corporate_action_availability_must_be_utc(valid_split):
    with pytest.raises(ValueError, match="timezone-aware"):
        validate_corporate_action(
            replace(valid_split, available_at_utc=T.replace(tzinfo=None))
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"ratio": None},
        {"ex_date": None},
        {"ratio": 1.0},
        {"ratio": 0.5},
    ],
)
def test_split_requires_valid_ratio_and_ex_date(valid_split, changes):
    with pytest.raises(ValueError):
        validate_corporate_action(replace(valid_split, **changes))


def test_reverse_split_requires_ratio_below_one(valid_split):
    action = replace(valid_split, event_type="reverse_split", ratio=0.1)
    validate_corporate_action(action)
    with pytest.raises(ValueError, match="reverse_split ratio"):
        validate_corporate_action(replace(action, ratio=1.5))


@pytest.mark.parametrize(
    "changes",
    [
        {"event_type": "dividend", "amount": 1.0, "currency": "USD"},
        {"event_type": "special_distribution", "amount": 1.0, "currency": "USD"},
    ],
)
def test_distribution_requires_ex_date(valid_split, changes):
    with pytest.raises(ValueError, match="ex_date"):
        validate_corporate_action(
            replace(valid_split, **changes, ex_date=None)
        )


def test_valid_dividend_passes(valid_split):
    action = replace(
        valid_split,
        event_type="dividend",
        ratio=None,
        amount=0.25,
        currency="USD",
    )
    validate_corporate_action(action)


def test_invalid_currency_shape_rejected(valid_split):
    action = replace(
        valid_split,
        event_type="dividend",
        ratio=None,
        amount=0.25,
        currency="usd",
    )
    with pytest.raises(ValueError, match="3-letter uppercase"):
        validate_corporate_action(action)


def test_non_string_bar_fields_rejected(valid_bar):
    with pytest.raises(ValueError, match="availability_basis"):
        validate_bar(replace(valid_bar, availability_basis=[]))
    with pytest.raises(ValueError, match="status"):
        validate_bar(replace(valid_bar, status=[]))


def test_non_string_corporate_action_availability_basis_rejected(valid_split):
    with pytest.raises(ValueError, match="availability_basis"):
        validate_corporate_action(
            replace(valid_split, availability_basis=[])
        )


def test_valid_bar_batch_accepts_sorted_multi_asset_records(valid_bar):
    msft_bar = replace(
        valid_bar,
        instrument_id="US5949181045",
        provider_symbol="MSFT",
    )
    validate_bar_batch([valid_bar, msft_bar])


def test_bar_batch_rejects_duplicate_instrument_session_timeframe(valid_bar):
    with pytest.raises(ValueError, match="duplicate bar"):
        validate_bar_batch([valid_bar, valid_bar])


def test_bar_batch_rejects_out_of_order_records(valid_bar):
    next_close = T + timedelta(days=1)
    next_bar = replace(
        valid_bar,
        session_date=date(2026, 1, 6),
        provider_bar_timestamp_utc=next_close,
        session_open_at_utc=next_close - timedelta(hours=6, minutes=30),
        session_close_at_utc=next_close,
        available_at_utc=next_close + timedelta(minutes=15),
        retrieved_at_utc=next_close + timedelta(minutes=20),
    )
    with pytest.raises(ValueError, match="ordered by instrument/session/timeframe"):
        validate_bar_batch([next_bar, valid_bar])


def test_bar_batch_validates_each_record(valid_bar):
    invalid_bar = replace(valid_bar, close=float("nan"))
    with pytest.raises(ValueError, match="close must be a finite number"):
        validate_bar_batch([invalid_bar])


def test_bar_currency_must_be_three_uppercase_letters(valid_bar):
    with pytest.raises(ValueError, match="3-letter uppercase"):
        validate_bar(replace(valid_bar, currency="usd"))


def test_bar_timeframe_must_be_daily(valid_bar):
    with pytest.raises(ValueError, match="only 1Day timeframe"):
        validate_bar(replace(valid_bar, timeframe="5Min"))


def test_provider_timestamp_must_belong_to_session_date(valid_bar):
    with pytest.raises(ValueError, match="does not belong to session_date"):
        validate_bar(
            replace(
                valid_bar,
                provider_bar_timestamp_utc=T - timedelta(days=1),
            )
        )


def test_provider_timestamp_must_not_follow_session_close(valid_bar):
    with pytest.raises(ValueError, match="after session close"):
        validate_bar(
            replace(
                valid_bar,
                provider_bar_timestamp_utc=T + timedelta(seconds=1),
            )
        )
