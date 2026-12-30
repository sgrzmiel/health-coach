"""Sleep overview: nights, averages, regularity and rule-based insights."""

from __future__ import annotations

import json
import math
import statistics
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Query

from .. import db
from .i18n import dec, tr

router = APIRouter()

DEFAULT_NEED_H = 7.5
ANALYSIS_DAYS = 90        # history used for the training / late-activity comparisons
REGULARITY_DAYS = 14
MIN_REGULARITY_NIGHTS = 5
MIN_WEEK_NIGHTS = 3
MIN_GROUP_NIGHTS = 5      # per group, before two groups are compared
LATE_HOUR = 20


def _need_h() -> float:
    try:
        value = float(str(db.get_config("sleep_need_h") or "").replace(",", "."))
    except ValueError:
        return DEFAULT_NEED_H
    return value if 4 <= value <= 12 else DEFAULT_NEED_H


def _clock(ms) -> str | None:
    """Garmin `*TimestampLocal` is local wall time encoded as if it were UTC: decode as UTC."""
    if not isinstance(ms, (int, float)):
        return None
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%H:%M")


def _times(raw_path: str | None) -> tuple[str | None, str | None]:
    if not raw_path:
        return None, None
    try:
        dto = json.loads((db.root() / raw_path).read_text())["sleep"]["dailySleepDTO"]
        return _clock(dto.get("sleepStartTimestampLocal")), _clock(dto.get("sleepEndTimestampLocal"))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None, None


def _night(row) -> dict:
    bed, wake = _times(row["raw_path"])
    return {
        "date": row["date"],  # wake-up date
        "hours": row["sleep_hours"],
        "score": row["sleep_score"],
        "deep_s": row["sleep_deep_s"],
        "light_s": row["sleep_light_s"],
        "rem_s": row["sleep_rem_s"],
        "awake_s": row["sleep_awake_s"],
        "bed_time": bed,
        "wake_time": wake,
        "spo2": row["sleep_spo2_avg"],
        "respiration": row["sleep_respiration_avg"],
        "sleep_stress": row["sleep_stress_avg"],
    }


def _window(nights: list[dict], end: date, days: int) -> list[dict]:
    lo, hi = (end - timedelta(days=days - 1)).isoformat(), end.isoformat()
    return [n for n in nights if lo <= n["date"] <= hi]


def _mean(values) -> float | None:
    values = [v for v in values if v is not None]
    return statistics.fmean(values) if values else None


def _round(value: float | None, digits: int = 1) -> float | None:
    return None if value is None else round(value, digits)


def _agg(nights: list[dict]) -> dict | None:
    if not nights:
        return None
    staged = [n for n in nights if None not in (n["deep_s"], n["light_s"], n["rem_s"])]
    total = sum(n["deep_s"] + n["light_s"] + n["rem_s"] for n in staged)
    return {
        "hours": _round(_mean(n["hours"] for n in nights), 2),
        "score": _round(_mean(n["score"] for n in nights)),
        "deep_pct": round(100 * sum(n["deep_s"] for n in staged) / total, 1) if total else None,
        "rem_pct": round(100 * sum(n["rem_s"] for n in staged) / total, 1) if total else None,
    }


def _from_noon(hhmm: str) -> int:
    """Minutes since 12:00, so times around midnight stay contiguous."""
    h, m = hhmm.split(":")
    return (int(h) * 60 + int(m) - 720) % 1440


def _hhmm(from_noon: float) -> str:
    total = (math.floor(from_noon + 0.5) + 720) % 1440
    return f"{total // 60:02d}:{total % 60:02d}"


def _regularity(nights: list[dict]) -> dict | None:
    timed = [n for n in nights if n["bed_time"] and n["wake_time"]]
    if len(timed) < MIN_REGULARITY_NIGHTS:
        return None
    bed = [_from_noon(n["bed_time"]) for n in timed]
    wake = [_from_noon(n["wake_time"]) for n in timed]
    return {
        "bed_std_min": round(statistics.pstdev(bed)),
        "wake_std_min": round(statistics.pstdev(wake)),
        "avg_bed": _hhmm(statistics.fmean(bed)),
        "avg_wake": _hhmm(statistics.fmean(wake)),
    }


