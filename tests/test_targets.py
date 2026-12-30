"""Goals: metrics from a temp DB, honest pace, primary goal in app_config, coach context."""

from __future__ import annotations

import json
from datetime import date, timedelta

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from app import db, v2
from app.v2 import coach, plan, targets, training

TODAY = date.today()
MONDAY = TODAY - timedelta(days=TODAY.weekday())


def ago(days: int) -> str:
    return (TODAY - timedelta(days=days)).isoformat()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(db, "_conn", None)
    monkeypatch.setattr(training, "PROGRAM_PATH", tmp_path / "program.json")
    v2.init()
    app = FastAPI()
    app.include_router(targets.router, prefix="/api/v2")
    yield TestClient(app)
    db._conn.close()


def weigh(first_kg: float, step_per_day: float, days: int = 28, end: int = 0) -> None:
    for i in range(days):
        db._q("INSERT INTO manual_weights (date, kg) VALUES (?, ?)",
              (ago(end + days - 1 - i), first_kg + step_per_day * i))


_ids = iter(range(1, 10_000))


def activity(day: str, sport: str, km: float = 0, z2_min: float = 0, vo2max=None) -> None:
    zones = json.dumps([{"zone": 2, "minutes": z2_min}]) if z2_min else None
    db._q("INSERT INTO garmin_activities (activity_id, start_time_local, start_time_utc, sport, distance_m, "
          "hr_zones_json, vo2max) VALUES (?, ?, ?, ?, ?, ?, ?)",
          (next(_ids), f"{day} 10:00:00", f"{day} 09:00:00", sport, km * 1000, zones, vo2max))


def items(client) -> dict:
    return {t["metric"]: t for t in client.get("/api/v2/targets").json()["items"]}


def test_seed_once_and_empty_data_is_unknown(client):
    got = items(client)
    assert list(got) == ["weight_kg", "strength_per_week", "z2_min_per_week", "longest_run_km"]
    assert got["weight_kg"]["id"] == 0 and got["weight_kg"]["primary"]
    for goal in got.values():
        assert goal["current_value"] is None and goal["progress"] is None and goal["pace"] == "unknown"
    for goal in got.values():
        if goal["id"]:
            assert client.delete(f"/api/v2/targets/{goal['id']}").status_code == 200
    assert list(items(client)) == ["weight_kg"]


def test_weekly_metrics_from_activities_and_gym_log(client):
    for week in range(1, 5):
        monday = MONDAY - timedelta(weeks=week)
        activity(monday.isoformat(), "strength_training")
        db._q("INSERT INTO gym_sessions (date, created_at) VALUES (?, '')", (monday.isoformat(),))  # same day
        db._q("INSERT INTO gym_sessions (date, created_at) VALUES (?, '')",
              ((monday + timedelta(days=3)).isoformat(),))
        activity((monday + timedelta(days=1)).isoformat(), "cycling", z2_min=60)
        activity((monday + timedelta(days=2)).isoformat(), "walking", z2_min=200)  # walks do not count
    activity(ago(0), "walking", z2_min=10)
    got = items(client)
    assert got["strength_per_week"]["current_value"] == 2
    assert got["strength_per_week"]["progress"] == 1 and got["strength_per_week"]["pace"] == "on"
    z2 = got["z2_min_per_week"]
    assert z2["current_value"] == 60 and z2["progress"] == 0.4 and z2["pace"] == "behind"
    assert z2["history"][-1]["value"] == 60
    assert got["longest_run_km"]["current_value"] is None  # never ran: unknown, not zero
    activity(ago(1), "running", km=7)
    run = items(client)["longest_run_km"]
    assert run["current_value"] == 7 and run["progress"] == pytest.approx(7 / 21.1, abs=0.001)


def test_stale_data_gives_no_progress_or_pace(client):
    weigh(86, -0.05, end=30)
    goal = items(client)["weight_kg"]
    assert goal["current_value"] is not None
    assert goal["progress"] is None and goal["pace"] == "unknown" and goal["required_per_week"] is None
    assert "Ostatnie dane" in goal["data_note"]


def test_weight_pace_and_safety_note(client):
    weigh(86, -0.07)
    db.set_config("goal_date", (TODAY + timedelta(weeks=30)).isoformat())
    goal = items(client)["weight_kg"]
    assert goal["pace"] == "ahead" and goal["required_per_week"] < 0 and targets.SAFETY_MARK not in goal["note"]
    soon = (TODAY + timedelta(weeks=3)).isoformat()
    fast = client.patch("/api/v2/targets/0", json={"deadline": soon, "note": "Na wiosnę"}).json()
    assert fast["pace"] == "behind" and targets.SAFETY_MARK in fast["note"]
    # Echoing the computed note back does not store it.
    client.patch("/api/v2/targets/0", json={"note": fast["note"]})
    assert db.get_config("goal_weight_note") == "Na wiosnę"


