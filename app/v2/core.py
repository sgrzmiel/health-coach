"""v2 core router: today, weight, energy, health, goals, sync."""

from __future__ import annotations

import json
import logging
import threading
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Body, HTTPException

from .. import db, fitatu, withings
from ..garmin import auth as garmin_auth, sync as garmin_sync
from . import GOAL_DEFAULTS
from . import energy as en
from . import push
from .i18n import dec, t, tr

router = APIRouter()
log = logging.getLogger(__name__)

MODES = ("normal", "sick", "travel", "break")


def _today() -> date:
    return date.today()


def _now_hour() -> int:
    return datetime.now().hour


def _day(value: Optional[str]) -> date:
    if not value:
        return _today()
    try:
        return en.parse_date(value)
    except (ValueError, TypeError):
        raise HTTPException(400, tr("Nieprawidłowa data (oczekiwane RRRR-MM-DD)", "Invalid date (expected YYYY-MM-DD)"))


def _r(value: Optional[float], digits: int = 0):
    if value is None:
        return None
    return int(round(value)) if digits == 0 else round(value, digits)


def _avg(values: list[float]) -> Optional[float]:
    return sum(values) / len(values) if values else None


# ---------------------------------------------------------------------------
# Data access
# ---------------------------------------------------------------------------


def _config(key: str) -> str:
    value = db.get_config(key)
    return GOAL_DEFAULTS[key] if value is None else value


def _goals() -> dict:
    def num(key: str) -> float:
        try:
            return float(_config(key))
        except ValueError:
            return float(GOAL_DEFAULTS[key])

    mode = _config("mode")
    return {
        "goal_weight_kg": num("goal_weight_kg"),
        "goal_date": _config("goal_date"),
        "deficit_kcal": int(num("deficit_kcal")),
        "protein_target_g": int(num("protein_target_g")),
        "height_cm": int(num("height_cm")),
        "birth_year": int(num("birth_year")),
        "mode": mode if mode in MODES else "normal",
    }


def _weight_rows(until: date) -> list[dict]:
    """One row per weighed date; a manual entry overrides the scale's value."""
    rows: dict[str, dict] = {}
    for r in db._qa("SELECT * FROM withings_weights WHERE date <= ?", (until.isoformat(),)):
        fat = r["fat_mass_kg"]
        rows[r["date"]] = {
            "date": r["date"],
            "kg": r["weight_kg"],
            "fat_pct": fat / r["weight_kg"] * 100 if fat and r["weight_kg"] else None,
            "muscle_kg": r["muscle_mass_kg"],
        }
    for r in db._qa("SELECT date, kg FROM manual_weights WHERE date <= ?", (until.isoformat(),)):
        rows.setdefault(r["date"], {"date": r["date"], "fat_pct": None, "muscle_kg": None})["kg"] = r["kg"]
    return [rows[k] for k in sorted(rows)]


def _series(rows: list[dict]) -> list[tuple[date, float]]:
    return [(en.parse_date(r["date"]), float(r["kg"])) for r in rows]


def _intake(since: date, until: date) -> dict[date, dict]:
    """Per date the larger of app meals and Fitatu (never the sum)."""
    span = (since.isoformat(), until.isoformat())
    out: dict[date, dict] = {}
    for r in db._qa(
        "SELECT date, calories, protein_g, carbs_g, fat_g FROM fitatu_diary WHERE date BETWEEN ? AND ?", span
    ):
        if r["calories"] and r["calories"] > 0:  # Fitatu stores 0 for days with no log
            out[en.parse_date(r["date"])] = {
                "kcal": r["calories"], "protein_g": r["protein_g"], "carbs_g": r["carbs_g"],
                "fat_g": r["fat_g"], "source": "fitatu",
            }
    for r in db._qa(
        "SELECT date, SUM(kcal) kcal, SUM(protein_g) protein_g, SUM(carbs_g) carbs_g, SUM(fat_g) fat_g "
        "FROM meals WHERE date BETWEEN ? AND ? GROUP BY date",
        span,
    ):
        day = en.parse_date(r["date"])
        if r["kcal"] and (day not in out or r["kcal"] > out[day]["kcal"]):
            out[day] = {**{k: r[k] for k in ("kcal", "protein_g", "carbs_g", "fat_g")}, "source": "app"}
    return out


