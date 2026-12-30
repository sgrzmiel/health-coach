"""Goals ("targets"): automatic metrics from real tables, honest progress and pace.

Unknown stays null: stale or thin data gives no progress and pace "unknown".
The primary weight goal is id 0 and lives in app_config (goal_weight_kg / goal_date).
"""

from __future__ import annotations

import json
import logging
import math
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Body, HTTPException

from .. import db
from . import GOAL_DEFAULTS, core, i18n
from . import energy as en
from . import plan, readiness, training
from .i18n import dec, t, tr

router = APIRouter()
log = logging.getLogger(__name__)

KINDS = ("weight", "strength", "cardio", "habit", "custom")
STATUSES = ("active", "paused", "done", "archived")

HISTORY_DAYS = 180
WEEKS_SHOWN = 16
WEEKS_AVERAGED = 4
MAX_WEEKLY_LOSS = 0.007     # share of body weight
EASY_WEEKLY_LOSS = 0.005    # used to suggest a calmer deadline
SAFETY_MARK = "Uwaga na tempo:"
SAFETY_MARK_EN = "Watch the pace:"

# key: (label, unit, direction, kind)
METRICS = {
    "weight_kg": ("Waga (trend)", "kg", "down", "weight"),
    "fat_pct": ("Tkanka tłuszczowa", "%", "down", "weight"),
    "strength_per_week": ("Treningi siłowe w tygodniu", "x/tydz.", "up", "strength"),
    "z2_min_per_week": ("Minuty w strefie 2 w tygodniu", "min/tydz.", "up", "cardio"),
    "steps_avg": ("Kroki (średnia 7 dni)", "kroki", "up", "habit"),
    "sleep_hours_avg": ("Sen (średnia 7 dni)", "h", "up", "habit"),
    "resting_hr": ("Tętno spoczynkowe (średnia 7 dni)", "bpm", "down", "habit"),
    "vo2max": ("VO2max", "ml/kg/min", "up", "cardio"),
    "longest_run_km": ("Najdłuższy bieg (90 dni)", "km", "up", "cardio"),
    "manual": ("Wartość wpisywana ręcznie", "", "up", "custom"),
}
# Levels to hold week after week: progress is current/target and there is no deadline maths.
HABITS = ("strength_per_week", "z2_min_per_week", "steps_avg", "sleep_hours_avg", "resting_hr")
# How old the newest data may be before progress and pace become unknown.
MAX_AGE = {"weight_kg": 10, "fat_pct": 14, "vo2max": 42, "longest_run_km": 14, "e1rm": 42}
DEFAULT_MAX_AGE = 7


def _today() -> date:
    return date.today()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _fail(detail: str, status: int = 400) -> HTTPException:
    return HTTPException(status_code=status, detail=detail)


def _num(value: float) -> str:
    return dec(f"{round(value, 2):g}")


def _avg(values: list[float]) -> float:
    return sum(values) / len(values)


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


class Series:
    """A metric as of today. `current` may be old; `stale` says it must not be judged."""

    def __init__(self, current: Optional[float] = None, history: Optional[list] = None,
                 last: Optional[date] = None, max_age: int = DEFAULT_MAX_AGE, problem: str = ""):
        self.current = None if current is None else round(current, 2)
        cutoff = _today() - timedelta(days=HISTORY_DAYS)
        self.history = [(d, round(v, 2)) for d, v in (history or []) if d >= cutoff]
        self.stale = bool(last and (_today() - last).days > max_age)
        self.problem = tr(f"Ostatnie dane z {last.isoformat()}.", f"Latest data from {last.isoformat()}.") if self.stale else problem


def _day_of(text: str) -> date:
    return date.fromisoformat(text[:10])


def _weight(column: str, max_age: int) -> Series:
    points = [(en.parse_date(r["date"]), float(r[column]))
              for r in core._weight_rows(_today()) if r[column] is not None]
    if not points:
        return Series(problem=tr("Brak pomiarów.", "No measurements."))
    trend = en.ewma(points)
    history = [(d, t) for (d, _), t in zip(points, trend)]
    return Series(trend[-1], history, points[-1][0], max_age)


