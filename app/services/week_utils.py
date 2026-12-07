"""ISO week parsing, normalization, and date range utilities.

Accepts both PRD shorthand (`YYYY-WW`, e.g. `2026-50`) and canonical ISO 8601
(`YYYY-Www`, e.g. `2026-W50`), normalizing internally to `YYYY-Www`.
"""

from datetime import date, timedelta
import re

_WEEK_PATTERN = re.compile(r"^(?P<year>\d{4})-W?(?P<week>\d{1,2})$", re.IGNORECASE)


def normalize_week(week_str: str) -> str:
    """Validate and normalize a week string into canonical `YYYY-Www` format."""
    if not week_str or not isinstance(week_str, str):
        raise ValueError("Week must be a non-empty string in 'YYYY-WW' or 'YYYY-Www' format.")

    match = _WEEK_PATTERN.match(week_str.strip())
    if not match:
        raise ValueError(
            f"Invalid week format '{week_str}'. Expected 'YYYY-WW' (e.g. '2026-50') or 'YYYY-Www' (e.g. '2026-W50')."
        )

    year = int(match.group("year"))
    week_num = int(match.group("week"))

    try:
        date.fromisocalendar(year, week_num, 1)
    except ValueError as exc:
        raise ValueError(
            f"Invalid ISO week '{week_str}': week {week_num} does not exist in year {year}."
        ) from exc

    return f"{year:04d}-W{week_num:02d}"


def date_to_iso_week(d: date) -> str:
    """Convert a calendar date to canonical `YYYY-Www` ISO week string."""
    iso_year, iso_week, _ = d.isocalendar()
    return f"{iso_year:04d}-W{iso_week:02d}"


def current_iso_week(today: date | None = None) -> str:
    """Return the current ISO week string (`YYYY-Www`)."""
    ref = today or date.today()
    return date_to_iso_week(ref)


def week_date_range(week_str: str) -> tuple[date, date]:
    """Return `(monday, sunday)` dates for a given week string."""
    normalized = normalize_week(week_str)
    year_str, week_part = normalized.split("-W")
    monday = date.fromisocalendar(int(year_str), int(week_part), 1)
    sunday = monday + timedelta(days=6)
    return monday, sunday


def add_weeks(week_str: str, offset: int) -> str:
    """Return the canonical ISO week string `offset` weeks after `week_str`."""
    monday, _ = week_date_range(week_str)
    target_monday = monday + timedelta(weeks=offset)
    return date_to_iso_week(target_monday)
