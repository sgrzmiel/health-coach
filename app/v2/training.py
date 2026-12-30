"""Training API: readiness, activities, weekly summary, next workout, workout log."""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import db, gym, profiles
from . import i18n, plan, push, readiness, reviews, variants
from .catalog import CATALOG, DEFAULT_REST_S
from .i18n import dec, t, tr

router = APIRouter()

PROGRAM_PATH = db.ROOT / "data" / "training_program.json"
RETURN_AFTER_DAYS = 14
SLOW_PROGRESSION_DAYS = 14
MAX_SETS = 5
# Garmin often mis-recognises exercises: a load far from the current one is treated as a wrong label.
PLAUSIBLE_RANGE = (0.4, 1.6)


def _ex(key: str, name: str, sets: int, reps: str, rule: str, aliases: list[str],
        cue: Optional[str] = None) -> dict:
    return {"key": key, "name": name, "sets": sets, "reps": reps, "rule": rule,
            "aliases": aliases, "cue": cue, "weight_kg": None, "step_kg": 2.5}


def _from_catalog(key: str, **overrides) -> dict:
    entry = {k: v for k, v in CATALOG[key].items() if k not in ("pattern", "muscles", "equipment")}
    return {**entry, "weight_kg": None, **overrides}


def program_path():
    return profiles.owned(PROGRAM_PATH, "data", "training_program.json")


# Generic fallback. The personal program (loads, order, cues) lives in PROGRAM_PATH.
# Rules: reps_first | reps_target | load_step | slow | hold.
_DAY_A = [
    _ex("split_squat", "Przysiad bułgarski", 3, "8-12", "reps_first",
        ["DUMBBELL_BULGARIAN_SPLIT_SQUAT", "BARBELL_BULGARIAN_SPLIT_SQUAT"]),
    _ex("row", "Wiosłowanie", 3, "8-12", "slow", ["ROW", "DUMBBELL_ROW"]),
    _ex("bench_press", "Wyciskanie leżąc", 3, "6-10", "reps_target", ["BENCH_PRESS"]),
    _ex("rdl", "Martwy ciąg rumuński", 3, "8-10", "load_step", ["ROMANIAN_DEADLIFT"]),
    _ex("sit_up", "Brzuszki z obciążeniem", 3, "10-15", "hold", ["WEIGHTED_SIT_UP"]),
]
# Day B complements A: vertical push and pull, hip extension, knee flexion, anti-rotation.
_DAY_B = [_DAY_A[0]] + [_from_catalog(k) for k in (
    "calf_raise", "lat_pulldown", "db_shoulder_press", "hip_thrust", "face_pull", "ring_leg_curl", "pallof_press")]
DEFAULT_PROGRAM = {
    "title": "FBW",
    "targets": {"strength": 2, "cardio": 2},
    "exercises": _DAY_A,
    "days": [{"id": "a", "name": "FBW A", "exercises": _DAY_A},
             {"id": "b", "name": "FBW B", "exercises": _DAY_B}],
    "weekend_extras": [],
}


def _rest(exercise: dict) -> int:
    rest = exercise.get("rest_s")
    return rest if rest is not None else CATALOG.get(exercise["key"], {}).get("rest_s", DEFAULT_REST_S)