def _activities(since: date) -> list:
    return db._qa(
        "SELECT substr(start_time_local, 1, 10) d, sport, distance_m, hr_zones_json, vo2max "
        "FROM garmin_activities WHERE substr(start_time_local, 1, 10) BETWEEN ? AND ?",
        (since.isoformat(), _today().isoformat()),
    )


def _data_through() -> Optional[date]:
    """Newest day for which "no training" can be told apart from "not synced"."""
    row = db._qone(
        "SELECT MAX(d) FROM (SELECT MAX(substr(start_time_local, 1, 10)) d FROM garmin_activities "
        "UNION ALL SELECT MAX(date) FROM garmin_daily_stats WHERE steps IS NOT NULL "
        "UNION ALL SELECT MAX(date) FROM gym_sessions)"
    )
    return _day_of(row[0]) if row[0] else None


def _first_training_day() -> Optional[date]:
    row = db._qone(
        "SELECT MIN(d) FROM (SELECT MIN(substr(start_time_local, 1, 10)) d FROM garmin_activities "
        "UNION ALL SELECT MIN(date) FROM gym_sessions)"
    )
    return _day_of(row[0]) if row[0] else None


def _weekly(values_by_day: dict[date, float], problem: str = "") -> Series:
    """Per-week sums; current = mean of the last full weeks that have data."""
    first, through = _first_training_day(), _data_through()
    if not first or not through:
        return Series(problem=tr("Brak danych o treningach.", "No training data."))
    this_week = _today() - timedelta(days=_today().weekday())
    weeks = []
    for i in range(WEEKS_SHOWN, 0, -1):
        start = this_week - timedelta(weeks=i)
        if start >= first - timedelta(days=first.weekday()) and start <= through:
            weeks.append((start, sum(values_by_day.get(start + timedelta(days=n), 0) for n in range(7))))
    recent = [v for d, v in weeks if d >= this_week - timedelta(weeks=WEEKS_AVERAGED)]
    current = _avg(recent) if len(recent) >= 2 and not problem else None
    if current is None and not problem:
        problem = tr("Za mało pełnych tygodni z danymi.", "Not enough full weeks with data.")
    return Series(current, weeks, through, DEFAULT_MAX_AGE, problem)


def _strength() -> Series:
    since = _today() - timedelta(weeks=WEEKS_SHOWN + 1)
    return _weekly({d: 1 for d in plan.strength_days(since, _today())})  # too short sessions do not count


def _z2() -> Series:
    since = _today() - timedelta(weeks=WEEKS_SHOWN + 1)
    minutes: dict[date, float] = {}
    recent = with_zones = 0
    for a in _activities(since):
        if a["sport"] in readiness.WALK_SPORTS:  # walks are movement, not zone 2 training
            continue
        day = _day_of(a["d"])
        zones = training._zones(a) or []
        if (_today() - day).days <= 7 * WEEKS_AVERAGED and a["sport"] != readiness.STRENGTH_SPORT:
            recent += 1
            with_zones += bool(zones)
        z2 = sum(z["seconds"] for z in zones if z["zone"] == 2) / 60
        minutes[day] = minutes.get(day, 0) + z2
    problem = tr("Większość aktywności nie ma stref tętna.",
                 "Most activities have no heart rate zones.") if recent and with_zones * 2 < recent else ""
    return _weekly(minutes, problem)


def _daily(column: str, include_today: bool) -> Series:
    """7-day average ending at the last day with data; history is weekly averages."""
    until = _today() if include_today else _today() - timedelta(days=1)  # today's steps are partial
    values = {
        _day_of(r["date"]): float(r[column])
        for r in db._qa(f"SELECT date, {column} FROM garmin_daily_stats "
                        f"WHERE date BETWEEN ? AND ? AND {column} > 0",
                        ((_today() - timedelta(days=HISTORY_DAYS)).isoformat(), until.isoformat()))
    }
    if not values:
        return Series(problem=tr("Brak danych z Garmina.", "No Garmin data."))
    last = max(values)
    window = [v for d, v in values.items() if (last - d).days < 7]
    weeks: dict[date, list] = {}
    for d in sorted(values):
        weeks.setdefault(d - timedelta(days=d.weekday()), []).append(values[d])
    history = [(d, _avg(v)) for d, v in weeks.items() if len(v) >= 3]
    enough = len(window) >= 4
    return Series(_avg(window) if enough else None, history, last, DEFAULT_MAX_AGE,
                  "" if enough else tr("Za mało dni z danymi w ostatnim tygodniu.",
                                          "Not enough days with data in the last week."))