def _activity_days(start: date, end: date) -> tuple[dict[str, float], set[str], str | None]:
    """Training load per day, days with a late workout, and the first day with any activity."""
    first = db._qone("SELECT MIN(substr(start_time_local, 1, 10)) AS d FROM garmin_activities")["d"]
    rows = db._qa(
        "SELECT start_time_local, sport, duration_s, training_load FROM garmin_activities "
        "WHERE substr(start_time_local, 1, 10) BETWEEN ? AND ?",
        (start.isoformat(), end.isoformat()),
    )
    load: dict[str, float] = {}
    late: set[str] = set()
    for r in rows:
        try:
            began = datetime.fromisoformat(r["start_time_local"])
        except (TypeError, ValueError):
            continue
        day = began.date().isoformat()
        load[day] = load.get(day, 0.0) + (r["training_load"] or 0.0)
        finished = began + timedelta(seconds=r["duration_s"] or 0)
        is_walk = "walk" in (r["sport"] or "").lower()
        if not is_walk and (r["duration_s"] or 0) >= 20 * 60:
            if finished.date() > began.date() or finished.hour >= LATE_HOUR:
                late.add(day)
    return load, late, first


def _insight(title: str, body: str, tone: str) -> dict:
    return {"title": title, "body": body, "tone": tone}


def _pl(value: float, digits: int = 1) -> str:
    return dec(f"{value:.{digits}f}")


def _compare(a: list[dict], b: list[dict]) -> str | None:
    """Describe a notable difference of group `a` against group `b`, or None if there is none."""
    if len(a) < MIN_GROUP_NIGHTS or len(b) < MIN_GROUP_NIGHTS:
        return None
    parts = []
    hours = _mean(n["hours"] for n in a) - _mean(n["hours"] for n in b)
    if abs(hours) >= 0.5:
        parts.append(tr(f"snu {'więcej' if hours > 0 else 'mniej'} o ok. {_pl(abs(hours))} h",
                        f"about {_pl(abs(hours))} h {'more' if hours > 0 else 'less'} sleep"))
    sa = [n["score"] for n in a if n["score"] is not None]
    sb = [n["score"] for n in b if n["score"] is not None]
    if len(sa) >= MIN_GROUP_NIGHTS and len(sb) >= MIN_GROUP_NIGHTS:
        score = statistics.fmean(sa) - statistics.fmean(sb)
        if abs(score) >= 5:
            parts.append(tr(f"wynik snu {'wyższy' if score > 0 else 'niższy'} o ok. {round(abs(score))} pkt",
                            f"sleep score about {round(abs(score))} pts {'higher' if score > 0 else 'lower'}"))
    return ", ".join(parts) or None


