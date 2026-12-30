import json
from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db, v2
from app.v2 import llm, plan, readiness, reviews, training

TODAY = date.today()


def ago(days: int) -> str:
    return (TODAY - timedelta(days=days)).isoformat()


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(db, "_conn", None)
    monkeypatch.setattr(training, "PROGRAM_PATH", tmp_path / "missing.json")
    monkeypatch.setattr(plan, "PROGRAM_PATH", tmp_path / "missing.json")
    v2.init()
    yield
    db._conn.close()


@pytest.fixture
def calls(monkeypatch):
    made = []

    def complete(system, dynamic, history, text, image=None):
        made.append(json.loads(text))
        return llm.ChatOutput(reply=f"ocena {len(made)}"), "test-model", ""

    monkeypatch.setattr(llm, "complete", complete)
    monkeypatch.setattr(reviews, "usable", lambda: True)
    return made


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(reviews.router, prefix="/api/v2")
    return TestClient(app)


def garmin(activity_id, days, sport="strength_training", minutes=60):
    start = f"{ago(days)} 18:00:00"
    db._q("INSERT INTO garmin_activities (activity_id, start_time_local, start_time_utc, sport, duration_s) "
          "VALUES (?, ?, ?, ?, ?)", (activity_id, start, start, sport, minutes * 60))


def test_recent_workouts_are_assessed_once_and_walks_and_backlog_are_not(calls, client):
    garmin(1, 0)
    garmin(2, 1, "indoor_cycling")
    garmin(3, 0, "walking")
    garmin(4, 9, "cycling")
    reviews.auto()
    reviews.auto()
    assert len(calls) == 2
    items = client.get("/api/v2/reviews").json()["items"]
    assert [(i["key"], bool(i["text"])) for i in items] == [
        (f"strength:{ago(0)}", True), ("activity:2", True), ("activity:4", False)]


def test_assessment_changes_only_on_request(calls, client):
    garmin(1, 0)
    reviews.auto()
    key = f"strength:{ago(0)}"
    assert client.post("/api/v2/reviews", json={"key": key}).json()["text"] == "ocena 2"
    reviews.auto()
    assert client.get("/api/v2/reviews").json()["items"][0]["text"] == "ocena 2"
    assert client.post("/api/v2/reviews", json={"key": "activity:999"}).status_code == 404


def test_failed_model_call_stores_nothing(calls, monkeypatch, client):
    def fail(*args, **kwargs):
        raise llm.LLMError("boom")

    monkeypatch.setattr(llm, "complete", fail)
    garmin(1, 0)
    reviews.auto()
    assert client.get("/api/v2/reviews").json()["items"][0]["text"] is None


def test_day_after_strength_is_rest_but_next_targets_stay():
    garmin(1, 1)
    for i in range(1, 15):
        db._q("INSERT INTO garmin_daily_stats (date, sleep_hours, sleep_score, hrv_avg, resting_hr) "
              "VALUES (?, 8, 85, 45, 52)", (ago(i - 1),))
    result = readiness.assess(None)
    assert (result["verdict"], result["next_verdict"]) == ("rest", "go")
    today = next(d for d in plan.build_week(TODAY)["days"] if d["date"] == ago(0))
    assert today["kind"] == "rest"
    assert training.get_next_workout()["title"] == "Dziś odpoczynek"