def test_thin_weight_data_has_unknown_pace(client):
    weigh(85, 0, days=2)
    db.set_config("goal_date", (TODAY + timedelta(weeks=20)).isoformat())
    goal = items(client)["weight_kg"]
    assert goal["pace"] == "unknown" and goal["required_per_week"] is not None


def test_primary_goal_is_app_config(client):
    weigh(85, 0)
    patched = client.patch("/api/v2/targets/0", json={"target_value": 80, "deadline": "2030-01-31"}).json()
    assert db.get_config("goal_weight_kg") == "80" and db.get_config("goal_date") == "2030-01-31"
    assert patched["title"] == "Waga 80 kg" and patched["start_value"] == 85 and patched["progress"] == 0
    db.set_config("goal_weight_kg", "79")
    assert items(client)["weight_kg"]["target_value"] == 79
    client.patch("/api/v2/targets/0", json={"deadline": None})
    assert db.get_config("goal_date") == ""
    assert client.delete("/api/v2/targets/0").status_code == 400
    assert client.patch("/api/v2/targets/0", json={"metric": "steps_avg"}).status_code == 400
    assert client.patch("/api/v2/targets/0", json={"target_value": 10}).status_code == 400


def test_crud_manual_e1rm_and_validation(client):
    post = lambda **body: client.post("/api/v2/targets", json=body)  # noqa: E731
    made = post(metric="manual", target_value=10, current_value=2, title="Podciągnięcia").json()
    assert made["start_value"] == 2 and made["progress"] == 0 and made["kind"] == "custom"
    done = client.patch(f"/api/v2/targets/{made['id']}", json={"current_value": 6}).json()
    assert done["current_value"] == 6 and done["progress"] == 0.5
    paused = client.patch(f"/api/v2/targets/{made['id']}", json={"status": "paused"}).json()
    assert paused["pace"] == "unknown"

    sid = db._q("INSERT INTO gym_sessions (date, created_at) VALUES (?, '')", (ago(2),)).lastrowid
    db._q("INSERT INTO gym_sets (session_id, exercise, set_idx, reps, weight_kg) VALUES (?, 'bench_press', 0, 6, 50)",
          (sid,))
    lift = post(metric="e1rm:bench_press", target_value=80).json()
    assert lift["current_value"] == 60 and lift["start_value"] == 60 and lift["unit"] == "kg"
    keys = {m["key"]: m for m in client.get("/api/v2/targets/metrics").json()["items"]}
    assert keys["e1rm:bench_press"]["current"] == 60 and keys["resting_hr"]["direction"] == "down"

    assert post(metric="nope", target_value=1).status_code == 400
    assert post(metric="steps_avg").status_code == 400
    assert post(metric="steps_avg", target_value="nan").status_code == 400
    assert post(metric="steps_avg", target_value=8000, deadline="x").status_code == 400
    assert client.patch("/api/v2/targets/999", json={}).status_code == 404


def test_daily_averages(client):
    for i in range(1, 8):
        db._q("INSERT INTO garmin_daily_stats (date, steps, resting_hr) VALUES (?, 9000, 52)", (ago(i),))
    goal = client.post("/api/v2/targets", json={"metric": "resting_hr", "target_value": 55}).json()
    assert goal["current_value"] == 52 and goal["pace"] == "on" and goal["progress"] == 1


def test_coach_context_has_goals_and_tolerates_missing_plan(client, monkeypatch):
    monkeypatch.setattr(coach, "_today_summary", lambda day: None)
    monkeypatch.setattr(plan, "router", APIRouter())
    data = json.loads(coach._dynamic_prompt(TODAY.isoformat()).split("\n", 1)[1])
    assert data["plan_tygodnia"] is None
    assert data["cele_aktywne"][0]["primary"] and "history" not in data["cele_aktywne"][0]

    router = APIRouter()

    @router.get("/plan")
    def get_plan(start: str = None):
        return {"week_start": start, "days": [{"date": start, "kind": "rest", "title": "Wolne"}], "summary": {}}

    monkeypatch.setattr(plan, "router", router)
    data = json.loads(coach._dynamic_prompt(TODAY.isoformat()).split("\n", 1)[1])
    assert data["plan_tygodnia"]["week_start"] == MONDAY.isoformat()
    assert data["plan_tygodnia"]["days"][0]["title"] == "Wolne"
