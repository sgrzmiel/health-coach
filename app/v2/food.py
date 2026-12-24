"""Meal storage and daily intake totals. All arithmetic lives here, never in the LLM."""

from __future__ import annotations

import re
from datetime import date as Date, datetime, timedelta, timezone
from typing import Optional

from .. import db
from .i18n import tr

FIELDS = ("date", "time", "name", "kcal", "protein_g", "carbs_g", "fat_g", "confidence", "origin")
_PUBLIC = ("id", *FIELDS)
CONFIDENCE = ("low", "medium", "high")
ORIGINS = ("chat", "manual", "favorite")
_LIMITS = {"kcal": 6000, "protein_g": 400, "carbs_g": 900, "fat_g": 500}


def valid_date(value: Optional[str]) -> bool:
    try:
        return bool(value) and Date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def clean(data: dict) -> dict:
    """Validate the given meal fields; raise ValueError with a message in the request language."""
    out = {k: v for k, v in data.items() if k in FIELDS}
    if "date" in out and not valid_date(out["date"]):
        raise ValueError(tr("Niepoprawna data.", "Invalid date."))
    if out.get("time") is not None and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", out["time"]):
        raise ValueError(tr("Niepoprawna godzina.", "Invalid time."))
    if "name" in out:
        out["name"] = (out["name"] or "").strip()[:200]
        if not out["name"]:
            raise ValueError(tr("Brak nazwy posiłku.", "Meal name is missing."))
    for key, top in _LIMITS.items():
        if key not in out:
            continue
        if out[key] is None:
            if key in ("kcal", "protein_g"):
                raise ValueError(tr("Kalorie i białko są wymagane.", "Calories and protein are required."))
            continue
        if not 0 <= out[key] <= top:
            raise ValueError(tr("Wartość poza zakresem.", "Value out of range."))
        out[key] = round(float(out[key]), 1)
    if "confidence" in out and out["confidence"] not in CONFIDENCE:
        raise ValueError(tr("Niepoprawna pewność szacunku.", "Invalid estimate confidence."))
    if "origin" in out and out["origin"] not in ORIGINS:
        raise ValueError(tr("Niepoprawne źródło posiłku.", "Invalid meal source."))
    return out


def public(row) -> dict:
    return {k: row[k] for k in _PUBLIC}


def get(meal_id: int) -> Optional[dict]:
    row = db._qone("SELECT * FROM meals WHERE id = ?", (meal_id,))
    return public(row) if row else None


def add(data: dict, message_id: Optional[int] = None) -> dict:
    values = clean({"time": None, "carbs_g": None, "fat_g": None, "confidence": "medium",
                    "origin": "manual", "protein_g": 0, **data})
    for key in ("date", "name", "kcal"):
        if key not in values:
            raise ValueError(tr("Posiłek wymaga daty, nazwy i kalorii.", "A meal needs a date, a name and calories."))
    cols = [*values, "message_id", "created_at"]
    cur = db._q(
        f"INSERT INTO meals ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
        (*values.values(), message_id, datetime.now(timezone.utc).isoformat()),
    )
    return get(cur.lastrowid)


def update(meal_id: int, data: dict, message_id: Optional[int] = None) -> Optional[dict]:
    if not get(meal_id):
        return None
    values = clean(data)
    if message_id is not None:
        values["message_id"] = message_id
    if values:
        sets = ", ".join(f"{k} = ?" for k in values)
        db._q(f"UPDATE meals SET {sets} WHERE id = ?", (*values.values(), meal_id))
    return get(meal_id)


def delete(meal_id: int) -> bool:
    return db._q("DELETE FROM meals WHERE id = ?", (meal_id,)).rowcount > 0


def on_date(day: str) -> list[dict]:
    return [public(r) for r in db._qa("SELECT * FROM meals WHERE date = ? ORDER BY COALESCE(time, ''), id", (day,))]


def totals(meals: list[dict]) -> dict:
    out = {}
    for key in ("kcal", "protein_g", "carbs_g", "fat_g"):
        values = [m[key] for m in meals if m[key] is not None]
        out[key] = round(sum(values), 1) if values else None
    return out


def intake(day: str) -> dict:
    """Contract intake rule: the larger of app meals and Fitatu, never the sum."""
    app_total = totals(on_date(day))
    row = db._qone("SELECT calories, protein_g, carbs_g, fat_g FROM fitatu_diary WHERE date = ?", (day,))
    app_kcal = app_total["kcal"]
    fit_kcal = row["calories"] if row and row["calories"] else None
    if app_kcal is None and fit_kcal is None:
        return {"eaten_kcal": None, "protein_g": None, "source": None}
    if fit_kcal is None or (app_kcal is not None and app_kcal >= fit_kcal):
        return {"eaten_kcal": app_kcal, "protein_g": app_total["protein_g"], "source": "app"}
    return {"eaten_kcal": round(fit_kcal, 1), "protein_g": row["protein_g"], "source": "fitatu"}


def favorites(limit: int = 20) -> list[dict]:
    """Meals logged at least twice, latest values, most frequent first."""
    since = (Date.today() - timedelta(days=180)).isoformat()
    rows = db._qa(
        "SELECT * FROM meals WHERE date >= ? ORDER BY date DESC, id DESC", (since,))
    groups: dict[str, list] = {}
    for row in rows:
        groups.setdefault(row["name"].strip().lower(), []).append(row)
    ranked = sorted((g for g in groups.values() if len(g) >= 2), key=len, reverse=True)[:limit]
    return [{**{k: g[0][k] for k in FIELDS if k != "date"}, "origin": "favorite"} for g in ranked]