def _burn_days(until: date) -> list[en.BurnDay]:
    since = until - timedelta(days=en.MAX_HISTORY_AGE_DAYS + 1)
    rows = db._qa(
        "SELECT date, raw_path FROM garmin_daily_stats WHERE date BETWEEN ? AND ? AND raw_path IS NOT NULL",
        (since.isoformat(), until.isoformat()),
    )
    today = _today()
    days = (en.load_burn_day(en.parse_date(r["date"]), db.root() / r["raw_path"], today) for r in rows)
    return [d for d in days if d]


def _burn_as_of(day: date) -> Optional[str]:
    """Local HH:MM of the last watch data behind the day's burn-so-far."""
    row = db._qone("SELECT raw_path FROM garmin_daily_stats WHERE date = ?", (day.isoformat(),))
    try:
        summary = json.loads((db.root() / row["raw_path"]).read_text())["summary"]
        return str(summary["wellnessEndTimeLocal"])[11:16] or None
    except (TypeError, KeyError, ValueError, OSError):
        return None


def _connected(check) -> bool:
    try:
        return bool(check())
    except Exception:
        return False


_SOURCES = {
    "garmin": (
        "SELECT MAX(d) FROM (SELECT MAX(date) d FROM garmin_daily_stats WHERE steps IS NOT NULL "
        "OR sleep_hours IS NOT NULL OR resting_hr IS NOT NULL "
        "UNION ALL SELECT MAX(substr(start_time_local, 1, 10)) FROM garmin_activities)",
        lambda: garmin_auth.tokens_exist(),
    ),
    "withings": ("SELECT MAX(date) FROM withings_weights", lambda: withings.is_connected()),
    "fitatu": ("SELECT MAX(date) FROM fitatu_diary WHERE calories > 0", lambda: fitatu.is_connected()),
}


def _last_date(source: str) -> Optional[str]:
    return db._qone(_SOURCES[source][0])[0]


def _freshness() -> list[dict]:
    out = []
    for source, (_, check) in _SOURCES.items():
        last = _last_date(source)
        out.append({
            "source": source,
            "last_date": last,
            "days_old": max((_today() - en.parse_date(last)).days, 0) if last else None,
            "connected": _connected(check),
        })
    return out


def _readiness(date_str: str) -> dict:
    try:
        from .readiness import assess

        return assess(date_str)
    except Exception:
        log.warning("readiness unavailable", exc_info=True)
        return {"score": None, "verdict": "unknown", "title": tr("Gotowość nieznana", "Readiness unknown"), "reasons": [], "data_date": None}


# ---------------------------------------------------------------------------
# Insight
# ---------------------------------------------------------------------------


def _kg(value: float) -> str:
    return dec(f"{value:.1f}")


def _days_pl(n: int) -> str:
    return tr("1 dzień" if n == 1 else f"{n} dni", "1 day" if n == 1 else f"{n} days")


