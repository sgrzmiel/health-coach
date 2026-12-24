"""Send what was entered in the app on to Garmin Connect, without duplicating it.

Withings' public API has no write endpoint, so measurements go to Garmin too.
Nothing here may break a local save: every entry point returns a status for the UI:
{"status": "sent"|"exists"|"skipped"|"off"|"error", "message": str, "skipped": [exercise names]}.
Activities recorded by the watch are never modified; only what this app created is updated
(remembered in the garmin_push table).
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import db
from ..garmin import auth
from .catalog import CATALOG
from .garmin_names import GARMIN
from .i18n import en_of, short_date, t, tr

router = APIRouter()
log = logging.getLogger(__name__)

AUTO_KEY = "garmin_auto_push"
STRENGTH = "strength_training"
DEFAULT_DURATION_MIN = 45
_lock = threading.Lock()  # a double tap must not create two copies

_SCHEMA = """
CREATE TABLE IF NOT EXISTS garmin_push (
    kind        TEXT NOT NULL,
    ref         TEXT NOT NULL,
    garmin_id   TEXT,
    schedule_id TEXT,
    digest      TEXT,
    done        INTEGER NOT NULL DEFAULT 0,
    updated_at  TEXT NOT NULL,
    PRIMARY KEY (kind, ref)
)
"""


class _NotConnected(Exception):
    pass


def _result(status: str, message: str, skipped: Optional[list[str]] = None) -> dict:
    if skipped:
        skipped = [t(name) for name in skipped]
        message += tr(" Bez odpowiednika w Garminie (pominięte): ", " No Garmin equivalent (skipped): ")
        message += ", ".join(skipped) + "."
    return {"status": status, "message": message, "skipped": skipped or []}


def _sent(message: str = "", skipped: Optional[list[str]] = None) -> dict:
    return _result("sent", message or tr("Wysłano do Garmina.", "Sent to Garmin."), skipped)


def _exists(skipped: Optional[list[str]] = None) -> dict:
    return _result("exists", tr("Już jest w Garminie.", "Already in Garmin."), skipped)


def _client():
    if not auth.is_logged_in():
        raise _NotConnected
    return auth.resume_client()


def _guarded(action: Callable[[], dict]) -> dict:
    try:
        with _lock:
            db._q(_SCHEMA)
            return action()
    except _NotConnected:
        return _result("skipped", tr("Nie wysłano: Garmin nie jest połączony.", "Not sent: Garmin is not connected."))
    except Exception as exc:  # the local save has already happened and must stand
        log.warning("garmin push failed: %s: %s", type(exc).__name__, exc)
        kind = type(exc).__name__
        if "Authentication" in kind:
            reason = tr("zaloguj się ponownie do Garmina", "sign in to Garmin again")
        elif "TooManyRequests" in kind:
            reason = tr("Garmin chwilowo ogranicza liczbę zapytań", "Garmin is temporarily rate limiting requests")
        elif isinstance(exc, ValueError):
            reason = tr("Garmin nie przyjmuje takiej wartości", "Garmin does not accept this value")
        else:
            reason = tr("błąd połączenia z Garminem", "Garmin connection error")
        return _result("error", tr(f"Zapisane w aplikacji, ale nie wysłane do Garmina: {reason}.",
                                    f"Saved in the app but not sent to Garmin: {reason}."))


def auto_enabled() -> bool:
    return db.get_config(AUTO_KEY, "1") != "0"


def _auto(action: Callable[[], dict]) -> dict:
    if not auto_enabled():
        return _result("off", "")
    return _guarded(action)


def _record(kind: str, ref: str) -> Optional[dict]:
    row = db._qone("SELECT * FROM garmin_push WHERE kind = ? AND ref = ?", (kind, ref))
    return dict(row) if row else None


def _remember(kind: str, ref: str, garmin_id=None, schedule_id=None, digest=None, done=True) -> None:
    db._q(
        "INSERT OR REPLACE INTO garmin_push (kind, ref, garmin_id, schedule_id, digest, done, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (kind, ref, None if garmin_id is None else str(garmin_id),
         None if schedule_id is None else str(schedule_id), digest, int(done),
         datetime.now(timezone.utc).isoformat()),
    )


def _timestamp(day: str, time: Optional[str], fallback: str) -> str:
    """Local ISO timestamp; "" (= now, for the client) when a today's entry has no time."""
    if not time and day == date.today().isoformat():
        return ""
    return f"{day}T{time or fallback}:00"


