from datetime import datetime, timedelta, timezone

from app import db
from app.v2 import scheduler


def test_runs_only_every_six_hours(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(db, "_conn", None)
    calls = []

    def sync():
        calls.append(1)
        return {"results": [{"source": "garmin", "ok": False}]}

    assert scheduler.run_if_due(sync)
    assert not scheduler.run_if_due(sync)
    db.set_config(scheduler.KEY, (datetime.now(timezone.utc) - timedelta(hours=7)).isoformat())
    assert scheduler.run_if_due(sync)
    assert len(calls) == 2
    db.conn()
    db._conn.close()
