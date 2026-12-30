"""Deterministic training readiness. Every penalty maps to one human-readable reason."""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Optional

from .. import db
from .i18n import dec, short_date, t, tr

STALE_DAYS = 2
BASELINE_DAYS = 28
BASELINE_MIN_SAMPLES = 7
HARD_LOAD = 100.0
HARD_TRAINING_EFFECT = 3.5
STRENGTH_SPORT = "strength_training"
WALK_SPORTS = ("walking", "hiking", "casual_walking", "speed_walking")
DONE_SHARE = 0.75  # a session shorter than this share of its planned time is not done

TITLES = {
    "go": "Możesz trenować mocno",
    "easy": "Dziś lżej",
    "rest": "Dziś odpuść",
    "unknown": "Brak aktualnych danych",
}


def long_enough(minutes: Optional[float], planned: Optional[float]) -> bool:
    """The 75% rule. An unknown duration or plan is never treated as too short."""
    return not minutes or not planned or minutes >= DONE_SHARE * planned


def required_minutes(planned: float) -> int:
    return math.ceil(DONE_SHARE * planned)


def sport_rank(sport: str) -> int:
    """Display priority: strength, cycling, other cardio, walks."""
    if sport == STRENGTH_SPORT:
        return 0
    if sport in WALK_SPORTS:
        return 3
    return 1 if any(word in sport for word in ("cycling", "biking", "bike", "ride")) else 2


def parse_date(value: Optional[str]) -> date:
    return date.fromisoformat(value) if value else date.today()


def _pl(day: date) -> str:
    return short_date(day, year=True)


def _num(value: float) -> str:
    return dec(f"{value:.1f}".removesuffix(".0"))


def _result(verdict: str, reasons: list[str], data_date: Optional[str],
            score: Optional[int] = None, title: Optional[str] = None) -> dict:
    return {"score": score, "verdict": verdict, "title": title or t(TITLES[verdict]),
            "reasons": reasons, "data_date": data_date}


def _baseline(column: str, before: date) -> Optional[float]:
    # `column` is always one of the literals used in this module.
    rows = db._qa(
        f"SELECT {column} AS v FROM garmin_daily_stats WHERE date >= ? AND date < ? AND {column} > 0",
        ((before - timedelta(days=BASELINE_DAYS)).isoformat(), before.isoformat()),
    )
    if len(rows) < BASELINE_MIN_SAMPLES:
        return None
    return sum(r["v"] for r in rows) / len(rows)


def _activities(first: date, last: date) -> list:
    return db._qa(
        "SELECT substr(start_time_local, 1, 10) AS day, sport, duration_s, training_load, training_effect_aerobic "
        "FROM garmin_activities WHERE substr(start_time_local, 1, 10) BETWEEN ? AND ?",
        (first.isoformat(), last.isoformat()),
    )


def _load_ratio(day: date) -> Optional[float]:
    """Load of the 3 days before `day` relative to the average 3 days of the last 4 weeks."""
    rows = _activities(day - timedelta(days=BASELINE_DAYS), day - timedelta(days=1))
    if not rows or (day - date.fromisoformat(min(r["day"] for r in rows))).days < 14:
        return None
    total = sum(r["training_load"] or 0 for r in rows)
    recent_from = (day - timedelta(days=3)).isoformat()
    recent = sum(r["training_load"] or 0 for r in rows if r["day"] >= recent_from)
    usual = total / BASELINE_DAYS * 3
    return recent / usual if usual > 0 else None


def _trained_today(day: date) -> tuple[bool, list[str]]:
    """What was already done today: whether it counts as the day's training, and what it was."""
    from . import plan  # plan imports this module

    acts = _activities(day, day)
    names = {STRENGTH_SPORT: tr("siłownia", "strength"), "running": tr("bieg", "run"),
             "cycling": tr("rower", "ride")}
    done = [f"{names.get(a['sport'], a['sport'].replace('_', ' '))} {round((a['duration_s'] or 0) / 60)} min"
            for a in sorted(acts, key=lambda a: sport_rank(a["sport"])) if a["sport"] not in WALK_SPORTS]
    logged = bool(db._qone("SELECT 1 FROM gym_sessions WHERE date = ?", (day.isoformat(),)))
    if logged and not any(a["sport"] == STRENGTH_SPORT for a in acts):
        done.insert(0, tr("siłownia", "strength"))
    walked = [a["duration_s"] or 0 for a in acts if a["sport"] in WALK_SPORTS]
    if walked:
        done.append(tr("spacer", "walk") + f" {round(sum(walked) / 60)} min")
    strength = day in plan.strength_days(day, day)  # a too short session does not count
    load = sum(a["training_load"] or 0 for a in acts)
    hard = any((a["training_effect_aerobic"] or 0) >= HARD_TRAINING_EFFECT for a in acts)
    return strength or hard or load >= HARD_LOAD, done