# --- measurements (manual entries only; imports never reach these) -----------

def push_bp(day: str, time: Optional[str], sys: int, dia: int, pulse: Optional[int], note: str = "") -> dict:
    def action() -> dict:
        api = _client()
        data = api.get_blood_pressure(day, day) or {}
        for summary in data.get("measurementSummaries") or []:
            for m in summary.get("measurements") or []:
                taken = str(m.get("measurementTimestampLocal") or day)[:10]
                if (taken == day and m.get("systolic") == sys and m.get("diastolic") == dia
                        and (pulse is None or m.get("pulse") in (None, pulse))):
                    return _exists()
        api.set_blood_pressure(sys, dia, pulse, timestamp=_timestamp(day, time, "12:00"), notes=note or "")
        return _sent()

    return _auto(action)


def push_weight(day: str, kg: float) -> dict:
    def action() -> dict:
        api = _client()
        data = api.get_daily_weigh_ins(day) or {}
        for w in data.get("dateWeightList") or []:
            grams = w.get("weight")
            if grams is not None and abs(grams / 1000 - kg) < 0.05:
                return _exists()
        api.add_weigh_in(kg, "kg", timestamp=_timestamp(day, None, "08:00"))
        return _sent()

    return _auto(action)


# --- exercises ---------------------------------------------------------------

def _mapping(key: Optional[str]) -> Optional[dict]:
    from .variants import LEAD_KEYS

    found = GARMIN.get(key) if key else None
    if not found and key in LEAD_KEYS:
        found = GARMIN.get("bss")
    return found if found and found.get("category") else None


def _keys_by_name() -> dict[str, str]:
    from . import gymlab, training

    names: dict[str, str] = {}
    program = training.load_program()
    entries = [e for d in program["days"] for e in d["exercises"]] + program["weekend_extras"]
    for key, entry in [*((e["key"], e) for e in entries), *gymlab.library().items()]:
        for name in (key, entry.get("name"), *entry.get("aliases", [])):
            if name:
                names.setdefault(name.casefold(), key)
                names.setdefault(en_of(name).casefold(), key)
    return names


def _is_timed(key: Optional[str]) -> bool:
    return str(CATALOG.get(key or "", {}).get("reps", "")).endswith(" s")


# --- logged workout ----------------------------------------------------------

def _exercise_sets(rows: list, start: datetime) -> tuple[list[dict], list[str]]:
    """`start` is timezone-aware; Garmin expects set start times in GMT."""
    names = _keys_by_name()
    sets, skipped, clock = [], [], start.astimezone(timezone.utc)
    for row in rows:
        key = names.get(row["exercise"].strip().casefold())
        found = _mapping(key)
        if not found:
            if row["exercise"] not in skipped:
                skipped.append(row["exercise"])
            continue
        reps, timed = row["reps"], _is_timed(key)
        duration = float(reps if timed and reps else (reps or 10) * 3)
        sets.append({
            "exercises": [{"category": found["category"], "name": found.get("name") or None, "probability": 100.0}],
            "duration": duration,
            "repetitionCount": None if timed else reps,
            "weight": None if row["weight_kg"] is None else round(row["weight_kg"] * 1000),
            "setType": "ACTIVE",
            "startTime": clock.strftime("%Y-%m-%dT%H:%M:%S.0"),
            "messageIndex": len(sets),
            "wktStepIndex": None,
        })
        clock += timedelta(seconds=duration + 90)
    return sets, skipped


def _put_sets(api, activity_id, sets: list[dict]) -> bool:
    """False when Garmin refused an exercise name and only categories were stored."""
    body = {"activityId": int(activity_id), "exerciseSets": sets}
    try:
        api.set_activity_exercise_sets(activity_id, body)
        return True
    except Exception as exc:
        if "Invalid" not in str(exc) and "400" not in str(exc):
            raise
    for s in sets:
        s["exercises"] = [{**e, "name": None} for e in s["exercises"]]
    api.set_activity_exercise_sets(activity_id, body)
    return False


