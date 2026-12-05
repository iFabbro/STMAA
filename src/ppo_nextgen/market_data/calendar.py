"""NYSE session calendar with timezone-aware UTC boundaries and version metadata."""

from datetime import date, datetime, timedelta, timezone
from importlib.metadata import PackageNotFoundError, version

import pandas_market_calendars as mcal

_NYSE = mcal.get_calendar("NYSE")
_EXCHANGE_TIMEZONE = "America/New_York"


def _distribution_version(distribution: str) -> str:
    try:
        return version(distribution)
    except PackageNotFoundError:
        return "UNKNOWN"


def nyse_calendar_metadata() -> dict[str, str]:
    """Return reproducibility metadata without guessing the system tzdb version."""
    return {
        "calendar_id": "NYSE",
        "calendar_provider": "pandas_market_calendars",
        "calendar_provider_version": _distribution_version(
            "pandas_market_calendars"
        ),
        "exchange_timezone": _EXCHANGE_TIMEZONE,
        "timezone_database_version": _distribution_version("tzdata"),
    }


def nyse_session_dates(
    start_date: date, end_date_exclusive: date
) -> tuple[date, ...]:
    """Return every NYSE session in [start_date, end_date_exclusive)."""
    for name, value in (
        ("start_date", start_date),
        ("end_date_exclusive", end_date_exclusive),
    ):
        if not isinstance(value, date) or isinstance(value, datetime):
            raise ValueError(f"{name} must be a date")
    if end_date_exclusive <= start_date:
        raise ValueError("end_date_exclusive must be after start_date")
    schedule = _NYSE.schedule(
        start_date=start_date.isoformat(),
        end_date=(end_date_exclusive - timedelta(days=1)).isoformat(),
    )
    return tuple(timestamp.date() for timestamp in schedule.index)


def nyse_session_bounds(
    session_date: date,
) -> tuple[datetime, datetime] | None:
    """Return (open, close) in UTC, or None when the date is not a session."""
    if not isinstance(session_date, date) or isinstance(session_date, datetime):
        raise ValueError("session_date must be a date, not a datetime")

    schedule = _NYSE.schedule(
        start_date=session_date.isoformat(),
        end_date=session_date.isoformat(),
    )
    if schedule.empty:
        return None

    row = schedule.iloc[0]
    market_open = row["market_open"].to_pydatetime().astimezone(timezone.utc)
    market_close = row["market_close"].to_pydatetime().astimezone(timezone.utc)
    return market_open, market_close
