"""Recovery, strain, sleep need, health monitor, journal and weekly report.

Own, deliberately simple scoring against the person's own 28-day baselines. Every score
lists its parts; missing data stays null. These are training heuristics, not diagnostics.
"""

from __future__ import annotations

import json
import math
import statistics
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from .. import db
from . import core, energy, readiness, sleep
from .i18n import dec, short_date, t, tr

router = APIRouter()

BASELINE_DAYS = 28
MIN_SAMPLES = 7
STALE_DAYS = 2

# Recovery: a value equal to the personal baseline scores 70; each standard deviation is 20 points.
AT_BASELINE = 70.0
PER_SD = 20.0
GREEN, YELLOW = 67, 34
WEIGHTS = {"hrv": 0.45, "resting_hr": 0.20, "sleep": 0.25, "respiration": 0.10}
# Smallest spread assumed for a baseline, so a very steady month does not turn noise into alarms.
SD_FLOOR = {"hrv": 0.07, "resting_hr": 2.0, "respiration": 0.7, "spo2": 1.0, "skin_temp": 0.25, "stress": 6.0}
RANGE_SD = 1.5

# Strain: load points, then a logarithmic 0-21 scale (FULL_POINTS and above = 21).
ZONE_POINTS = {1: 1.0, 2: 2.0, 3: 3.0, 4: 5.0, 5: 8.0}   # per minute in the HR zone
BELOW_ZONE_POINTS = 0.5       # per active minute under zone 1
DEFAULT_ZONE_LOWS = [113, 139, 155, 167, 175]
STRENGTH_PER_MIN = 1.5        # wrist HR under-reads lifting, so it is scored by time or sets
STRENGTH_PER_SET = 4.0
POINTS_PER_1000_STEPS = 4.0   # everyday steps outside recorded walks and runs
STEPS_PER_MIN = {"walking": 100, "hiking": 100, "running": 160}
STRAIN_SCALE = 25.0
FULL_POINTS = 600.0
TARGETS = {"green": (10, 14), "yellow": (7, 11), "red": (2, 7)}
SICK_TARGET = (0, 4)

DEBT_NIGHTS = 7
DEBT_SHARE = 0.25             # part of last week's shortfall added to one night
DEBT_CAP_H = 1.5
STRAIN_EXTRA_FROM, STRAIN_EXTRA_SPAN, STRAIN_EXTRA_MAX_H = 8.0, 10.0, 0.75
MIN_WAKE_NIGHTS = 5

JOURNAL = [
    ("alcohol", "Alkohol", "bool"),
    ("late_meal", "Późny posiłek", "bool"),
    ("caffeine_late", "Kofeina po 14:00", "bool"),
    ("stress", "Stres (1–5)", "scale"),
    ("mood", "Nastrój (1–5)", "scale"),
    ("soreness", "Zakwasy (1–5)", "scale"),
    ("illness", "Choroba lub infekcja", "bool"),
    ("gut", "Dolegliwości jelitowe", "bool"),
    ("magnesium", "Magnez", "bool"),
    ("screen_late", "Ekran przed snem", "bool"),
    ("travel", "Delegacja / podróż", "bool"),
]
KINDS = {key: kind for key, _, kind in JOURNAL}
INSIGHT_DAYS = 180
MIN_GROUP = 5


def _day(value: Optional[str]) -> date:
    try:
        return readiness.parse_date(value)
    except ValueError:
        raise HTTPException(400, tr("Nieprawidłowa data (oczekiwane RRRR-MM-DD)", "Invalid date (expected YYYY-MM-DD)"))


def _mean(values) -> Optional[float]:
    values = [v for v in values if v is not None]
    return statistics.fmean(values) if values else None


def _r(value: Optional[float], digits: int = 1):
    if value is None:
        return None
    return round(value, digits) if digits else round(value)


def _clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, value))


def _num(value: float) -> str:
    return dec(f"{value:.1f}".removesuffix(".0"))


# --- data ------------------------------------------------------------------------

