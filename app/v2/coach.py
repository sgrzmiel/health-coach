"""Coach router: chat, food log, memory, AI settings."""

from __future__ import annotations

import base64
import binascii
import json
import threading
from datetime import date as Date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import db, profiles
from . import food, i18n, llm
from .i18n import tr

router = APIRouter()

ROOT = Path(__file__).resolve().parents[2]
PROMPT_PATH = ROOT / "prompts" / "coach_v2.md"
PROFILE_PATH = ROOT / "prompts" / "profile.md"
SEED_PATH = ROOT / "docs" / "private" / "memory_seed.json"

CATEGORIES = ("profile", "goal", "health", "preference", "equipment", "decision", "event")
IMAGE_TYPES = ("image/jpeg", "image/png", "image/gif", "image/webp")
MAX_IMAGE_B64 = 7_000_000
HISTORY_LIMIT = 12
MODE_PL = {"normal": "normalny", "sick": "choroba", "travel": "delegacja", "break": "przerwa"}

_lock = threading.Lock()


def _profile_path() -> Path:
    return profiles.owned(PROFILE_PATH, "profile.md")


def _seed_path() -> Path:
    return profiles.owned(SEED_PATH, "memory_seed.json")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _fail(status: int, detail: str) -> HTTPException:
    return HTTPException(status_code=status, detail=detail)


# ---------------------------------------------------------------------------
# Memory
# ---------------------------------------------------------------------------


def _seed_memory() -> None:
    """One-time seed from a gitignored file, only into an empty memory."""
    if db.get_config("memory_seeded") or not _seed_path().exists():
        return
    if not db._qone("SELECT 1 FROM memory_items LIMIT 1"):
        try:
            items = json.loads(_seed_path().read_text(encoding="utf-8"))
        except ValueError:
            return
        for item in items:
            _add_memory(item["category"], item["text"])
    db.set_config("memory_seeded", "1")


def _memory() -> list[dict]:
    _seed_memory()
    rows = db._qa("SELECT id, category, text, updated_at FROM memory_items ORDER BY category, id")
    return [dict(r) for r in rows]


def _memory_item(item_id: int) -> Optional[dict]:
    row = db._qone("SELECT id, category, text, updated_at FROM memory_items WHERE id = ?", (item_id,))
    return dict(row) if row else None


def _add_memory(category: str, text: str) -> Optional[dict]:
    """Insert unless the same text is already remembered."""
    text = text.strip()
    if category not in CATEGORIES or not text:
        return None
    for row in db._qa("SELECT id, text FROM memory_items"):
        if row["text"].strip().casefold() == text.casefold():
            return _memory_item(row["id"])
    cur = db._q("INSERT INTO memory_items (category, text, updated_at) VALUES (?, ?, ?)",
                (category, text[:1000], _now()))
    return _memory_item(cur.lastrowid)


class MemoryBody(BaseModel):
    category: Optional[str] = None
    text: Optional[str] = None


@router.get("/memory")
def memory_list() -> dict:
    return {"items": _memory()}


@router.post("/memory")
def memory_add(body: MemoryBody) -> dict:
    _seed_memory()
    item = _add_memory(body.category or "", body.text or "")
    if not item:
        raise _fail(400, tr("Podaj kategorię i treść.", "Provide a category and text."))
    return item


@router.patch("/memory/{item_id}")
def memory_patch(item_id: int, body: MemoryBody) -> dict:
    item = _memory_item(item_id)
    if not item:
        raise _fail(404, tr("Nie ma takiego wpisu.", "No such entry."))
    category = item["category"] if body.category is None else body.category
    text = item["text"] if body.text is None else body.text.strip()
    if category not in CATEGORIES or not text:
        raise _fail(400, tr("Niepoprawna kategoria lub pusta treść.", "Invalid category or empty text."))
    db._q("UPDATE memory_items SET category = ?, text = ?, updated_at = ? WHERE id = ?",
          (category, text[:1000], _now(), item_id))
    return _memory_item(item_id)


@router.delete("/memory/{item_id}")
def memory_delete(item_id: int) -> dict:
    if not db._q("DELETE FROM memory_items WHERE id = ?", (item_id,)).rowcount:
        raise _fail(404, tr("Nie ma takiego wpisu.", "No such entry."))
    return {"ok": True}


