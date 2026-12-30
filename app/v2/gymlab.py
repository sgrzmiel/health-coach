"""Gym API: equipment, multi-day program, exercise library and per-exercise history."""

from __future__ import annotations

import json
import os
import re
import shutil
import unicodedata
from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import db, equipment
from . import i18n, training
from .catalog import CATALOG, DEFAULT_REST_S, EQUIPMENT_LABELS, PATTERNS, REST_BY_PATTERN
from .garmin_names import GARMIN, catalog_key
from .guides import GUIDES, image_urls
from .guides_en import GUIDES_EN
from .i18n import t, tr
from .variants import LEAD_KEYS, owned_tags

router = APIRouter()

CUSTOM_KEY = "custom_exercises"  # app_config entry holding user-defined exercises


# --- equipment ---------------------------------------------------------------

class EquipmentIn(BaseModel):
    name: str
    kind: str = "other"
    detail: str = ""


class EquipmentPatch(BaseModel):
    name: Optional[str] = None
    kind: Optional[str] = None
    detail: Optional[str] = None


def _item(row: dict) -> dict:
    return {"id": row["id"], "name": t(row["name"]), "kind": row["kind"], "detail": t(row["detail"])}


def _exists_or_404(item_id: int) -> None:
    if not db._qone("SELECT 1 FROM equipment WHERE id = ?", (item_id,)):
        raise HTTPException(404, tr("Nie znaleziono sprzętu", "Equipment not found"))


@router.get("/equipment")
def list_equipment() -> dict:
    return {"items": [_item(r) for r in equipment.list_all()]}


@router.post("/equipment")
def add_equipment(body: EquipmentIn) -> dict:
    if not body.name.strip():
        raise HTTPException(400, tr("Podaj nazwę sprzętu", "Provide the equipment name"))
    return _item(equipment.add(body.name, body.kind, body.detail))


@router.patch("/equipment/{item_id}")
def patch_equipment(item_id: int, body: EquipmentPatch) -> dict:
    _exists_or_404(item_id)
    if body.name is not None and not body.name.strip():
        raise HTTPException(400, tr("Podaj nazwę sprzętu", "Provide the equipment name"))
    # a translated seeded value sent back unchanged must not overwrite the stored one
    name, detail = (i18n.canon(v, "seed_equipment") for v in (body.name, body.detail))
    return _item(equipment.update(item_id, name, body.kind, detail))


@router.delete("/equipment/{item_id}")
def delete_equipment(item_id: int) -> dict:
    _exists_or_404(item_id)
    equipment.delete(item_id)
    return {"ok": True}


# --- library -----------------------------------------------------------------

def _custom() -> dict[str, dict]:
    try:
        items = json.loads(db.get_config(CUSTOM_KEY) or "[]")
    except ValueError:
        return {}
    return {e["key"]: e for e in items}


def _program_entries(program: dict) -> dict[str, dict]:
    entries: dict[str, dict] = {}
    for exercise in [e for d in program["days"] for e in d["exercises"]] + program["weekend_extras"]:
        entries.setdefault(exercise["key"], exercise)
    return entries


def library() -> dict[str, dict]:
    """Catalogue + custom exercises + whatever the program holds under other keys."""
    items = {**CATALOG, **_custom()}
    for key, entry in _program_entries(training.load_program()).items():
        if key not in items:
            base = CATALOG["bss"] if key in LEAD_KEYS else {"pattern": "other", "muscles": [], "equipment": []}
            items[key] = {**base, **entry}
    return items


def _exercise(key: str, items: dict, entries: dict) -> dict:
    """The definition used to match logs: program settings win over catalogue ones."""
    base, own = items[key], entries.get(key, {})
    aliases = list(dict.fromkeys([*base.get("aliases", []), *own.get("aliases", [])]))
    return {**base, **own, "aliases": aliases}


def _best(history: list[dict]) -> Optional[dict]:
    ranked = [h for h in history if h["e1rm_kg"]]
    if not ranked:
        return None
    top = max(ranked, key=lambda h: (h["e1rm_kg"], h["date"]))
    return {k: top[k] for k in ("date", "weight_kg", "reps", "e1rm_kg")}


def _view(key: str, items: dict, entries: dict, owned: set, history: list[dict]) -> dict:
    exercise = _exercise(key, items, entries)
    last = history[0] if history else None
    return {"key": key, "name": t(exercise["name"]), "pattern": exercise["pattern"],
            "muscles": [t(m) for m in exercise["muscles"]],
            "equipment": [t(EQUIPMENT_LABELS.get(tag, tag)) for tag in exercise["equipment"]],
            "cue": t(exercise.get("cue")), "available": set(exercise["equipment"]) <= owned,
            "in_program": key in entries,
            "last": {k: last[k] for k in ("date", "weight_kg", "reps")} if last else None,
            "best": _best(history)}


