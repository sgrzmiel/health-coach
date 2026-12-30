"""Pull activities + daily stats from Garmin Connect and persist to SQLite."""

from __future__ import annotations

import json
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from .. import db, profiles
from . import auth

RAW_DIR = db.ROOT / "data" / "raw"


def _raw_path(kind: str, name: str) -> Path:
    sub = profiles.owned(RAW_DIR, "data", "raw") / kind / datetime.utcnow().strftime("%Y-%m")
    sub.mkdir(parents=True, exist_ok=True)
    return sub / name


def _dump_raw(kind: str, name: str, payload: Any) -> str:
    path = _raw_path(kind, name)
    path.write_text(json.dumps(payload, indent=2, default=str))
    return str(path.relative_to(db.root()))


def _as_float(v: Any) -> Optional[float]:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _as_int(v: Any) -> Optional[int]:
    if v is None:
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _pace_min_per_km(distance_m: Optional[float], duration_s: Optional[float]) -> Optional[float]:
    if not distance_m or not duration_s or distance_m <= 0:
        return None
    return (duration_s / 60.0) / (distance_m / 1000.0)


def _exercise_sets_json(a: dict) -> Optional[str]:
    sets = a.get("summarizedExerciseSets")
    if not sets:
        return None
    cleaned = []
    for s in sets:
        cat = s.get("category") or ""
        sub = s.get("subCategory") or ""
        name = sub if sub else cat
        weight_g = s.get("maxWeight") or 0
        vol_g = s.get("volume") or 0
        entry = {
            "name": name,
            "sets": s.get("sets") or 0,
            "reps": s.get("reps") or 0,
            "max_weight_kg": round(weight_g / 1000, 2) if weight_g else 0,
            "volume_kg": round(vol_g / 1000, 1) if vol_g else 0,
        }
        cleaned.append(entry)
    return json.dumps(cleaned, ensure_ascii=False)


def _persist_activity(a: dict) -> None:
    activity_id = int(a["activityId"])
    sport = (a.get("activityType") or {}).get("typeKey") or "unknown"
    sub_sport = ((a.get("eventType") or {}).get("typeKey")) or None
    start_local = a.get("startTimeLocal") or ""
    start_utc = a.get("startTimeGMT") or start_local
    distance_m = _as_float(a.get("distance"))
    duration_s = _as_float(a.get("duration"))
    raw_path = _dump_raw("activities", f"{activity_id}.json", a)
    ex_sets = _exercise_sets_json(a)

    db._q(
        """
        INSERT INTO garmin_activities (
            activity_id, start_time_local, start_time_utc, sport, sub_sport,
            name, duration_s, distance_m, calories, avg_hr, max_hr,
            avg_pace_min_per_km, elevation_gain_m,
            training_effect_aerobic, training_effect_anaerobic, training_load,
            vo2max, exercise_sets_json, raw_path
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(activity_id) DO UPDATE SET
            start_time_local = COALESCE(excluded.start_time_local, start_time_local),
            start_time_utc = COALESCE(excluded.start_time_utc, start_time_utc),
            sport = COALESCE(excluded.sport, sport),
            sub_sport = COALESCE(excluded.sub_sport, sub_sport),
            name = COALESCE(excluded.name, name),
            duration_s = COALESCE(excluded.duration_s, duration_s),
            distance_m = COALESCE(excluded.distance_m, distance_m),
            calories = COALESCE(excluded.calories, calories),
            avg_hr = COALESCE(excluded.avg_hr, avg_hr),
            max_hr = COALESCE(excluded.max_hr, max_hr),
            avg_pace_min_per_km = COALESCE(excluded.avg_pace_min_per_km, avg_pace_min_per_km),
            elevation_gain_m = COALESCE(excluded.elevation_gain_m, elevation_gain_m),
            training_effect_aerobic = COALESCE(excluded.training_effect_aerobic, training_effect_aerobic),
            training_effect_anaerobic = COALESCE(excluded.training_effect_anaerobic, training_effect_anaerobic),
            training_load = COALESCE(excluded.training_load, training_load),
            vo2max = COALESCE(excluded.vo2max, vo2max),
            exercise_sets_json = COALESCE(excluded.exercise_sets_json, exercise_sets_json),
            raw_path = COALESCE(excluded.raw_path, raw_path)
        """,
        (
            activity_id, start_local, start_utc, sport, sub_sport,
            a.get("activityName"), duration_s, distance_m,
            _as_float(a.get("calories")), _as_float(a.get("averageHR")), _as_float(a.get("maxHR")),
            _pace_min_per_km(distance_m, duration_s), _as_float(a.get("elevationGain")),
            _as_float(a.get("aerobicTrainingEffect")), _as_float(a.get("anaerobicTrainingEffect")),
            _as_float(a.get("activityTrainingLoad")), _as_float(a.get("vO2MaxValue")),
            ex_sets, raw_path,
        ),
    )