class _Data:
    """Everything needed for the days up to `end`, loaded once."""

    def __init__(self, end: date, span: int) -> None:
        since = end - timedelta(days=span + BASELINE_DAYS + DEBT_NIGHTS + 2)
        window = (since.isoformat(), end.isoformat())
        self.base_need = sleep._need_h()
        self.daily = {r["date"]: dict(r) for r in db._qa(
            "SELECT * FROM garmin_daily_stats WHERE date BETWEEN ? AND ?", window)}
        self.acts: dict[str, list] = {}
        for r in db._qa("SELECT * FROM garmin_activities WHERE substr(start_time_local, 1, 10) "
                        "BETWEEN ? AND ?", window):
            self.acts.setdefault(r["start_time_local"][:10], []).append(r)
        self.gym = {r["date"]: (r["minutes"] or 0, r["sets"]) for r in db._qa(
            "SELECT s.date, SUM(s.duration_min) AS minutes, "
            "SUM((SELECT COUNT(*) FROM gym_sets g WHERE g.session_id = s.id)) AS sets "
            "FROM gym_sessions s WHERE s.date BETWEEN ? AND ? GROUP BY s.date", window)}
        self._raw: dict[str, dict] = {}

    def raw(self, iso: str) -> dict:
        if iso not in self._raw:
            data = {}
            path = (self.daily.get(iso) or {}).get("raw_path")
            if path:
                try:
                    data = json.loads((db.ROOT / path).read_text())
                except (OSError, ValueError):
                    pass
            self._raw[iso] = data if isinstance(data, dict) else {}
        return self._raw[iso]

    def value(self, iso: str, key: str) -> Optional[float]:
        if key == "skin_temp":
            v = (self.raw(iso).get("sleep") or {}).get("avgSkinTempDeviationC")
            return float(v) if isinstance(v, (int, float)) else None
        column = {"hrv": "hrv_avg", "resting_hr": "resting_hr", "respiration": "sleep_respiration_avg",
                  "spo2": "sleep_spo2_avg", "stress": "stress_avg"}[key]
        v = (self.daily.get(iso) or {}).get(column)
        return float(v) if v is not None and v > 0 else None

    def slept(self, day: date) -> Optional[float]:
        v = (self.daily.get(day.isoformat()) or {}).get("sleep_hours")
        return v if v and v > 0 else None

    def baseline(self, key: str, before: date) -> Optional[tuple[float, float]]:
        """(mean, sd) of the 28 days before `before`; HRV is in ln(ms)."""
        values = []
        for i in range(1, BASELINE_DAYS + 1):
            v = self.value((before - timedelta(days=i)).isoformat(), key)
            if v is not None:
                values.append(math.log(v) if key == "hrv" else v)
        if len(values) < MIN_SAMPLES:
            return None
        return statistics.fmean(values), max(statistics.stdev(values), SD_FLOOR[key])


# --- strain ------------------------------------------------------------------------

def _zone_list(row) -> list[dict]:
    try:
        zones = json.loads(row["hr_zones_json"] or "[]")
    except ValueError:
        return []
    return [z for z in zones if isinstance(z, dict) and z.get("zone") in ZONE_POINTS]


def _heart_points(row, minutes: float) -> float:
    zones = _zone_list(row)
    if zones:
        in_zones = sum(z.get("minutes") or 0 for z in zones)
        easy = max(0.0, minutes - in_zones) * BELOW_ZONE_POINTS
        return easy + sum((z.get("minutes") or 0) * ZONE_POINTS[z["zone"]] for z in zones)
    if not row["avg_hr"]:
        return minutes
    zone = sum(row["avg_hr"] >= low for low in DEFAULT_ZONE_LOWS)
    return minutes * ZONE_POINTS.get(zone, BELOW_ZONE_POINTS)


def _scale(points: float) -> float:
    return round(min(21.0, 21 * math.log1p(points / STRAIN_SCALE) / math.log1p(FULL_POINTS / STRAIN_SCALE)), 1)


def _load(data: _Data, day: date) -> Optional[dict]:
    """Load points of one day by source, or None when nothing at all is known about it."""
    iso = day.isoformat()
    acts = data.acts.get(iso, [])
    steps = (data.daily.get(iso) or {}).get("steps")
    if not acts and steps is None and iso not in data.gym:
        return None
    cardio = cardio_min = garmin_strength_min = step_activity = 0.0
    for a in acts:
        minutes = (a["duration_s"] or 0) / 60
        if a["sport"] == readiness.STRENGTH_SPORT:
            garmin_strength_min += minutes
            continue
        cardio += _heart_points(a, minutes)
        cardio_min += minutes
        step_activity += minutes * STEPS_PER_MIN.get(a["sport"], 0)
    manual_min, sets = data.gym.get(iso, (0, 0))
    # A manual log and a Garmin strength activity on one day describe the same session.
    strength_min = max(garmin_strength_min, manual_min)
    strength = max(strength_min * STRENGTH_PER_MIN, sets * STRENGTH_PER_SET)
    other_steps = max(0.0, steps - step_activity) if steps is not None else 0.0
    everyday = other_steps / 1000 * POINTS_PER_1000_STEPS
    return {"points": cardio + strength + everyday, "cardio": cardio, "cardio_min": cardio_min,
            "strength": strength, "strength_min": strength_min, "sets": sets,
            "everyday": everyday, "steps": steps}


