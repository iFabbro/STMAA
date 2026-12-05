"""NYSE session calendar with timezone-aware UTC boundaries and version metadata."""

import re
from datetime import date, datetime, timedelta, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from zoneinfo import TZPATH

import pandas_market_calendars as mcal
import pytz

_NYSE = mcal.get_calendar("NYSE")
_EXCHANGE_TIMEZONE = "America/New_York"


def _distribution_version(distribution: str) -> str:
    try:
        return version(distribution)
    except PackageNotFoundError:
        return "UNKNOWN"


def _zoneinfo_database_version() -> str:
    """Identify the active system zoneinfo database when its release is exposed."""
    for root in TZPATH:
        root_path = Path(root)
        version_file = root_path / "tzdata.zi"
        if version_file.is_file():
            first_line = version_file.read_text(encoding="utf-8").splitlines()[0]
            match = re.match(r"# version\s+(\S+)", first_line)
            if match:
                return match.group(1)
        if (root_path / _EXCHANGE_TIMEZONE).is_file():
            return "UNKNOWN"
    package_version = _distribution_version("tzdata")
    return (
        f"tzdata-package-{package_version}"
        if package_version != "UNKNOWN"
        else "UNKNOWN"
    )


def nyse_calendar_metadata() -> dict[str, str]:
    """Return actual calendar/timezone provenance without guessing system versions."""
    return {
        "calendar_id": "NYSE",
        "calendar_provider": "pandas_market_calendars",
        "calendar_provider_version": _distribution_version(
            "pandas_market_calendars"
        ),
        "exchange_timezone": _EXCHANGE_TIMEZONE,
        "calendar_timezone_database_version": getattr(
            pytz, "OLSON_VERSION", "UNKNOWN"
        ),
        "zoneinfo_timezone_database_version": _zoneinfo_database_version(),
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