@router.get("/exercises")
def list_exercises() -> dict:
    items, entries, owned = library(), _program_entries(training.load_program()), owned_tags()
    today = date.today()
    logs = training.load_logs(today)
    return {"items": [
        _view(k, items, entries, owned, training._history(_exercise(k, items, entries), today, logs))
        for k in items]}


class ExerciseIn(BaseModel):
    name: str
    pattern: str
    muscles: list[str] = []
    equipment: list[str] = []
    cue: Optional[str] = None


def _slug(name: str) -> str:
    text = unicodedata.normalize("NFKD", name.casefold().replace("ł", "l")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


@router.post("/exercises")
def create_exercise(body: ExerciseIn) -> dict:
    name, key = body.name.strip(), _slug(body.name)
    if not key:
        raise HTTPException(400, tr("Podaj nazwę ćwiczenia", "Provide the exercise name"))
    if body.pattern not in PATTERNS:
        raise HTTPException(400, tr("Nieznany wzorzec ruchu. Dostępne: ", "Unknown movement pattern. Available: ") + ", ".join(PATTERNS))
    items = library()
    taken = {n.casefold() for e in items.values() for n in (e["name"], i18n.en_of(e["name"]))}
    if key in items or name.casefold() in taken:
        raise HTTPException(400, tr("Takie ćwiczenie już istnieje", "This exercise already exists"))
    labels = {label: tag for tag, label in EQUIPMENT_LABELS.items()}
    tags = [labels.get(i18n.canon(v.strip(), "equipment"), v.strip()) for v in body.equipment if v.strip()]
    muscles = [i18n.canon(m, "muscle") for m in body.muscles]
    exercise = {"key": key, "name": name, "pattern": body.pattern, "muscles": muscles,
                "equipment": tags, "cue": (body.cue or "").strip() or None, "sets": 3, "reps": "8-12",
                "rule": "reps_first", "step_kg": 2.5, "aliases": [],
                "rest_s": REST_BY_PATTERN.get(body.pattern, DEFAULT_REST_S)}
    db.set_config(CUSTOM_KEY, json.dumps([*_custom().values(), exercise], ensure_ascii=False))
    return _view(key, library(), _program_entries(training.load_program()), owned_tags(), [])


@router.get("/exercises/{key}/history")
def exercise_history(key: str) -> dict:
    items = library()
    if key not in items:
        raise HTTPException(404, tr("Nie znaleziono ćwiczenia", "Exercise not found"))
    exercise = _exercise(key, items, _program_entries(training.load_program()))
    history = training._history(exercise, date.today())
    return {"points": [{"date": h["date"], "top_weight_kg": h["weight_kg"], "reps": h["reps"],
                        "e1rm_kg": h["e1rm_kg"], "volume_kg": h["volume_kg"]} for h in reversed(history)]}


# --- Garmin names and how-to --------------------------------------------------

@router.get("/exercises/garmin")
def garmin_index() -> dict:
    """Garmin names per exercise key, plus name -> key for places that only store the exercise name."""
    found, names = {}, {}
    for key, entry in library().items():
        source = catalog_key(key, entry.get("name"), entry.get("aliases", []))
        if source:
            found[key] = GARMIN[source]
        for name in (entry.get("name"), CATALOG.get(key, {}).get("name")):
            if name:
                names[name.casefold()] = names[i18n.en_of(name).casefold()] = key
    return {"items": found, "names": names}


@router.get("/exercises/{key}/guide")
def exercise_guide(key: str) -> dict:
    items = library()
    if key not in items:
        raise HTTPException(404, tr("Nie znaleziono ćwiczenia", "Exercise not found"))
    exercise = _exercise(key, items, _program_entries(training.load_program()))
    source = catalog_key(key, exercise.get("name"), exercise.get("aliases", []))
    guide = (GUIDES_EN if i18n.is_en() else GUIDES).get(source or "", {})
    muscles = exercise.get("muscles") or CATALOG.get(source or "", {}).get("muscles", [])
    return {"key": key, "name": t(exercise["name"]), "garmin": GARMIN.get(source or ""),
            "muscles": [t(m) for m in muscles],
            "cue": t(exercise.get("cue")), "setup": guide.get("setup"), "steps": guide.get("steps", []),
            "mistakes": guide.get("mistakes", []), "images": image_urls(guide.get("image"))}


# --- program -----------------------------------------------------------------

class ProgramExercise(BaseModel):
    key: str
    name: Optional[str] = None
    sets: int
    reps: str
    weight_kg: Optional[float] = None
    rest_s: Optional[int] = None
    cue: Optional[str] = None


class ProgramDay(BaseModel):
    id: str = ""
    name: str
    exercises: list[ProgramExercise]


class ProgramIn(BaseModel):
    days: list[ProgramDay]


def _public_program(program: dict) -> dict:
    return {"days": [{"id": d["id"], "name": d["name"], "exercises": [
        {"key": e["key"], "name": t(e["name"]), "sets": e["sets"], "reps": str(e["reps"]),
         "weight_kg": e.get("weight_kg"), "rest_s": e["rest_s"], "cue": t(e.get("cue"))}
        for e in d["exercises"]]} for d in program["days"]]}


@router.get("/program")
def get_program() -> dict:
    return _public_program(training.load_program())


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise HTTPException(400, message)


def _validate(days: list[ProgramDay], items: dict) -> None:
    _check(1 <= len(days) <= 7, tr("Plan musi mieć od 1 do 7 dni", "The program must have 1 to 7 days"))
    for day in days:
        _check(bool(day.name.strip()), tr("Każdy dzień potrzebuje nazwy", "Every day needs a name"))
        _check(1 <= len(day.exercises) <= 20, tr(f"{day.name}: od 1 do 20 ćwiczeń", f"{day.name}: 1 to 20 exercises"))
        keys = [e.key for e in day.exercises]
        _check(len(set(keys)) == len(keys), tr(f"{day.name}: powtórzone ćwiczenie", f"{day.name}: duplicate exercise"))
        _check(not LEAD_KEYS & set(keys[1:]), tr(f"{day.name}: przysiad bułgarski musi być pierwszy", f"{day.name}: the Bulgarian split squat must come first"))
        for e in day.exercises:
            _check(e.key in items, tr(f"Nieznane ćwiczenie: {e.key}", f"Unknown exercise: {e.key}"))
            _check(1 <= e.sets <= 10, tr(f"{day.name}: liczba serii od 1 do 10", f"{day.name}: 1 to 10 sets"))
            _check(bool(e.reps.strip()) and len(e.reps) <= 20, tr(f"{day.name}: podaj powtórzenia", f"{day.name}: provide the reps"))
            _check(e.weight_kg is None or 0 <= e.weight_kg <= 500, tr(f"{day.name}: ciężar od 0 do 500 kg", f"{day.name}: load from 0 to 500 kg"))
            _check(e.rest_s is None or 0 <= e.rest_s <= 600, tr(f"{day.name}: przerwa od 0 do 600 s", f"{day.name}: rest from 0 to 600 s"))


def _write(data: dict) -> None:
    path = training.program_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    if path.exists():
        shutil.copyfile(path, path.with_name(path.name + ".bak"))
    os.replace(tmp, path)


@router.put("/program")
def put_program(body: ProgramIn) -> dict:
    program, items = training.load_program(), library()
    _validate(body.days, items)
    entries = _program_entries(program)
    old_days = {d["id"]: {e["key"]: e for e in d["exercises"]} for d in program["days"]}
    today = date.today().isoformat()

    used, days, edited = set(), [], {}
    for day in body.days:
        base = day.id.strip() or _slug(day.name) or "day"
        day_id, n = base, 2
        while day_id in used:
            day_id, n = f"{base}_{n}", n + 1
        used.add(day_id)
        exercises = []
        for sent in day.exercises:
            old = old_days.get(day_id, {}).get(sent.key) or entries.get(sent.key)
            source = old or {k: v for k, v in items[sent.key].items()
                             if k not in ("pattern", "muscles", "equipment")}
            name, cue = (sent.name or "").strip() or source["name"], sent.cue
            # translated text sent back unchanged keeps the stored original
            if name == i18n.en_of(source["name"]):
                name = source["name"]
            cue = source.get("cue") if cue and source.get("cue") and cue == i18n.en_of(source["cue"]) \
                else i18n.canon(cue, "cue")
            entry = {**source, "key": sent.key, "name": name,
                     "sets": sent.sets, "reps": sent.reps.strip(), "weight_kg": sent.weight_kg,
                     "rest_s": sent.rest_s if sent.rest_s is not None else source.get("rest_s", DEFAULT_REST_S),
                     "cue": cue}
            if sent.weight_kg is not None and sent.weight_kg != (old or {}).get("weight_kg"):
                edited[sent.key] = sent.weight_kg
            exercises.append(entry)
        days.append({"id": day_id, "name": day.name.strip(), "exercises": exercises})

    # One working load per exercise, whichever day it was edited on.
    for exercise in (e for d in days for e in d["exercises"]):
        if exercise["key"] in edited:
            exercise["weight_kg"], exercise["weight_set_on"] = edited[exercise["key"]], today

    _write({"title": program["title"], "targets": program["targets"], "days": days,
            "weekend_extras": program["weekend_extras"]})
    return _public_program(training.load_program())