def _insight(
    *, mode: str, is_today: bool, hour: int, data_age: Optional[int], weight_age: Optional[int],
    weight: Optional[float], rate: Optional[float], remaining: Optional[float],
    protein_left: Optional[float],
) -> dict:
    """First matching rule wins. Calm wording, no shame, no precision we do not have."""

    def card(title: str, body: str, tone: str = "neutral") -> dict:
        return {"title": title, "body": body, "tone": tone}

    if mode == "sick":
        return card(tr("Tryb choroby", "Sick mode"),
                    tr("Dziś bez deficytu i bez mocnych treningów. Sen, płyny i białko. "
                       "Jeśli objawy się nasilają lub nie mijają, skontaktuj się z lekarzem.",
                       "No deficit and no hard training today. Sleep, fluids and protein. "
                       "If symptoms get worse or do not go away, see a doctor."))
    if mode in ("travel", "break"):
        return card(tr("Tryb podróży", "Travel mode") if mode == "travel" else tr("Przerwa", "Break"),
                    tr("Celem jest utrzymanie, nie deficyt. Trochę ruchu i białko w każdym większym posiłku wystarczą.",
                       "The goal is maintenance, not a deficit. Some movement and protein in every main meal is enough."))
    if weight is None and data_age is None:
        return card(tr("Zacznijmy od danych", "Let's start with data"),
                    tr("Zsynchronizuj źródła albo dodaj pierwszy pomiar wagi.",
                       "Sync your sources or add a first weigh-in."))
    if is_today and data_age is not None and data_age > 7:
        last = (tr(f" Ostatni trend wagi to {_kg(weight)} kg.", f" Your last weight trend is {_kg(weight)} kg.")
                if weight is not None else "")
        return card(tr(f"Dane sprzed {_days_pl(data_age)}", f"Data is {_days_pl(data_age)} old"),
                    tr(f"Zsynchronizuj źródła i zważ się rano, żeby obraz był aktualny.{last} "
                       "Przerwa to nic złego, wracamy od dziś.",
                       f"Sync your sources and weigh yourself in the morning to get a current picture.{last} "
                       "A gap is fine, we pick up from today."))
    if is_today and weight_age is not None and weight_age > 7:
        return card(tr("Czas na pomiar wagi", "Time to weigh in"),
                    tr(f"Ostatni był {_days_pl(weight_age)} temu. Poranne ważenie przywróci wiarygodny trend.",
                       f"The last one was {_days_pl(weight_age)} ago. A morning weigh-in will restore a reliable trend."))
    if is_today and remaining is not None and remaining < -200:
        return card(tr("Dziś powyżej budżetu", "Over budget today"),
                    tr("Jeden dzień nie zmienia trendu. Jutro po prostu wróć do zwykłego rytmu, bez odrabiania.",
                       "One day does not change the trend. Just return to your usual rhythm tomorrow, "
                       "without making up for it."))
    if is_today and hour >= 17 and protein_left is not None and protein_left >= 35:
        grams = int(round(protein_left / 5) * 5)
        return card(tr("Domknij białko", "Close the protein gap"),
                    tr(f"Brakuje ok. {grams} g. Skyr, serek wiejski albo chude mięso na kolację.",
                       f"About {grams} g to go. Skyr, cottage cheese or lean meat for dinner."))
    if rate is not None:
        if rate < -1.0:
            return card(tr("Tempo jest szybkie", "The pace is fast"),
                        tr("Waga spada ponad 1 kg tygodniowo. Jeśli to nie tylko woda, dołóż trochę jedzenia, "
                           "żeby chronić mięśnie i regenerację.",
                           "Weight is dropping by more than 1 kg a week. If it is not just water, eat a bit more "
                           "to protect muscle and recovery."), "warn")
        if rate <= -0.1:
            return card(tr("Trend idzie w dół", "The trend is going down"),
                        tr(f"Ok. {_kg(-rate)} kg tygodniowo w ostatnich tygodniach. Trzymaj obecny rytm.",
                           f"About {_kg(-rate)} kg a week over recent weeks. Keep the current rhythm."), "good")
        if rate < 0.15:
            return card(tr("Waga stoi", "Weight is flat"),
                        tr("Trend jest płaski. Krótkie wahania to zwykle woda i sól; jeśli to potrwa dłużej, "
                           "sprawdź, czy dziennik jedzenia jest kompletny.",
                           "The trend is flat. Short swings are usually water and salt; if it lasts longer, "
                           "check that the food log is complete."))
        return card(tr("Trend lekko w górę", "Trend slightly up"),
                    tr("Bez paniki. Kilka dni z kompletnym dziennikiem i codzienny ruch pokażą, co się dzieje.",
                       "No panic. A few days of complete logging and daily movement will show what is going on."))
    return card(tr("Zbieramy dane", "Collecting data"),
                tr("Kilka porannych pomiarów w ciągu dwóch tygodni i pokażę wiarygodne tempo.",
                   "A few morning weigh-ins over two weeks and I will show a reliable pace."))


# ---------------------------------------------------------------------------
# Today
# ---------------------------------------------------------------------------