def assess(date_str: Optional[str] = None) -> dict:
    day = parse_date(date_str)
    mode = db.get_config("mode", "normal") if day >= date.today() else "normal"

    row = db._qone(
        "SELECT * FROM garmin_daily_stats WHERE date <= ? AND "
        "(sleep_hours > 0 OR hrv_avg > 0 OR resting_hr > 0) ORDER BY date DESC LIMIT 1",
        (day.isoformat(),),
    )
    data_day = date.fromisoformat(row["date"]) if row else None
    data_date = row["date"] if row else None

    if mode == "sick":
        return _result("rest", [tr("Włączony tryb choroby: bez treningu, wracaj łagodnie po ustąpieniu objawów.",
                                   "Sick mode is on: no training, come back gently once symptoms clear.")],
                       data_date, title=tr("Choroba: odpoczynek", "Sick: rest"))
    if data_day is None:
        return _result("unknown", [tr("Brak danych o śnie, HRV i tętnie spoczynkowym. Zsynchronizuj Garmina.",
                                      "No sleep, HRV or resting heart rate data. Sync Garmin.")], None)
    if (day - data_day).days > STALE_DAYS:
        age = (day - data_day).days
        return _result("unknown", [tr(f"Ostatnie dane z {_pl(data_day)} ({age} dni temu). Zsynchronizuj Garmina.",
                                      f"Latest data from {_pl(data_day)} ({age} days ago). Sync Garmin.")], data_date)

    score = 100
    reasons: list[str] = []
    if data_day != day:
        reasons.append(tr(f"Dane o regeneracji z {_pl(data_day)}.", f"Recovery data from {_pl(data_day)}."))

    sleep, sleep_score = row["sleep_hours"], row["sleep_score"]
    if sleep:
        penalty = 30 if sleep < 6 else 12 if sleep < 7 else 0
        score -= penalty
        reasons.append(tr(f"Sen {_num(sleep)} h", f"Sleep {_num(sleep)} h")
                       + (tr(" (za krótko).", " (too short).") if penalty else "."))
    if sleep_score and sleep_score < 75:
        score -= 15 if sleep_score < 60 else 7
        reasons.append(tr(f"Słaba jakość snu ({sleep_score}/100).", f"Poor sleep quality ({sleep_score}/100)."))

    hrv, hrv_base = row["hrv_avg"], _baseline("hrv_avg", data_day)
    if hrv and hrv_base:
        ratio = hrv / hrv_base
        score -= 30 if ratio < 0.85 else 15 if ratio < 0.92 else 0
        state = tr("poniżej normy", "below your norm") if ratio < 0.92 else tr("w normie", "normal")
        usual = _num(round(hrv_base))
        reasons.append(tr(f"HRV {_num(hrv)} ms, {state} (Twoja średnia {usual} ms).",
                          f"HRV {_num(hrv)} ms, {state} (your average {usual} ms)."))

    rhr, rhr_base = row["resting_hr"], _baseline("resting_hr", data_day)
    if rhr and rhr_base:
        diff = rhr - rhr_base
        score -= 30 if diff >= 7 else 15 if diff >= 4 else 0
        state = tr("podwyższone", "elevated") if diff >= 4 else tr("w normie", "normal")
        reasons.append(tr(f"Tętno spoczynkowe {rhr}, {state} (Twoja średnia {round(rhr_base)}).",
                          f"Resting heart rate {rhr}, {state} (your average {round(rhr_base)})."))

    ratio = _load_ratio(day)
    if ratio and ratio > 1.3:
        score -= 20 if ratio > 1.6 else 10
        reasons.append(tr(f"Obciążenie z 3 dni to {round(ratio * 100)}% Twojej normy.",
                          f"3-day load is {round(ratio * 100)}% of your norm."))

    yesterday = day - timedelta(days=1)
    acts = _activities(yesterday, yesterday)
    strength = any(a["sport"] == STRENGTH_SPORT for a in acts) or bool(
        db._qone("SELECT 1 FROM gym_sessions WHERE date = ?", (yesterday.isoformat(),)))
    hard = any(a["sport"] != STRENGTH_SPORT and (
        (a["training_load"] or 0) >= HARD_LOAD or (a["training_effect_aerobic"] or 0) >= HARD_TRAINING_EFFECT)
        for a in acts)
    base = score  # how recovered one is apart from yesterday's and today's sessions
    if strength:
        score -= 15
        reasons.append(tr("Wczoraj była siłownia: mięśnie jeszcze się regenerują.",
                          "Strength training yesterday: muscles are still recovering."))
    if hard:
        score -= 15
        reasons.append(tr("Wczoraj był mocny trening.", "Hard training yesterday."))

    score = max(0, min(100, score))
    title = None
    if strength:
        score = min(score, 40)  # the day after a strength session is always a rest day
        title = tr("Po siłowni: odpoczynek", "Day after strength: rest")
    if day == date.today():
        trained, done = _trained_today(day)
        if trained:
            score = min(score, 40)  # the day's session is done: nothing more is advised
            title = tr("Na dziś wystarczy", "Enough for today")
            reasons.insert(0, tr("Dziś już: ", "Done today: ") + ", ".join(done) + ".")
    if mode == "travel":
        reasons.append(tr("Tryb delegacji: trenuj tyle, ile pozwalają warunki.",
                          "Travel mode: train as much as conditions allow."))
    elif mode == "break":
        reasons.append(tr("Tryb przerwy: trening tylko, jeśli masz ochotę.", "Break mode: train only if you feel like it."))
    verdict = "go" if score >= 70 else "easy" if score >= 45 else "rest"
    result = _result(verdict, reasons, data_date, score=score, title=title)
    result["next_verdict"] = "go" if base >= 70 else "easy" if base >= 45 else "rest"
    return result