def _vo2max() -> Series:
    values: dict[date, float] = {}
    for a in _activities(_today() - timedelta(days=365)):
        if a["vo2max"] and a["vo2max"] > 0:
            day = _day_of(a["d"])
            values[day] = max(a["vo2max"], values.get(day, 0))
    if not values:
        return Series(problem=tr("Brak pomiarów VO2max.", "No VO2max measurements."))
    last = max(values)
    window = [v for d, v in values.items() if (last - d).days < 28]
    return Series(_avg(window), sorted(values.items()), last, MAX_AGE["vo2max"])


def _longest_run() -> Series:
    runs = [(_day_of(a["d"]), a["distance_m"] / 1000)
            for a in _activities(_today() - timedelta(days=HISTORY_DAYS))
            if "run" in (a["sport"] or "") and a["distance_m"]]
    recent = [km for d, km in runs if (_today() - d).days < 90]
    weeks: dict[date, float] = {}
    for d, km in sorted(runs):
        week = d - timedelta(days=d.weekday())
        weeks[week] = max(km, weeks.get(week, 0))
    # Staleness is about the sync, not about the last run.
    return Series(max(recent) if recent else None, list(weeks.items()), _data_through(),
                  MAX_AGE["longest_run_km"], "" if recent else tr("Brak biegów w danych z 90 dni.", "No runs in the last 90 days."))


def _program_exercises() -> dict[str, dict]:
    try:
        program = training.load_program()
        found = list(program.get("exercises") or [])
        for day in program.get("days") or []:
            found += day.get("exercises") or []
        found += program.get("weekend_extras") or []
        return {e["key"]: e for e in found if e.get("key")}
    except Exception:
        log.warning("training program unavailable", exc_info=True)
        return {}


def _e1rm(key: str) -> Series:
    """Best estimated 1RM (Epley) of the last 6 weeks."""
    exercise = _program_exercises().get(key) or {"key": key, "name": key}
    try:
        sessions = training._history(exercise, _today())
    except Exception:
        log.warning("exercise history unavailable", exc_info=True)
        sessions = []
    points = sorted(
        (_day_of(s["date"]), s["weight_kg"] * (1 + s["reps"] / 30))
        for s in sessions if s.get("weight_kg") and s.get("reps") and s["reps"] <= 15
    )
    if not points:
        return Series(problem=tr("Brak serii z ciężarem i powtórzeniami.", "No sets with load and reps."))
    last = points[-1][0]
    best = max(v for d, v in points if (last - d).days < 42)
    return Series(best, points, last, MAX_AGE["e1rm"])


def metric_info(metric: str) -> Optional[tuple[str, str, str, str]]:
    """(label, unit, direction, kind), or None for an unknown metric."""
    if metric.startswith("e1rm:") and metric[5:].strip():
        name = (_program_exercises().get(metric[5:]) or {}).get("name") or metric[5:]
        name = t(name)
        return tr(f"{name}: szacowany 1RM", f"{name}: estimated 1RM"), "kg", "up", "strength"
    info = METRICS.get(metric)
    return (t(info[0]), t(info[1]), info[2], info[3]) if info else None


def metric_series(metric: str, manual: Optional[float] = None) -> Series:
    builders = {
        "weight_kg": lambda: _weight("kg", MAX_AGE["weight_kg"]),
        "fat_pct": lambda: _weight("fat_pct", MAX_AGE["fat_pct"]),
        "strength_per_week": _strength,
        "z2_min_per_week": _z2,
        "steps_avg": lambda: _daily("steps", False),
        "sleep_hours_avg": lambda: _daily("sleep_hours", True),
        "resting_hr": lambda: _daily("resting_hr", True),
        "vo2max": _vo2max,
        "longest_run_km": _longest_run,
        "manual": lambda: Series(manual),
    }
    if metric.startswith("e1rm:"):
        return _e1rm(metric[5:])
    build = builders.get(metric)
    return build() if build else Series(problem=tr("Nieznany wskaźnik.", "Unknown metric."))