@router.get("/today")
def get_today(date: Optional[str] = None) -> dict:  # noqa: A002 - name fixed by the API contract
    day = _day(date)
    today = _today()
    goals = _goals()
    mode = goals["mode"]

    points = _series(_weight_rows(day))
    trend = en.ewma(points)
    trend_kg = trend[-1] if trend else None
    weight_age = (day - points[-1][0]).days if points else None
    rate = en.weekly_rate(points)
    goal_kg = goals["goal_weight_kg"]
    # A projection from old weigh-ins would pretend nothing changed since.
    live_rate = rate if weight_age is not None and weight_age <= 10 else None
    eta = en.eta_date(day, trend_kg, goal_kg, live_rate) if trend_kg is not None else None

    eaten = _intake(day, day).get(day)
    burn_days = _burn_days(day)
    pred = en.predict_burn(day, burn_days)
    partial = next((d for d in burn_days if d.day == day and not d.full), None)
    override = db._qone("SELECT kcal FROM burn_overrides WHERE date = ?", (day.isoformat(),))
    override_kcal = override["kcal"] if override else None

    if override_kcal is not None:
        burn = low = high = override_kcal
    elif pred:
        burn, low, high = pred.kcal, pred.low, pred.high
    else:
        burn = low = high = None
    budget = None
    if burn is not None:
        budget = burn - goals["deficit_kcal"] if mode == "normal" else burn

    eaten_kcal = eaten["kcal"] if eaten else None
    remaining = budget - eaten_kcal if budget is not None and eaten_kcal is not None else None
    protein = eaten["protein_g"] if eaten else None
    target = goals["protein_target_g"]
    protein_left = max(target - protein, 0) if protein is not None else None

    stats = db._qone("SELECT * FROM garmin_daily_stats WHERE date = ?", (day.isoformat(),))
    stat = dict(stats) if stats else {}

    freshness = _freshness()
    dates = [f["last_date"] for f in freshness if f["last_date"]]
    if points:
        dates.append(points[-1][0].isoformat())
    data_age = (today - en.parse_date(max(dates))).days if dates else None

    if not any(stat.get(k) for k in ("sleep_hours", "hrv_avg", "resting_hr")):
        row = db._qone(
            "SELECT * FROM garmin_daily_stats WHERE date <= ? AND sleep_hours IS NOT NULL "
            "ORDER BY date DESC LIMIT 1", (day.isoformat(),))
        if row:
            stat = dict(row)
    return {
        "date": day.isoformat(),
        "mode": mode,
        "weight": {
            "latest_kg": _r(points[-1][1], 1) if points else None,
            "latest_date": points[-1][0].isoformat() if points else None,
            "trend_kg": _r(trend_kg, 1),
            "change_7d_kg": _r(en.trend_change(points, trend, 7), 1),
            "change_30d_kg": _r(en.trend_change(points, trend, 30), 1),
        },
        "goal": {
            "weight_kg": goal_kg,
            "date": goals["goal_date"] or None,
            "remaining_kg": _r(trend_kg - goal_kg, 1) if trend_kg is not None else None,
            "eta_date": eta.isoformat() if eta else None,
            "pace_kg_per_week": _r(live_rate, 2),
        },
        "energy": {
            "eaten_kcal": _r(eaten_kcal),
            "source": eaten["source"] if eaten else None,
            "protein_g": _r(protein),
            "carbs_g": _r(eaten["carbs_g"]) if eaten else None,
            "fat_g": _r(eaten["fat_g"]) if eaten else None,
            "predicted_burn_kcal": _r(burn),
            "burn_low": _r(low),
            "burn_high": _r(high),
            "burn_so_far_kcal": _r(pred.so_far) if pred else None,
            "burn_override_kcal": _r(override_kcal),
            "burn_resting_kcal": _r(en.resting_forecast(partial)) if partial else None,
            "burn_as_of": _burn_as_of(day) if pred and pred.so_far is not None else None,
            "budget_kcal": _r(budget),
            "remaining_kcal": _r(remaining),
            "protein_target_g": target,
            "protein_remaining_g": _r(protein_left),
        },
        "readiness": _readiness(day.isoformat()),
        "daily": {
            "date": stat.get("date"),
            "steps": stat.get("steps"),
            "sleep_hours": stat.get("sleep_hours"),
            "sleep_score": stat.get("sleep_score"),
            "hrv": stat.get("hrv_avg"),
            "resting_hr": stat.get("resting_hr"),
            # Garmin reports negative stress when there is no measurement.
            "stress": stat.get("stress_avg") if (stat.get("stress_avg") or 0) >= 0 else None,
            "body_battery": stat.get("body_battery_max"),
        },
        "insight": _insight(
            mode=mode, is_today=day == today, hour=_now_hour(), data_age=data_age,
            weight_age=weight_age, weight=trend_kg, rate=live_rate,
            remaining=remaining, protein_left=protein_left,
        ),
        "freshness": freshness,
    }


REFRESH_AFTER = timedelta(minutes=15)