def _strain_score(data: _Data, day: date) -> Optional[float]:
    load = _load(data, day)
    return None if load is None else _scale(load["points"])


def _strain(data: _Data, day: date, band: Optional[str]) -> dict:
    load = _load(data, day)
    target = TARGETS.get(band) if band else None
    if day >= date.today() and db.get_config("mode", "normal") == "sick":
        target = SICK_TARGET
    parts: list[dict] = []
    score = None
    if load:
        score = _scale(load["points"])
        if load["cardio_min"]:
            minutes, points = round(load["cardio_min"]), round(load["cardio"])
            parts.append({"label": tr("Aktywności (strefy tętna)", "Activities (heart rate zones)"),
                          "value": tr(f"{minutes} min, {points} pkt obciążenia", f"{minutes} min, {points} load pts")})
        if load["strength"]:
            what = (f"{round(load['strength_min'])} min" if load["strength_min"]
                    else tr(f"{load['sets']} serii", f"{load['sets']} sets"))
            points = round(load["strength"])
            parts.append({"label": tr("Siłownia", "Strength"),
                          "value": tr(f"{what}, {points} pkt obciążenia", f"{what}, {points} load pts")})
        if load["steps"] is not None:
            points = round(load["everyday"])
            parts.append({"label": tr("Codzienny ruch (kroki)", "Daily movement (steps)"),
                          "value": tr(f"{load['steps']} kroków, {points} pkt obciążenia",
                                      f"{load['steps']} steps, {points} load pts")})
    if score is None:
        summary = tr("Brak danych o ruchu z tego dnia.", "No movement data for this day.")
    else:
        so_far = tr(" do tej pory", " so far") if day == date.today() else ""
        summary = tr(f"Obciążenie{so_far}: {_num(score)} w skali 0–21 (skala logarytmiczna).",
                     f"Strain{so_far}: {_num(score)} on a 0–21 scale (logarithmic).")
        if target:
            low, high = target
            if score < low:
                summary += tr(f" Do dolnej granicy celu brakuje {_num(low - score)}.",
                              f" {_num(low - score)} short of the lower end of the target.")
            elif score <= high:
                summary += tr(" Jesteś w zakresie na dziś.", " You are within today's range.")
            else:
                summary += tr(" Powyżej zakresu na dziś: zadbaj o sen i spokojniejsze jutro.",
                              " Above today's range: look after your sleep and take tomorrow easier.")
    return {"score": score, "target_low": target[0] if target else None,
            "target_high": target[1] if target else None, "parts": parts, "summary": summary}


# --- sleep need ----------------------------------------------------------------------

def _need(data: _Data, night: date) -> tuple[float, list[dict]]:
    """Need for the night ending on the morning of `night`: base + debt + previous day's strain."""
    parts = [{"label": tr("Podstawa", "Base"), "hours": data.base_need}]
    past = [data.slept(night - timedelta(days=i)) for i in range(1, DEBT_NIGHTS + 1)]
    past = [h for h in past if h is not None]
    if len(past) >= sleep.MIN_WEEK_NIGHTS:
        debt = sum(max(0.0, data.base_need - h) for h in past)
        extra = round(min(DEBT_CAP_H, debt * DEBT_SHARE), 2)
        if extra:
            parts.append({"label": tr("Zaległości z ostatnich nocy", "Sleep debt from recent nights"), "hours": extra})
    strain = _strain_score(data, night - timedelta(days=1))
    if strain is not None:
        extra = round(_clamp((strain - STRAIN_EXTRA_FROM) / STRAIN_EXTRA_SPAN, 0, 1) * STRAIN_EXTRA_MAX_H, 2)
        if extra:
            parts.append({"label": tr("Obciążenie dnia", "Day strain"), "hours": extra})
    return round(sum(p["hours"] for p in parts), 2), parts