def sync_activities(days: int = 90, limit: int = 200) -> dict:
    api = auth.resume_client()
    since = datetime.now(timezone.utc) - timedelta(days=days)
    fetched = 0
    inserted = 0
    start = 0
    while True:
        batch = api.get_activities(start, limit)
        if not batch:
            break
        for a in batch:
            fetched += 1
            try:
                start_local = datetime.fromisoformat((a.get("startTimeGMT") or a.get("startTimeLocal")).replace(" ", "T"))
            except Exception:
                start_local = None
            if start_local and start_local.replace(tzinfo=timezone.utc) < since:
                return {"fetched": fetched, "inserted": inserted}
            _persist_activity(a)
            inserted += 1
        if len(batch) < limit:
            break
        start += limit
        time.sleep(0.4)
    return {"fetched": fetched, "inserted": inserted}


def _safe_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Per-activity detail: HR stream, splits/laps, HR zones, weather
# ---------------------------------------------------------------------------


def _merged_summary(activity_full: dict) -> dict:
    """Flatten Garmin's activity DTO: summaryDTO fields take precedence over root scalars."""
    root_scalars = {k: v for k, v in activity_full.items() if not isinstance(v, (dict, list))}
    summary = activity_full.get("summaryDTO") or {}
    return {**root_scalars, **summary}


def _speed_to_pace(speed_mps: Optional[float]) -> Optional[float]:
    if not speed_mps or speed_mps <= 0:
        return None
    return (1000.0 / speed_mps) / 60.0


def _detail_metric_index(descriptors: list, *keys: str) -> Optional[int]:
    for d in descriptors or []:
        if (d.get("key") or "") in keys:
            idx = d.get("metricsIndex")
            return int(idx) if idx is not None else None
    return None


def _hr_drift_pct(details: Optional[dict]) -> Optional[float]:
    """Aerobic decoupling: compare HR-per-pace of 2nd half vs 1st half of the HR stream.

    Falls back to raw HR drift (no pace normalisation) when speed is unavailable.
    A positive value means HR climbed for the same effort = cardiac drift.
    """
    if not details:
        return None
    descriptors = details.get("metricDescriptors") or []
    rows = details.get("activityDetailMetrics") or []
    hr_i = _detail_metric_index(descriptors, "directHeartRate")
    spd_i = _detail_metric_index(descriptors, "directSpeed")
    if hr_i is None or len(rows) < 10:
        return None

    samples = []
    for r in rows:
        m = r.get("metrics") or []
        if hr_i >= len(m):
            continue
        hr = m[hr_i]
        spd = m[spd_i] if (spd_i is not None and spd_i < len(m)) else None
        if hr and hr > 0:
            samples.append((hr, spd))
    if len(samples) < 10:
        return None

    mid = len(samples) // 2
    first, second = samples[:mid], samples[mid:]

    def _mean(vals):
        vals = [v for v in vals if v is not None and v > 0]
        return sum(vals) / len(vals) if vals else None

    hr1, hr2 = _mean([s[0] for s in first]), _mean([s[0] for s in second])
    spd1, spd2 = _mean([s[1] for s in first]), _mean([s[1] for s in second])
    if not hr1 or not hr2:
        return None

    if spd1 and spd2:
        ratio1, ratio2 = hr1 / spd1, hr2 / spd2  # HR per unit speed
        drift = (ratio2 / ratio1 - 1.0) * 100.0
    else:
        drift = (hr2 / hr1 - 1.0) * 100.0
    return round(drift, 1)


