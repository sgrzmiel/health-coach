"""Sending entries on to Garmin. The client is a fake; conftest blocks the real one."""

from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db, v2
from app.garmin import auth
from app.v2 import core, labs, push, training

TODAY = date.today().isoformat()
PAST = (date.today() - timedelta(days=3)).isoformat()


class FakeGarmin:
    def __init__(self):
        self.calls, self.bp, self.weights, self.activities, self.sets = [], [], [], [], {}
        self.workouts, self.fail = {}, None

    def _call(self, name, *args):
        if self.fail == name:
            raise ConnectionError("boom")
        self.calls.append((name, args))

    def names(self):
        return [n for n, _ in self.calls]

    def get_user_timezone(self):
        return "Europe/Warsaw"

    def get_blood_pressure(self, start, end):
        return {"measurementSummaries": [{"measurements": self.bp}]}

    def set_blood_pressure(self, sys, dia, pulse, timestamp="", notes=""):
        self._call("set_bp", sys, dia, pulse, timestamp)
        self.bp.append({"systolic": sys, "diastolic": dia, "pulse": pulse,
                        "measurementTimestampLocal": timestamp or f"{TODAY}T08:00:00"})

    def get_daily_weigh_ins(self, day):
        return {"dateWeightList": self.weights}

    def add_weigh_in(self, kg, unit, timestamp=""):
        self._call("add_weigh_in", kg, timestamp)
        self.weights.append({"weight": kg * 1000})

    def get_activities_by_date(self, start, end):
        return [a for a in self.activities if a["startTimeLocal"][:10] == start]

    def create_manual_activity(self, start, zone, type_key, distance, minutes, name):
        self._call("create_activity", start, type_key, minutes)
        activity_id = 100 + len(self.activities)
        self.activities.append({"activityId": activity_id, "startTimeLocal": start,
                                "activityType": {"typeKey": type_key}})
        return {"activityId": activity_id}

    def set_activity_exercise_sets(self, activity_id, payload):
        self._call("set_sets", activity_id)
        self.sets[int(activity_id)] = payload["exerciseSets"]

    def get_workouts(self, start, limit, **kwargs):
        return [{"workoutId": i} for i in self.workouts]

    def upload_workout(self, payload):
        self._call("upload")
        workout_id = 500 + len(self.workouts)
        self.workouts[workout_id] = payload
        return {"workoutId": workout_id}

    def update_workout(self, workout_id, payload):
        self._call("update", workout_id)
        self.workouts[int(workout_id)] = payload

    def schedule_workout(self, workout_id, day):
        self._call("schedule", workout_id, day)
        return {"workoutScheduleId": 900}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(db, "_conn", None)
    monkeypatch.setattr(training, "PROGRAM_PATH", tmp_path / "missing.json")
    v2.init()
    app = FastAPI()
    for router in (core.router, labs.router, training.router, push.router):
        app.include_router(router, prefix="/api/v2")
    yield TestClient(app)
    db._conn.close()
    db._conn = None


@pytest.fixture
def garmin(monkeypatch):
    fake = FakeGarmin()
    monkeypatch.setattr(auth, "is_logged_in", lambda: True)
    monkeypatch.setattr(auth, "resume_client", lambda: fake)
    monkeypatch.setattr(push, "GARMIN", {
        "bench_press": {"category": "BENCH_PRESS", "name": "BARBELL_BENCH_PRESS"},
        "bss": {"category": "LUNGE", "name": ""},
        "plank": {"category": "PLANK", "name": "PLANK"},
    })
    return fake


def post_bp(client, day=PAST):
    return client.post("/api/v2/bp", json={"date": day, "time": "07:30", "sys": 124, "dia": 81, "pulse": 60}).json()


def log(client, day=TODAY, exercises=("Wyciskanie leżąc",)):
    return client.post("/api/v2/workouts", json={"date": day, "duration_min": 40, "sets": [
        {"exercise": e, "set_idx": 0, "reps": 8, "weight_kg": 50} for e in exercises]}).json()


def test_blood_pressure_sent_once(client, garmin):
    assert post_bp(client)["garmin"]["message"] == "Wysłano do Garmina."
    assert post_bp(client)["garmin"]["message"] == "Już jest w Garminie."
    assert garmin.calls == [("set_bp", (124, 81, 60, f"{PAST}T07:30:00"))]