def _sleep_pct(data: _Data, night: date) -> Optional[int]:
    slept = data.slept(night)
    return None if slept is None else round(min(100.0, 100 * slept / _need(data, night)[0]))


def _bedtime(data: _Data, day: date, need: float) -> tuple[Optional[str], Optional[str]]:
    """(bedtime, wake) for the night after `day`, from typical wake times of the last 4 weeks."""
    nights = []
    for i in range(BASELINE_DAYS):
        d = day - timedelta(days=i)
        if data.slept(d) is None:
            continue
        _, wake = sleep._times((data.daily[d.isoformat()]).get("raw_path"))
        if wake:
            nights.append((d, sleep._from_noon(wake), data.daily[d.isoformat()].get("sleep_awake_s")))
    if len(nights) < MIN_WAKE_NIGHTS:
        return None, None
    weekend = (day + timedelta(days=1)).weekday() >= 5
    same = [w for d, w, _ in nights if (d.weekday() >= 5) == weekend]
    wake = statistics.median(same if len(same) >= 4 else [w for _, w, _ in nights])
    # Time in bed also has to cover the usual time awake during the night.
    awake_min = min(60.0, (_mean(a for _, _, a in nights) or 0) / 60)
    return sleep._hhmm(wake - need * 60 - awake_min), sleep._hhmm(wake)


# --- recovery ------------------------------------------------------------------------

def _band(score: Optional[int]) -> Optional[str]:
    if score is None:
        return None
    return "green" if score >= GREEN else "yellow" if score >= YELLOW else "red"


def _recovery(data: _Data, day: Optional[date]) -> dict:
    parts = []
    specs = [("hrv", "HRV w nocy", "ms", 1), ("resting_hr", "Tętno spoczynkowe", "ud./min", -1),
             ("sleep", "Sen względem potrzeby", "%", 0), ("respiration", "Oddech we śnie", "odd./min", -1)]
    for key, label, unit, sign in specs:
        value = baseline = score = None
        if day is not None and key == "sleep":
            value = _sleep_pct(data, day)
            baseline = 100 if value is not None else None
            score = None if value is None else _clamp((value - 50) * 2)
        elif day is not None:
            value = data.value(day.isoformat(), key)
            base = data.baseline(key, day)
            if base:
                mean, sd = base
                baseline = math.exp(mean) if key == "hrv" else mean
                if value is not None:
                    z = ((math.log(value) if key == "hrv" else value) - mean) / sd * sign
                    if key == "respiration":
                        # Only a rise counts against recovery; a lower rate is not a bonus.
                        z = min(z, 0.0)
                    score = _clamp(AT_BASELINE + PER_SD * z)
        parts.append({"key": key, "label": t(label), "value": _r(value), "baseline": _r(baseline),
                      "unit": t(unit), "score": _r(score, 0), "weight": WEIGHTS[key]})

    scored = [p for p in parts if p["score"] is not None]
    weight = sum(p["weight"] for p in scored)
    has_heart = any(p["key"] in ("hrv", "resting_hr") for p in scored)
    score = None
    if has_heart and weight >= 0.4:
        score = round(sum(p["score"] * p["weight"] for p in scored) / weight)
    band = _band(score)
    if score is None:
        summary = tr("Za mało danych, by ocenić regenerację: potrzebny jest odczyt z nocy i co najmniej "
                     f"{MIN_SAMPLES} wcześniejszych dni z ostatnich {BASELINE_DAYS}.",
                     "Not enough data to assess recovery: an overnight reading and at least "
                     f"{MIN_SAMPLES} earlier days out of the last {BASELINE_DAYS} are needed.")
    else:
        summary = {"green": tr("Sygnały zbliżone do Twojej normy lub lepsze.", "Signals near your norm or better."),
                   "yellow": tr("Część sygnałów poniżej Twojej normy: rozważ umiarkowany dzień.",
                                "Some signals below your norm: consider a moderate day."),
                   "red": tr("Wyraźnie poniżej Twojej normy: lżejszy dzień i sen będą rozsądne.",
                             "Clearly below your norm: an easier day and sleep would be sensible.")}[band]
        missing = [p["label"] for p in parts if p["score"] is None]
        if missing:
            names = ", ".join(missing)
            summary += tr(f" Ocena niepełna, brakuje: {names}.", f" Partial score, missing: {names}.")
        summary += tr(" To wskazówka treningowa, nie ocena zdrowia.",
                      " This is a training hint, not a health assessment.")
    return {"score": score, "band": band, "parts": parts, "summary": summary}


