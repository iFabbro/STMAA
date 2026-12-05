from datetime import date, datetime, timezone

import pytest

from ppo_nextgen.market_data.calendar import nyse_session_bounds

UTC = timezone.utc


def test_regular_session_winter_utc():
    assert nyse_session_bounds(date(2026, 1, 5)) == (
        datetime(2026, 1, 5, 14, 30, tzinfo=UTC),
        datetime(2026, 1, 5, 21, 0, tzinfo=UTC),
    )


def test_session_after_dst_transition():
    assert nyse_session_bounds(date(2026, 3, 9)) == (
        datetime(2026, 3, 9, 13, 30, tzinfo=UTC),
        datetime(2026, 3, 9, 20, 0, tzinfo=UTC),
    )


def test_market_holiday_returns_none():
    assert nyse_session_bounds(date(2026, 7, 3)) is None


def test_early_close_session():
    assert nyse_session_bounds(date(2026, 11, 27)) == (
        datetime(2026, 11, 27, 14, 30, tzinfo=UTC),
        datetime(2026, 11, 27, 18, 0, tzinfo=UTC),
    )


def test_datetime_input_is_rejected():
    with pytest.raises(ValueError, match="must be a date"):
        nyse_session_bounds(datetime(2026, 1, 5, tzinfo=UTC))