def _activity_insights(nights: list[dict], end: date) -> list[dict]:
    load, late, first = _activity_days(end - timedelta(days=ANALYSIS_DAYS), end)
    if not first:
        return []
    # (day before the night, night); days before the activity history starts are unknown, not rest.
    pairs = [((date.fromisoformat(n["date"]) - timedelta(days=1)).isoformat(), n)
             for n in _window(nights, end, ANALYSIS_DAYS)]
    pairs = [(d, n) for d, n in pairs if d >= first]
    out = []
    diff = _compare([n for d, n in pairs if d in late], [n for d, n in pairs if d not in late])
    if diff:
        out.append(_insight(
            tr("Późne treningi a sen", "Late workouts and sleep"),
            tr(f"Po dniach z treningiem kończonym po {LATE_HOUR}:00: {diff} (względem pozostałych nocy). "
               "To zbieżność w Twoich danych, nie dowód przyczyny.",
               f"After days with a workout ending past {LATE_HOUR}:00: {diff} (vs other nights). "
               "This is a correlation in your data, not proof of cause."),
            "neutral"))
    loads = sorted(v for v in load.values() if v > 0)
    if len(loads) >= 2 * MIN_GROUP_NIGHTS:
        high = loads[len(loads) * 2 // 3]
        diff = _compare([n for d, n in pairs if load.get(d, 0) >= high],
                        [n for d, n in pairs if load.get(d, 0) < high])
        if diff:
            out.append(_insight(
                tr("Ciężkie dni treningowe a sen", "Hard training days and sleep"),
                tr(f"Po dniach z największym obciążeniem: {diff} (względem pozostałych nocy). "
                   "To zbieżność w Twoich danych, nie dowód przyczyny.",
                   f"After your highest-load days: {diff} (vs other nights). "
                   "This is a correlation in your data, not proof of cause."),
                "neutral"))
    return out


def _insights(nights: list[dict], end: date, need: float, regularity: dict | None) -> list[dict]:
    out = []
    week = _window(nights, end, 7)
    if len(week) < MIN_WEEK_NIGHTS:
        out.append(_insight(tr("Za mało danych", "Not enough data"),
                            tr("W ostatnim tygodniu jest za mało nocy z zegarka, by ocenić trend.",
                               "Too few nights from the watch in the last week to judge a trend."), "neutral"))
    else:
        avg = _mean(n["hours"] for n in week)
        head = tr(f"Średnio {_pl(avg)} h z ostatnich nocy ({len(week)}), cel {_pl(need)} h.",
                  f"{_pl(avg)} h on average over recent nights ({len(week)}), goal {_pl(need)} h.")
        if avg < need - 0.5:
            out.append(_insight(tr("Za mało snu", "Not enough sleep"),
                                head + tr(" Spróbuj kłaść się 20–30 min wcześniej przez kilka dni.",
                                          " Try going to bed 20–30 min earlier for a few days."), "warn"))
        elif avg < need:
            out.append(_insight(tr("Trochę poniżej celu", "Slightly below the goal"),
                                head + tr(" Brakuje niewiele.", " Not far off."), "neutral"))
        else:
            out.append(_insight(tr("Długość snu w normie", "Sleep duration on track"), head, "good"))
        earlier = [n for n in _window(nights, end, 28) if n not in week]
        if len(earlier) >= 10:
            change = avg - _mean(n["hours"] for n in earlier)
            if abs(change) >= 0.5:
                word = tr("dłużej", "longer") if change > 0 else tr("krócej", "less")
                out.append(_insight(
                    tr("Trend długości snu", "Sleep duration trend"),
                    tr(f"W ostatnim tygodniu śpisz o ok. {_pl(abs(change))} h {word} niż w trzech wcześniejszych.",
                       f"In the last week you sleep about {_pl(abs(change))} h {word} than in the three before."),
                    "good" if change > 0 else "warn"))
    last = nights[-1]
    if last["hours"] < need - 1.5:
        out.append(_insight(
            tr("Krótka ostatnia noc", "Short night"),
            tr(f"{_pl(last['hours'])} h. Jedna noc to nie problem: rozważ lżejszy dzień i wcześniejszy sen.",
               f"{_pl(last['hours'])} h. One night is not a problem: consider an easier day and an earlier bedtime."),
            "warn"))
    if regularity:
        spread = max(regularity["bed_std_min"], regularity["wake_std_min"])
        detail = tr(f"Zasypianie zwykle ok. {regularity['avg_bed']} (±{regularity['bed_std_min']} min), "
                    f"pobudka ok. {regularity['avg_wake']} (±{regularity['wake_std_min']} min).",
                    f"You usually fall asleep around {regularity['avg_bed']} (±{regularity['bed_std_min']} min) "
                    f"and wake around {regularity['avg_wake']} (±{regularity['wake_std_min']} min).")
        if spread > 60:
            out.append(_insight(tr("Nieregularne pory snu", "Irregular sleep times"),
                                detail + tr(" Najłatwiej zacząć od stałej godziny pobudki.",
                                            " The easiest start is a fixed wake-up time."), "warn"))
        elif spread <= 30:
            out.append(_insight(tr("Regularny rytm", "Regular rhythm"), detail, "good"))
        else:
            out.append(_insight(tr("Pory snu dość zmienne", "Fairly variable sleep times"), detail, "neutral"))
    out += _activity_insights(nights, end)
    out.append(_insight(
        tr("Jak czytać te dane", "How to read this data"),
        tr("Zegarek na nadgarstku tylko szacuje fazy snu. Trend z wielu nocy mówi więcej niż jedna noc.",
           "A wrist watch only estimates sleep stages. A trend over many nights says more than a single night."),
        "neutral"))
    return out


@router.get("/sleep")
def sleep(days: int = Query(30, ge=1, le=365)) -> dict:
    need = _need_h()
    end_row = db._qone("SELECT MAX(date) AS d FROM garmin_daily_stats WHERE sleep_hours > 0 AND date <= ?",
                       (date.today().isoformat(),))
    if not end_row["d"]:
        return {"last": None, "avg_7d": None, "baseline_28d": None, "debt_h_7d": None, "need_h": need,
                "regularity": None, "insights": [], "nights": []}
    end = date.fromisoformat(end_row["d"])
    span = max(days, ANALYSIS_DAYS)
    rows = db._qa(
        "SELECT * FROM garmin_daily_stats WHERE sleep_hours > 0 AND date BETWEEN ? AND ? ORDER BY date",
        ((end - timedelta(days=span - 1)).isoformat(), end.isoformat()),
    )
    nights = [_night(r) for r in rows]
    week = _window(nights, end, 7)
    regularity = _regularity(_window(nights, end, REGULARITY_DAYS))
    # Shortfalls only: a long night does not cancel a short one. Missing nights count as unknown.
    debt = sum(max(0.0, need - n["hours"]) for n in week) if len(week) >= MIN_WEEK_NIGHTS else None
    return {
        "last": nights[-1],
        "avg_7d": _agg(week),
        "baseline_28d": _agg(_window(nights, end, 28)),
        "debt_h_7d": _round(debt),
        "need_h": need,
        "regularity": regularity,
        "insights": _insights(nights, end, need, regularity),
        "nights": _window(nights, end, days),
    }
