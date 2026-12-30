"""Stored LLM assessment of each finished workout.

Generated once, when the workout first arrives; regenerated only when the user asks.
Walks are not assessed. Strength is one workout per day, whichever way it was recorded.
"""

from __future__ import annotations

import contextvars
import json
import logging
import threading
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import db, profiles
from . import i18n, llm, plan, readiness
from .i18n import t, tr

router = APIRouter()
log = logging.getLogger(__name__)

AUTO_DAYS = 2  # only today and yesterday are assessed on their own, never the backlog
_lock = threading.Lock()

SYSTEM = """Jesteś trenerem siłowym i kolarskim. Oceniasz jeden zakończony trening na podstawie danych.
Pisz krótko i konkretnie, do 120 słów, bez nagłówków i bez markdown:
1) co poszło dobrze, 2) co poprawić, 3) cel na następny taki trening z liczbami (mikroprogresja:
jedno powtórzenie więcej albo najmniejszy skok ciężaru; w cardio kilka minut więcej w tej samej strefie).
Zasady: trening musi iść do przodu; dzień po siłowni jest dniem odpoczynku, nigdy nie proponuj wtedy treningu.
Nie zmyślaj: jeśli czegoś nie ma w danych, pomiń to. Nie stawiaj diagnoz.
Całą ocenę wpisz w pole `reply`; `meals` i `memory` zostaw puste, `intent` ustaw na "other"."""


def usable() -> bool:
    """Whether a model is set up: never fall back to a local Ollama nobody configured."""
    provider = llm.configured_provider()
    if provider == "ollama":
        return True
    name = "DEEPSEEK_API_KEY" if provider == "deepseek" else "ANTHROPIC_API_KEY"
    return bool(profiles.key(name))


def _sport_title(sport: str) -> str:
    if sport == readiness.STRENGTH_SPORT:
        return tr("Siłownia", "Strength")
    if "cycling" in sport or "biking" in sport:
        return tr("Rower", "Ride")
    return tr("Bieg", "Run") if "running" in sport else sport.replace("_", " ").capitalize()


def workouts(days: int = 14) -> list[dict]:
    """Finished workouts, newest first: {key, date, sport, title, minutes, rows}."""
    since = (date.today() - timedelta(days=max(1, min(days, 365)) - 1)).isoformat()
    out: dict[str, dict] = {}

    def slot(key: str, day: str, sport: str) -> dict:
        return out.setdefault(key, {"key": key, "date": day, "sport": sport, "minutes": 0, "rows": []})

    for r in db._qa("SELECT * FROM garmin_activities WHERE substr(start_time_local, 1, 10) >= ? "
                    "ORDER BY start_time_local", (since,)):
        sport, day, minutes = r["sport"], r["start_time_local"][:10], (r["duration_s"] or 0) / 60
        strength = sport == readiness.STRENGTH_SPORT
        if sport in readiness.WALK_SPORTS or (not strength and minutes < plan.COUNTED_MIN):
            continue
        item = slot(f"strength:{day}" if strength else f"activity:{r['activity_id']}", day, sport)
        item["minutes"] += minutes
        item["rows"].append(dict(r))
    for r in db._qa("SELECT date, SUM(duration_min) AS m FROM gym_sessions WHERE date >= ? GROUP BY date", (since,)):
        item = slot(f"strength:{r['date']}", r["date"], readiness.STRENGTH_SPORT)
        item["minutes"] = max(item["minutes"], r["m"] or 0)
    for item in out.values():
        item["title"] = _sport_title(item["sport"])
        item["minutes"] = round(item["minutes"])
    return sorted(out.values(), key=lambda i: (i["date"], -readiness.sport_rank(i["sport"])), reverse=True)