def _data_day(data: _Data, day: date) -> Optional[date]:
    """Latest day within STALE_DAYS that has any overnight reading."""
    for i in range(STALE_DAYS + 1):
        d = day - timedelta(days=i)
        if data.slept(d) or data.value(d.isoformat(), "hrv") or data.value(d.isoformat(), "resting_hr"):
            return d
    return None


# --- monitor -------------------------------------------------------------------------

MONITOR = [("hrv", "HRV", "ms", 0), ("resting_hr", "Tętno spoczynkowe", "ud./min", 0),
           ("respiration", "Oddech we śnie", "odd./min", 1), ("spo2", "SpO2 we śnie", "%", 0),
           ("skin_temp", "Temperatura skóry (odchylenie)", "°C", 1), ("stress", "Stres (poprzedni dzień)", "pkt", 0)]


def _monitor(data: _Data, day: Optional[date]) -> list[dict]:
    out = []
    for key, label, unit, digits in MONITOR:
        value = low = high = None
        state = "unknown"
        if day is not None:
            # Daytime stress is incomplete until the day ends, so the day before is shown.
            when = day - timedelta(days=1) if key == "stress" else day
            value = data.value(when.isoformat(), key)
            base = data.baseline(key, when)
            if base:
                mean, sd = base
                low, high = mean - RANGE_SD * sd, mean + RANGE_SD * sd
                if key == "hrv":
                    low, high = math.exp(low), math.exp(high)
                elif key == "spo2":
                    high = min(high, 100.0)
                low, high = round(low, digits), round(high, digits)
                if value is not None:
                    shown = round(value, digits)
                    state = "below" if shown < low else "above" if shown > high else "in"
        out.append({"key": key, "label": t(label), "value": _r(value, digits), "unit": t(unit),
                    "low": _r(low, digits), "high": _r(high, digits), "state": state})
    return out


# --- endpoints -----------------------------------------------------------------------

@router.get("/performance")
def performance(date_str: Optional[str] = Query(None, alias="date")) -> dict:
    day = _day(date_str)
    data = _Data(day, STALE_DAYS)
    seen = _data_day(data, day)
    recovery = _recovery(data, seen)
    if seen and seen != day:
        recovery["summary"] = tr(f"Dane z {short_date(seen)}. ", f"Data from {short_date(seen)}. ") + recovery["summary"]

    need, need_parts = _need(data, day + timedelta(days=1))   # tonight
    slept = data.slept(day)                                   # last night
    bedtime, wake = _bedtime(data, day, need)
    return {
        "date": day.isoformat(),
        "data_date": seen.isoformat() if seen else None,
        "recovery": recovery,
        "strain": _strain(data, day, recovery["band"]),
        "sleep": {"performance_pct": _sleep_pct(data, day), "need_h": need, "need_parts": need_parts,
                  "slept_h": _r(slept, 2), "recommended_bedtime": bedtime, "wake_time": wake},
        "monitor": _monitor(data, seen),
    }


@router.get("/performance/history")
def history(days: int = Query(30, ge=1, le=365)) -> dict:
    end = date.today()
    data = _Data(end, days)
    out = []
    for i in range(days - 1, -1, -1):
        d = end - timedelta(days=i)
        out.append({"date": d.isoformat(), "recovery": _recovery(data, d)["score"],
                    "strain": _strain_score(data, d), "sleep_pct": _sleep_pct(data, d)})
    return {"days": out}


# --- journal -------------------------------------------------------------------------

class JournalIn(BaseModel):
    date: Optional[str] = None
    values: dict[str, Optional[float]]


def _journal(day: date) -> dict:
    saved = {r["key"]: r["value"] for r in db._qa(
        "SELECT key, value FROM journal_entries WHERE date = ?", (day.isoformat(),))}
    return {"date": day.isoformat(),
            "items": [{"key": k, "label": t(label), "kind": kind, "value": saved.get(k)}
                      for k, label, kind in JOURNAL]}


@router.get("/journal")
def get_journal(date_str: Optional[str] = Query(None, alias="date")) -> dict:
    return _journal(_day(date_str))