def _strength_ids(api, day: str) -> list[str]:
    return [str(a.get("activityId")) for a in api.get_activities_by_date(day, day) or []
            if (a.get("activityType") or {}).get("typeKey") == STRENGTH
            and str(a.get("startTimeLocal") or day)[:10] == day]


def _send_workout(session_id: int) -> dict:
    session = db._qone("SELECT * FROM gym_sessions WHERE id = ?", (session_id,))
    day = session["date"]
    api = _client()
    record = _record("activity", day)
    present = _strength_ids(api, day)
    ours = record["garmin_id"] if record and record["garmin_id"] in present else None
    same_session = record is not None and record["digest"] == str(session_id)

    if any(i != ours for i in present):  # recorded by the watch (or entered elsewhere): hands off
        return _exists()
    if ours and (record["done"] or not same_session):
        if same_session:
            return _exists()
        return _result("exists", tr("Już jest w Garminie trening z tego dnia; drugiego nie dodaję.",
                                        "Garmin already has a workout for this day; not adding a second one."))

    minutes = session["duration_min"] or DEFAULT_DURATION_MIN
    now = datetime.now()
    start = (now - timedelta(minutes=minutes) if day == now.date().isoformat()
             else datetime.fromisoformat(f"{day}T18:00:00"))
    if start.date().isoformat() != day:
        start = datetime.fromisoformat(f"{day}T00:00:00")

    rows = db._qa("SELECT exercise, reps, weight_kg FROM gym_sets WHERE session_id = ? ORDER BY id", (session_id,))
    sets, skipped = _exercise_sets(rows, start.astimezone())

    activity_id = ours
    if not activity_id:
        zone = api.get_user_timezone() or "Europe/Warsaw"
        created = api.create_manual_activity(start.strftime("%Y-%m-%dT%H:%M:%S.000"), zone, STRENGTH,
                                             0.0, minutes, tr("Trening siłowy", "Strength training"))
        activity_id = created.get("activityId") if isinstance(created, dict) else None
        if not activity_id:
            new = _strength_ids(api, day)
            if len(new) != 1:
                return _sent(tr("Wysłano do Garmina trening, ale bez listy ćwiczeń.",
                                   "Workout sent to Garmin, but without the exercise list."))
            activity_id = new[0]
        _remember("activity", day, activity_id, digest=str(session_id), done=False)

    exact = _put_sets(api, activity_id, sets) if sets else True
    # nothing mappable yet: leave it open so a retry can still add the sets
    _remember("activity", day, activity_id, digest=str(session_id), done=bool(sets) or not rows)
    message = "" if exact else tr("Wysłano do Garmina (tylko kategorie ćwiczeń).",
                                  "Sent to Garmin (exercise categories only).")
    return _sent(message, skipped)


def push_workout(session_id: int) -> dict:
    return _auto(lambda: _send_workout(session_id))


# --- planned workout to the watch --------------------------------------------

def _build_workout(day: str, plan: dict) -> tuple[Optional[dict], list[str]]:
    from garminconnect import workout as gw

    steps, skipped, order = [], [], 1
    for exercise in plan["exercises"]:
        found = _mapping(exercise["key"])
        if not found:
            skipped.append(exercise["name"])
            continue
        reps = str(exercise["reps"])
        numbers = [int(n) for n in re.findall(r"\d+", reps)]
        note = f"{exercise['name']}: {reps}" + (f". {exercise['cue']}" if exercise.get("cue") else "")
        common = {"exercise_name": found.get("name") or "", "weight_kg": exercise.get("weight_kg"),
                  "description": note[:500]}
        if reps.endswith(" s") or reps.endswith(" m"):  # holds and carries are timed on the watch
            seconds = numbers[0] if reps.endswith(" s") and numbers else 40
            work = gw.create_strength_timed_step(found["category"], order + 1, seconds, **common)
        else:
            work = gw.create_strength_exercise_step(found["category"], order + 1,
                                                    numbers[0] if numbers else 10, **common)
        rest = gw.create_strength_rest_step(exercise.get("rest_s") or 60, order + 2)
        steps.append(gw.create_repeat_group(exercise["sets"], [work, rest], order))
        order += 3
    if not steps:
        return None, skipped

    sport = {"sportTypeId": gw.SportType.STRENGTH_TRAINING, "sportTypeKey": STRENGTH, "displayOrder": 5}
    label = f"{plan['title']} {short_date(date.fromisoformat(day))}"
    payload = gw.StrengthWorkout(
        workoutName=label[:80],
        estimatedDurationInSecs=sum(e["sets"] * (40 + (e.get("rest_s") or 60)) for e in plan["exercises"]),
        workoutSegments=[gw.WorkoutSegment(segmentOrder=1, sportType=sport, workoutSteps=steps)],
    ).to_dict()
    return payload, skipped