@router.post("/today/refresh")
def post_today_refresh() -> dict:
    """Re-read only today's watch data, so burn and steps are current when the app is opened."""
    today = _today()
    row = db._qone("SELECT raw_path FROM garmin_daily_stats WHERE date = ?", (today.isoformat(),))
    try:
        fetched = datetime.fromtimestamp((db.root() / row["raw_path"]).stat().st_mtime)
        if datetime.now() - fetched < REFRESH_AFTER:
            return {"refreshed": False}
    except (TypeError, OSError):
        pass  # nothing stored for today yet
    if not _connected(_SOURCES["garmin"][1]) or not _sync_lock.acquire(blocking=False):
        return {"refreshed": False}
    try:
        return {"refreshed": garmin_sync._persist_daily(today, garmin_auth.resume_client())}
    except Exception as exc:  # the stored values stay; the scheduled sync will retry
        log.warning("today refresh failed: %s", type(exc).__name__)
        return {"refreshed": False}
    finally:
        _sync_lock.release()


@router.put("/today/burn")
def put_burn(payload: dict = Body(...)) -> dict:
    day = _day(payload.get("date")).isoformat()
    kcal = payload.get("kcal")
    if kcal is None:
        db._q("DELETE FROM burn_overrides WHERE date = ?", (day,))
    else:
        kcal = _number(kcal, 800, 8000, tr("Spalanie musi być w zakresie 800–8000 kcal", "Burn must be between 800 and 8000 kcal"))
        db._q("INSERT OR REPLACE INTO burn_overrides (date, kcal) VALUES (?, ?)", (day, kcal))
    return {"date": day, "kcal": kcal}


# ---------------------------------------------------------------------------
# Weight and energy history
# ---------------------------------------------------------------------------


def _number(value, lo: float, hi: float, message: str) -> float:
    if isinstance(value, bool):
        raise HTTPException(400, message)
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise HTTPException(400, message)
    if not lo <= number <= hi:  # also rejects NaN
        raise HTTPException(400, message)
    return number


@router.post("/weight")
def post_weight(payload: dict = Body(...)) -> dict:
    if not payload.get("date"):
        raise HTTPException(400, tr("Podaj datę pomiaru", "Provide the measurement date"))
    day = _day(payload["date"])
    if day > _today():
        raise HTTPException(400, tr("Data pomiaru nie może być z przyszłości", "The measurement date cannot be in the future"))
    kg = _number(payload.get("kg"), 30, 250, tr("Waga musi być w zakresie 30–250 kg", "Weight must be between 30 and 250 kg"))
    db._q("INSERT OR REPLACE INTO manual_weights (date, kg) VALUES (?, ?)", (day.isoformat(), kg))
    return {"date": day.isoformat(), "kg": kg, "garmin": push.push_weight(day.isoformat(), kg)}


@router.get("/weight")
def get_weight(days: int = 180) -> dict:
    """History window ends at the last weigh-in, so stale data still draws a chart."""
    days = max(1, min(days, 3660))
    rows = _weight_rows(_today())
    points = _series(rows)
    stats = dict.fromkeys(
        ("min_kg", "max_kg", "change_kg", "rate_kg_per_week", "bmi", "tdee_kcal", "avg_intake_kcal")
    )
    if not points:
        return {"points": [], "stats": stats}

    end = points[-1][0]
    start = end - timedelta(days=days - 1)
    trend = en.ewma(points)  # over all history, so the window has no warm-up artefact
    window = [(r, p, t) for r, p, t in zip(rows, points, trend) if p[0] >= start]

    intake = {d: v["kcal"] for d, v in _intake(start, end).items()}
    complete = [v for v in intake.values() if v >= en.MIN_COMPLETE_INTAKE]
    burns = [d.total for d in _burn_days(end) if d.full and (end - d.day).days < 28]
    calibrated = en.calibrate_tdee(points, {d: v["kcal"] for d, v in _intake(end - timedelta(days=27), end).items()},
                                   _avg(burns))
    height_m = _goals()["height_cm"] / 100
    raw = [p[1] for _, p, _ in window]
    stats.update(
        min_kg=_r(min(raw), 1),
        max_kg=_r(max(raw), 1),
        change_kg=_r(window[-1][2] - window[0][2], 1) if len(window) > 1 else None,
        rate_kg_per_week=_r(en.weekly_rate(points), 2),
        bmi=_r(trend[-1] / height_m ** 2, 1),
        # Rounded to 50: the method is not more precise than that.
        tdee_kcal=int(round(calibrated[0] / 50) * 50) if calibrated else None,
        avg_intake_kcal=_r(_avg(complete)),
    )
    return {
        "points": [
            {"date": r["date"], "kg": _r(r["kg"], 2), "trend_kg": _r(t, 2),
             "fat_pct": _r(r["fat_pct"], 1), "muscle_kg": _r(r["muscle_kg"], 1)}
            for r, _, t in window
        ],
        "stats": stats,
    }


