"""Weekly training plan: deterministic and explainable. Every adjustment adds one rationale line.

Rules: strength >= 48 h apart and never on or right before the long ride; cardio mostly in zone 2;
daily dog walk as the base; volume grows in small steps from the actual last 4 weeks; every 4th
consecutive training week is a deload; missed sessions are never crammed into the remaining days.
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from itertools import combinations
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import db, profiles
from . import i18n, readiness
from .i18n import tr

router = APIRouter()

PROGRAM_PATH = db.ROOT / "data" / "training_program.json"
SETTINGS_KEY = "plan_settings"
DEFAULTS = {"strength_per_week": 2, "cardio_per_week": 2, "strength_weekdays": [0, 3],
            "long_weekday": 5, "cardio_types": ["indoor_bike", "bike"]}
CARDIO_TYPES = ("indoor_bike", "bike", "run")
WINTER_MONTHS = {11, 12, 1, 2, 3}
LTHR = 173                  # bike lactate threshold HR (prompts/profile.md)
Z2_OF_LTHR = (0.75, 0.83)   # fallback when no recorded ride carries zone bounds
STEP_PCT, STEP_MIN = 0.10, 10
SESSION_MIN, DELOAD_SESSION_MIN, WEEKLY_CAP = 30, 25, 300
DELOAD_EVERY, DELOAD_FACTOR = 4, 0.65
RETURN_AFTER_DAYS = 14
COUNTED_MIN = 15            # shorter cardio does not count as a session
STRENGTH_MIN, DELOAD_STRENGTH_MIN, TRAVEL_MIN = 50, 40, 30
WALK_SPORTS = readiness.WALK_SPORTS
TRAINING = ("strength", "cardio")


# --- settings and program ----------------------------------------------------

def load_settings() -> dict:
    try:
        stored = json.loads(db.get_config(SETTINGS_KEY) or "{}")
    except ValueError:
        stored = {}
    return {**DEFAULTS, **{k: v for k, v in stored.items() if k in DEFAULTS}}


def program_days() -> list[dict]:
    """[{id, name}] from the training program. The old flat shape has one unnamed day."""
    try:
        program = json.loads(profiles.owned(PROGRAM_PATH, "data", "training_program.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        program = {}
    days = program.get("days") if isinstance(program, dict) else None
    if days:
        return [{"id": str(d["id"]), "name": d.get("name") or str(d["id"])} for d in days if d.get("id")]
    return [{"id": None, "name": (program or {}).get("title") or "FBW"}]


# --- actual training ---------------------------------------------------------

def _history(first: date, last: date) -> dict[date, dict]:
    """What was really done, per date: {strength: minutes|None, cardio: [(sport, min)], brief: [...], walk: min}.
    Strength minutes of 0 mean "done, duration unknown"; `brief` cardio is shown but never counted."""
    out: dict[date, dict] = {}

    def slot(iso: str) -> dict:
        return out.setdefault(date.fromisoformat(iso), {"strength": None, "cardio": [], "brief": [], "walk": 0})

    span = (first.isoformat(), last.isoformat())
    for r in db._qa("SELECT substr(start_time_local, 1, 10) AS day, sport, duration_s FROM garmin_activities "
                    "WHERE substr(start_time_local, 1, 10) BETWEEN ? AND ?", span):
        minutes, day = (r["duration_s"] or 0) / 60, slot(r["day"])
        if r["sport"] == readiness.STRENGTH_SPORT:
            day["strength"] = (day["strength"] or 0) + minutes
        elif r["sport"] in WALK_SPORTS:
            day["walk"] += minutes
        else:
            day["cardio" if minutes >= COUNTED_MIN else "brief"].append((r["sport"], minutes))
    for r in db._qa("SELECT date, SUM(duration_min) AS m, SUM(COALESCE(duration_min, 0) = 0) AS unknown "
                    "FROM gym_sessions WHERE date BETWEEN ? AND ? GROUP BY date", span):
        day = slot(r["date"])
        if day["strength"] is None:
            day["strength"] = 0 if r["unknown"] else r["m"]
        elif r["m"]:  # a Garmin strength activity is the same session: the longer record wins
            day["strength"] = max(day["strength"], r["m"])
    return out


def _did(done: Optional[dict], kind: str, planned: Optional[int]) -> bool:
    """Whether what was recorded counts as the planned session (75% of its time, see readiness)."""
    if not done:
        return False
    if kind == "strength":
        return done["strength"] is not None and readiness.long_enough(done["strength"], planned)
    if kind == "cardio":
        return bool(done["cardio"]) and readiness.long_enough(sum(m for _, m in done["cardio"]), planned)
    if kind == "walk":
        return done["walk"] > 0 and readiness.long_enough(done["walk"], planned)
    return True


def _planned_minutes(day: date, kind: str, template: dict, deload: bool, override, travel: bool) -> Optional[int]:
    """Planned length of a session of this kind on this day; None when unknown."""
    if override and override["kind"] == kind:
        return override["duration_min"]
    if travel and kind in TRAINING:
        return TRAVEL_MIN
    if kind == "strength":
        return DELOAD_STRENGTH_MIN if deload else STRENGTH_MIN
    if kind != "cardio":
        return None
    slot = template.get(day)
    if slot and slot["kind"] == "cardio":
        return slot["minutes"]
    # Done outside its slot: measured against the shortest session it could stand in for.
    return min((s["minutes"] for s in template.values() if s["kind"] == "cardio"), default=None)


def _too_short(planned: int) -> str:
    needed = readiness.required_minutes(planned)
    return tr(f" (za krótko, liczy się od {needed} min)", f" (too short, counts from {needed} min)")


def _actual_text(done: Optional[dict], planned: Optional[dict] = None) -> Optional[str]:
    """Strength, cycling, other cardio, then walks. `planned` = {kind: minutes} flags short sessions."""
    if not done:
        return None
    planned = planned or {}
    parts = []
    if done["strength"] is not None:
        parts.append(tr("Siłownia", "Strength") + (f" {round(done['strength'])} min" if done["strength"] else ""))
        if not _did(done, "strength", planned.get("strength")):
            parts[-1] += _too_short(planned["strength"])
    cardio = sorted(done["cardio"] + done["brief"], key=lambda c: readiness.sport_rank(c[0]))
    short = planned.get("cardio") and not _did(done, "cardio", planned["cardio"])
    for i, (sport, minutes) in enumerate(cardio):
        label = (tr("Rower", "Ride") if "cycling" in sport or "biking" in sport
                 else tr("Bieg", "Run") if "running" in sport else "Cardio")
        parts.append(f"{label} {round(minutes)} min")
        if short and i == len(cardio) - 1:
            parts[-1] += _too_short(planned["cardio"])
    if done["walk"]:
        parts.append(tr("Spacer", "Walk") + f" {round(done['walk'])} min")
    return ", ".join(parts) or None


def z2_range(kind: str) -> tuple[int, int]:
    """Zone 2 bounds from the owner's latest recorded activity of that kind."""
    pattern = "%running%" if kind == "run" else "%cycling%"
    for r in db._qa("SELECT hr_zones_json FROM garmin_activities WHERE sport LIKE ? AND hr_zones_json IS NOT NULL "
                    "ORDER BY start_time_local DESC LIMIT 10", (pattern,)):
        try:
            low = {z["zone"]: z.get("low_bpm") for z in json.loads(r["hr_zones_json"])}
        except (ValueError, TypeError, KeyError):
            continue
        if low.get(2) and low.get(3):
            return round(low[2]), round(low[3]) - 1
    return round(LTHR * Z2_OF_LTHR[0]), round(LTHR * Z2_OF_LTHR[1])