# ---------------------------------------------------------------------------
# Progress and pace
# ---------------------------------------------------------------------------


def _direction(metric: str, start: Optional[float], target: float) -> str:
    """Body numbers can be set either way; the rest follow the metric."""
    if metric in ("weight_kg", "fat_pct", "manual") and start is not None and start != target:
        return "up" if target > start else "down"
    info = metric_info(metric)
    return info[2] if info else "up"


def _reached(direction: str, current: float, target: float) -> bool:
    return current >= target if direction == "up" else current <= target


def _progress(metric: str, direction: str, start: Optional[float], current: float, target: float) -> Optional[float]:
    if _reached(direction, current, target):
        return 1.0
    if metric in HABITS or metric == "longest_run_km":
        ratio = current / target if direction == "up" else target / current
    elif start is None or start == target:
        return None
    else:
        ratio = (current - start) / (target - start)
    return round(min(max(ratio, 0.0), 1.0), 3)


def _rate(metric: str, series: Series) -> Optional[float]:
    """Observed change per week, or None when the data is too thin to tell."""
    if metric == "weight_kg":
        raw = [(en.parse_date(r["date"]), float(r["kg"])) for r in core._weight_rows(_today()) if r["kg"]]
        return en.weekly_rate(raw)
    points = [(d, v) for d, v in series.history if (_today() - d).days <= 56]
    if len(points) < 3 or (points[-1][0] - points[0][0]).days < 14:
        return None
    xs = [(d - points[0][0]).days for d, _ in points]
    mx, my = _avg(xs), _avg([v for _, v in points])
    sxx = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (v - my) for x, (_, v) in zip(xs, points)) / sxx * 7


def _safety_note(current: float, target: float, weeks: float) -> str:
    per_week = (current - target) / weeks
    if per_week <= current * MAX_WEEKLY_LOSS:
        return ""
    calmer = _today() + timedelta(weeks=math.ceil((current - target) / (current * EASY_WEEKLY_LOSS)))
    weekly = _num(round(per_week, 1))
    share = _num(round(per_week / current * 100, 1))
    return tr(f"{SAFETY_MARK} ten termin wymaga ok. {weekly} kg tygodniowo ({share}% masy), więcej niż ok. 0,7%. "
              f"Spokojniejszy termin: {calmer.isoformat()}.",
              f"{SAFETY_MARK_EN} this deadline needs about {weekly} kg a week ({share}% of body weight), "
              f"more than about 0.7%. A calmer deadline: {calmer.isoformat()}.")


def _evaluate(metric: str, target: float, start: Optional[float], deadline: Optional[str],
              status: str, series: Series) -> dict:
    current = series.current
    direction = _direction(metric, start, target)
    out = {"current_value": current, "progress": None, "pace": "unknown", "required_per_week": None,
           "safety": "", "data_note": series.problem}
    if current is None or series.stale:
        return out
    out["progress"] = _progress(metric, direction, start, current, target)
    if status != "active":
        return out
    reached = _reached(direction, current, target)
    if metric in HABITS:
        if not reached:
            out["pace"] = "behind"
        else:
            margin = (current - target if direction == "up" else target - current) / target
            out["pace"] = "ahead" if margin >= 0.15 else "on"
        return out
    if reached:
        out["pace"] = "ahead"
        return out
    if not deadline:
        return out
    weeks = (date.fromisoformat(deadline) - _today()).days / 7
    if weeks <= 0:
        out["pace"] = "behind"
        return out
    weeks = max(weeks, 1.0)  # "per week" over a few days would be a meaningless figure
    required = (target - current) / weeks
    out["required_per_week"] = round(required, 2)
    if metric == "weight_kg" and required < 0:
        out["safety"] = _safety_note(current, target, weeks)
    rate = _rate(metric, series)
    if rate is not None:
        ratio = rate / required
        out["pace"] = "ahead" if ratio > 1.15 else "on" if ratio >= 0.85 else "behind"
    return out


# ---------------------------------------------------------------------------
# Targets
# ---------------------------------------------------------------------------


