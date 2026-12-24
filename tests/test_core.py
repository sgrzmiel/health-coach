"""Core API and energy engine. Temp DB, no network."""

import json
from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db, v2
from app.v2 import core, llm
from app.v2 import energy as en

TODAY = date(2026, 12, 24)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(db, "_conn", None)
    monkeypatch.setattr(core, "_today", lambda: TODAY)
    monkeypatch.setattr(core, "_now_hour", lambda: 12)
    monkeypatch.setattr(llm, "ollama_available", lambda: False)
    monkeypatch.setattr(core.garmin_auth, "tokens_exist", lambda: False)
    v2.init()
    app = FastAPI()
    app.include_router(core.router, prefix="/api/v2")
    yield TestClient(app)
    db._conn.close()
    db._conn = None


def add_weights(end: date, n: int, start_kg: float, per_day: float):
    for i in range(n):
        day = end - timedelta(days=n - 1 - i)
        db._q("INSERT OR REPLACE INTO manual_weights (date, kg) VALUES (?, ?)",
              (day.isoformat(), start_kg + per_day * i))


def add_burn(tmp_path, day: date, total: float, hours: float = 24, bmr: float = 2150):
    part = bmr * hours / 24
    path = tmp_path / f"{day}.json"
    path.write_text(json.dumps({"summary": {
        "totalKilocalories": total, "bmrKilocalories": part, "activeKilocalories": total - part,
        "durationInMilliseconds": int(hours * 3_600_000), "includesWellnessData": True}}))
    db._q("INSERT OR REPLACE INTO garmin_daily_stats (date, steps, raw_path) VALUES (?, ?, ?)",
          (day.isoformat(), 9000, str(path)))


def add_food(day: date, kcal: float, protein: float = 100):
    db._q("INSERT OR REPLACE INTO fitatu_diary (date, calories, protein_g) VALUES (?, ?, ?)",
          (day.isoformat(), kcal, protein))


# -- engine -------------------------------------------------------------------


def test_ewma_gap_and_spike():
    d = date(2026, 1, 1)
    spike = en.ewma([(d, 80.0), (d + timedelta(1), 90.0)])
    assert spike[1] == pytest.approx(80 + 0.12 * 1.5)
    after_gap = en.ewma([(d, 90.0), (d + timedelta(60), 80.0)])
    assert after_gap[1] == pytest.approx(80.0, abs=0.01)


def test_rate_needs_span():
    d = date(2026, 1, 1)
    assert en.weekly_rate([(d + timedelta(i), 80.0) for i in range(10)]) is None
    pts = [(d + timedelta(i), 80 - 0.1 * i) for i in range(20)]
    assert en.weekly_rate(pts) == pytest.approx(-0.7)


def test_calibration_requires_complete_logs():
    d = date(2026, 1, 1)
    weights = [(d + timedelta(i), 80 - 0.05 * i) for i in range(28)]
    intake = {d + timedelta(i): 2200.0 for i in range(28)}
    tdee, avg = en.calibrate_tdee(weights, intake, 2600)
    assert avg == 2200 and tdee == pytest.approx(2200 + 0.05 * 7700)
    sparse = {k: v for k, v in intake.items() if k.day % 2}
    assert en.calibrate_tdee(weights, sparse, 2600) is None
    assert en.calibrate_tdee(weights, {k: 1000.0 for k in intake}, 2800) is None  # under-logged


def test_prediction_full_partial_and_history(client, tmp_path):
    for i in range(1, 15):
        add_burn(tmp_path, TODAY - timedelta(i), 2900)
    history = client.get("/api/v2/today").json()["energy"]
    assert history["predicted_burn_kcal"] == 2900 and history["burn_so_far_kcal"] is None

    add_burn(tmp_path, TODAY, 1500, hours=12)
    e = client.get("/api/v2/today").json()["energy"]
    # so far + half the BMR + typical activity (750) for 10 of 15 remaining active hours
    assert e["burn_so_far_kcal"] == 1500
    assert e["predicted_burn_kcal"] == 1500 + 1075 + 500
    assert e["burn_low"] <= e["predicted_burn_kcal"] <= e["burn_high"]
    assert e["budget_kcal"] == e["predicted_burn_kcal"] - 400

    past = client.get(f"/api/v2/today?date={TODAY - timedelta(1)}").json()["energy"]
    assert past["predicted_burn_kcal"] == past["burn_low"] == 2900


