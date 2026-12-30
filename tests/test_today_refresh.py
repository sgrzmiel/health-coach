from datetime import date

import pytest

from app import db
from app.garmin import auth
from app.v2 import core
from app.v2 import energy as en


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(db, "_conn", None)
    monkeypatch.setattr(db, "ROOT", tmp_path)


def test_refresh_fetches_only_when_stored_data_is_old(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setitem(core._SOURCES, "garmin", (core._SOURCES["garmin"][0], lambda: True))
    monkeypatch.setattr(auth, "resume_client", lambda: "api")
    monkeypatch.setattr(core.garmin_sync, "_persist_daily", lambda d, api: calls.append(d) or True)

    assert core.post_today_refresh() == {"refreshed": True}
    (tmp_path / "today.json").write_text('{"summary": {"wellnessEndTimeLocal": "2026-12-25T19:40:00.0"}}')
    db._q("INSERT INTO garmin_daily_stats (date, raw_path) VALUES (?, 'today.json')", (date.today().isoformat(),))
    assert core.post_today_refresh() == {"refreshed": False}
    assert calls == [date.today()]
    assert core._burn_as_of(date.today()) == "19:40"


def test_resting_forecast_matches_the_watch():
    day = en.BurnDay(date.today(), total=2220, bmr=1675, active=545, hours=67260 / 3600, full=False)
    assert round(en.resting_forecast(day)) == 2697
