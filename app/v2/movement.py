"""Steps and distance per calendar week, month and year."""

from __future__ import annotations

import calendar
from datetime import date, timedelta

from fastapi import APIRouter, Query

from .. import db
from .i18n import tr

router = APIRouter()

# Garmin sport key fragment -> group shown in the app. First match wins.
_GROUPS = (
    ("cycl", "bike", "Rower", "Cycling"), ("biking", "bike", "Rower", "Cycling"),
    ("walking", "walk", "Spacery", "Walks"), ("hiking", "hike", "Wędrówki", "Hikes"),
    ("running", "run", "Bieg", "Running"), ("swimming", "swim", "Pływanie", "Swimming"),
)


def _today() -> date:
    return date.today()


def _bounds(period: str, offset: int, today: date) -> tuple[date, date]:
    """First and last day of the calendar period `offset` periods back."""
    if period == "week":
        start = today - timedelta(days=today.weekday() + 7 * offset)
        return start, start + timedelta(days=6)
    if period == "month":
        year, month = divmod(today.year * 12 + today.month - 1 - offset, 12)
        return date(year, month + 1, 1), date(year, month + 1, calendar.monthrange(year, month + 1)[1])
    return date(today.year - offset, 1, 1), date(today.year - offset, 12, 31)


def _rows(start: date, end: date) -> dict[date, tuple]:
    return {date.fromisoformat(r["date"]): (r["steps"], r["distance_m"]) for r in db._qa(
        "SELECT date, steps, distance_m FROM garmin_daily_stats WHERE date BETWEEN ? AND ? AND steps > 0",
        (start.isoformat(), end.isoformat()))}


def _summary(rows: dict[date, tuple], today: date) -> dict:
    # Today is still running: it counts in the totals but not in the daily average.
    full = [s for d, (s, _) in rows.items() if d < today] or [s for s, _ in rows.values()]
    distances = [m for _, m in rows.values() if m is not None]
    best = max(rows.items(), key=lambda x: x[1][0], default=None)
    return {
        "steps": sum(s for s, _ in rows.values()) if rows else None,
        "km": round(sum(distances) / 1000, 1) if distances else None,
        "avg_steps": round(sum(full) / len(full)) if full else None,
        "days": len(rows),
        "best": {"date": best[0].isoformat(), "steps": best[1][0]} if best else None,
    }


def _activities(start: date, end: date) -> list[dict]:
    out: dict[str, dict] = {}
    for r in db._qa("SELECT sport, distance_m, duration_s FROM garmin_activities "
                    "WHERE substr(start_time_local, 1, 10) BETWEEN ? AND ? AND distance_m > 0",
                    (start.isoformat(), end.isoformat())):
        key, pl, en = next(((k, pl, en) for part, k, pl, en in _GROUPS if part in (r["sport"] or "")),
                           ("other", "Inne", "Other"))
        g = out.setdefault(key, {"key": key, "label": tr(pl, en), "count": 0, "km": 0.0, "minutes": 0.0})
        g["count"] += 1
        g["km"] += r["distance_m"] / 1000
        g["minutes"] += (r["duration_s"] or 0) / 60
    return sorted(({**g, "km": round(g["km"], 1), "minutes": round(g["minutes"])} for g in out.values()),
                  key=lambda g: -g["km"])


@router.get("/movement")
def get_movement(period: str = Query("week", pattern="^(week|month|year)$"),
                 offset: int = Query(0, ge=0, le=520)) -> dict:
    today = _today()
    start, end = _bounds(period, offset, today)
    rows = _rows(start, end)

    if period == "year":
        bars = []
        for month in range(1, 13):
            values = [v for d, v in rows.items() if d.month == month]
            bars.append({"date": date(start.year, month, 1).isoformat(),
                         "steps": sum(s for s, _ in values) if values else None,
                         "km": round(sum(m or 0 for _, m in values) / 1000, 1) if values else None})
    else:
        bars = []
        for i in range((end - start).days + 1):
            day = start + timedelta(days=i)
            steps, metres = rows.get(day, (None, None))
            bars.append({"date": day.isoformat(), "steps": steps,
                         "km": round(metres / 1000, 1) if metres is not None else None})

    # A running period is compared with as many finished days of the one before.
    prev_start, prev_end = _bounds(period, offset + 1, today)
    if offset == 0:
        prev_end = min(prev_end, prev_start + timedelta(days=max((today - start).days - 1, 0)))

    first = db._qa("SELECT MIN(date) AS d FROM garmin_daily_stats WHERE steps > 0")[0]["d"]
    now = rows.get(today, (None, None)) if offset == 0 else _rows(today, today).get(today, (None, None))
    return {
        "period": period, "offset": offset, "start": start.isoformat(), "end": end.isoformat(),
        "today": {"steps": now[0], "km": round(now[1] / 1000, 1) if now[1] is not None else None},
        "total": _summary(rows, today), "previous": _summary(_rows(prev_start, prev_end), today),
        "bars": bars, "activities": _activities(start, end),
        "has_older": bool(first and date.fromisoformat(first) < start),
        "activities_since": db._qa("SELECT MIN(substr(start_time_local, 1, 10)) AS d FROM garmin_activities")[0]["d"],
    }