# ---------------------------------------------------------------------------
# Meals
# ---------------------------------------------------------------------------


class MealBody(BaseModel):
    date: Optional[str] = None
    time: Optional[str] = None
    name: Optional[str] = None
    kcal: Optional[float] = None
    protein_g: Optional[float] = None
    carbs_g: Optional[float] = None
    fat_g: Optional[float] = None
    confidence: Optional[str] = None
    origin: Optional[str] = None


@router.get("/meals/favorites")
def meals_favorites() -> dict:
    return {"items": food.favorites()}


@router.get("/meals")
def meals_list(date: Optional[str] = None) -> dict:
    day = date or Date.today().isoformat()
    if not food.valid_date(day):
        raise _fail(400, tr("Niepoprawna data.", "Invalid date."))
    meals = food.on_date(day)
    return {"meals": meals, "total": food.totals(meals)}


@router.post("/meals")
def meals_add(body: MealBody) -> dict:
    data = body.model_dump(exclude_unset=True, exclude_none=True)
    data.setdefault("date", Date.today().isoformat())
    try:
        return food.add(data)
    except ValueError as exc:
        raise _fail(400, str(exc))


@router.patch("/meals/{meal_id}")
def meals_patch(meal_id: int, body: MealBody) -> dict:
    try:
        meal = food.update(meal_id, body.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise _fail(400, str(exc))
    if not meal:
        raise _fail(404, tr("Nie ma takiego posiłku.", "No such meal."))
    return meal


@router.delete("/meals/{meal_id}")
def meals_delete(meal_id: int) -> dict:
    if not food.delete(meal_id):
        raise _fail(404, tr("Nie ma takiego posiłku.", "No such meal."))
    return {"ok": True}


# ---------------------------------------------------------------------------
# Context
# ---------------------------------------------------------------------------


def _today_summary(day: str) -> Optional[dict]:
    """The same numbers the Today screen shows; None if they cannot be computed."""
    try:
        from .core import get_today
        full = get_today(day)
        return {k: full.get(k) for k in ("weight", "goal", "energy", "daily", "readiness")}
    except Exception:
        return None


def _budget(summary: Optional[dict]) -> Optional[float]:
    if not summary:
        return None
    energy = summary.get("energy")
    return (energy if isinstance(energy, dict) else summary).get("budget_kcal")


def _protein_target() -> Optional[float]:
    try:
        return float(db.get_config("protein_target_g") or "")
    except ValueError:
        return None


def _freshness() -> dict:
    queries = {
        "waga_withings": "SELECT MAX(date) FROM withings_weights",
        "waga_reczna": "SELECT MAX(date) FROM manual_weights",
        "fitatu": "SELECT MAX(date) FROM fitatu_diary WHERE calories > 0",
        "posilki_w_aplikacji": "SELECT MAX(date) FROM meals",
        "garmin_dzienne": "SELECT MAX(date) FROM garmin_daily_stats",
        "garmin_aktywnosci": "SELECT MAX(substr(start_time_local, 1, 10)) FROM garmin_activities",
        "silownia": "SELECT MAX(date) FROM gym_sessions",
    }
    return {name: db._qone(sql)[0] for name, sql in queries.items()}


def _computed(day: str) -> dict:
    """Fallback numbers when energy.py is absent. Unknown stays null."""
    weights = db._qa(
        "SELECT date, weight_kg FROM withings_weights WHERE date <= ? "
        "UNION SELECT date, kg FROM manual_weights WHERE date <= ? ORDER BY date DESC LIMIT 10", (day, day))
    start = Date.fromisoformat(day)
    week = {d: food.intake(d) for d in ((start - timedelta(days=i)).isoformat() for i in range(1, 8))}
    return {
        "ostatnie_wazenia": [{"date": r[0], "kg": r[1]} for r in weights],
        "spozycie_7_dni_wstecz": week,
    }


def _active_goals() -> Optional[list[dict]]:
    """Goals with code-computed progress; history is left out to keep the prompt short."""
    try:
        from .targets import all_targets
        keys = ("title", "metric", "unit", "start_value", "current_value", "target_value", "progress",
                "deadline", "pace", "required_per_week", "note", "data_note", "primary")
        return [{k: t[k] for k in keys} for t in all_targets() if t["status"] == "active"]
    except Exception:
        return None


def _week_plan(day: str) -> Optional[dict]:
    """The week shown on the plan screen; None while the plan module cannot provide it."""
    try:
        from . import plan
        get = next(r.endpoint for r in plan.router.routes if r.path == "/plan" and "GET" in r.methods)
        start = Date.fromisoformat(day) - timedelta(days=Date.fromisoformat(day).weekday())
        full = get(start=start.isoformat())
        keys = ("date", "kind", "title", "detail", "duration_min", "zone", "status", "actual")
        return {"week_start": full["week_start"],
                "days": [{k: d.get(k) for k in keys} for d in full["days"]],
                "summary": full.get("summary")}
    except Exception:
        return None


def _stable_prompt(memory: list[dict]) -> str:
    parts = [PROMPT_PATH.read_text(encoding="utf-8")]
    if _profile_path().exists():
        parts.append("## Profil (może być nieaktualny)\n" + _profile_path().read_text(encoding="utf-8"))
    lines = [f"- [id {m['id']}] ({m['category']}) {m['text']}" for m in memory]
    parts.append("## Pamięć (nowsza i ważniejsza niż profil)\n" + ("\n".join(lines) or "- pusto"))
    equipment = db._qa("SELECT name, detail FROM equipment ORDER BY position, id")
    parts.append("## Sprzęt\n" + "\n".join(
        f"- {e['name']}" + (f" ({e['detail']})" if e["detail"] else "") for e in equipment))
    if i18n.is_en():  # Polish keeps the prompt exactly as before
        parts.append("## Language\nThe app is set to English. Write `reply`, meal names and memory texts in English. "
                     "This overrides any instruction above to answer in Polish.")
    return "\n\n".join(parts)


def _dynamic_prompt(day: str) -> str:
    today = Date.today().isoformat()
    yesterday = (Date.fromisoformat(day) - timedelta(days=1)).isoformat()
    mode = db.get_config("mode") or "normal"
    data = {
        "dzisiaj": today,
        "godzina": datetime.now().strftime("%H:%M"),
        "rozmowa_dotyczy_dnia": day,
        "tryb": MODE_PL.get(mode, mode),
        "cele_obowiazujace": {key: db.get_config(key) or None for key in (
            "goal_weight_kg", "goal_date", "deficit_kcal", "protein_target_g", "height_cm", "birth_year")},
        "spozycie_dnia": food.intake(day),
        "posilki_dnia": food.on_date(day),
        "posilki_dzien_wczesniej": food.on_date(yesterday),
        "ostatnie_daty_danych": _freshness(),
    }
    summary = _today_summary(day)
    if summary:
        data["wyliczenia_dnia"] = summary
    else:
        data["wyliczenia_dnia"] = _computed(day)
    data["cele_aktywne"] = _active_goals()
    data["plan_tygodnia"] = _week_plan(day)
    from . import labs
    data["badania_i_cisnienie"] = labs.labs_context() or None
    return "## Dane wyliczone przez aplikację\n" + json.dumps(data, ensure_ascii=False, default=str)


def _history() -> list[dict]:
    rows = db._qa("SELECT role, text, has_image FROM chat_messages ORDER BY id DESC LIMIT ?", (HISTORY_LIMIT,))
    out = [{"role": r["role"], "content": ("[zdjęcie] " if r["has_image"] else "") + r["text"]}
           for r in reversed(rows)]
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out


# ---------------------------------------------------------------------------
# Applying model output
# ---------------------------------------------------------------------------


def _norm(name: str) -> str:
    return " ".join(name.casefold().split())


def _meal_day(value: Optional[str], default: str) -> str:
    """Accept a model-supplied date only if it is recent and not in the future."""
    if food.valid_date(value):
        age = (Date.fromisoformat(default) - Date.fromisoformat(value)).days
        if 0 <= age <= 14:
            return value
    return default


def _fields(op: llm.MealOp) -> dict:
    keys = ("time", "name", "kcal", "protein_g", "carbs_g", "fat_g", "confidence")
    return {k: getattr(op, k) for k in keys if getattr(op, k) is not None}


def _apply_meals(output: llm.ChatOutput, day: str, message_id: int) -> tuple[list[str], list[llm.MealOp]]:
    """Write meal operations. Returns (problems, hypothetical meals to evaluate)."""
    problems: list[str] = []
    checks: list[llm.MealOp] = []
    touched = False
    for op in output.meals:
        kind = op.op
        if output.intent == "question":
            # A question never changes the log.
            if kind in ("add", "check"):
                checks.append(op)
            continue
        if kind == "check":
            checks.append(op)
            continue
        target = op.meal_id
        if kind == "add" and output.intent == "correction" and op.name:
            same = [m for m in food.on_date(_meal_day(op.date, day)) if _norm(m["name"]) == _norm(op.name)]
            if same:
                kind, target = "update", same[-1]["id"]
        try:
            if kind == "add":
                meal_day = _meal_day(op.date, day)
                data = {**_fields(op), "date": meal_day, "origin": "chat"}
                if "time" not in data and meal_day == Date.today().isoformat():
                    data["time"] = datetime.now().strftime("%H:%M")
                food.add(data, message_id)
                touched = True
            elif target is None or not food.get(target):
                problems.append(tr("Nie znalazłem wpisu do zmiany, nic nie zmieniłem.",
                                   "I did not find the entry to change, so nothing was changed."))
            elif kind == "delete":
                food.delete(target)
                touched = True
            else:
                data = _fields(op)
                if food.valid_date(op.date):
                    data["date"] = op.date
                food.update(target, data, message_id)
                touched = True
        except ValueError as exc:
            name = op.name or tr("posiłek", "meal")
            problems.append(tr(f"Nie zapisałem „{name}”: {exc}", f"I did not save \"{name}\": {exc}"))
    if touched:
        problems.append(_day_line(day))
    return problems, checks


def _num(value: float) -> str:
    return f"{value:.0f}"


def _day_line(day: str) -> str:
    total = food.intake(day)
    label = tr("Dziś", "Today") if day == Date.today().isoformat() else day
    if total["eaten_kcal"] is None:
        return tr(f"{label}: brak zapisanych posiłków.", f"{label}: no meals logged.")
    line = f"{label}: {_num(total['eaten_kcal'])} kcal"
    if total["protein_g"] is not None:
        line += tr(f", białko {_num(total['protein_g'])} g", f", protein {_num(total['protein_g'])} g")
        target = _protein_target()
        if target:
            line += tr(f" z {_num(target)}", f" of {_num(target)}")
    if total["source"] == "fitatu":
        line += tr(" (wg Fitatu)", " (from Fitatu)")
    budget = _budget(_today_summary(day))
    if budget is not None:
        left = budget - total["eaten_kcal"]
        line += (tr(f". Zostaje ok. {_num(left)} kcal", f". About {_num(left)} kcal left") if left >= 0
                 else tr(f". Ponad budżet ok. {_num(-left)} kcal", f". About {_num(-left)} kcal over budget"))
    return line + "."


def _check_line(day: str, checks: list[llm.MealOp]) -> Optional[str]:
    """What the day would look like with the asked-about food. Nothing is stored."""
    priced = [c for c in checks if c.kcal is not None and 0 <= c.kcal <= 6000]
    if not priced:
        return None
    extra = sum(c.kcal for c in priced)
    total = food.intake(day)
    eaten = total["eaten_kcal"] or 0
    line = tr(f"Szacunek: {_num(extra)} kcal", f"Estimate: {_num(extra)} kcal")
    protein = sum(c.protein_g or 0 for c in priced)
    if protein:
        line += tr(f", {_num(protein)} g białka", f", {_num(protein)} g protein")
    line += tr(f". Po tym byłoby {_num(eaten + extra)} kcal", f". That would make {_num(eaten + extra)} kcal")
    budget = _budget(_today_summary(day))
    if budget is not None:
        left = budget - eaten - extra
        line += (tr(f", zostałoby ok. {_num(left)} kcal", f", leaving about {_num(left)} kcal") if left >= 0
                 else tr(f", ok. {_num(-left)} kcal ponad budżet", f", about {_num(-left)} kcal over budget"))
    return line + tr(" (nie zapisuję).", " (not saved).")


def _apply_memory(ops: list[llm.MemoryOp]) -> None:
    for op in ops[:5]:
        text = op.text.strip()
        if not text or op.category not in CATEGORIES:
            continue
        if op.id is not None and _memory_item(op.id):
            db._q("UPDATE memory_items SET category = ?, text = ?, updated_at = ? WHERE id = ?",
                  (op.category, text[:1000], _now(), op.id))
        else:
            _add_memory(op.category, text)


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------


class ImageBody(BaseModel):
    media_type: str
    data_base64: str


class ChatBody(BaseModel):
    text: str = ""
    image: Optional[ImageBody] = None
    date: Optional[str] = None


def _message(row) -> dict:
    meals = db._qa("SELECT * FROM meals WHERE message_id = ? ORDER BY id", (row["id"],))
    return {
        "id": row["id"], "role": row["role"], "text": row["text"], "created_at": row["created_at"],
        "meals": [food.public(m) for m in meals], "model": row["model"], "has_image": bool(row["has_image"]),
    }


def _insert_message(role: str, text: str, model: Optional[str], has_image: bool) -> int:
    return db._q(
        "INSERT INTO chat_messages (role, text, model, has_image, created_at) VALUES (?, ?, ?, ?, ?)",
        (role, text, model, int(has_image), _now()),
    ).lastrowid


def _get_message(message_id: int) -> dict:
    return _message(db._qone("SELECT * FROM chat_messages WHERE id = ?", (message_id,)))


@router.get("/chat")
def chat_list(limit: int = 50) -> dict:
    rows = db._qa("SELECT * FROM chat_messages ORDER BY id DESC LIMIT ?", (max(1, min(limit, 500)),))
    return {"messages": [_message(r) for r in reversed(rows)]}


@router.post("/chat")
def chat_send(body: ChatBody) -> dict:
    text = body.text.strip()
    image = body.image.model_dump() if body.image else None
    if not text and not image:
        raise _fail(400, tr("Napisz wiadomość albo dodaj zdjęcie.", "Write a message or add a photo."))
    if image:
        if image["media_type"] not in IMAGE_TYPES:
            raise _fail(400, tr("Obsługiwane zdjęcia: JPEG, PNG, GIF, WebP.", "Supported photos: JPEG, PNG, GIF, WebP."))
        if len(image["data_base64"]) > MAX_IMAGE_B64:
            raise _fail(400, tr("Zdjęcie jest za duże (limit około 5 MB).", "The photo is too large (limit about 5 MB)."))
        try:
            base64.b64decode(image["data_base64"], validate=True)
        except (binascii.Error, ValueError):
            raise _fail(400, tr("Uszkodzone dane zdjęcia.", "Corrupted photo data."))
    day = body.date or Date.today().isoformat()
    if not food.valid_date(day):
        raise _fail(400, tr("Niepoprawna data.", "Invalid date."))

    with _lock:  # one turn at a time, so a double tap cannot interleave writes
        try:
            output, model, notice = llm.complete(
                _stable_prompt(_memory()), _dynamic_prompt(day), _history(),
                text or tr("Oceń to zdjęcie i zapisz posiłek.", "Assess this photo and log the meal."), image)
        except llm.LLMError as exc:
            raise _fail(exc.status, exc.detail)

        # Nothing is stored until the model answered, so a retry cannot duplicate.
        user_id = _insert_message("user", text, None, bool(image))
        reply_id = _insert_message("assistant", output.reply.strip(), model, False)
        problems, checks = _apply_meals(output, day, reply_id)
        _apply_memory(output.memory)
        extra = [line for line in (_check_line(day, checks), *problems, notice) if line]
        if extra:
            db._q("UPDATE chat_messages SET text = ? WHERE id = ?",
                  ("\n\n".join([output.reply.strip(), *extra]), reply_id))
        return {"message": _get_message(user_id), "reply": _get_message(reply_id)}


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


class SettingsBody(BaseModel):
    provider: Optional[str] = None
    anthropic_model: Optional[str] = None
    deepseek_model: Optional[str] = None
    ollama_model: Optional[str] = None


@router.get("/settings")
def settings_get() -> dict:
    return llm.settings_view()


@router.put("/settings")
def settings_put(body: SettingsBody) -> dict:
    if body.provider is not None and body.provider not in llm.PROVIDERS:
        raise _fail(400, tr("Nieznany dostawca AI.", "Unknown AI provider."))
    if body.provider is not None:
        db.set_config("llm_provider", body.provider)
    for field, key in (("anthropic_model", "claude_model"), ("deepseek_model", "deepseek_model"),
                       ("ollama_model", "ollama_model")):
        value = getattr(body, field)
        if value is not None:
            db.set_config(key, value.strip()[:100])
    return llm.settings_view()
