"""Deterministic weight / energy maths. No DB access, no LLM."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Optional

KCAL_PER_KG = 7700.0
EWMA_ALPHA = 0.12            # per-day smoothing factor
SPIKE_CLIP_KG = 1.5          # max deviation a single recent weigh-in may pull with
MIN_COMPLETE_INTAKE = 800.0  # below this a day's food log is considered incomplete
FULL_DAY_MS = 22.9 * 3600 * 1000  # 23h DST days still count
HISTORY_DAYS = 28            # full days used for the burn baseline
MAX_HISTORY_AGE_DAYS = 90    # older history is not used for predictions
ACTIVE_WINDOW = (7.0, 22.0)  # hours in which activity energy is assumed to accrue


# ---------------------------------------------------------------------------
# Weight trend
# ---------------------------------------------------------------------------


def ewma(points: list[tuple[date, float]]) -> list[float]:
    """Time-aware EWMA over sorted (date, kg): a gap of n days counts as n steps."""
    out: list[float] = []
    for i, (day, kg) in enumerate(points):
        if i == 0:
            out.append(kg)
            continue
        dt = max((day - points[i - 1][0]).days, 1)
        prev = out[-1]
        delta = kg - prev
        if dt <= 3:  # after a longer gap a big jump is real, not a spike
            delta = max(-SPIKE_CLIP_KG, min(SPIKE_CLIP_KG, delta))
        out.append(prev + (1 - (1 - EWMA_ALPHA) ** dt) * delta)
    return out


def trend_change(points: list[tuple[date, float]], trend: list[float], days: int) -> Optional[float]:
    """Trend difference between the last weigh-in and `days` before it, or None if no nearby data."""
    if len(points) < 2:
        return None
    end = points[-1][0]
    target = end - timedelta(days=days)
    for i in range(len(points) - 1, -1, -1):
        day = points[i][0]
        if day <= target:
            if (target - day).days > max(3, days // 3):
                return None
            value = trend[i]
            nxt_day = points[i + 1][0]
            frac = (target - day).days / (nxt_day - day).days
            value += frac * (trend[i + 1] - trend[i])
            return trend[-1] - value
    return None


def weekly_rate(points: list[tuple[date, float]], window: int = 28) -> Optional[float]:
    """kg/week by least squares on raw weigh-ins (no EWMA lag). Needs 5 points over 14 days."""
    if not points:
        return None
    start = points[-1][0] - timedelta(days=window - 1)
    pts = [(d, kg) for d, kg in points if d >= start]
    if len(pts) < 5 or (pts[-1][0] - pts[0][0]).days < 14:
        return None
    xs = [(d - pts[0][0]).days for d, _ in pts]
    ys = [kg for _, kg in pts]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx * 7


def eta_date(today: date, trend_kg: float, goal_kg: float, rate: Optional[float]) -> Optional[date]:
    """When the goal is reached at the observed rate; None if not heading there."""
    if rate is None:
        return None
    remaining = trend_kg - goal_kg
    if remaining <= 0 or rate > -0.05:
        return None
    weeks = remaining / -rate
    return today + timedelta(days=round(weeks * 7)) if weeks <= 104 else None


# ---------------------------------------------------------------------------
# Garmin daily burn
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BurnDay:
    day: date
    total: float
    bmr: float
    active: float
    hours: float   # span of wellness data covered
    full: bool


@lru_cache(maxsize=1024)
def _read_summary(path: str, mtime_ns: int) -> Optional[dict]:
    try:
        return json.loads(Path(path).read_text()).get("summary") or None
    except (OSError, ValueError, AttributeError):
        return None


def load_burn_day(day: date, path: Path, today: date) -> Optional[BurnDay]:
    """Parse one raw Garmin daily file. A day fetched before it ended is marked partial."""
    try:
        mtime = path.stat().st_mtime_ns
    except OSError:
        return None
    s = _read_summary(str(path), mtime)
    if not s or s.get("includesWellnessData") is False:
        return None
    total, bmr = s.get("totalKilocalories"), s.get("bmrKilocalories")
    if not total or not bmr:
        return None
    ms = s.get("durationInMilliseconds") or 0
    if not ms:
        return None
    return BurnDay(
        day=day,
        total=float(total),
        bmr=float(bmr),
        active=float(s.get("activeKilocalories") or max(total - bmr, 0)),
        hours=min(ms / 3_600_000, 24.0),
        full=ms >= FULL_DAY_MS and day < today,
    )


def percentile(values: list[float], q: float) -> float:
    s = sorted(values)
    pos = (len(s) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


@dataclass(frozen=True)
class Prediction:
    kcal: float
    low: float
    high: float
    so_far: Optional[float]


def resting_forecast(current: BurnDay) -> float:
    """What the watch projects: burn so far plus resting energy until midnight, no further activity."""
    return current.total + current.bmr / current.hours * (24 - current.hours)


def predict_burn(target: date, days: list[BurnDay]) -> Optional[Prediction]:
    """Total expenditure for `target`.

    Complete day: the measured value. Otherwise: recent full days (weekday-aware),
    or, with a partial reading, burn so far + remaining BMR + typical remaining activity.
    """
    current = next((d for d in days if d.day == target), None)
    if current and current.full:
        return Prediction(current.total, current.total, current.total, None)

    history = sorted(
        (d for d in days if d.full and d.day < target and (target - d.day).days <= MAX_HISTORY_AGE_DAYS),
        key=lambda d: d.day,
    )[-HISTORY_DAYS:]
    so_far = current.total if current else None
    if len(history) < 3:
        return None

    # A stale baseline says less about the target day, so the range widens.
    stale = (target - history[-1].day).days
    extra = 150.0 if stale > 14 else 0.0

    if current:
        hours = current.hours
        start, end = ACTIVE_WINDOW
        frac = max(0.0, min(1.0, (end - hours) / (end - start)))
        bmr_left = percentile([d.bmr for d in history], 0.5) * (24 - hours) / 24
        base = current.total + bmr_left
        active = [d.active for d in history]
        margin = 100.0 * frac + extra
        kcal = base + _mean(active) * frac
        low = base + percentile(active, 0.1) * frac - margin
        high = base + percentile(active, 0.9) * frac + margin
        return Prediction(kcal, max(low, base), high, so_far)

    totals = [d.total for d in history]
    kcal = _mean(totals)
    same_weekday = [d.total for d in history if d.day.weekday() == target.weekday()]
    if len(same_weekday) >= 3:
        kcal = 0.6 * kcal + 0.4 * _mean(same_weekday)
    low = min(percentile(totals, 0.1), kcal) - extra
    high = max(percentile(totals, 0.9), kcal) + extra
    return Prediction(kcal, low, high, None)


# ---------------------------------------------------------------------------
# Calibration
# ---------------------------------------------------------------------------


def calibrate_tdee(
    weights: list[tuple[date, float]],
    intake: dict[date, float],
    burn_mean: Optional[float] = None,
    window: int = 28,
) -> Optional[tuple[float, float]]:
    """(tdee, avg_intake) from weight slope + food logs, or None when the data cannot support it."""
    if not weights:
        return None
    end = weights[-1][0]
    start = end - timedelta(days=window - 1)
    pts = [(d, kg) for d, kg in weights if d >= start]
    if len(pts) < 8:
        return None
    # The end day is excluded: a morning weigh-in does not reflect that day's food.
    eaten = [v for d, v in intake.items() if start <= d < end and v >= MIN_COMPLETE_INTAKE]
    if len(eaten) < 0.7 * (window - 1):
        return None
    rate = weekly_rate(pts, window)
    if rate is None:
        return None
    avg = _mean(eaten)
    tdee = avg - rate / 7 * KCAL_PER_KG
    if not 1600 <= tdee <= 4500:
        return None
    # Far from the watch usually means under-logged food, not a real metabolism.
    if burn_mean and abs(tdee - burn_mean) / burn_mean > 0.25:
        return None
    return tdee, avg


def parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()
