from datetime import date, datetime, timezone

from ppo_nextgen.market_data.calendar import (
    nyse_calendar_metadata,
    nyse_session_bounds,
    nyse_session_dates,
)

UTC = timezone.utc


def test_nyse_holiday_has_no_session_bounds():
    assert nyse_session_bounds(date(2026, 1, 1)) is None


def test_nyse_early_close_is_preserved_in_utc():
    assert nyse_session_bounds(date(2026, 11, 27)) == (
        datetime(2026, 11, 27, 14, 30, tzinfo=UTC),
        datetime(2026, 11, 27, 18, 0, tzinfo=UTC),
    )


def test_nyse_dst_transition_changes_utc_session_bounds():
    assert nyse_session_bounds(date(2026, 3, 6)) == (
        datetime(2026, 3, 6, 14, 30, tzinfo=UTC),
        datetime(2026, 3, 6, 21, 0, tzinfo=UTC),
    )
    assert nyse_session_bounds(date(2026, 3, 9)) == (
        datetime(2026, 3, 9, 13, 30, tzinfo=UTC),
        datetime(2026, 3, 9, 20, 0, tzinfo=UTC),
    )


def test_nyse_session_dates_exclude_holidays_and_weekends():
    assert nyse_session_dates(date(2026, 1, 1), date(2026, 1, 6)) == (
        date(2026, 1, 2),
        date(2026, 1, 5),
    )


def test_calendar_metadata_records_library_and_timezone_versions():
    metadata = nyse_calendar_metadata()
    assert metadata["calendar_id"] == "NYSE"
    assert metadata["calendar_provider"] == "pandas_market_calendars"
    assert metadata["calendar_provider_version"]
    assert metadata["exchange_timezone"] == "America/New_York"
    assert metadata["calendar_timezone_database_version"]
    assert metadata["zoneinfo_timezone_database_version"]