def load_program() -> dict:
    """Normalised program. A legacy file (flat "exercises") becomes a single day, unchanged."""
    try:
        custom = json.loads(program_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        custom = {}
    program = {**DEFAULT_PROGRAM, **custom}
    days = custom.get("days")
    if not days:
        days = ([{"id": "a", "name": program["title"], "exercises": custom["exercises"]}]
                if custom.get("exercises") else DEFAULT_PROGRAM["days"])
    program["days"] = [{**d, "exercises": [{**e, "rest_s": _rest(e)} for e in d["exercises"]]} for d in days]
    program["weekend_extras"] = [{**e, "rest_s": _rest(e)} for e in program.get("weekend_extras", [])]
    program["exercises"] = program["days"][0]["exercises"]
    return program


def _date_or_400(value: Optional[str]) -> date:
    try:
        return readiness.parse_date(value)
    except ValueError:
        raise HTTPException(400, tr("Nieprawidłowa data (oczekiwane RRRR-MM-DD)", "Invalid date (expected YYYY-MM-DD)"))


def _json_list(text: Optional[str]) -> list:
    try:
        value = json.loads(text or "[]")
    except ValueError:
        return []
    return value if isinstance(value, list) else []


def _round(value: Optional[float], digits: int = 0) -> Optional[float]:
    if value is None:
        return None
    return round(value, digits) if digits else round(value)


def _activity_rows(first: date, last: date) -> list:
    return db._qa(
        "SELECT * FROM garmin_activities WHERE substr(start_time_local, 1, 10) BETWEEN ? AND ? "
        "ORDER BY start_time_local DESC",
        (first.isoformat(), last.isoformat()),
    )


def _zones(row) -> Optional[list[dict]]:
    zones = [{"zone": z["zone"], "seconds": round((z.get("minutes") or 0) * 60)}
             for z in _json_list(row["hr_zones_json"]) if z.get("zone")]
    return zones or None


# --- readiness and activities ------------------------------------------------

@router.get("/readiness")
def get_readiness(date: Optional[str] = None) -> dict:
    return readiness.assess(_date_or_400(date).isoformat())


@router.get("/activities")
def get_activities(days: int = 30) -> dict:
    today = date.today()
    items = []
    for r in _activity_rows(today - timedelta(days=max(1, min(days, 3650)) - 1), today):
        items.append({
            "id": r["activity_id"],
            "date": r["start_time_local"][:10],
            "start_time": r["start_time_local"][11:16] or None,
            "sport": r["sport"],
            "name": r["name"],
            "duration_min": _round(r["duration_s"] / 60) if r["duration_s"] is not None else None,
            "distance_km": _round(r["distance_m"] / 1000, 2) if r["distance_m"] else None,
            "calories": _round(r["calories"]),
            "avg_hr": _round(r["avg_hr"]),
            "max_hr": _round(r["max_hr"]),
            "elevation_m": _round(r["elevation_gain_m"]),
            "load": _round(r["training_load"]),
            "zones": _zones(r),
            "hr_drift_pct": r["hr_drift_pct"],
        })
    # Newest day first; within a day strength, cycling, other cardio, then walks.
    items.sort(key=lambda i: (i["date"], -readiness.sport_rank(i["sport"]), i["start_time"] or ""), reverse=True)
    return {"items": items}


@router.get("/training/week")
def get_week(date: Optional[str] = None) -> dict:
    day = _date_or_400(date)
    start = day - timedelta(days=day.weekday())
    dates = [(start + timedelta(days=i)).isoformat() for i in range(7)]
    rows = _activity_rows(start, start + timedelta(days=6))
    manual = {r["date"]: r["duration_min"] or 0 for r in db._qa(
        "SELECT date, SUM(duration_min) AS duration_min FROM gym_sessions "
        "WHERE date BETWEEN ? AND ? GROUP BY date", (dates[0], dates[-1]))}

    cardio_done = plan.cardio_days(start)
    strength_done = {d.isoformat() for d in plan.strength_days(start, start + timedelta(days=6))}
    days, z2_seconds = [], 0
    for iso in dates:
        acts = [r for r in rows if r["start_time_local"][:10] == iso]
        walks = [r for r in acts if r["sport"] in readiness.WALK_SPORTS]
        acts = [r for r in acts if r["sport"] not in readiness.WALK_SPORTS]  # walks are reported apart
        garmin_strength = any(a["sport"] == readiness.STRENGTH_SPORT for a in acts)
        # A manual log on a day with a Garmin strength activity is the same session.
        manual_only = iso in manual and not garmin_strength
        minutes = sum(a["duration_s"] or 0 for a in acts) / 60 + (manual[iso] if manual_only else 0)
        days.append({"date": iso, "activities": len(acts) + manual_only, "minutes": round(minutes),
                     "walk_minutes": round(sum(a["duration_s"] or 0 for a in walks) / 60),
                     "load": round(sum(a["training_load"] or 0 for a in acts + walks)),
                     "strength": iso in strength_done})
        z2_seconds += sum(z["seconds"] for a in acts for z in (_zones(a) or []) if z["zone"] == 2)

    return {"week_start": dates[0], "days": days,
            "minutes_total": sum(d["minutes"] for d in days),
            "walk_minutes": sum(d["walk_minutes"] for d in days),
            "z2_minutes": round(z2_seconds / 60),
            "strength_sessions": len(strength_done),
            "cardio_sessions": len(cardio_done),
            "target": load_program()["targets"]}


# --- next workout ------------------------------------------------------------

def _names(exercise: dict) -> set[str]:
    values = [exercise["key"], exercise["name"], i18n.en_of(exercise["name"]), *exercise.get("aliases", [])]
    return {v.casefold() for v in values}


def load_logs(before: date) -> tuple[list, list]:
    """Raw manual sets and Garmin strength entries up to `before`, to be matched per exercise."""
    manual = db._qa(
        "SELECT s.date, g.exercise, g.reps, g.weight_kg FROM gym_sets g "
        "JOIN gym_sessions s ON s.id = g.session_id WHERE s.date <= ?", (before.isoformat(),))
    garmin = [(r["day"], _json_list(r["exercise_sets_json"])) for r in db._qa(
        "SELECT substr(start_time_local, 1, 10) AS day, exercise_sets_json FROM garmin_activities "
        "WHERE exercise_sets_json IS NOT NULL AND substr(start_time_local, 1, 10) <= ? "
        "ORDER BY start_time_local DESC", (before.isoformat(),))]
    return manual, garmin


def e1rm(weight: Optional[float], reps: Optional[float]) -> Optional[float]:
    """Epley estimate; meaningless without load or far from a heavy set."""
    if not weight or not reps or reps > 15:
        return None
    return round(weight * (1 + reps / 30), 1) if reps > 1 else float(weight)


def _history(exercise: dict, before: date, logs: Optional[tuple] = None) -> list[dict]:
    """Past performances, newest first. A manual log wins over Garmin on the same date."""
    names = _names(exercise)
    manual_rows, garmin_rows = logs or load_logs(before)
    by_date: dict[str, dict] = {}

    manual: dict[str, list] = {}
    for r in manual_rows:
        if r["exercise"].casefold() in names:
            manual.setdefault(r["date"], []).append(r)
    for day, sets in manual.items():
        weight = max((s["weight_kg"] for s in sets if s["weight_kg"] is not None), default=None)
        reps = [s["reps"] for s in sets if s["reps"] and s["weight_kg"] == weight]
        estimates = [v for s in sets if (v := e1rm(s["weight_kg"], s["reps"]))]
        by_date[day] = {"date": day, "weight_kg": weight, "reps": min(reps) if reps else None,
                        "e1rm_kg": max(estimates, default=None),
                        "volume_kg": round(sum((s["reps"] or 0) * (s["weight_kg"] or 0) for s in sets), 1) or None}

    matched: dict[str, list] = {}
    for day, entries in garmin_rows:
        matched.setdefault(day, []).extend(s for s in entries if str(s.get("name", "")).casefold() in names)
    reference = exercise.get("weight_kg")
    if not reference:  # no working load known: the median logged load is the yardstick
        loads = sorted(s["max_weight_kg"] for found in matched.values() for s in found if s.get("max_weight_kg"))
        reference = loads[len(loads) // 2] if len(loads) >= 3 else None
    for day, found in matched.items():
        if day in manual:
            continue
        if reference:
            found = [s for s in found if not s.get("max_weight_kg")
                     or PLAUSIBLE_RANGE[0] <= s["max_weight_kg"] / reference <= PLAUSIBLE_RANGE[1]]
        if not found:
            continue
        sets = sum(s.get("sets") or 0 for s in found)
        reps = sum(s.get("reps") or 0 for s in found)
        weight = max(s.get("max_weight_kg") or 0 for s in found) or None
        average = round(reps / sets) if sets and reps else None  # Garmin stores the total
        by_date[day] = {"date": day, "weight_kg": weight, "reps": average, "e1rm_kg": e1rm(weight, average),
                        "volume_kg": round(sum(s.get("volume_kg") or 0 for s in found), 1) or None}
    return [by_date[d] for d in sorted(by_date, reverse=True)]


def next_day(program: dict, before: date, logs: tuple) -> dict:
    """The day after the one trained last, judged by the exercises that tell the days apart."""
    days = program["days"]
    if len(days) < 2:
        return days[0]
    shared = set.intersection(*({e["key"] for e in d["exercises"]} for d in days))
    seen: dict[str, list[int]] = {}
    for i, d in enumerate(days):
        for exercise in d["exercises"]:
            if exercise["key"] in shared:
                continue
            for h in _history(exercise, before, logs):
                seen.setdefault(h["date"], [0] * len(days))[i] += 1
    if not seen:
        return days[0]
    counts = seen[max(seen)]
    return days[(counts.index(max(counts)) + 1) % len(days)]


def _kg(value: float) -> str:
    return dec(f"{value:g}")


def _prescribe(exercise: dict, history: list[dict], day: date, verdict: str) -> dict:
    last = history[0] if history else None
    weight, reps, sets = exercise.get("weight_kg"), str(exercise["reps"]), exercise["sets"]
    step = exercise.get("step_kg") or 2.5
    rule = exercise.get("rule", "hold")
    numbers = [int(n) for n in re.findall(r"\d+", reps)]
    low, high = (numbers[0], numbers[-1]) if numbers else (None, None)
    notes = [t(exercise["cue"])] if exercise.get("cue") else []

    # A load edited in the program after the last session overrides the log.
    edited = bool(last) and exercise.get("weight_set_on", "") > last["date"]

    if last and not edited:
        weight = last["weight_kg"] if last["weight_kg"] is not None else weight
        away = (day - date.fromisoformat(last["date"])).days
        done = last["reps"]
        if away > RETURN_AFTER_DAYS:
            lighter = round(weight * 0.9 / step) * step if weight else 0
            if 0 < lighter < weight:  # small loads may not have a lighter step
                weight = lighter
                notes.append(tr(f"Powrót po {away} dniach przerwy: ok. 10% lżej.",
                                f"Back after a {away}-day break: about 10% lighter."))
        elif verdict in ("go", "unknown") and done and low is not None:
            target = exercise.get("target_reps") or high
            ready = done >= (target if rule == "reps_target" else high)
            if rule == "slow" and ready:
                since = min((h["date"] for h in history if h["weight_kg"] == last["weight_kg"]), default=last["date"])
                ready = (day - date.fromisoformat(since)).days >= SLOW_PROGRESSION_DAYS
            if ready and weight and rule in ("reps_first", "reps_target", "load_step", "slow"):
                weight += step
                reps = str(low)
                notes.append(tr(f"Progresja: +{_kg(step)} kg.", f"Progression: +{_kg(step)} kg."))
            else:
                # Every session moves something: at least one rep (or a few seconds) more than last time.
                timed = bool(re.search(r"\d\s*s\b", reps))
                goal = max(low, done + (5 if timed else 1))
                if weight and not timed:
                    goal = min(goal, high + 2)
                reps = f"{goal} s" if timed else str(goal)
                if rule == "reps_first" and done < high:
                    notes.append(tr("Najpierw powtórzenia, potem ciężar.", "Reps first, then load."))
                notes.append(tr(f"Cel: {reps}{'' if timed else ' powt.'} (ostatnio {done}).",
                                f"Target: {reps}{'' if timed else ' reps'} (last time {done})."))
                recent = {(h["weight_kg"], h["reps"]) for h in history[:3]}
                if len(history) >= 3 and len(recent) == 1 and sets < MAX_SETS:
                    sets += 1
                    notes.append(tr("Zastój od 3 treningów: dołóż jedną serię.",
                                    "No progress for 3 sessions: add one set."))

    if verdict in ("easy", "rest"):
        sets = max(1, sets - 1)

    return {"key": exercise["key"], "name": t(exercise["name"]), "sets": sets, "reps": reps,
            "weight_kg": round(weight, 2) if weight else None, "rest_s": _rest(exercise),
            "last": {k: last[k] for k in ("date", "weight_kg", "reps")} if last else None,
            "cue": " ".join(notes) or None}


def _lighten(prescribed: dict, exercise: dict) -> dict:
    weight, step = prescribed["weight_kg"], exercise.get("step_kg") or 2.5
    if weight:
        lighter = round(weight * variants.LIGHT_LOAD / step) * step
        if 0 < lighter < weight:  # small loads may not have a lighter step
            prescribed["weight_kg"] = round(lighter, 2)
    return prescribed


@router.get("/workout/next")
def get_next_workout(date: Optional[str] = None, day_id: Optional[str] = None, focus: str = "full") -> dict:
    day = _date_or_400(date)
    if focus not in variants.VARIANTS:
        raise HTTPException(400, tr("Nieznany wariant treningu", "Unknown workout variant"))
    program = load_program()
    ready = readiness.assess(day.isoformat())
    verdict = ready["verdict"]
    logs = load_logs(day)
    if day_id:
        workout = next((d for d in program["days"] if d["id"] == day_id), None)
        if workout is None:
            raise HTTPException(404, tr("Nie ma takiego dnia w planie", "No such day in the program"))
    else:
        workout = next_day(program, day, logs)

    variant = variants.VARIANTS[focus]
    full = focus == "full"
    weekend = full and day.weekday() >= 5 and verdict not in ("easy", "rest")
    if full:
        exercises = list(workout["exercises"])
        if weekend:
            exercises += program["weekend_extras"]
        exercises = [e for e in exercises if day.month not in e.get("skip_months", [])]
        title = workout["name"] + (tr(" + dodatki weekendowe", " + weekend extras")
                                   if weekend and program["weekend_extras"] else "")
        focus_note = (tr("Słabsza gotowość: rozważ wariant Lekki.", "Lower readiness: consider the Light variant.")
                      if verdict in ("easy", "rest") else None)
    else:
        exercises = variants.build(focus, program, day.month)
        title, focus_note = t(variant["label"]), t(variant["note"])

    # The light variant already is the reduced session: two sets, no progression.
    # Resting only because of yesterday's or today's training: still show full targets for next time.
    upcoming = ready.get("next_verdict", verdict) if verdict == "rest" else verdict
    applied = "easy" if focus == "light" else upcoming
    notes = []
    if verdict == "rest":
        title = tr("Dziś odpoczynek", "Rest today")
        notes.append(tr("Nie trenuj dziś. Poniżej cele na następny trening.",
                        "Do not train today. Below are the targets for next time.") if upcoming != "rest" else
                     tr("Nie trenuj dziś. Poniżej lżejsza wersja na kolejny raz.",
                        "Do not train today. Below is an easier version for next time."))
    elif verdict == "easy" and focus != "light":
        title += tr(" (lżej)", " (easier)")
        notes.append(tr("O jedną serię mniej, bez dokładania ciężaru.", "One set fewer, no added load."))
    elif verdict == "unknown":
        notes.append(tr("Gotowość nieznana: oceń samopoczucie na rozgrzewce.",
                        "Readiness unknown: check how you feel during the warm-up."))
    notes += ready["reasons"]
    if full:
        notes.append(tr("Kolejność ćwiczeń jest stała.", "The exercise order is fixed."))

    prescribed = []
    for e in exercises:
        if focus == "light":
            e = {**e, "sets": e["sets"] + 1}  # _prescribe takes one set off an easy day
        item = _prescribe(e, _history(e, day, logs), day, applied)
        prescribed.append(_lighten(item, e) if focus == "light" else item)

    return {"title": title, "note": " ".join(notes), "day_id": workout["id"],
            "days": [{"id": d["id"], "name": d["name"]} for d in program["days"]],
            "focus": focus, "focus_options": variants.options(), "focus_note": focus_note,
            "exercises": prescribed}


# --- workout log -------------------------------------------------------------

class SetIn(BaseModel):
    exercise: str
    set_idx: int = 0
    reps: Optional[int] = None
    weight_kg: Optional[float] = None


class WorkoutIn(BaseModel):
    date: str
    duration_min: Optional[int] = None
    rpe: Optional[int] = None
    notes: str = ""
    sets: list[SetIn] = []


def _workout(session_id: int) -> dict:
    session = gym.get_session(session_id)
    sets = [{**{k: s[k] for k in ("set_idx", "reps", "weight_kg")}, "exercise": t(s["exercise"])}
            for s in sorted(session["sets"], key=lambda s: s["id"])]
    return {**{k: session[k] for k in ("id", "date", "duration_min", "rpe", "notes")},
            "sets": sets,
            "volume_kg": round(sum((s["reps"] or 0) * (s["weight_kg"] or 0) for s in sets), 1)}


@router.get("/workouts")
def list_workouts(limit: int = 20) -> dict:
    return {"items": [_workout(s["id"]) for s in gym.list_sessions(max(1, min(limit, 500)))]}


@router.post("/workouts")
def create_workout(body: WorkoutIn) -> dict:
    day = _date_or_400(body.date or "?").isoformat()
    if body.rpe is not None and not 1 <= body.rpe <= 10:
        raise HTTPException(400, tr("RPE musi być w zakresie 1-10", "RPE must be between 1 and 10"))
    if any(not s.exercise.strip() or (s.reps or 0) < 0 or (s.weight_kg or 0) < 0 for s in body.sets):
        raise HTTPException(400, tr("Nieprawidłowa seria: podaj ćwiczenie i nieujemne wartości",
                                "Invalid set: provide an exercise and non-negative values"))
    session = gym.create_session(day, body.duration_min, body.rpe, body.notes)
    # names shown in English are stored under their canonical Polish form
    gym.replace_sets(session["id"], [{**s.model_dump(), "exercise": i18n.canon(s.exercise, "exercise")}
                                     for s in body.sets])
    reviews.trigger()
    return {**_workout(session["id"]), "garmin": push.push_workout(session["id"])}


@router.delete("/workouts/{session_id}")
def delete_workout(session_id: int) -> dict:
    if not gym.get_session(session_id):
        raise HTTPException(404, tr("Nie znaleziono treningu", "Workout not found"))
    gym.delete_session(session_id)
    return {"ok": True}