def _config_float(key: str) -> Optional[float]:
    try:
        return float(db.get_config(key) or "")
    except ValueError:
        return None


def _label(metric: str, lang: str) -> str:
    with i18n.use(lang):
        info = metric_info(metric)
    return info[0] if info else ""


def _title_out(metric: str, title: str) -> str:
    """Automatic and seeded titles follow the language; the user's own stay as typed."""
    if title == _label(metric, "pl"):
        return _label(metric, i18n.lang())
    return i18n.t(title) if title in i18n.TABLES["target_text"] else title


def _title_in(metric: str, title: str) -> str:
    """The stored form of a title a client sends back translated."""
    if title and title == _label(metric, "en"):
        return _label(metric, "pl")
    return i18n.canon(title, "target_text")


def _note_out(note: str) -> str:
    note = note.replace(_OLD_Z2_NOTE, Z2_NOTE)
    for pl, en in i18n.TABLES["target_text"].items():
        if i18n.is_en():
            note = note.replace(pl, en)
    return note


def _build(*, target_id: int, kind: str, title: str, metric: str, unit: str, start: Optional[float],
           target: float, manual: Optional[float], start_date: str, deadline: Optional[str],
           status: str, note: str) -> dict:
    try:
        series = metric_series(metric, manual)
        result = _evaluate(metric, target, start, deadline, status, series)
    except Exception:  # one broken source must not hide the other goals
        log.warning("metric %s unavailable", metric, exc_info=True)
        series = Series()
        result = _evaluate(metric, target, start, deadline, status, series)
    safety, data_note = result.pop("safety"), result.pop("data_note")
    return {
        "id": target_id, "kind": kind, "title": _title_out(metric, title), "metric": metric, "unit": t(unit),
        "start_value": start, "target_value": target, "start_date": start_date, "deadline": deadline,
        "status": status, **result,
        "note": " ".join(part for part in (_note_out(note), safety) if part),
        "data_note": data_note or None,
        "primary": target_id == 0,
        "history": [{"date": d.isoformat(), "value": v} for d, v in series.history],
    }


def _primary() -> dict:
    target = _config_float("goal_weight_kg") or float(GOAL_DEFAULTS["goal_weight_kg"])
    start = _config_float("goal_weight_start_kg")
    start_date = db.get_config("goal_weight_start_date")
    current = metric_series("weight_kg")
    # The start is fixed at first use, and reset when the goal moves to the other side of it.
    wrong_side = (start is not None and current.current is not None
                  and (start - target) * (current.current - target) < 0
                  and abs(current.current - target) > 1.0)
    if (start is None or wrong_side) and current.current is not None and not current.stale:
        start, start_date = round(current.current, 1), _today().isoformat()
        db.set_config("goal_weight_start_kg", str(start))
        db.set_config("goal_weight_start_date", start_date)
    return _build(
        target_id=0, kind="weight",
        title=db.get_config("goal_weight_title") or tr(f"Waga {_num(target)} kg", f"Weight {_num(target)} kg"),
        metric="weight_kg", unit="kg", start=start, target=target, manual=None,
        start_date=start_date or _today().isoformat(), deadline=db.get_config("goal_date") or None,
        status=db.get_config("goal_weight_status") or "active",
        note=db.get_config("goal_weight_note") or "",
    )


def _from_row(row) -> dict:
    return _build(
        target_id=row["id"], kind=row["kind"], title=row["title"], metric=row["metric"], unit=row["unit"],
        start=row["start_value"], target=row["target_value"], manual=row["manual_value"],
        start_date=row["start_date"], deadline=row["deadline"], status=row["status"], note=row["note"],
    )


def _insert(kind: str, title: str, metric: str, unit: str, start: Optional[float], target: float,
            manual: Optional[float] = None, deadline: Optional[str] = None, note: str = "") -> int:
    return db._q(
        "INSERT INTO targets (kind, title, metric, unit, start_value, target_value, manual_value, "
        "start_date, deadline, status, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)",
        (kind, title, metric, unit, start, target, manual, _today().isoformat(), deadline, note, _now()),
    ).lastrowid


Z2_NOTE = "Liczy się rower i inne cardio; spacery nie."
_OLD_Z2_NOTE = "Spacery w strefie 2 też się liczą."  # seeded before walks stopped counting