@router.get("/energy")
def get_energy(days: int = 30) -> dict:
    days = max(1, min(days, 366))
    today = _today()
    burns = {d.day: d.total for d in _burn_days(today) if d.full}
    all_intake = _intake(today - timedelta(days=366 + en.MAX_HISTORY_AGE_DAYS), today)
    known = [*burns, *all_intake]
    if not known:
        return {"days": [], "avg_deficit": None, "avg_protein_g": None}

    end = max(known)
    out, deficits, proteins = [], [], []
    for offset in range(days - 1, -1, -1):
        day = end - timedelta(days=offset)
        food = all_intake.get(day)
        eaten = food["kcal"] if food else None
        burn = burns.get(day)
        complete = eaten is not None and eaten >= en.MIN_COMPLETE_INTAKE
        deficit = burn - eaten if complete and burn is not None and day < today else None
        if deficit is not None:
            deficits.append(deficit)
        protein = food["protein_g"] if food else None
        if complete and day < today and protein is not None:
            proteins.append(protein)
        out.append({"date": day.isoformat(), "eaten": _r(eaten), "burn": _r(burn), "deficit": _r(deficit),
                    "protein_g": _r(protein), "complete": complete})
    return {"days": out, "avg_deficit": _r(_avg(deficits)), "avg_protein_g": _r(_avg(proteins))}


# ---------------------------------------------------------------------------
# Health metrics
# ---------------------------------------------------------------------------


def _metric_status(key: str, avg7: Optional[float], base: Optional[float]) -> tuple[str, str]:
    if avg7 is None:
        return "neutral", tr("Za mało danych z ostatniego tygodnia, żeby ocenić.",
                             "Not enough data from the last week to judge.")

    def good_or_neutral(good: bool, good_text: tuple[str, str], other: tuple[str, str]) -> tuple[str, str]:
        return ("good", tr(*good_text)) if good else ("neutral", tr(*other))

    if key == "sleep_hours":
        if avg7 < 6.5:
            return "warn", tr("Średnio poniżej 6,5 h. Sen wpływa na głód i regenerację.",
                              "Below 6.5 h on average. Sleep affects hunger and recovery.")
        return good_or_neutral(avg7 >= 7, ("Sen na dobrym poziomie.", "Sleep is at a good level."),
                               ("Blisko celu 7 h.", "Close to the 7 h goal."))
    if key == "sleep_score":
        if avg7 < 60:
            return "warn", tr("Jakość snu ostatnio słabsza.", "Sleep quality has been weaker lately.")
        return good_or_neutral(avg7 >= 75, ("Dobra jakość snu.", "Good sleep quality."),
                               ("Sen przeciętnej jakości.", "Average sleep quality."))
    if key == "steps":
        if avg7 < 5000:
            return "warn", tr("Mało ruchu w ciągu dnia. Krótki spacer robi różnicę.",
                              "Little movement during the day. A short walk makes a difference.")
        return good_or_neutral(avg7 >= 8000, ("Solidna codzienna porcja ruchu.", "A solid daily dose of movement."),
                               ("Umiarkowana aktywność.", "Moderate activity."))
    if base is None:
        return "neutral", tr("Zbieramy punkt odniesienia.", "Building your baseline.")
    if key == "hrv":
        if avg7 < base * 0.92:
            return "warn", tr("HRV poniżej Twojej normy. Możliwe zmęczenie, stres lub infekcja.",
                              "HRV below your norm. Possibly fatigue, stress or an infection.")
        return good_or_neutral(avg7 >= base * 0.98, ("HRV w normie lub powyżej.", "HRV at or above your norm."),
                               ("HRV lekko poniżej normy.", "HRV slightly below your norm."))
    if key == "resting_hr":
        if avg7 > base + 4:
            return "warn", tr("Tętno spoczynkowe wyższe niż zwykle. Daj sobie lżejsze dni.",
                              "Resting heart rate higher than usual. Take some easier days.")
        return good_or_neutral(avg7 <= base + 1,
                               ("Tętno spoczynkowe w Twojej normie.", "Resting heart rate within your norm."),
                               ("Lekko podwyższone.", "Slightly elevated."))
    if key == "stress":
        if avg7 > base + 7:
            return "warn", tr("Stres wyższy niż zwykle.", "Stress higher than usual.")
        return good_or_neutral(avg7 <= base + 1,
                               ("Stres w Twojej normie lub niżej.", "Stress at or below your norm."),
                               ("Stres lekko wyższy.", "Stress slightly higher."))
    if key == "vo2max":
        if abs(avg7 - base) > 4:  # physiology does not move this fast
            return "neutral", tr("Duży skok to raczej zmiana sposobu pomiaru niż formy.",
                                 "A big jump is more likely a change in measurement than in fitness.")
        if avg7 >= base + 0.5:
            return "good", tr("Wydolność rośnie.", "Fitness is improving.")
        return "neutral", (tr("Wydolność bez większych zmian.", "Fitness largely unchanged.") if avg7 > base - 1.5
                           else tr("Lekki spadek wydolności.", "A slight drop in fitness."))
    return "neutral", ""