@router.put("/journal")
def put_journal(body: JournalIn) -> dict:
    day = _day(body.date)
    for key, value in body.values.items():  # validate everything before writing anything
        kind = KINDS.get(key)
        if kind is None:
            raise HTTPException(400, tr(f"Nieznana pozycja dziennika: {key}", f"Unknown journal item: {key}"))
        if value is not None and value not in ((0, 1) if kind == "bool" else (1, 2, 3, 4, 5)):
            raise HTTPException(400, tr("Dozwolone wartości: ", "Allowed values: ")
                                + (tr("0 lub 1", "0 or 1") if kind == "bool" else tr("od 1 do 5", "1 to 5")))
    for key, value in body.values.items():
        if value is None:
            db._q("DELETE FROM journal_entries WHERE date = ? AND key = ?", (day.isoformat(), key))
        else:
            db._q("INSERT OR REPLACE INTO journal_entries (date, key, value) VALUES (?, ?, ?)",
                  (day.isoformat(), key, value))
    return _journal(day)


@router.get("/journal/insights")
def journal_insights() -> dict:
    today = date.today()
    data = _Data(today, INSIGHT_DAYS + 1)
    rows = db._qa("SELECT date, key, value FROM journal_entries WHERE date >= ? AND date < ?",
                  ((today - timedelta(days=INSIGHT_DAYS)).isoformat(), today.isoformat()))
    next_day: dict[str, Optional[int]] = {}
    groups: dict[str, tuple[list, list]] = {}
    for r in rows:
        iso = r["date"]
        if iso not in next_day:
            next_day[iso] = _recovery(data, date.fromisoformat(iso) + timedelta(days=1))["score"]
        score, kind = next_day[iso], KINDS.get(r["key"])
        if score is None or kind is None:
            continue
        # Only logged days are compared: a day without an entry is unknown, not "no".
        high, low = r["value"] >= (4 if kind == "scale" else 1), r["value"] <= (2 if kind == "scale" else 0)
        if high or low:
            groups.setdefault(r["key"], ([], []))[0 if high else 1].append(score)

    items = []
    for key, label, kind in JOURNAL:
        with_, without = groups.get(key, ([], []))
        if len(with_) < MIN_GROUP or len(without) < MIN_GROUP:
            continue
        effect = round(statistics.fmean(with_) - statistics.fmean(without))
        label = t(label)
        name = label.split(" (")[0]
        group = (tr(f"{name}: po dniach z oceną 4–5 (względem 1–2)", f"{name}: after days rated 4–5 (vs 1–2)")
                 if kind == "scale" else
                 tr(f"{name}: po dniach z tym wpisem (względem dni bez)",
                    f"{name}: after days with this entry (vs days without)"))
        if abs(effect) < 5:
            text = tr(f"{group} regeneracja była podobna.", f"{group} recovery was similar.")
        else:
            points = abs(effect)
            text = tr(f"{group} regeneracja była średnio o {points} pkt {'wyższa' if effect > 0 else 'niższa'}.",
                      f"{group} recovery was on average {points} pts {'higher' if effect > 0 else 'lower'}.")
        items.append({"key": key, "label": label, "effect_pct": effect,
                      "n_with": len(with_), "n_without": len(without), "text": text})
    items.sort(key=lambda i: -abs(i["effect_pct"]))
    note = tr(f"Porównanie regeneracji następnego dnia; wymaga co najmniej {MIN_GROUP} dni w każdej grupie. "
              "To zbieżność w Twoich danych, nie dowód przyczyny: małe próby łatwo mylą.",
              f"Compares next-day recovery; needs at least {MIN_GROUP} days in each group. "
              "This is a correlation in your data, not proof of cause: small samples mislead easily.")
    return {"items": items, "note": note}


# --- weekly report -------------------------------------------------------------------

def _avg_of(values: list, minimum: int = 3, digits: int = 1):
    values = [v for v in values if v is not None]
    return _r(statistics.fmean(values), digits) if len(values) >= minimum else None


def _weight_change(end: date) -> Optional[float]:
    points = core._series([w for w in core._weight_rows(end) if w["kg"]])
    if not points or (end - points[-1][0]).days > 7:
        return None
    return _r(energy.trend_change(points, energy.ewma(points), 7), 2)