def test_weight_sent_once(client, garmin):
    body = {"date": PAST, "kg": 82.4}
    assert client.post("/api/v2/weight", json=body).json()["garmin"]["status"] == "sent"
    assert client.post("/api/v2/weight", json=body).json()["garmin"]["status"] == "exists"
    assert garmin.names() == ["add_weigh_in"]


def test_failures_never_block_the_local_save(client, garmin):
    garmin.fail = "set_bp"
    saved = post_bp(client)
    assert saved["garmin"]["status"] == "error" and saved["id"]
    assert db._qone("SELECT COUNT(*) AS n FROM blood_pressure")["n"] == 1


def test_not_connected(client):
    assert post_bp(client)["garmin"]["status"] == "skipped"


def test_auto_send_off(client, garmin):
    assert client.put("/api/v2/push/settings", json={"auto": False}).json() == {"auto": False}
    assert post_bp(client)["garmin"]["status"] == "off"
    assert log(client)["garmin"]["status"] == "off"
    assert garmin.calls == []


def test_watch_activity_is_never_touched(client, garmin):
    garmin.activities.append({"activityId": 1, "startTimeLocal": f"{TODAY} 18:00:00",
                              "activityType": {"typeKey": "strength_training"}})
    assert log(client)["garmin"]["status"] == "exists"
    assert garmin.calls == []


def test_logged_workout_creates_activity_with_sets(client, garmin):
    saved = log(client, exercises=("Wyciskanie leżąc", "Przysiad bułgarski", "Coś własnego"))
    assert saved["garmin"]["status"] == "sent" and saved["garmin"]["skipped"] == ["Coś własnego"]
    bench, lunge = garmin.sets[100]
    assert (bench["weight"], bench["repetitionCount"]) == (50000, 8)
    assert bench["exercises"][0]["name"] == "BARBELL_BENCH_PRESS"
    assert lunge["exercises"][0]["category"] == "LUNGE" and lunge["exercises"][0]["name"] is None
    again = client.post(f"/api/v2/workouts/{saved['id']}/push").json()
    assert again["status"] == "exists"
    assert log(client)["garmin"]["status"] == "exists"  # a second log of the same day
    assert garmin.names() == ["create_activity", "set_sets"]


def test_retry_completes_a_half_sent_workout(client, garmin):
    garmin.fail = "set_sets"
    saved = log(client)
    assert saved["garmin"]["status"] == "error"
    garmin.fail = None
    assert client.post(f"/api/v2/workouts/{saved['id']}/push").json()["status"] == "sent"
    assert garmin.names() == ["create_activity", "set_sets"]


def test_send_to_watch_is_idempotent(client, garmin):
    first = client.post("/api/v2/workout/send", json={}).json()
    assert first["status"] == "sent" and first["skipped"]
    assert client.post("/api/v2/workout/send", json={}).json()["status"] == "exists"
    assert garmin.names() == ["upload", "schedule"]
    [payload] = garmin.workouts.values()
    assert payload["sportType"]["sportTypeKey"] == "strength_training"

    push.GARMIN["row"] = {"category": "ROW", "name": "DUMBBELL_ROW"}  # the session changed
    assert client.post("/api/v2/workout/send", json={}).json()["status"] == "sent"
    assert garmin.names() == ["upload", "schedule", "update"]

    garmin.workouts.clear()  # deleted in Garmin Connect
    assert client.post("/api/v2/workout/send", json={}).json()["status"] == "sent"
    assert garmin.names()[-2:] == ["upload", "schedule"]


def test_send_to_watch_retries_only_the_scheduling(client, garmin):
    garmin.fail = "schedule"
    assert client.post("/api/v2/workout/send", json={}).json()["status"] == "error"
    garmin.fail = None
    assert client.post("/api/v2/workout/send", json={}).json()["status"] == "sent"
    assert garmin.names() == ["upload", "schedule"]


def test_send_to_watch_validates(client, garmin):
    assert client.post("/api/v2/workout/send", json={"focus": "nope"}).status_code == 400
    assert client.post("/api/v2/workout/send", json={"day_id": "zz"}).status_code == 404


def test_real_garmin_is_unreachable():
    with pytest.raises(AssertionError):
        auth.resume_client()
    from garminconnect import Garmin

    with pytest.raises(AssertionError):
        Garmin()