def _context(item: dict) -> str:
    fields = ("duration_s", "distance_m", "avg_hr", "max_hr", "training_load", "training_effect_aerobic",
              "training_effect_anaerobic", "hr_zones_json", "exercise_sets_json", "hr_drift_pct")

    def slim(row: dict) -> dict:
        return {"date": row["start_time_local"][:10], **{k: row.get(k) for k in fields if row.get(k) is not None}}

    data: dict = {"trening": {"data": item["date"], "rodzaj": item["title"], "minuty": item["minutes"],
                              "zapis_z_zegarka": [slim(r) for r in item["rows"]]}}
    previous = db._qa("SELECT * FROM garmin_activities WHERE sport = ? AND substr(start_time_local, 1, 10) < ? "
                      "ORDER BY start_time_local DESC LIMIT 3", (item["sport"], item["date"]))
    data["poprzednie_tego_rodzaju"] = [slim(dict(r)) for r in previous]
    if item["sport"] == readiness.STRENGTH_SPORT:
        data["serie_z_dziennika"] = [dict(r) for r in db._qa(
            "SELECT s.date, s.rpe AS rpe_sesji, s.notes, g.exercise, g.set_idx, g.reps, g.weight_kg FROM gym_sets g "
            "JOIN gym_sessions s ON s.id = g.session_id WHERE s.date IN "
            "(SELECT DISTINCT date FROM gym_sessions WHERE date <= ? ORDER BY date DESC LIMIT 3) "
            "ORDER BY s.date DESC, g.id", (item["date"],))]
        from . import training  # training imports this module
        data["cele_na_nastepny_raz"] = training.get_next_workout(focus="full")["exercises"]
    night = db._qone("SELECT sleep_hours, sleep_score, hrv_avg, resting_hr FROM garmin_daily_stats WHERE date = ?",
                     (item["date"],))
    data["noc_przed"] = dict(night) if night else None
    return json.dumps(data, ensure_ascii=False, default=str)


def _system() -> str:
    from . import coach

    parts = [SYSTEM]
    path = coach._profile_path()
    if path.exists():
        parts.append("## Profil (może być nieaktualny)\n" + path.read_text(encoding="utf-8"))
    memory = coach._memory()
    if memory:
        parts.append("## Pamięć\n" + "\n".join(f"- ({m['category']}) {m['text']}" for m in memory))
    if i18n.is_en():
        parts.append("Write `reply` in English.")
    return "\n\n".join(parts)


def stored(key: str) -> Optional[dict]:
    row = db._qone("SELECT text, model, created_at FROM workout_reviews WHERE key = ?", (key,))
    return dict(row) if row else None


def generate(item: dict) -> dict:
    output, model, _ = llm.complete(_system(), "", [], _context(item))
    text = output.reply.strip()
    if not text:
        raise llm.LLMError(tr("Model zwrócił pustą odpowiedź.", "The model returned an empty response."))
    db._q("INSERT OR REPLACE INTO workout_reviews (key, date, sport, text, model, created_at) VALUES (?, ?, ?, ?, ?, ?)",
          (item["key"], item["date"], item["sport"], text, model, datetime.now(timezone.utc).isoformat()))
    return stored(item["key"])


def auto() -> None:
    """Assess recent workouts that have no assessment yet. Existing ones are never touched."""
    if not usable():
        return
    with _lock:
        for item in workouts(AUTO_DAYS):
            if stored(item["key"]):
                continue
            try:
                generate(item)
            except Exception as exc:  # the next sync tries again
                log.warning("workout review failed: %s", type(exc).__name__)


def trigger() -> None:
    """Run `auto` in the background, keeping the current profile and language."""
    if usable():
        context = contextvars.copy_context()
        threading.Thread(target=context.run, args=(auto,), daemon=True).start()


def _view(item: dict) -> dict:
    review = stored(item["key"]) or {}
    return {**{k: item[k] for k in ("key", "date", "sport", "title", "minutes")},
            "text": review.get("text"), "created_at": review.get("created_at")}


@router.get("/reviews")
def list_reviews(days: int = 14) -> dict:
    return {"items": [_view(i) for i in workouts(days)]}


class ReviewIn(BaseModel):
    key: str


@router.post("/reviews")
def refresh_review(body: ReviewIn) -> dict:
    item = next((i for i in workouts(365) if i["key"] == body.key), None)
    if item is None:
        raise HTTPException(404, tr("Nie znaleziono treningu", "Workout not found"))
    if not usable():
        raise HTTPException(503, tr("Dodaj klucz modelu w Ustawieniach.", "Add a model key in Settings."))
    try:
        with _lock:
            generate(item)
    except llm.LLMError as exc:
        raise HTTPException(exc.status, exc.detail)
    return _view(item)