@router.get("/report/weekly")
def weekly(end: Optional[str] = None) -> dict:
    last = _day(end)
    start = last - timedelta(days=6)
    week = [start + timedelta(days=i) for i in range(7)]
    data = _Data(last, 7)
    done = [d for d in week if d < date.today()]  # today's load and food are still incomplete

    recovery = _avg_of([_recovery(data, d)["score"] for d in week], digits=0)
    strain = _avg_of([_strain_score(data, d) for d in done])
    sleep_h = _avg_of([data.slept(d) for d in week])
    sleep_pct = _avg_of([_sleep_pct(data, d) for d in week], digits=0)

    intake = core._intake(start, last)
    burns = {b.day: b for b in core._burn_days(last)}
    complete = {d: intake[d] for d in done if d in intake and intake[d]["kcal"] >= energy.MIN_COMPLETE_INTAKE}
    deficit = _avg_of([burns[d].total - e["kcal"] for d, e in complete.items() if d in burns and burns[d].full],
                      digits=0)
    protein = _avg_of([e["protein_g"] for e in complete.values()], digits=0)

    isos = [d.isoformat() for d in week]
    tracked = any(i in data.daily or i in data.acts or i in data.gym for i in isos)
    strength = z2 = None
    if tracked:
        strength = sum(i in data.gym or any(a["sport"] == readiness.STRENGTH_SPORT
                                            for a in data.acts.get(i, [])) for i in isos)
        z2 = round(sum(z.get("minutes") or 0 for i in isos for a in data.acts.get(i, [])
                       for z in _zone_list(a) if z["zone"] == 2))
    change = _weight_change(last)

    wins = []
    if strength is not None and strength >= 2:
        wins.append(tr(f"Siłownia {strength} razy w tygodniu.", f"Strength training {strength} times this week."))
    if sleep_h is not None and sleep_h >= data.base_need:
        wins.append(tr(f"Średnio {_num(sleep_h)} h snu, czyli co najmniej tyle, ile zakładasz.",
                       f"{_num(sleep_h)} h of sleep on average, at least as much as you plan."))
    if change is not None and change <= -0.2:
        wins.append(tr(f"Trend wagi w dół o {_num(-change)} kg.", f"Weight trend down by {_num(-change)} kg."))
    target_protein = float(db.get_config("protein_target_g") or 130)
    if protein is not None and protein >= target_protein:
        wins.append(tr(f"Białko średnio {round(protein)} g, cel osiągnięty.",
                       f"Protein {round(protein)} g on average, goal reached."))
    if z2 is not None and z2 >= 90:
        wins.append(tr(f"{z2} min w strefie 2.", f"{z2} min in zone 2."))

    # One thing to work on, in order of importance.
    if sleep_h is not None and sleep_h < data.base_need - 0.5:
        focus = tr(f"Sen: średnio {_num(sleep_h)} h. Spróbuj kłaść się 20–30 min wcześniej.",
                   f"Sleep: {_num(sleep_h)} h on average. Try going to bed 20–30 min earlier.")
    elif strength is not None and strength < 2:
        focus = tr("Siła: zaplanuj dwie sesje w przyszłym tygodniu.", "Strength: plan two sessions next week.")
    elif protein is not None and protein < target_protein - 10:
        focus = tr(f"Białko: średnio {round(protein)} g przy celu {round(target_protein)} g.",
                   f"Protein: {round(protein)} g on average against a goal of {round(target_protein)} g.")
    elif z2 is not None and z2 < 90:
        focus = tr(f"Kondycja: {z2} min w strefie 2. Dodaj jedną spokojną sesję 45 min.",
                   f"Fitness: {z2} min in zone 2. Add one easy 45-minute session.")
    elif not complete:
        focus = tr("Dziennik jedzenia: kilka pełnych dni pozwoli ocenić deficyt i białko.",
                   "Food log: a few complete days will allow judging the deficit and protein.")
    else:
        focus = tr("Utrzymaj obecny rytm.", "Keep the current rhythm.")

    return {"start": start.isoformat(), "end": last.isoformat(), "recovery_avg": recovery,
            "strain_avg": strain, "sleep_avg_h": sleep_h, "sleep_pct_avg": sleep_pct,
            "weight_change_kg": change, "avg_deficit_kcal": deficit, "avg_protein_g": protein,
            "strength_sessions": strength, "z2_minutes": z2, "wins": wins, "focus": focus}