_SEEDS = (
    ("strength", "Siłownia 2 razy w tygodniu", "strength_per_week", 2, ""),
    ("cardio", "150 minut w strefie 2 tygodniowo", "z2_min_per_week", 150, Z2_NOTE),
    ("cardio", "Półmaraton (długoterminowo)", "longest_run_km", 21.1, "Bez terminu. Dystans budować stopniowo."),
)


def _seed() -> None:
    """Once, and only into an empty table, so deleted goals do not come back."""
    if db.get_config("targets_seeded"):
        return
    if not db._qone("SELECT 1 FROM targets LIMIT 1"):
        for kind, title, metric, target, note in _SEEDS:
            _insert(kind, title, metric, METRICS[metric][1], metric_series(metric).current, target, note=note)
    db.set_config("targets_seeded", "1")


def all_targets() -> list[dict]:
    _seed()
    return [_primary(), *(_from_row(r) for r in db._qa("SELECT * FROM targets ORDER BY id"))]


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

_FIELDS = {"kind", "title", "metric", "unit", "start_value", "target_value", "current_value",
           "deadline", "status", "note"}


def _number(value, message: str) -> float:
    if isinstance(value, bool):
        raise _fail(message)
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise _fail(message)
    if not math.isfinite(number) or not 0 <= number <= 1_000_000:
        raise _fail(message)
    return number


def _clean(payload: dict) -> dict:
    """Validate the writable fields present in the payload. Unknown keys are rejected."""
    unknown = set(payload) - _FIELDS
    if unknown:
        raise _fail(tr(f"Nieznane pole: {sorted(unknown)[0]}", f"Unknown field: {sorted(unknown)[0]}"))
    out: dict = {}
    for key, value in payload.items():
        if key in ("target_value", "start_value", "current_value"):
            optional = key != "target_value"
            out[key] = None if value is None and optional else _number(value, tr("Wartość musi być liczbą nieujemną", "The value must be a non-negative number"))
        elif key == "deadline":
            try:
                out[key] = en.parse_date(value).isoformat() if value else None
            except (ValueError, TypeError):
                raise _fail(tr("Nieprawidłowa data (oczekiwane RRRR-MM-DD)", "Invalid date (expected YYYY-MM-DD)"))
        elif key == "kind":
            if value not in KINDS:
                raise _fail(tr("Nieznany rodzaj celu", "Unknown goal kind"))
            out[key] = value
        elif key == "status":
            if value not in STATUSES:
                raise _fail(tr("Nieznany status", "Unknown status"))
            out[key] = value
        elif key == "metric":
            if not isinstance(value, str) or not metric_info(value):
                raise _fail(tr("Nieznany wskaźnik", "Unknown metric"))
            out[key] = value
        else:
            text = "" if value is None else str(value)
            if key == "note":
                # computed text echoed back by a client
                text = i18n.canon(text.split(SAFETY_MARK)[0].split(SAFETY_MARK_EN)[0].strip(), "target_text")
            out[key] = text.strip()[:500]
    return out


def _check_target(metric: str, target: float) -> None:
    if metric == "weight_kg" and not 40 <= target <= 200:
        raise _fail(tr("Cel wagowy musi być w zakresie 40–200 kg", "Weight goal must be between 40 and 200 kg"))
    if metric != "manual" and target <= 0:
        raise _fail(tr("Cel musi być większy od zera", "The target must be greater than zero"))


@router.get("/targets")
def list_targets() -> dict:
    return {"items": all_targets()}


@router.get("/targets/metrics")
def list_metrics() -> dict:
    keys = list(METRICS)
    logged = [r[0] for r in db._qa("SELECT DISTINCT exercise FROM gym_sets ORDER BY exercise")]
    for key in [*_program_exercises(), *logged]:
        if f"e1rm:{key}" not in keys:
            keys.append(f"e1rm:{key}")
    items = []
    for key in keys:
        label, unit, direction, _ = metric_info(key)
        try:
            series = metric_series(key)
            current = None if series.stale else series.current
        except Exception:
            log.warning("metric %s unavailable", key, exc_info=True)
            current = None
        items.append({"key": key, "label": label, "unit": unit, "direction": direction, "current": current})
    return {"items": items}