_METRICS = [
    ("sleep_hours", "Sen", "h", "sleep_hours", 1),
    ("sleep_score", "Jakość snu", "pkt", "sleep_score", 0),
    ("hrv", "HRV", "ms", "hrv_avg", 0),
    ("resting_hr", "Tętno spoczynkowe", "bpm", "resting_hr", 0),
    ("stress", "Stres", "pkt", "stress_avg", 0),
    ("steps", "Kroki", "", "steps", 0),
    ("vo2max", "VO2max", "ml/kg/min", None, 1),
]


@router.get("/health")
def get_health(days: int = 90) -> dict:
    """Each metric's windows end at its own last date with data, not at today."""
    days = max(7, min(days, 730))
    today = _today()
    rows = db._qa("SELECT * FROM garmin_daily_stats WHERE date <= ? ORDER BY date", (today.isoformat(),))
    # A day fetched before it ended has only part of its steps.
    partial = {d.day for d in _burn_days(today) if not d.full}
    vo2 = db._qa(
        "SELECT substr(start_time_local, 1, 10) d, MAX(vo2max) v FROM garmin_activities "
        "WHERE vo2max > 0 GROUP BY d ORDER BY d"
    )

    metrics = []
    for key, label, unit, column, digits in _METRICS:
        if column:
            values = {
                en.parse_date(r["date"]): float(r[column])
                for r in rows
                if r[column] is not None and r[column] >= 0 and not (key == "steps" and r[column] == 0)
            }
        else:
            values = {en.parse_date(r["d"]): float(r["v"]) for r in vo2 if r["d"] <= today.isoformat()}
        if key == "steps":
            values = {d: v for d, v in values.items() if d not in partial and d < today}

        latest = latest_date = avg7 = base = None
        points = []
        if values:
            latest_date = max(values)
            latest = values[latest_date]

            def window(n: int, minimum: int) -> Optional[float]:
                got = [v for d, v in values.items() if (latest_date - d).days < n]
                return _avg(got) if len(got) >= minimum else None

            # VO2max is measured only on some activities, so fewer points are enough.
            avg7 = window(7, 1 if key == "vo2max" else 3)
            base = window(28, 2 if key == "vo2max" else 10)
            start = latest_date - timedelta(days=days - 1)
            if key == "vo2max":
                span = sorted(d for d in values if d >= start)
            else:
                first = max(start, min(values))
                span = [first + timedelta(days=i) for i in range((latest_date - first).days + 1)]
            points = [{"date": d.isoformat(), "value": _r(values.get(d), digits)} for d in span]

        status, note = _metric_status(key, avg7, base)
        metrics.append({
            "key": key, "label": t(label), "unit": t(unit),
            "latest": _r(latest, digits),
            "latest_date": latest_date.isoformat() if latest_date else None,
            "avg_7d": _r(avg7, digits),
            "baseline_28d": _r(base, digits),
            "status": status, "note": note, "points": points,
        })
    return {"metrics": metrics}


# ---------------------------------------------------------------------------
# Goals
# ---------------------------------------------------------------------------