def _in_library(api, workout_id: str) -> bool:
    items = api.get_workouts(0, 100, order_by="UPDATE_DATE", order_seq="DESC") or []
    return any(str(w.get("workoutId")) == workout_id for w in items)


def _send_plan(day: str, day_id: Optional[str], focus: str) -> dict:
    from . import training

    plan = training.get_next_workout(day, day_id, focus)
    payload, skipped = _build_workout(day, plan)
    if payload is None:
        return _result("skipped", tr("Nie wysłano: żadne ćwiczenie nie ma odpowiednika w Garminie.",
                                          "Not sent: no exercise has a Garmin equivalent."), skipped)

    api = _client()
    ref = f"{day}|{focus}|{plan['day_id'] if focus == 'full' else ''}"
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    record = _record("workout", ref)
    workout_id = record["garmin_id"] if record else None
    if workout_id and not _in_library(api, workout_id):  # deleted on Garmin's side: upload afresh
        workout_id, record = None, None
    schedule_id = record["schedule_id"] if record else None
    scheduled = bool(record and record["done"])
    if workout_id and scheduled and record["digest"] == digest:
        return _exists(skipped)

    if not workout_id:
        workout_id = str(api.upload_workout(payload)["workoutId"])
        _remember("workout", ref, workout_id, digest=digest, done=False)
    elif record["digest"] != digest:
        api.update_workout(workout_id, payload)  # our own workout: same id, schedule stays
        _remember("workout", ref, workout_id, schedule_id, digest, scheduled)
    if not scheduled:
        answer = api.schedule_workout(workout_id, day)
        schedule_id = answer.get("workoutScheduleId") if isinstance(answer, dict) else None
        _remember("workout", ref, workout_id, schedule_id, digest, True)
    return _sent(tr("Wysłano do Garmina. Zsynchronizuj zegarek.", "Sent to Garmin. Sync your watch."), skipped)


class WatchIn(BaseModel):
    date: Optional[str] = None
    day_id: Optional[str] = None
    focus: str = "full"


@router.post("/workout/send")
def send_to_watch(body: WatchIn) -> dict:
    """Explicit button, so it works even with auto-send switched off."""
    try:
        day = date.fromisoformat(body.date).isoformat() if body.date else date.today().isoformat()
    except ValueError:
        raise HTTPException(400, tr("Nieprawidłowa data (oczekiwane RRRR-MM-DD)", "Invalid date (expected YYYY-MM-DD)"))
    from . import training, variants

    if body.focus not in variants.VARIANTS:
        raise HTTPException(400, tr("Nieznany wariant treningu", "Unknown workout variant"))
    if body.day_id and body.day_id not in {d["id"] for d in training.load_program()["days"]}:
        raise HTTPException(404, tr("Nie ma takiego dnia w planie", "No such day in the program"))
    return _guarded(lambda: _send_plan(day, body.day_id, body.focus))


@router.post("/workouts/{session_id}/push")
def retry_workout(session_id: int) -> dict:
    if not db._qone("SELECT 1 FROM gym_sessions WHERE id = ?", (session_id,)):
        raise HTTPException(404, tr("Nie znaleziono treningu", "Workout not found"))
    return _guarded(lambda: _send_workout(session_id))


class PushSettings(BaseModel):
    auto: bool


@router.get("/push/settings")
def get_push_settings() -> dict:
    return {"auto": auto_enabled()}


@router.put("/push/settings")
def put_push_settings(body: PushSettings) -> dict:
    db.set_config(AUTO_KEY, "1" if body.auto else "0")
    return get_push_settings()
