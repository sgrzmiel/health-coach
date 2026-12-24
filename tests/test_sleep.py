import json
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db
from app.v2 import init, sleep


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(db, "_conn", None)
    init()
    app = FastAPI()
    app.include_router(sleep.router)
    yield TestClient(app)
    db._conn.close()


def _ms(d: date, h: int, m: int) -> int:
    """Garmin-style local timestamp: wall clock encoded as UTC."""
    return int(datetime(d.year, d.month, d.day, h, m, tzinfo=timezone.utc).timestamp() * 1000)


def _add(tmp_path, d: date, hours: float, bed=(23, 0), wake=(7, 0), score=80):
    bed_day = d - timedelta(days=1) if bed[0] >= 12 else d
    raw = tmp_path / f"{d}.json"
    raw.write_text(json.dumps({"sleep": {"dailySleepDTO": {
        "sleepStartTimestampLocal": _ms(bed_day, *bed), "sleepEndTimestampLocal": _ms(d, *wake)}}}))
    db._q("INSERT INTO garmin_daily_stats (date, sleep_hours, sleep_score, sleep_deep_s, sleep_light_s, "
          "sleep_rem_s, raw_path) VALUES (?, ?, ?, 3600, 14400, 7200, ?)",
          (d.isoformat(), hours, score, str(raw)))


def test_empty(client):
    body = client.get("/sleep").json()
    assert body["last"] is None and body["nights"] == [] and body["debt_h_7d"] is None
    assert body["need_h"] == 7.5


def test_windows_times_and_debt(client, tmp_path):
    end = date.today() - timedelta(days=3)
    for i in range(10):
        _add(tmp_path, end - timedelta(days=i), 6.0 if i < 7 else 8.0,
             bed=(23, 50) if i % 2 else (0, 10))
    db._q("INSERT INTO garmin_daily_stats (date) VALUES (?)", (date.today().isoformat(),))
    body = client.get("/sleep?days=5").json()
    assert body["last"]["date"] == end.isoformat()
    assert body["last"]["bed_time"] == "00:10" and body["last"]["wake_time"] == "07:00"
    assert len(body["nights"]) == 5
    assert body["avg_7d"] == {"hours": 6.0, "score": 80.0, "deep_pct": 14.3, "rem_pct": 28.6}
    assert body["debt_h_7d"] == 10.5
    assert body["regularity"] == {"bed_std_min": 10, "wake_std_min": 0, "avg_bed": "00:00", "avg_wake": "07:00"}
    titles = [i["title"] for i in body["insights"]]
    assert "Za mało snu" in titles and "Regularny rytm" in titles
    assert not any("trening" in t.lower() for t in titles)


def test_need_from_config_and_missing_raw(client):
    db.set_config("sleep_need_h", "8")
    db._q("INSERT INTO garmin_daily_stats (date, sleep_hours) VALUES (?, 7)", (date.today().isoformat(),))
    body = client.get("/sleep").json()
    assert body["need_h"] == 8 and body["last"]["bed_time"] is None
    assert body["regularity"] is None and body["debt_h_7d"] is None


def test_late_activity_only_when_data_supports_it(client, tmp_path):
    end = date.today()
    for i in range(16):
        late = i % 2 == 0
        d = end - timedelta(days=i)
        _add(tmp_path, d, 6.5 if late else 8.0)
        hour = 20 if late else 10
        db._q("INSERT INTO garmin_activities (activity_id, start_time_local, start_time_utc, sport, duration_s) "
              "VALUES (?, ?, '', 'cycling', 3600)", (i, f"{d - timedelta(days=1)} {hour}:00:00"))
    titles = [i["title"] for i in client.get("/sleep").json()["insights"]]
    assert "Późne treningi a sen" in titles