# --- week template (depends only on data before the week) --------------------

def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _week_done(history: dict, start: date) -> tuple[int, float]:
    """(training days, cardio minutes) of one week."""
    days = [history.get(start + timedelta(days=i)) for i in range(7)]
    days = [d for d in days if d]
    # Strength is measured against the deload length: the lowest bar, so this does not depend on itself.
    return (sum(_did(d, "strength", DELOAD_STRENGTH_MIN) or bool(d["cardio"]) for d in days),
            sum(m for d in days for _, m in d["cardio"]))


def _streak(history: dict, before: date) -> int:
    count = 0
    while count < 52 and _week_done(history, before - timedelta(weeks=count + 1))[0] >= 2:
        count += 1
    return count


def _is_deload(history: dict, ws: date, current: date) -> bool:
    ahead = max(0, (ws - current).days // 7)
    return (_streak(history, ws - timedelta(weeks=ahead)) + ahead) % DELOAD_EVERY == DELOAD_EVERY - 1


def _spaced(picked: tuple, taken: list[date]) -> bool:
    everything = sorted([*picked, *taken])
    return all((b - a).days >= 2 for a, b in zip(everything, everything[1:]) if a in picked or b in picked)


def _pick_strength(candidates: list[date], count: int, preferred: set, taken: list[date],
                   long_weekday: Optional[int]) -> list[date]:
    """Largest set (<= count) kept 48 h apart, clear of the long ride; preferred days first."""
    if long_weekday is not None:
        blocked = {long_weekday, (long_weekday - 1) % 7}
        candidates = [d for d in candidates if d.weekday() not in blocked]
    for size in range(min(count, len(candidates)), 0, -1):
        options = [c for c in combinations(candidates, size) if _spaced(c, taken)]
        if options:
            return list(max(options, key=lambda c: sum(d in preferred for d in c)))
    return []


def _template(ws: date, current: date, settings: dict, rationale: list[str]) -> tuple[dict, bool]:
    """Planned sessions {date: {kind, minutes, long, type}} and the deload flag."""
    dates = [ws + timedelta(days=i) for i in range(7)]
    ahead = max(0, (ws - current).days // 7)
    anchor = ws - timedelta(weeks=ahead)  # future weeks are projected from the current one
    history = _history(anchor - timedelta(weeks=53), anchor - timedelta(days=1))

    n_cardio, long_day = settings["cardio_per_week"], settings["long_weekday"]
    deload = _is_deload(history, ws, current)
    weeks = sorted(_week_done(history, anchor - timedelta(weeks=i))[1] for i in range(1, 5))
    baseline = sum(weeks[1:]) / 3  # drop the weakest week: one illness or deload should not reset progress
    floor = n_cardio * SESSION_MIN

    target = baseline
    for _ in range(ahead + 1):
        target = max(floor, min(WEEKLY_CAP, target + max(STEP_MIN, target * STEP_PCT)))
    if deload:
        target = max(floor, baseline) * DELOAD_FACTOR
        rationale.append(tr(f"Tydzień lżejszy (co {DELOAD_EVERY}. tydzień ciągłego treningu): cardio ok. 65%, "
                            "w sile o jedną serię mniej.",
                            f"Deload week (every {DELOAD_EVERY}th week of continuous training): cardio about 65%, "
                            "one set fewer in strength."))

    plan: dict[date, dict] = {}
    previous = sorted(d for d, v in history.items() if _did(v, "strength", DELOAD_STRENGTH_MIN) and d < ws)[-7:]
    preferred = {ws + timedelta(days=i) for i in settings["strength_weekdays"]}
    strength = _pick_strength(dates, settings["strength_per_week"], preferred, sorted(previous),
                              long_day if n_cardio else None)
    for d in strength:
        plan[d] = {"kind": "strength"}
    if len(strength) < settings["strength_per_week"]:
        wanted = settings['strength_per_week']
        rationale.append(tr(f"Zmieściło się {len(strength)} z {wanted} treningów siłowych: "
                            "48 h przerwy i świeże nogi przed długą jazdą.",
                            f"Only {len(strength)} of {wanted} strength sessions fit: "
                            "48 h of rest and fresh legs before the long ride."))
    elif strength:
        rationale.append(tr("Siła co najmniej 48 h od siebie, bez ciężkich nóg w przeddzień długiej jazdy.",
                            "Strength sessions at least 48 h apart, no heavy legs the day before the long ride."))

    if n_cardio:
        chosen = [ws + timedelta(days=long_day)]
        # the day after strength is a rest day
        after = {d + timedelta(days=1) for d in [*strength, *previous]}
        free = [d for d in dates if d not in plan and d not in after and d != chosen[0]]
        while free and len(chosen) < n_cardio:
            best = max(free, key=lambda d: (min(abs((d - c).days) for c in chosen), -d.toordinal()))
            chosen.append(best)
            free.remove(best)
        winter = (ws + timedelta(days=3)).month in WINTER_MONTHS
        types = [t for t in settings["cardio_types"] if t in CARDIO_TYPES] or ["indoor_bike"]
        if winter and "indoor_bike" in types:
            types = ["indoor_bike"]
            rationale.append(tr("Zima: cardio na trenażerze.", "Winter: cardio on the indoor trainer."))
        elif not winter and "bike" in types:
            types = [t for t in types if t != "indoor_bike"]
        smallest = DELOAD_SESSION_MIN if deload else SESSION_MIN
        unit = target / (len(chosen) + 0.5)  # the long session weighs 1.5
        for i, d in enumerate(chosen):
            kind = types[0] if i == 0 else types[(i - 1) % len(types)]
            cap = 75 if i else (90 if kind == "indoor_bike" else 150)
            minutes = int(5 * round(unit * (1 if i else 1.5) / 5))
            plan[d] = {"kind": "cardio", "minutes": min(cap, max(smallest, minutes)), "long": i == 0, "type": kind}
        total = sum(p["minutes"] for p in plan.values() if p["kind"] == "cardio")
        small = "" if deload else tr(", dokładamy małym krokiem", ", adding in small steps")
        rationale.append(tr(f"Cardio {total} min w strefie 2; średnia z ostatnich 4 tygodni (bez najsłabszego) to "
                            f"{round(baseline)} min/tydz.{small}.",
                            f"Cardio {total} min in zone 2; the average of the last 4 weeks (without the weakest) is "
                            f"{round(baseline)} min/wk{small}."))
    return plan, deload


# --- counting done sessions --------------------------------------------------

def _overrides(first: date, last: date) -> dict:
    return {date.fromisoformat(r["date"]): r for r in db._qa(
        "SELECT * FROM plan_overrides WHERE date BETWEEN ? AND ?", (first.isoformat(), last.isoformat()))}


def strength_days(first: date, last: date) -> set[date]:
    """Days whose strength session counts as done."""
    current, travel = _monday(date.today()), db.get_config("mode", "normal") == "travel"
    history = _history(_monday(first) - timedelta(weeks=53), last)
    overrides, deloads, out = _overrides(first, last), {}, set()
    for d, done in history.items():
        if d < first or done["strength"] is None:
            continue
        ws = _monday(d)
        if ws not in deloads:
            deloads[ws] = _is_deload(history, ws, current)
        planned = _planned_minutes(d, "strength", {}, deloads[ws], overrides.get(d), travel and ws == current)
        if _did(done, "strength", planned):
            out.add(d)
    return out


def cardio_days(ws: date) -> set[date]:
    """Days of the week starting `ws` whose cardio counts as done."""
    current = _monday(date.today())
    travel = ws == current and db.get_config("mode", "normal") == "travel"
    template, deload = _template(ws, current, load_settings(), [])
    overrides = _overrides(ws, ws + timedelta(days=6))
    return {d for d, done in _history(ws, ws + timedelta(days=6)).items()
            if _did(done, "cardio", _planned_minutes(d, "cardio", template, deload, overrides.get(d), travel))}


# --- week assembly -----------------------------------------------------------

def _item(kind: str, title: str, detail: str = "", minutes: Optional[int] = None,
          zone: Optional[int] = None, day_id: Optional[str] = None) -> dict:
    return {"kind": kind, "title": title, "detail": detail, "duration_min": minutes,
            "zone": zone, "day_id": day_id}


def _walk(minutes: Optional[int], title: str = "", detail: str = "") -> dict:
    return _item("walk", title or tr("Spacer z psem", "Dog walk"),
                 detail or tr("Spokojnie, baza tlenowa.", "Easy, aerobic base."), minutes, 1)


def _cardio(slot: dict, deload: bool) -> dict:
    low, high = z2_range(slot["type"])
    name = {"indoor_bike": tr("Trenażer", "Indoor trainer"), "bike": tr("Rower", "Ride"),
            "run": tr("Bieg", "Run")}[slot["type"]]
    kind = tr("długa strefa 2", "long zone 2") if slot["long"] else tr("strefa 2", "zone 2")
    detail = tr(f"Tętno {low}-{high}, równo, da się rozmawiać.",
                f"Heart rate {low}-{high}, steady, you can hold a conversation.")
    if deload:
        detail += tr(" Tydzień lżejszy.", " Deload week.")
    return _item("cardio", f"{name}: {kind}", detail, slot["minutes"], 2)


def _travel(kind: str) -> dict:
    if kind == "strength":
        return _item("strength", tr("Siła w delegacji", "Travel strength"),
                     tr("Bez sprzętu: przysiad bułgarski, pompki, wiosło z gumą, deska. 2-3 serie, zapas 2 powt.",
                        "No equipment: Bulgarian split squat, push-ups, band row, plank. 2-3 sets, 2 reps in reserve."),
                     TRAVEL_MIN)
    return _item("cardio", tr("Lekkie cardio w delegacji", "Easy travel cardio"),
                 tr("Marszobieg lub rower hotelowy, spokojnie.", "Run-walk or hotel bike, take it easy."), TRAVEL_MIN, 2)


# Stored overrides are kept in Polish; generated texts inside them are translated back on the way out.
_STORED_EN = [(re.compile(pattern), english) for pattern, english in (
    (r"Siłownia: ", "Strength: "), (r"Trenażer: ", "Indoor trainer: "), (r"Rower: ", "Ride: "), (r"Bieg: ", "Run: "),
    (r"długa strefa 2", "long zone 2"), (r"strefa 2", "zone 2"),
    (r"Spacer z psem", "Dog walk"), (r"Spokojnie, baza tlenowa\.", "Easy, aerobic base."),
    (r"Przysiad bułgarski pierwszy\. Zostaw 1-3 powtórzenia zapasu\.",
     "Bulgarian split squat first. Leave 1-3 reps in reserve."),
    (r"O jedną serię mniej, bez dokładania ciężaru\.", "One set fewer, no added load."),
    (r"Dziś lżej: o jedną serię mniej, bez dokładania ciężaru\.", "Easier today: one set fewer, no added load."),
    (r"Dziś krócej, w dolnej części strefy\.", "Shorter today, in the lower part of the zone."),
    (r"Tętno (\d+-\d+), równo, da się rozmawiać\.", r"Heart rate \1, steady, you can hold a conversation."),
    (r"Tydzień lżejszy\.", "Deload week."), (r"Siła w delegacji", "Travel strength"),
    (r"Bez sprzętu: przysiad bułgarski, pompki, wiosło z gumą, deska\. 2-3 serie, zapas 2 powt\.",
     "No equipment: Bulgarian split squat, push-ups, band row, plank. 2-3 sets, 2 reps in reserve."),
    (r"Lekkie cardio w delegacji", "Easy travel cardio"),
    (r"Marszobieg lub rower hotelowy, spokojnie\.", "Run-walk or hotel bike, take it easy."),
    (r"Choroba: odpoczynek", "Sick: rest"),
    (r"Bez treningu, wróć łagodnie po ustąpieniu objawów\.", "No training, come back gently once symptoms clear."),
    (r"Przerwa: tylko spacer\.", "Break: walks only."), (r"Odpoczynek i spacer", "Rest and a walk"),
    (r"Gotowość niska: trening przepada, nie nadrabiaj\.", "Low readiness: the session is skipped, do not make it up."),
    (r"Zrobione poza planem\.", "Done outside the plan."),
)]


def _stored_text(text: Optional[str]) -> Optional[str]:
    """English form of a stored override text; anything with the owner's own words stays as is."""
    if not text or not i18n.is_en():
        return text
    out, rest = text, text
    for pattern, english in _STORED_EN:
        out, rest = pattern.sub(english, out), pattern.sub("", rest)
    # "FBW A" after "Strength: " is a program day name, not a sentence of its own
    rest = re.sub(r"^FBW( [A-Z])?$", "", rest.strip())
    return out if not rest.strip(" .") else text


def build_week(start: date) -> dict:
    today = date.today()
    ws, current = _monday(start), _monday(today)
    dates = [ws + timedelta(days=i) for i in range(7)]
    settings, mode = load_settings(), db.get_config("mode", "normal")
    rationale: list[str] = []
    template, deload = _template(ws, current, settings, rationale)
    history = _history(ws - timedelta(weeks=8), dates[-1])
    overrides = _overrides(ws, dates[-1])
    travel = mode == "travel" and ws == current

    walks = [v["walk"] for d, v in history.items() if v["walk"] and ws - timedelta(days=28) <= d < ws]
    walk_min = int(5 * round(sum(walks) / len(walks) / 5)) if walks else None

    def planned(day: date, kind: str) -> Optional[int]:
        if kind == "walk" and not (day in overrides and overrides[day]["kind"] == "walk"):
            return walk_min
        return _planned_minutes(day, kind, template, deload, overrides.get(day), travel)

    def did(day: date, kind: str) -> bool:
        return _did(history.get(day), kind, planned(day, kind))

    # Sessions to show: past slots as planned, remaining ones trimmed to what is still missing.
    slots = {d: s for d, s in template.items() if d < today}
    extra: dict[date, str] = {}
    for kind in ("strength", "cardio"):
        done_days = [d for d in dates if d <= today and did(d, kind)]
        for d in done_days:
            if d in overrides:
                continue
            if template.get(d, {}).get("kind") != kind:
                extra[d] = kind
            elif d == today:  # done as planned: stays on today's card instead of turning into a walk
                slots[d], extra[d] = template[d], kind
        moved = sum(1 for d in done_days if d in extra and template.get(d, {}).get("kind") != kind)
        for d in [d for d, s in slots.items() if s["kind"] == kind and not did(d, kind) and d not in overrides][:moved]:
            del slots[d]  # done on another day, so not "missed"

        upcoming = [d for d, s in template.items() if d >= today and s["kind"] == kind]
        fixed = [d for d, o in overrides.items() if o["kind"] == kind and d >= today and not did(d, kind)]
        missing = settings[f"{kind}_per_week"] - len(done_days) - len(fixed)
        count = max(0, min(missing, len([d for d in upcoming if not did(d, kind)])))
        if kind == "strength":
            candidates = [d for d in dates if d >= today and d not in overrides and not did(d, kind)]
            taken = sorted({d for d, v in history.items() if _did(v, "strength", DELOAD_STRENGTH_MIN)} | set(fixed))
            picked = _pick_strength(candidates, count, set(upcoming), taken,
                                    settings["long_weekday"] if settings["cardio_per_week"] else None)
            for d in picked:
                slots[d] = {"kind": "strength"}
        else:
            open_days = [d for d in upcoming if d not in overrides and not did(d, kind) and d not in slots]
            open_days.sort(key=lambda d: (not template[d]["long"], d))
            for d in open_days[:count]:
                slots[d] = template[d]

    if any(d < today and s["kind"] in TRAINING and not did(d, s["kind"]) for d, s in slots.items()):
        rationale.append(tr("Opuszczonych treningów nie nadrabiamy na siłę.", "We do not force missed sessions back in."))

    last_training = max((d for d, v in history.items()
                         if d < min(ws, today) and (v["strength"] is not None or v["cardio"])), default=None)
    returning = ws <= today and (not last_training or (ws - last_training).days > RETURN_AFTER_DAYS)
    if returning:
        rationale.append(tr("Powrót po przerwie: zacznij o serię mniej i ok. 10% lżej.",
                            "Back after a break: start with one set fewer and about 10% lighter."))

    program = program_days()
    rotation = db._qone(
        "SELECT COUNT(*) AS n FROM (SELECT date FROM gym_sessions WHERE date < ? UNION SELECT "
        "substr(start_time_local, 1, 10) FROM garmin_activities WHERE sport = ? "
        "AND substr(start_time_local, 1, 10) < ?)",
        (ws.isoformat(), readiness.STRENGTH_SPORT, ws.isoformat()))["n"]

    days = []
    for d in dates:
        kind = extra.get(d) or slots.get(d, {}).get("kind")
        if kind == "strength":
            program_day = program[rotation % len(program)] if program else {"id": None, "name": "FBW"}
            rotation += 1
            detail = tr("Przysiad bułgarski pierwszy. Zostaw 1-3 powtórzenia zapasu.",
                        "Bulgarian split squat first. Leave 1-3 reps in reserve.")
            if deload or (returning and d >= today):
                detail = tr("O jedną serię mniej, bez dokładania ciężaru.", "One set fewer, no added load.")
            item = _item("strength", tr("Siłownia", "Strength") + f": {program_day['name']}", detail, DELOAD_STRENGTH_MIN if deload else STRENGTH_MIN,
                         day_id=program_day["id"])
        elif kind == "cardio":
            slot = slots.get(d)
            if slot and slot["kind"] == "cardio":
                item = _cardio(slot, deload)
            else:
                item = _item("cardio", "Cardio", tr("Zrobione poza planem.", "Done outside the plan."), zone=2)
        else:
            item = _walk(walk_min)

        if d >= today and d not in extra:
            if mode == "sick":
                item = _item("rest", tr("Choroba: odpoczynek", "Sick: rest"),
                             tr("Bez treningu, wróć łagodnie po ustąpieniu objawów.",
                                "No training, come back gently once symptoms clear."))
            elif mode == "break" and item["kind"] in TRAINING:
                item = _walk(walk_min, detail=tr("Przerwa: tylko spacer.", "Break: walks only."))
            elif mode == "travel" and item["kind"] in TRAINING:
                item = _travel(item["kind"])

        override = overrides.get(d)
        if override:
            item = {k: override[k] for k in ("kind", "title", "detail", "duration_min", "zone", "day_id")}
            item.update(title=_stored_text(item["title"]), detail=_stored_text(item["detail"]))

        before = history.get(d - timedelta(days=1))
        lifted = bool(before and before["strength"] is not None) or bool(
            d > today and days and days[-1]["kind"] == "strength" and days[-1]["status"] != "missed")
        if d >= today and lifted and item["kind"] in TRAINING and not did(d, item["kind"]):
            item = _item("rest", tr("Odpoczynek po siłowni", "Rest after strength"),
                         tr("Dzień po siłowni bez treningu. Spacer z psem jak zwykle.",
                            "No training the day after strength. Walk the dog as usual."))

        done = did(d, item["kind"]) and (d <= today)
        status = "done" if done else "today" if d == today else "missed" if d < today else "planned"
        if item["kind"] == "rest" and d < today:
            status = "done"

        if d == today and not done and not override and item["kind"] in TRAINING and mode != "sick":
            ready = readiness.assess(d.isoformat())
            why = " ".join(ready["reasons"])
            if ready["verdict"] == "rest":
                rationale.append(tr(f"Gotowość: dziś odpuść, bez treningu. {why}", f"Readiness: skip it today, no training. {why}"))
                item = _walk(walk_min, tr("Odpoczynek i spacer", "Rest and a walk"),
                             tr("Gotowość niska: trening przepada, nie nadrabiaj.",
                                "Low readiness: the session is skipped, do not make it up."))
            elif ready["verdict"] == "easy":
                rationale.append(tr(f"Gotowość: dziś lżej. {why}", f"Readiness: go easier today. {why}"))
                if item["kind"] == "cardio":
                    item["duration_min"] = max(20, int(5 * round((item["duration_min"] or 30) * 0.7 / 5)))
                    item["detail"] += tr(" Dziś krócej, w dolnej części strefy.",
                                         " Shorter today, in the lower part of the zone.")
                    if _did(history.get(d), "cardio", item["duration_min"]):
                        status = "done"  # long enough for the shortened session
                else:
                    item["detail"] = tr("Dziś lżej: o jedną serię mniej, bez dokładania ciężaru.",
                                        "Easier today: one set fewer, no added load.")

        limits = {k: planned(d, k) for k in TRAINING}
        if item["kind"] in TRAINING:
            limits[item["kind"]] = item["duration_min"]
        days.append({"date": d.isoformat(), **item, "status": status,
                     "actual": _actual_text(history.get(d), limits) if d <= today else None,
                     "overridden": bool(override)})

    if mode != "normal" and dates[-1] >= today:
        rationale.insert(0, {
            "sick": tr("Tryb choroby: odpoczynek do ustąpienia objawów.", "Sick mode: rest until symptoms clear."),
            "travel": tr("Tryb delegacji: krótkie treningi bez sprzętu.",
                         "Travel mode: short workouts without equipment."),
            "break": tr("Tryb przerwy: bez planowanych treningów, sam spacer.",
                        "Break mode: no planned workouts, just walking."),
        }.get(mode, ""))
    rationale.append(tr("Codzienny spacer z psem to baza, niezależnie od treningów.",
                        "The daily dog walk is the base, whatever the training."))

    active = [d for d in days if d["status"] != "missed"]
    training = [d for d in days if d["kind"] in TRAINING]
    summary = {"strength": sum(d["kind"] == "strength" for d in active),
               "cardio": sum(d["kind"] == "cardio" for d in active),
               "z2_min": sum(d["duration_min"] or 0 for d in active if d["kind"] == "cardio" and d["zone"] == 2),
               "done": sum(d["status"] == "done" for d in training),
               "planned": len(training)}
    return {"week_start": ws.isoformat(), "days": days, "rationale": rationale, "summary": summary}


# --- API ---------------------------------------------------------------------

def _date_or_400(value: Optional[str]) -> date:
    try:
        return date.fromisoformat(value) if value else date.today()
    except ValueError:
        raise HTTPException(400, tr("Nieprawidłowa data (oczekiwane RRRR-MM-DD)", "Invalid date (expected YYYY-MM-DD)"))


class DayIn(BaseModel):
    date: str
    kind: Literal["strength", "cardio", "walk", "rest"]
    title: str
    detail: str = ""
    duration_min: Optional[int] = None
    zone: Optional[int] = None
    day_id: Optional[str] = None


class SettingsIn(BaseModel):
    strength_per_week: Optional[int] = None
    cardio_per_week: Optional[int] = None
    strength_weekdays: Optional[list[int]] = None
    long_weekday: Optional[int] = None
    cardio_types: Optional[list[str]] = None


@router.get("/plan")
def get_plan(start: Optional[str] = None) -> dict:
    return build_week(_date_or_400(start))


def _canonical(day: date, title: str, detail: str) -> tuple[str, str]:
    """A generated English text sent back by the client is stored in its Polish form."""
    if not i18n.is_en():
        return title, detail
    weeks = {}
    for code in i18n.LANGS:
        with i18n.use(code):
            weeks[code] = build_week(day)["days"]
    known = {en[field]: pl[field] for pl, en in zip(weeks["pl"], weeks["en"]) for field in ("title", "detail")}
    return known.get(title, title), known.get(detail, detail)


@router.put("/plan/day")
def put_day(body: DayIn) -> dict:
    day = _date_or_400(body.date or "?")
    if not body.title.strip():
        raise HTTPException(400, tr("Podaj tytuł", "Provide a title"))
    if (body.duration_min is not None and not 0 <= body.duration_min <= 600) or \
            (body.zone is not None and not 1 <= body.zone <= 5):
        raise HTTPException(400, tr("Nieprawidłowy czas lub strefa", "Invalid duration or zone"))
    title, detail = _canonical(day, body.title.strip(), body.detail)
    db._q("INSERT OR REPLACE INTO plan_overrides (date, kind, title, detail, duration_min, zone, day_id) "
          "VALUES (?, ?, ?, ?, ?, ?, ?)", (day.isoformat(), body.kind, title, detail,
                                           body.duration_min, body.zone, body.day_id))
    return build_week(day)["days"][day.weekday()]


@router.delete("/plan/day")
def delete_day(date: str) -> dict:
    day = _date_or_400(date or "?")
    db._q("DELETE FROM plan_overrides WHERE date = ?", (day.isoformat(),))
    return build_week(day)["days"][day.weekday()]


@router.get("/plan/settings")
def get_settings() -> dict:
    return load_settings()


@router.put("/plan/settings")
def put_settings(body: SettingsIn) -> dict:
    settings = {**load_settings(), **body.model_dump(exclude_none=True)}
    weekdays = settings["strength_weekdays"]
    if not (0 <= settings["strength_per_week"] <= 4 and 0 <= settings["cardio_per_week"] <= 5):
        raise HTTPException(400, tr("Siła: 0-4, cardio: 0-5 razy w tygodniu", "Strength: 0-4, cardio: 0-5 times a week"))
    if not (0 <= settings["long_weekday"] <= 6 and all(0 <= w <= 6 for w in weekdays)):
        raise HTTPException(400, tr("Dni tygodnia: 0 (pon) do 6 (niedz)", "Weekdays: 0 (Mon) to 6 (Sun)"))
    if any(t not in CARDIO_TYPES for t in settings["cardio_types"]):
        raise HTTPException(400, tr("Dozwolone rodzaje cardio: ", "Allowed cardio types: ") + ", ".join(CARDIO_TYPES))
    settings["strength_weekdays"] = sorted(set(weekdays))
    db.set_config(SETTINGS_KEY, json.dumps(settings))
    return settings
