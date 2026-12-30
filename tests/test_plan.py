import json
from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db, v2
from app.v2 import plan

MONDAY = date(2027, 1, 11)  # winter


class Clock(date):
    now = MONDAY

    @classmethod
    def today(cls):
        return cls.now


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(db, "_conn", None)
    monkeypatch.setattr(plan, "PROGRAM_PATH", tmp_path / "program.json")
    monkeypatch.setattr(plan, "date", Clock)
    monkeypatch.setattr(plan.readiness, "assess", lambda *_: {"verdict": "go", "reasons": []})
    Clock.now = MONDAY
    v2.init()
    yield
    db._conn.close()


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(plan.router, prefix="/api/v2")
    return TestClient(app)


def activity(day: date, sport: str, minutes: int = 45, zones=None):
    start = f"{day.isoformat()} 18:00:00"
    db._q("INSERT INTO garmin_activities (start_time_local, start_time_utc, sport, duration_s, hr_zones_json) "
          "VALUES (?, ?, ?, ?, ?)", (start, start, sport, minutes * 60, json.dumps(zones) if zones else None))


def week(client, start=MONDAY):
    return client.get(f"/api/v2/plan?start={start.isoformat()}").json()


def weekdays(result, kind):
    return [i for i, d in enumerate(result["days"]) if d["kind"] == kind]


def cardio_minutes(result):
    return sum(d["duration_min"] for d in result["days"] if d["kind"] == "cardio")


def test_default_week(client):
    result = week(client)
    assert weekdays(result, "strength") == [0, 3]
    assert 5 in weekdays(result, "cardio") and len(weekdays(result, "cardio")) == 2
    long_day = result["days"][5]
    assert long_day["title"].startswith("Trenażer") and "130-144" in long_day["detail"]
    assert result["days"][1]["kind"] in ("walk", "cardio")
    assert result["summary"]["planned"] == 4 and result["rationale"]


def test_hr_range_comes_from_recorded_zones(client):
    activity(MONDAY - timedelta(days=90), "gravel_cycling",
             zones=[{"zone": 2, "low_bpm": 128}, {"zone": 3, "low_bpm": 146}])
    assert "128-145" in week(client)["days"][5]["detail"]


def test_strength_never_right_before_long_ride_and_48h_apart(client):
    client.put("/api/v2/plan/settings", json={"strength_per_week": 3, "strength_weekdays": [4, 5, 6]})
    days = weekdays(week(client), "strength")
    assert len(days) == 3 and not {4, 5} & set(days)
    assert all(b - a >= 2 for a, b in zip(days, days[1:]))


def test_volume_grows_in_small_steps_from_actual(client):
    for i in range(1, 5):
        for offset in (1, 3):
            activity(MONDAY - timedelta(weeks=i) + timedelta(days=offset), "indoor_cycling", 50)
    client.put("/api/v2/plan/settings", json={"strength_per_week": 0})
    assert 100 < cardio_minutes(week(client)) <= 115


def test_deload_on_fourth_week(client):
    for i in range(1, 4):
        for offset in (1, 3):
            activity(MONDAY - timedelta(weeks=i) + timedelta(days=offset), "indoor_cycling", 50)
    result = week(client)
    assert any("lżejszy" in r for r in result["rationale"])
    assert cardio_minutes(result) < 100


def test_missed_sessions_are_not_crammed(client):
    Clock.now = MONDAY + timedelta(days=2)
    result = week(client)
    assert result["days"][0]["status"] == "missed"
    assert weekdays(result, "strength") == [0, 3]
    assert result["summary"]["strength"] == 1


def test_session_done_on_another_day_moves_the_plan(client):
    activity(MONDAY + timedelta(days=2), "strength_training")
    Clock.now = MONDAY + timedelta(days=3)
    result = week(client)
    days = weekdays(result, "strength")
    assert days[0] == 2 and result["days"][2]["status"] == "done"
    assert len(days) == 2 and days[1] - 2 >= 2 and days[1] not in (4, 5)


