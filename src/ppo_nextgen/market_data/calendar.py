"""NYSE session calendar with timezone-aware UTC boundaries."""

from datetime import date, datetime, timezone

import pandas_market_calendars as mcal


_NYSE = mcal.get_calendar("NYSE")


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