def test_partial_past_day_not_counted_as_full(client, tmp_path):
    for i in range(2, 12):
        add_burn(tmp_path, TODAY - timedelta(i), 2900)
    add_burn(tmp_path, TODAY - timedelta(1), 2200, hours=15)
    add_food(TODAY - timedelta(1), 2000)
    last = client.get("/api/v2/energy?days=5").json()["days"][-1]
    assert last["burn"] is None and last["deficit"] is None and last["complete"]


# -- API ----------------------------------------------------------------------


def test_empty_database(client):
    body = client.get("/api/v2/today").json()
    assert body["weight"]["trend_kg"] is None
    assert body["energy"]["predicted_burn_kcal"] is None and body["energy"]["remaining_kcal"] is None
    assert body["readiness"]["verdict"]
    assert client.get("/api/v2/weight").json()["points"] == []
    assert client.get("/api/v2/energy").json()["days"] == []
    assert len(client.get("/api/v2/health").json()["metrics"]) == 7


def test_stale_data(client, tmp_path):
    end = date(2026, 11, 28)
    add_weights(end, 30, 84.0, -0.07)
    for i in range(20):
        add_burn(tmp_path, end - timedelta(i), 2900)
    body = client.get("/api/v2/today").json()
    assert body["goal"]["eta_date"] is None and body["goal"]["pace_kg_per_week"] is None
    assert body["weight"]["latest_date"] == "2026-11-28"
    assert body["energy"]["burn_low"] < body["energy"]["predicted_burn_kcal"] < body["energy"]["burn_high"]
    assert body["insight"]["title"] == "Dane sprzed 26 dni"
    assert len(client.get("/api/v2/weight?days=30").json()["points"]) == 30
    steps = client.get("/api/v2/health").json()["metrics"][5]
    assert steps["latest_date"] == "2026-11-28" and steps["avg_7d"] == 9000


def test_intake_larger_source_and_eta(client, tmp_path):
    add_weights(TODAY, 30, 84.0, -0.07)
    add_food(TODAY, 1200, 60)
    db._q("INSERT INTO meals (date, name, kcal, protein_g, created_at) VALUES (?, 'x', 1500, 90, 'now')",
          (TODAY.isoformat(),))
    body = client.get("/api/v2/today").json()
    assert (body["energy"]["eaten_kcal"], body["energy"]["source"]) == (1500, "app")
    assert body["energy"]["protein_remaining_g"] == 30  # default target is 120 g
    assert body["goal"]["pace_kg_per_week"] == -0.49
    assert body["goal"]["eta_date"] > TODAY.isoformat()


def test_override_and_mode(client):
    assert client.put("/api/v2/today/burn", json={"date": TODAY.isoformat(), "kcal": 3000}).status_code == 200
    e = client.get("/api/v2/today").json()["energy"]
    assert (e["predicted_burn_kcal"], e["budget_kcal"]) == (3000, 2600)
    client.put("/api/v2/goals", json={"mode": "sick"})
    assert client.get("/api/v2/today").json()["energy"]["budget_kcal"] == 3000
    client.put("/api/v2/today/burn", json={"date": TODAY.isoformat(), "kcal": None})
    assert client.get("/api/v2/today").json()["energy"]["burn_override_kcal"] is None


def test_validation(client):
    bad = client.put("/api/v2/goals", json={"deficit_kcal": 300, "mode": "x"})
    assert bad.status_code == 400 and isinstance(bad.json()["detail"], str)
    assert client.get("/api/v2/goals").json()["deficit_kcal"] == 400
    assert client.post("/api/v2/weight", json={"date": "2027-01-01", "kg": 80}).status_code == 400
    assert client.post("/api/v2/weight", json={"date": "2026-12-20", "kg": 80.5}).status_code == 200
    assert client.get("/api/v2/today?date=nope").status_code == 400


def test_sync_isolates_failures(client, monkeypatch):
    calls = {}

    def boom(days):
        raise RuntimeError("secret-token")

    monkeypatch.setattr(core.garmin_auth, "tokens_exist", lambda: True)
    monkeypatch.setattr(core.withings, "is_connected", lambda: True)
    monkeypatch.setattr(core.fitatu, "is_connected", lambda: False)
    monkeypatch.setattr(core.garmin_sync, "sync_all", boom)
    monkeypatch.setattr(core.withings, "sync_measurements",
                        lambda days: calls.update(days=days) or {"inserted_days": 3})
    db._q("INSERT INTO withings_weights (date, weight_kg) VALUES ('2026-11-28', 82)")
    results = client.post("/api/v2/sync").json()["results"]
    assert [r["ok"] for r in results] == [False, True, False]
    assert calls["days"] == 40
    assert "secret-token" not in json.dumps(results)