def _parse_splits(splits: Optional[dict]) -> list[dict]:
    laps = (splits or {}).get("lapDTOs") or []
    out = []
    for i, lap in enumerate(laps):
        dist = _as_float(lap.get("distance"))
        dur = _as_float(lap.get("duration"))
        spd = _as_float(lap.get("averageSpeed"))
        out.append({
            "lap_idx": int(lap.get("lapIndex") or (i + 1)),
            "distance_m": dist,
            "duration_s": dur,
            "moving_duration_s": _as_float(lap.get("movingDuration")),
            "avg_hr": _as_float(lap.get("averageHR")),
            "max_hr": _as_float(lap.get("maxHR")),
            "avg_pace_min_per_km": _pace_min_per_km(dist, dur) or _speed_to_pace(spd),
            "avg_speed_mps": spd,
            "elevation_gain_m": _as_float(lap.get("elevationGain")),
            "elevation_loss_m": _as_float(lap.get("elevationLoss")),
            "avg_cadence": _as_float(lap.get("averageRunCadence") or lap.get("averageBikeCadence")),
            "avg_power": _as_float(lap.get("averagePower")),
        })
    return out


def _parse_hr_zones(zones: Optional[list]) -> list[dict]:
    out = []
    for z in zones or []:
        secs = _as_float(z.get("secsInZone"))
        out.append({
            "zone": _as_int(z.get("zoneNumber")),
            "minutes": round(secs / 60.0, 1) if secs else 0.0,
            "low_bpm": _as_int(z.get("zoneLowBoundary")),
        })
    return out


def _parse_weather(weather: Optional[dict]) -> Optional[dict]:
    if not weather:
        return None
    wt = weather.get("weatherTypeDTO") or {}
    out = {
        "temp_c": _as_float(weather.get("temp")),
        "apparent_temp_c": _as_float(weather.get("apparentTemp")),
        "humidity_pct": _as_float(weather.get("relativeHumidity")),
        "wind_kph": _as_float(weather.get("windSpeed")),
        "wind_dir": weather.get("windDirectionCompassPoint"),
        "desc": wt.get("desc") or weather.get("weatherStationDTO", {}).get("name"),
    }
    return out if any(v is not None for v in out.values()) else None