_GOAL_NUMBERS = {
    "goal_weight_kg": (40, 200, ("Cel wagowy musi być w zakresie 40–200 kg", "Weight goal must be between 40 and 200 kg")),
    "deficit_kcal": (0, 1000, ("Deficyt musi być w zakresie 0–1000 kcal", "Deficit must be between 0 and 1000 kcal")),
    "protein_target_g": (40, 300, ("Cel białka musi być w zakresie 40–300 g", "Protein goal must be between 40 and 300 g")),
    "height_cm": (120, 230, ("Wzrost musi być w zakresie 120–230 cm", "Height must be between 120 and 230 cm")),
    "birth_year": (1920, 2020, ("Rok urodzenia musi być w zakresie 1920–2020", "Birth year must be between 1920 and 2020")),
}


@router.get("/goals")
def get_goals() -> dict:
    return _goals()


@router.put("/goals")
def put_goals(payload: dict = Body(...)) -> dict:
    updates: dict[str, str] = {}
    for key, value in payload.items():
        if key in _GOAL_NUMBERS:
            lo, hi, messages = _GOAL_NUMBERS[key]
            number = _number(value, lo, hi, tr(*messages))
            updates[key] = f"{number:g}" if key == "goal_weight_kg" else str(int(round(number)))
        elif key == "goal_date":
            updates[key] = _day(value).isoformat() if value else ""
        elif key == "mode":
            if value not in MODES:
                raise HTTPException(400, tr("Nieznany tryb", "Unknown mode"))
            updates[key] = value
        else:
            raise HTTPException(400, tr(f"Nieznane pole: {key}", f"Unknown field: {key}"))
    for key, value in updates.items():  # written only after everything validated
        db.set_config(key, value)
    return _goals()


# ---------------------------------------------------------------------------
# Sync
# ---------------------------------------------------------------------------


def _sync_days(source: str) -> int:
    last = _last_date(source)
    if not last:
        return 90
    return min(90, 14 + max((_today() - en.parse_date(last)).days, 0))


def _run_garmin(days: int) -> tuple[bool, str]:
    result = garmin_sync.sync_all(days=days)
    got = (result.get("daily") or {}).get("days", 0)
    if not got:
        return False, tr("Nie udało się pobrać danych dziennych", "Could not fetch daily data")
    inserted = (result.get('activities') or {}).get('inserted', 0)
    return True, tr(f"Pobrano {got} dni i {inserted} aktywności", f"Fetched {got} days and {inserted} activities")


def _run_withings(days: int) -> tuple[bool, str]:
    result = withings.sync_measurements(days=days)
    try:
        from . import labs
        labs.sync_withings_bp(days=days)
    except Exception as exc:  # blood pressure is optional; weight already synced
        log.warning("blood pressure sync failed: %s", type(exc).__name__)
    weighed = result.get('inserted_days', 0)
    return True, tr(f"Dni z pomiarem wagi: {weighed}", f"Days with a weigh-in: {weighed}")


def _run_fitatu(days: int) -> tuple[bool, str]:
    result = fitatu.sync_diary(days=days)
    got, errors = result.get("synced_days", 0), result.get("errors", 0)
    if not got:
        return False, tr("Nie udało się pobrać dziennika", "Could not fetch the food log")
    suffix = tr(f", błędy: {errors}", f", errors: {errors}") if errors else ""
    return not errors, tr(f"Zsynchronizowane dni: {got}{suffix}", f"Synced days: {got}{suffix}")


_sync_lock = threading.Lock()  # manual and scheduled sync must not overlap (token refresh)


@router.post("/sync")
def post_sync() -> dict:
    with _sync_lock:
        result = _sync_all_sources()
    from . import reviews
    reviews.trigger()  # in the background: an assessment must not slow the sync down
    return result


def _sync_all_sources() -> dict:
    runners = {"garmin": _run_garmin, "withings": _run_withings, "fitatu": _run_fitatu}
    results = []
    for source, run in runners.items():
        if not _connected(_SOURCES[source][1]):
            results.append({"source": source, "ok": False, "message": tr("Źródło nie jest połączone", "Source is not connected")})
            continue
        try:
            ok, message = run(_sync_days(source))
        except Exception as exc:  # one failing source must not stop the others
            # Exception text can carry tokens or response bodies: log the type only.
            log.warning("sync %s failed: %s", source, type(exc).__name__)
            ok, message = False, tr("Synchronizacja nieudana. Sprawdź połączenie lub zaloguj źródło ponownie.",
                                    "Sync failed. Check the connection or sign in to the source again.")
        results.append({"source": source, "ok": ok, "message": message})
    return {"results": results}


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

# API field -> app_config key (defaults and availability live in llm.py)
