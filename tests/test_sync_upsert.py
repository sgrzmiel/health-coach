"""A partly failed Garmin sync must never erase stored data."""

from datetime import date

from app import db
from app.garmin import sync


class _Api:
    def __init__(self, summary=None, sleep=None):
        self.summary, self.sleep = summary, sleep

    def get_user_summary(self, _):
        if self.summary is None:
            raise RuntimeError("offline")
        return self.summary

    def get_sleep_data(self, _):
        if self.sleep is None:
            raise RuntimeError("offline")
        return self.sleep

    def get_training_readiness(self, _):
        raise RuntimeError("offline")

    def get_hrv_data(self, _):
        raise RuntimeError("offline")


def test_failed_fetch_keeps_stored_day(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(db, "_conn", None)
    monkeypatch.setattr(sync, "_dump_raw", lambda *a: "raw.json")
    db.conn()
    day = date(2026, 11, 20)
    full = _Api({"totalSteps": 9000}, {"dailySleepDTO": {"sleepTimeSeconds": 25200}})

    assert sync._persist_daily(day, full)
    assert not sync._persist_daily(day, _Api())  # everything fails
    assert sync._persist_daily(day, _Api({"totalSteps": 9500}))  # sleep fails

    row = db._qone("SELECT steps, sleep_hours FROM garmin_daily_stats WHERE date = ?", (day.isoformat(),))
    assert (row["steps"], row["sleep_hours"]) == (9500, 7.0)
    db.conn().close()
    db._conn = None
