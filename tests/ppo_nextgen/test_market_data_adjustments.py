from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from ppo_nextgen.market_data.adjustments import causal_feature_ohlcv
from ppo_nextgen.market_data.models import BarRecord, CorporateAction

UTC = timezone.utc
CLOSE = datetime(2026, 1, 5, 21, 0, tzinfo=UTC)
AVAILABLE = CLOSE + timedelta(minutes=15)
SPLIT_EFFECTIVE = datetime(2026, 1, 6, 14, 30, tzinfo=UTC)


@pytest.fixture
def bar():
    return BarRecord(
        instrument_id="US0378331005",
        provider_symbol="AAPL",
        exchange="NASDAQ",
        currency="USD",
        asset_type="equity",
        session_date=date(2026, 1, 5),
        provider_bar_timestamp_utc=CLOSE,
        session_open_at_utc=CLOSE - timedelta(hours=6, minutes=30),
        session_close_at_utc=CLOSE,
        available_at_utc=AVAILABLE,
        retrieved_at_utc=AVAILABLE + timedelta(minutes=5),
        open=100.0,
        high=110.0,
        low=90.0,
        close=105.0,
        volume=1_000_000,
        provider="fixture",
        feed="sip",
        timeframe="1Day",
        adjustment="raw",
        source_row_sha256="a" * 64,
        availability_basis="policy_conservative",
        status="tradable",
    )


@pytest.fixture
def split():
    return CorporateAction(
        instrument_id="US0378331005",
        event_type="split",
        effective_at_utc=SPLIT_EFFECTIVE,
        available_at_utc=CLOSE + timedelta(minutes=5),
        availability_basis="policy_conservative",
        announcement_at_utc=CLOSE,
        ex_date=date(2026, 1, 6),
        source="fixture",
        source_sha256="b" * 64,
        ratio=2.0,
    )


def test_split_adjustment_is_causal_and_preserves_raw_bar(bar, split):
    before_effective = causal_feature_ohlcv(
        bar, [split], CLOSE + timedelta(minutes=20)
    )
    after_effective = causal_feature_ohlcv(
        bar, [split], SPLIT_EFFECTIVE + timedelta(seconds=1)
    )

    assert before_effective.split_factor == 1.0
    assert before_effective.close == 105.0
    assert after_effective.split_factor == 2.0
    assert after_effective.close == 52.5
    assert after_effective.volume == 2_000_000
    assert bar.close == 105.0
    assert bar.volume == 1_000_000


def test_future_split_details_cannot_change_earlier_feature_values(bar, split):
    changed_future_event = replace(split, ratio=4.0)
    decision_time = CLOSE + timedelta(minutes=20)

    first = causal_feature_ohlcv(bar, [split], decision_time)
    second = causal_feature_ohlcv(bar, [changed_future_event], decision_time)

    assert first == second


def test_dividend_remains_a_cash_event_not_a_price_adjustment(bar, split):
    dividend = replace(
        split,
        event_type="dividend",
        ratio=None,
        amount=0.25,
        currency="USD",
    )
    result = causal_feature_ohlcv(bar, [dividend], SPLIT_EFFECTIVE + timedelta(seconds=1))

    assert result.split_factor == 1.0
    assert result.open == bar.open
    assert result.close == bar.close
    assert bar.adjustment == "raw"


def test_unsupported_effective_corporate_action_fails_closed(bar, split):
    merger = replace(split, event_type="merger", ratio=None, ex_date=None)
    with pytest.raises(ValueError, match="blocks feature track"):
        causal_feature_ohlcv(bar, [merger], SPLIT_EFFECTIVE + timedelta(seconds=1))


def test_bar_not_yet_available_cannot_enter_feature_track(bar, split):
    with pytest.raises(ValueError, match="not available"):
        causal_feature_ohlcv(bar, [split], AVAILABLE - timedelta(seconds=1))


def test_non_utc_decision_time_is_rejected(bar, split):
    with pytest.raises(ValueError, match="expressed in UTC"):
        causal_feature_ohlcv(
            bar, [split], CLOSE.replace(tzinfo=timezone(timedelta(hours=1)))
        )


def test_split_normalized_prior_close_is_continuous_with_post_split_raw_close(
    bar, split
):
    prior = causal_feature_ohlcv(
        bar, [split], SPLIT_EFFECTIVE + timedelta(seconds=1)
    )
    post_close = datetime(2026, 1, 6, 21, 0, tzinfo=UTC)
    post_split_bar = replace(
        bar,
        session_date=date(2026, 1, 6),
        provider_bar_timestamp_utc=post_close,
        session_open_at_utc=post_close - timedelta(hours=6, minutes=30),
        session_close_at_utc=post_close,
        available_at_utc=post_close + timedelta(minutes=15),
        retrieved_at_utc=post_close + timedelta(minutes=20),
        open=50.0,
        high=55.0,
        low=45.0,
        close=52.5,
        volume=2_000_000,
        source_row_sha256="d" * 64,
    )
    current = causal_feature_ohlcv(
        post_split_bar, [split], post_close + timedelta(minutes=15)
    )

    assert prior.close == current.close
    assert prior.volume == current.volume