@pytest.mark.parametrize("minutes,done", [(37, False), (38, True)])
def test_strength_needs_three_quarters_of_the_planned_time(client, minutes, done):
    activity(MONDAY, "strength_training", minutes)
    day = week(client)["days"][0]
    assert (day["status"] == "done") is done
    assert day["actual"].startswith(f"Siłownia {minutes} min")
    assert ("za krótko, liczy się od 38 min" in day["actual"]) is not done
    assert (MONDAY in plan.strength_days(MONDAY, MONDAY)) is done


def test_short_session_keeps_the_day_planned(client):
    activity(MONDAY, "strength_training", 10)
    result = week(client)
    assert result["days"][0]["status"] == "today" and weekdays(result, "strength") == [0, 3]


def test_cardio_is_measured_against_the_slot(client):
    long_day = MONDAY + timedelta(days=5)
    planned = week(client)["days"][5]["duration_min"]
    Clock.now = long_day
    activity(long_day, "indoor_cycling", int(planned * 0.75) - 1)
    day = week(client)["days"][5]
    assert day["status"] == "today" and "za krótko" in day["actual"] and long_day not in plan.cardio_days(MONDAY)
    activity(long_day, "indoor_cycling", 15)
    assert week(client)["days"][5]["status"] == "done" and long_day in plan.cardio_days(MONDAY)


def test_actual_lists_strength_then_cycling_and_walks_last(client):
    for sport in ("walking", "running", "cycling", "strength_training"):
        activity(MONDAY, sport, 60)
    assert week(client)["days"][0]["actual"] == "Siłownia 60 min, Rower 60 min, Bieg 60 min, Spacer 60 min"


def test_readiness_rest_and_easy(client, monkeypatch):
    monkeypatch.setattr(plan.readiness, "assess", lambda *_: {"verdict": "rest", "reasons": ["Sen 4 h."]})
    result = week(client)
    assert result["days"][0]["kind"] == "walk" and any("Sen 4 h." in r for r in result["rationale"])
    monkeypatch.setattr(plan.readiness, "assess", lambda *_: {"verdict": "easy", "reasons": []})
    assert "Dziś lżej" in week(client)["days"][0]["detail"]


@pytest.mark.parametrize("mode", ["sick", "break", "travel"])
def test_modes(client, mode):
    db.set_config("mode", mode)
    result = week(client)
    if mode == "sick":
        assert {d["kind"] for d in result["days"]} == {"rest"}
    elif mode == "break":
        assert {d["kind"] for d in result["days"]} == {"walk"}
    else:
        assert all(d["duration_min"] == 30 for d in result["days"] if d["kind"] in ("strength", "cardio"))


def test_program_day_ids_rotate_and_flat_shape_is_tolerated(client):
    assert week(client)["days"][0]["day_id"] is None
    plan.PROGRAM_PATH.write_text(json.dumps({"days": [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}]}))
    assert [d["day_id"] for d in week(client)["days"] if d["kind"] == "strength"] == ["a", "b"]


def test_override_and_reset(client):
    day = (MONDAY + timedelta(days=1)).isoformat()
    body = {"date": day, "kind": "strength", "title": "Moje"}
    assert client.put("/api/v2/plan/day", json=body).json()["overridden"]
    days = weekdays(week(client), "strength")
    assert 1 in days and len(days) == 2 and 0 not in days
    assert not client.delete(f"/api/v2/plan/day?date={day}").json()["overridden"]


def test_settings_validation(client):
    assert client.put("/api/v2/plan/settings", json={"long_weekday": 9}).status_code == 400
    assert client.put("/api/v2/plan/settings", json={"long_weekday": 6}).json()["long_weekday"] == 6
    assert client.get("/api/v2/plan/settings").json()["long_weekday"] == 6
