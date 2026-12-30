import json
from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db, v2
from app.v2 import readiness, training

TODAY = date.today()


def ago(days: int) -> str:
    return (TODAY - timedelta(days=days)).isoformat()


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(db, "_conn", None)
    monkeypatch.setattr(training, "PROGRAM_PATH", tmp_path / "missing.json")
    v2.init()
    yield
    db._conn.close()


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(training.router, prefix="/api/v2")
    return TestClient(app)


def daily(days: int, sleep=8.0, hrv=45.0, rhr=52):
    db._q("INSERT INTO garmin_daily_stats (date, sleep_hours, sleep_score, hrv_avg, resting_hr) "
          "VALUES (?, ?, 85, ?, ?)", (ago(days), sleep, hrv, rhr))


def history():
    for i in range(1, 15):
        daily(i)


def garmin(activity_id: int, days: int, sport="strength_training", sets=None, load=50):
    start = f"{ago(days)} 18:00:00"
    db._q("INSERT INTO garmin_activities (activity_id, start_time_local, start_time_utc, sport, "
          "duration_s, training_load, exercise_sets_json, hr_zones_json) VALUES (?, ?, ?, ?, 3600, ?, ?, ?)",
          (activity_id, start, start, sport, load, json.dumps(sets) if sets else None,
           json.dumps([{"zone": 2, "minutes": 20.0}])))


def bss(reps_total, weight):
    return [{"name": "DUMBBELL_BULGARIAN_SPLIT_SQUAT", "sets": 3, "reps": reps_total, "max_weight_kg": weight}]


def first_exercise(client):
    return client.get("/api/v2/workout/next").json()["exercises"][0]


def test_readiness_without_data_is_unknown():
    result = readiness.assess(None)
    assert (result["score"], result["verdict"], result["data_date"]) == (None, "unknown", None)


def test_stale_data_is_unknown_and_names_the_date():
    daily(10)
    result = readiness.assess(None)
    assert result["verdict"] == "unknown" and result["data_date"] == ago(10)
    assert (TODAY - timedelta(days=10)).strftime("%d.%m.%Y") in result["reasons"][0]


def test_good_day_is_go_and_bad_night_is_rest():
    history()
    daily(0)
    assert readiness.assess(None)["verdict"] == "go"
    db._q("UPDATE garmin_daily_stats SET sleep_hours = 5, hrv_avg = 30, resting_hr = 60 WHERE date = ?", (ago(0),))
    assert readiness.assess(None)["verdict"] == "rest"


def test_strength_yesterday_and_sick_mode():
    history()
    daily(0)
    garmin(1, 1)
    assert readiness.assess(None)["verdict"] == "rest"  # the day after strength is always rest
    db.set_config("mode", "sick")
    assert readiness.assess(None)["verdict"] == "rest"


def test_todays_strength_session_means_enough_for_today():
    history()
    daily(0)
    garmin(1, 0)
    result = readiness.assess(None)
    assert result["verdict"] == "rest" and result["title"] == "Na dziś wystarczy"
    assert result["reasons"][0].startswith("Dziś już: siłownia 60 min")


def test_short_strength_session_is_not_done_and_does_not_end_the_day(client):
    history()
    daily(0)
    garmin(1, 0, load=20)
    db._q("UPDATE garmin_activities SET duration_s = 600 WHERE activity_id = 1")
    assert readiness.assess(None)["title"] != "Na dziś wystarczy"
    week = client.get("/api/v2/training/week").json()
    assert week["strength_sessions"] == 0 and not any(d["strength"] for d in week["days"])
    db._q("UPDATE garmin_activities SET training_load = 120 WHERE activity_id = 1")
    assert readiness.assess(None)["title"] == "Na dziś wystarczy"  # a hard load still counts


def test_manual_session_without_duration_counts(client):
    client.post("/api/v2/workouts", json={"date": ago(0)})
    assert client.get("/api/v2/training/week").json()["strength_sessions"] == 1


def test_walks_do_not_inflate_training_and_come_last(client):
    garmin(1, 0, sport="walking")
    garmin(2, 0, sport="cycling")
    garmin(3, 0)
    assert [i["sport"] for i in client.get("/api/v2/activities").json()["items"]] == \
        ["strength_training", "cycling", "walking"]
    week = client.get("/api/v2/training/week").json()
    today = week["days"][TODAY.weekday()]
    assert (today["activities"], today["minutes"], today["walk_minutes"]) == (2, 120, 60)
    assert (week["minutes_total"], week["walk_minutes"], week["cardio_sessions"], week["z2_minutes"]) == (120, 60, 1, 40)


def test_reps_progress_before_weight(client):
    garmin(1, 3, sets=bss(30, 12))
    assert (first_exercise(client)["weight_kg"], first_exercise(client)["reps"]) == (12, "11")


def test_weight_goes_up_at_top_of_range(client):
    garmin(1, 3, sets=bss(36, 12))
    exercise = first_exercise(client)
    assert (exercise["weight_kg"], exercise["reps"]) == (14.5, "8")
    assert exercise["last"] == {"date": ago(3), "weight_kg": 12, "reps": 12}


def test_easy_day_drops_a_set_and_holds_weight(client):
    history()
    daily(0, sleep=6.5, hrv=38)
    garmin(1, 3, sets=bss(36, 12))
    exercise = first_exercise(client)
    assert (exercise["sets"], exercise["weight_kg"]) == (2, 12)


def test_return_after_break_is_lighter(client):
    garmin(1, 30, sets=bss(36, 20))
    assert first_exercise(client)["weight_kg"] == 17.5


def test_implausible_garmin_load_is_ignored(client, tmp_path, monkeypatch):
    program = {"exercises": [{**training.DEFAULT_PROGRAM["exercises"][0], "weight_kg": 12}]}
    (tmp_path / "p.json").write_text(json.dumps(program))
    monkeypatch.setattr(training, "PROGRAM_PATH", tmp_path / "p.json")
    garmin(1, 3, sets=bss(30, 50))  # really a deadlift, mislabelled
    assert first_exercise(client)["last"] is None


def test_workout_log_roundtrip_feeds_next_workout(client):
    created = client.post("/api/v2/workouts", json={"date": ago(1), "rpe": 7, "sets": [
        {"exercise": "split_squat", "set_idx": i, "reps": 9, "weight_kg": 14} for i in range(3)]}).json()
    assert created["volume_kg"] == 378
    assert created.pop("garmin")["status"] == "skipped"  # Garmin is not connected in tests
    assert client.get("/api/v2/workouts").json()["items"] == [created]
    assert first_exercise(client)["last"] == {"date": ago(1), "weight_kg": 14, "reps": 9}
    assert client.delete(f"/api/v2/workouts/{created['id']}").status_code == 200
    assert client.delete(f"/api/v2/workouts/{created['id']}").status_code == 404
    assert client.post("/api/v2/workouts", json={"date": "wczoraj"}).status_code == 400


def test_activities_and_week(client):
    garmin(1, 0)
    client.post("/api/v2/workouts", json={"date": ago(0), "duration_min": 40})
    item = client.get("/api/v2/activities").json()["items"][0]
    assert item["duration_min"] == 60 and item["zones"] == [{"zone": 2, "seconds": 1200}]
    week = client.get("/api/v2/training/week").json()
    assert (week["strength_sessions"], week["minutes_total"], week["z2_minutes"]) == (1, 60, 20)
    assert len(week["days"]) == 7
