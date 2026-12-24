import json
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db
from app.v2 import init, performance


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(db, "_conn", None)
    init()
    app = FastAPI()
    app.include_router(performance.router)
    yield TestClient(app)
    db._conn.close()


def _add(tmp_path, d: date, hrv=45.0, rhr=52, hours=7.5, resp=15.0, steps=5000):
    ms = int(datetime(d.year, d.month, d.day, 7, 0, tzinfo=timezone.utc).timestamp() * 1000)
    raw = tmp_path / f"{d}.json"
    raw.write_text(json.dumps({"sleep": {"dailySleepDTO": {"sleepEndTimestampLocal": ms}}}))
    db._q("INSERT OR REPLACE INTO garmin_daily_stats (date, hrv_avg, resting_hr, sleep_hours, "
          "sleep_respiration_avg, steps, raw_path) VALUES (?, ?, ?, ?, ?, ?, ?)",
          (d.isoformat(), hrv, rhr, hours, resp, steps, str(raw)))


def _month(tmp_path, days=29):
    for i in range(days):
        _add(tmp_path, date.today() - timedelta(days=i))


def test_empty_is_null(client):
    body = client.get("/performance").json()
    assert body["data_date"] is None
    assert body["recovery"]["score"] is None and body["recovery"]["band"] is None
    assert body["strain"]["score"] is None and body["strain"]["target_low"] is None
    assert body["sleep"]["performance_pct"] is None and body["sleep"]["recommended_bedtime"] is None
    assert body["sleep"]["need_h"] == 7.5
    assert {m["state"] for m in body["monitor"]} == {"unknown"}
    report = client.get("/report/weekly").json()
    assert report["recovery_avg"] is None and report["strength_sessions"] is None and report["wins"] == []


def test_thin_baseline_gives_no_score(client, tmp_path):
    _month(tmp_path, days=4)
    body = client.get("/performance").json()
    assert body["recovery"]["score"] is None
    assert body["monitor"][0]["value"] == 45 and body["monitor"][0]["low"] is None


def test_recovery_at_and_below_baseline(client, tmp_path):
    _month(tmp_path)
    normal = client.get("/performance").json()
    assert normal["recovery"]["band"] == "green"
    assert (normal["strain"]["target_low"], normal["strain"]["target_high"]) == (10, 14)
    assert normal["sleep"]["performance_pct"] == 100
    assert (normal["sleep"]["wake_time"], normal["sleep"]["recommended_bedtime"]) == ("07:00", "23:30")

    _add(tmp_path, date.today(), hrv=32.0, rhr=60, hours=5.0, resp=17.0)
    bad = client.get("/performance").json()
    assert bad["recovery"]["band"] == "red"
    assert bad["sleep"]["need_h"] > 7.5
    states = {m["key"]: m["state"] for m in bad["monitor"]}
    assert states["hrv"] == "below" and states["resting_hr"] == "above" and states["spo2"] == "unknown"


def test_strain_grows_logarithmically_with_zones_and_strength(client, tmp_path):
    _month(tmp_path)
    before = client.get("/performance").json()["strain"]["score"]
    zones = json.dumps([{"zone": 3, "minutes": 60.0, "low_bpm": 155}])
    db._q("INSERT INTO garmin_activities (activity_id, start_time_local, start_time_utc, sport, duration_s, "
          "hr_zones_json) VALUES (1, ?, '', 'cycling', 3600, ?)", (f"{date.today()} 10:00:00", zones))
    ride = client.get("/performance").json()["strain"]["score"]
    db._q("INSERT INTO gym_sessions (date, duration_min, created_at) VALUES (?, 60, '')",
          (date.today().isoformat(),))
    both = client.get("/performance").json()["strain"]["score"]
    assert before < ride < both <= 21
    assert both - ride < ride - before


def test_history_and_report(client, tmp_path):
    _month(tmp_path, days=40)
    days = client.get("/performance/history?days=10").json()["days"]
    assert len(days) == 10 and days[-1]["date"] == date.today().isoformat()
    assert days[0]["recovery"] is not None and days[0]["sleep_pct"] == 100
    report = client.get("/report/weekly").json()
    assert report["sleep_avg_h"] == 7.5 and report["strength_sessions"] == 0
    assert report["weight_change_kg"] is None and report["avg_deficit_kcal"] is None
    assert report["focus"].startswith("Siła")


def test_journal_roundtrip_and_validation(client):
    body = client.put("/journal", json={"date": "2026-01-02", "values": {"alcohol": 1, "stress": 4}}).json()
    values = {i["key"]: i["value"] for i in body["items"]}
    assert values["alcohol"] == 1 and values["stress"] == 4 and values["travel"] is None
    client.put("/journal", json={"date": "2026-01-02", "values": {"alcohol": None}})
    assert client.get("/journal?date=2026-01-02").json()["items"][0]["value"] is None
    assert client.put("/journal", json={"values": {"nope": 1}}).status_code == 400
    assert client.put("/journal", json={"values": {"stress": 9}}).status_code == 400


def test_insights_need_five_days_each(client, tmp_path):
    for i in range(60):
        d = date.today() - timedelta(days=i)
        # Entry on day i, HRV drops the following morning.
        drank = (i + 1) % 4 == 0
        _add(tmp_path, d, hrv=34.0 if drank else 46.0)
    for i in range(1, 9):
        day = (date.today() - timedelta(days=i)).isoformat()
        client.put("/journal", json={"date": day, "values": {"alcohol": int(i % 4 == 0)}})
    assert client.get("/journal/insights").json()["items"] == []
    for i in range(9, 29):
        day = (date.today() - timedelta(days=i)).isoformat()
        client.put("/journal", json={"date": day, "values": {"alcohol": int(i % 4 == 0)}})
    item = client.get("/journal/insights").json()["items"][0]
    assert item["key"] == "alcohol" and item["effect_pct"] < -10 and item["n_with"] >= 5