@router.post("/targets")
def create_target(payload: dict = Body(...)) -> dict:
    data = _clean(payload)
    metric, target = data.get("metric"), data.get("target_value")
    if not metric or target is None:
        raise _fail(tr("Podaj wskaźnik i wartość docelową", "Provide a metric and a target value"))
    _check_target(metric, target)
    _seed()
    with i18n.use("pl"):  # stored language-independently
        label, unit, _, kind = metric_info(metric)
    manual = data.get("current_value") if metric == "manual" else None
    start = data.get("start_value")
    if start is None:
        series = metric_series(metric, manual)
        start = None if series.stale else series.current
    target_id = _insert(data.get("kind") or kind, _title_in(metric, data.get("title") or "") or label, metric,
                        i18n.canon(data.get("unit"), "unit") or unit, start, target, manual,
                        data.get("deadline"), data.get("note", ""))
    if data.get("status"):
        db._q("UPDATE targets SET status = ? WHERE id = ?", (data["status"], target_id))
    return _from_row(_row(target_id))


def _row(target_id: int):
    row = db._qone("SELECT * FROM targets WHERE id = ?", (target_id,))
    if not row:
        raise _fail(tr("Nie ma takiego celu", "No such goal"), 404)
    return row


_PRIMARY_KEYS = {"title": "goal_weight_title", "note": "goal_weight_note", "status": "goal_weight_status",
                 "start_value": "goal_weight_start_kg", "target_value": "goal_weight_kg",
                 "deadline": "goal_date"}


def _patch_primary(data: dict) -> dict:
    # Clients may send the whole object back: unchanged fixed fields are fine.
    for key, fixed in (("kind", "weight"), ("metric", "weight_kg"), ("unit", "kg")):
        if data.pop(key, fixed) != fixed:
            raise _fail(tr("W głównym celu wagowym nie można zmienić wskaźnika",
                                "The metric of the main weight goal cannot be changed"))
    data.pop("current_value", None)
    if "target_value" in data:
        _check_target("weight_kg", data["target_value"])
    current = _config_float('goal_weight_kg') or 0
    with i18n.use("pl"):
        automatic = {f"Waga {_num(current)} kg"}
    with i18n.use("en"):
        automatic.add(f"Weight {_num(current)} kg")
    if data.get("title") in automatic:
        del data["title"]  # keep the automatic title following the target
    for key, value in data.items():
        if isinstance(value, float):
            value = f"{value:g}"
        db.set_config(_PRIMARY_KEYS[key], "" if value is None else value)
    return _primary()


@router.patch("/targets/{target_id}")
def patch_target(target_id: int, payload: dict = Body(...)) -> dict:
    data = _clean(payload)
    if target_id == 0:
        return _patch_primary(data)
    row = _row(target_id)
    metric = data.get("metric", row["metric"])
    if "current_value" in data:
        value = data.pop("current_value")
        if metric == "manual":
            data["manual_value"] = value
    _check_target(metric, data.get("target_value", row["target_value"]))
    if metric != row["metric"]:
        series = metric_series(metric)
        data.setdefault("start_value", None if series.stale else series.current)
        with i18n.use("pl"):
            data.setdefault("unit", metric_info(metric)[1])
    if data.get("title") == "":
        del data["title"]
    elif "title" in data:
        data["title"] = _title_in(metric, data["title"])
    if "unit" in data:
        data["unit"] = i18n.canon(data["unit"], "unit")
    if data:  # keys come from the _FIELDS whitelist
        sets = ", ".join(f"{key} = ?" for key in data)
        db._q(f"UPDATE targets SET {sets} WHERE id = ?", (*data.values(), target_id))
    return _from_row(_row(target_id))


@router.delete("/targets/{target_id}")
def delete_target(target_id: int) -> dict:
    if target_id == 0:
        raise _fail(tr("Głównego celu wagowego nie można usunąć. Możesz go wstrzymać.",
                        "The main weight goal cannot be deleted. You can pause it."))
    _row(target_id)
    db._q("DELETE FROM targets WHERE id = ?", (target_id,))
    return {"ok": True}
