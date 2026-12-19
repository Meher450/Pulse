"""Pure date helpers for the Time Entries week strip.

No database access here, so the week logic can be unit-tested on its own.
Weeks run Sunday to Saturday to match the calendars shown in the UI.
"""
from datetime import date, timedelta
from typing import Dict, List, Mapping, Tuple

DAYS_IN_WEEK = 7


def week_bounds(day: date) -> Tuple[date, date]:
    """Return (sunday, saturday) of the week that contains `day`."""
    # weekday(): Monday=0 ... Sunday=6, so shift by one to make Sunday=0
    days_since_sunday = (day.weekday() + 1) % DAYS_IN_WEEK
    start = day - timedelta(days=days_since_sunday)
    return start, start + timedelta(days=DAYS_IN_WEEK - 1)


def build_week(day: date, totals_by_date: Mapping[date, float]) -> List[Dict[str, object]]:
    """Return 7 {date, hours} rows for the week of `day`.

    Days with no entry in `totals_by_date` get 0, so the UI always has a full
    week to draw. Totals for dates outside the week are ignored.
    """
    start, _ = week_bounds(day)
    week = []
    for offset in range(DAYS_IN_WEEK):
        current = start + timedelta(days=offset)
        week.append({
            'date': current.strftime('%Y-%m-%d'),
            'hours': float(totals_by_date.get(current, 0)),
        })
    return week