def _persist_laps(activity_id: int, laps: list[dict]) -> None:
    db._q("DELETE FROM garmin_activity_laps WHERE activity_id = ?", (activity_id,))
    for lap in laps:
        db._q(
            """
            INSERT INTO garmin_activity_laps (
                activity_id, lap_idx, distance_m, duration_s, moving_duration_s,
                avg_hr, max_hr, avg_pace_min_per_km, avg_speed_mps,
                elevation_gain_m, elevation_loss_m, avg_cadence, avg_power
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                activity_id, lap["lap_idx"], lap["distance_m"], lap["duration_s"],
                lap["moving_duration_s"], lap["avg_hr"], lap["max_hr"],
                lap["avg_pace_min_per_km"], lap["avg_speed_mps"],
                lap["elevation_gain_m"], lap["elevation_loss_m"],
                lap["avg_cadence"], lap["avg_power"],
            ),
        )


def _enrich_one(api, activity_id: int) -> bool:
    """Fetch and persist detailed data for a single activity. Returns True on success."""
    full = _safe_call(api.get_activity, activity_id)
    details = _safe_call(api.get_activity_details, activity_id)
    splits = _safe_call(api.get_activity_splits, activity_id)
    hr_zones = _safe_call(api.get_activity_hr_in_timezones, activity_id)
    weather = _safe_call(api.get_activity_weather, activity_id)

    # If every detail call failed (API down / transient), leave the row unmarked so a
    # later sync retries instead of recording an empty bundle as "enriched".
    if full is None and details is None and splits is None and hr_zones is None:
        return False

    raw_path = _dump_raw(
        "activity_detail", f"{activity_id}.json",
        {"activity": full, "details": details, "splits": splits, "hr_zones": hr_zones, "weather": weather},
    )

    summary = _merged_summary(full or {})
    laps = _parse_splits(splits)
    zones_parsed = _parse_hr_zones(hr_zones)
    weather_parsed = _parse_weather(weather)
    drift = _hr_drift_pct(details)

    if laps:
        _persist_laps(activity_id, laps)

    db._q(
        """
        UPDATE garmin_activities SET
            min_hr = COALESCE(?, min_hr),
            avg_speed_mps = COALESCE(?, avg_speed_mps),
            max_speed_mps = COALESCE(?, max_speed_mps),
            avg_cadence = COALESCE(?, avg_cadence),
            max_cadence = COALESCE(?, max_cadence),
            avg_power = COALESCE(?, avg_power),
            norm_power = COALESCE(?, norm_power),
            max_power = COALESCE(?, max_power),
            avg_respiration = COALESCE(?, avg_respiration),
            moving_duration_s = COALESCE(?, moving_duration_s),
            elevation_loss_m = COALESCE(?, elevation_loss_m),
            start_lat = COALESCE(?, start_lat),
            start_lon = COALESCE(?, start_lon),
            hr_zones_json = ?, splits_json = ?, weather_json = ?,
            hr_drift_pct = ?, detail_path = ?
        WHERE activity_id = ?
        """,
        (
            _as_float(summary.get("minHR")),
            _as_float(summary.get("averageSpeed")),
            _as_float(summary.get("maxSpeed")),
            _as_float(summary.get("averageRunCadence") or summary.get("averageBikeCadence")),
            _as_float(summary.get("maxRunCadence") or summary.get("maxBikeCadence")),
            _as_float(summary.get("averagePower")),
            _as_float(summary.get("normPower") or summary.get("normalizedPower")),
            _as_float(summary.get("maxPower")),
            _as_float(summary.get("avgRespirationRate")),
            _as_float(summary.get("movingDuration")),
            _as_float(summary.get("elevationLoss")),
            _as_float(summary.get("startLatitude")),
            _as_float(summary.get("startLongitude")),
            json.dumps(zones_parsed, ensure_ascii=False) if zones_parsed else None,
            json.dumps(laps, ensure_ascii=False) if laps else None,
            json.dumps(weather_parsed, ensure_ascii=False) if weather_parsed else None,
            drift, raw_path, activity_id,
        ),
    )
    return True


def enrich_activity_details(days: Optional[int] = None, limit: Optional[int] = None) -> dict:
    """Backfill detailed data for activities missing it (HR-tracked or distance-based only)."""
    if days is None:
        days = int(db.get_config("sync_window_days") or "90")
    api = auth.resume_client()
    since = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
    rows = db._qa(
        """
        SELECT activity_id FROM garmin_activities
        WHERE detail_path IS NULL
          AND substr(start_time_local, 1, 10) >= ?
          AND (distance_m > 0 OR avg_hr IS NOT NULL)
        ORDER BY start_time_utc DESC
        """,
        (since,),
    )
    if limit:
        rows = rows[:limit]
    enriched = 0
    for r in rows:
        try:
            if _enrich_one(api, int(r["activity_id"])):
                enriched += 1
        except Exception:
            pass
        time.sleep(0.5)
    return {"candidates": len(rows), "enriched": enriched}


def _persist_daily(d: date, api) -> bool:
    iso = d.isoformat()
    summary = _safe_call(api.get_user_summary, iso) or {}
    if not summary:
        return False  # fetch failed: keep what is already stored
    readiness = _safe_call(api.get_training_readiness, iso) or []
    sleep = _safe_call(api.get_sleep_data, iso) or {}
    hrv = _safe_call(api.get_hrv_data, iso) or {}

    raw_path = _dump_raw("daily", f"{iso}.json", {"summary": summary, "readiness": readiness, "sleep": sleep, "hrv": hrv})

    bb_max = _as_int(summary.get("bodyBatteryHighestValue"))
    bb_min = _as_int(summary.get("bodyBatteryLowestValue"))
    resting_hr = _as_int(summary.get("restingHeartRate"))
    steps = _as_int(summary.get("totalSteps"))
    stress_avg = _as_int(summary.get("averageStressLevel"))

    sleep_dto = (sleep or {}).get("dailySleepDTO") or {}
    sleep_seconds = _as_float(sleep_dto.get("sleepTimeSeconds"))
    sleep_hours = round(sleep_seconds / 3600.0, 2) if sleep_seconds else None
    sleep_scores = sleep_dto.get("sleepScores") or {}
    sleep_score = _as_int(sleep_scores.get("overall", {}).get("value")) if isinstance(sleep_scores, dict) else None
    sleep_deep_s = _as_int(sleep_dto.get("deepSleepSeconds"))
    sleep_light_s = _as_int(sleep_dto.get("lightSleepSeconds"))
    sleep_rem_s = _as_int(sleep_dto.get("remSleepSeconds"))
    sleep_awake_s = _as_int(sleep_dto.get("awakeSleepSeconds"))
    sleep_spo2 = _as_float(sleep_dto.get("averageSpO2Value"))
    sleep_resp = _as_float(sleep_dto.get("averageRespirationValue"))
    sleep_stress = _as_float(sleep_dto.get("avgSleepStress"))
    sleep_feedback = sleep_dto.get("sleepScoreFeedback") or None

    hrv_summary = (hrv or {}).get("hrvSummary") or {}
    hrv_avg = _as_float(hrv_summary.get("lastNightAvg") or hrv_summary.get("weeklyAvg"))
    hrv_status = hrv_summary.get("status")

    readiness_score = None
    if isinstance(readiness, list) and readiness:
        readiness_score = _as_int(readiness[0].get("score"))
    elif isinstance(readiness, dict):
        readiness_score = _as_int(readiness.get("score"))

    db._q(
        """
        INSERT INTO garmin_daily_stats (
            date, body_battery_max, body_battery_min, hrv_avg, hrv_status,
            sleep_hours, sleep_score, sleep_deep_s, sleep_light_s, sleep_rem_s,
            sleep_awake_s, sleep_spo2_avg, sleep_respiration_avg, sleep_stress_avg,
            sleep_score_feedback, training_readiness, resting_hr, steps,
            stress_avg, weight_kg, raw_path, distance_m
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                  (SELECT weight_kg FROM garmin_daily_stats WHERE date = ?), ?, ?)
        ON CONFLICT(date) DO UPDATE SET
            body_battery_max = COALESCE(excluded.body_battery_max, body_battery_max),
            body_battery_min = COALESCE(excluded.body_battery_min, body_battery_min),
            hrv_avg = COALESCE(excluded.hrv_avg, hrv_avg),
            hrv_status = COALESCE(excluded.hrv_status, hrv_status),
            sleep_hours = COALESCE(excluded.sleep_hours, sleep_hours),
            sleep_score = COALESCE(excluded.sleep_score, sleep_score),
            sleep_deep_s = COALESCE(excluded.sleep_deep_s, sleep_deep_s),
            sleep_light_s = COALESCE(excluded.sleep_light_s, sleep_light_s),
            sleep_rem_s = COALESCE(excluded.sleep_rem_s, sleep_rem_s),
            sleep_awake_s = COALESCE(excluded.sleep_awake_s, sleep_awake_s),
            sleep_spo2_avg = COALESCE(excluded.sleep_spo2_avg, sleep_spo2_avg),
            sleep_respiration_avg = COALESCE(excluded.sleep_respiration_avg, sleep_respiration_avg),
            sleep_stress_avg = COALESCE(excluded.sleep_stress_avg, sleep_stress_avg),
            sleep_score_feedback = COALESCE(excluded.sleep_score_feedback, sleep_score_feedback),
            training_readiness = COALESCE(excluded.training_readiness, training_readiness),
            resting_hr = COALESCE(excluded.resting_hr, resting_hr),
            steps = COALESCE(excluded.steps, steps),
            stress_avg = COALESCE(excluded.stress_avg, stress_avg),
            weight_kg = COALESCE(excluded.weight_kg, weight_kg),
            raw_path = COALESCE(excluded.raw_path, raw_path),
            distance_m = COALESCE(excluded.distance_m, distance_m)
        """,
        (
            iso, bb_max, bb_min, hrv_avg, hrv_status,
            sleep_hours, sleep_score, sleep_deep_s, sleep_light_s, sleep_rem_s,
            sleep_awake_s, sleep_spo2, sleep_resp, sleep_stress,
            sleep_feedback, readiness_score, resting_hr, steps,
            stress_avg, iso, raw_path, _as_float(summary.get("totalDistanceMeters")),
        ),
    )
    return True


def sync_daily_stats(days: int = 90) -> dict:
    api = auth.resume_client()
    today = datetime.now(timezone.utc).date()
    count = 0
    for i in range(days):
        d = today - timedelta(days=i)
        try:
            _persist_daily(d, api)
            count += 1
        except Exception:
            continue
        time.sleep(0.25)
    return {"days": count}


STEPS_HISTORY_DAYS = 730
_STEPS_BACKFILLED = "steps_history_synced"


def sync_steps_history(days: int) -> dict:
    """Daily steps and distance in bulk (28 days per request); two years on the first run."""
    api = auth.resume_client()
    today = date.today()
    span = days if db.get_config(_STEPS_BACKFILLED) else max(days, STEPS_HISTORY_DAYS)
    rows = _safe_call(api.get_daily_steps, (today - timedelta(days=span - 1)).isoformat(), today.isoformat())
    if rows is None:
        return {"days": 0}  # fetch failed: try the full range again next time
    count = 0
    for r in rows:
        iso, steps = r.get("calendarDate"), _as_int(r.get("totalSteps"))
        if not iso or not steps:
            continue
        db._q(
            """
            INSERT INTO garmin_daily_stats (date, steps, distance_m) VALUES (?, ?, ?)
            ON CONFLICT(date) DO UPDATE SET
                steps = MAX(COALESCE(steps, 0), excluded.steps),
                distance_m = COALESCE(excluded.distance_m, distance_m)
            """,
            (iso, steps, _as_float(r.get("totalDistance"))),
        )
        count += 1
    db.set_config(_STEPS_BACKFILLED, "1")
    return {"days": count}


def sync_all(days: Optional[int] = None) -> dict:
    if days is None:
        cfg = db.get_config("sync_window_days") or "90"
        days = int(cfg)
    act = sync_activities(days=days)
    daily = sync_daily_stats(days=days)
    steps = sync_steps_history(days=days)
    ex_backfill = _backfill_exercise_sets(days=days)
    sleep_backfill = _backfill_sleep_components(days=days)
    detail = enrich_activity_details(days=days)
    db.set_config("last_sync_at", datetime.now(timezone.utc).isoformat())
    return {
        "activities": act, "daily": daily, "steps": steps, "days": days,
        "ex_backfill": ex_backfill, "sleep_backfill": sleep_backfill,
        "detail": detail,
    }


def recent_activities(limit: int = 20) -> list[dict]:
    rows = db._qa("SELECT * FROM garmin_activities ORDER BY start_time_utc DESC LIMIT ?", (limit,))
    return [dict(r) for r in rows]


def activity_laps(activity_id: int) -> list[dict]:
    rows = db._qa(
        "SELECT * FROM garmin_activity_laps WHERE activity_id = ? ORDER BY lap_idx", (activity_id,)
    )
    return [dict(r) for r in rows]


def _backfill_exercise_sets(days: int = 90) -> dict:
    """Re-read raw activity JSON files and populate exercise_sets_json for existing rows."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).date()
    rows = db._qa(
        "SELECT activity_id, start_time_local, raw_path FROM garmin_activities WHERE exercise_sets_json IS NULL AND raw_path IS NOT NULL"
    )
    updated = 0
    for r in rows:
        date_str = (r["start_time_local"] or "")[:10]
        try:
            if date_str and date_str < since.isoformat():
                continue
            raw_file = db.root() / r["raw_path"]
            if not raw_file.exists():
                continue
            a = json.loads(raw_file.read_text())
            ex_sets = _exercise_sets_json(a)
            if ex_sets:
                db._q("UPDATE garmin_activities SET exercise_sets_json = ? WHERE activity_id = ?", (ex_sets, r["activity_id"]))
                updated += 1
        except Exception:
            continue
    return {"updated": updated}


def recent_daily(limit: int = 14) -> list[dict]:
    rows = db._qa("SELECT * FROM garmin_daily_stats ORDER BY date DESC LIMIT ?", (limit,))
    return [dict(r) for r in rows]


def _backfill_sleep_components(days: int = 90) -> dict:
    """Re-read raw daily JSON files and populate sleep component columns for existing rows."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
    rows = db._qa(
        "SELECT date, raw_path FROM garmin_daily_stats WHERE sleep_deep_s IS NULL AND raw_path IS NOT NULL AND date >= ?",
        (since,),
    )
    updated = 0
    for r in rows:
        try:
            raw_file = db.root() / r["raw_path"]
            if not raw_file.exists():
                continue
            data = json.loads(raw_file.read_text())
            sleep_dto = (data.get("sleep") or {}).get("dailySleepDTO") or {}
            deep = _as_int(sleep_dto.get("deepSleepSeconds"))
            light = _as_int(sleep_dto.get("lightSleepSeconds"))
            rem = _as_int(sleep_dto.get("remSleepSeconds"))
            awake = _as_int(sleep_dto.get("awakeSleepSeconds"))
            spo2 = _as_float(sleep_dto.get("averageSpO2Value"))
            resp = _as_float(sleep_dto.get("averageRespirationValue"))
            stress = _as_float(sleep_dto.get("avgSleepStress"))
            feedback = sleep_dto.get("sleepScoreFeedback") or None
            if any(v is not None for v in [deep, light, rem, awake]):
                db._q(
                    "UPDATE garmin_daily_stats SET sleep_deep_s=?, sleep_light_s=?, sleep_rem_s=?, sleep_awake_s=?, sleep_spo2_avg=?, sleep_respiration_avg=?, sleep_stress_avg=?, sleep_score_feedback=? WHERE date=?",
                    (deep, light, rem, awake, spo2, resp, stress, feedback, r["date"]),
                )
                updated += 1
        except Exception:
            continue
    return {"updated": updated}
