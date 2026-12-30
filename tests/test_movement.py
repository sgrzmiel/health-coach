from datetime import date

import pytest

from app import db
from app.garmin import auth, sync
from app.v2 import movement

TODAY = date(2026, 3, 11)  # Wednesday


@pytest.fixture(autouse=True)
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(db, "_conn", None)
    monkeypatch.setattr(movement, "_today", lambda: TODAY)
    for day, steps, metres in (("2026-03-02", 5000, 4000), ("2026-03-04", 7000, 5000), ("2026-03-05", 90000, 1),
                               ("2026-03-09", 10000, 8000), ("2026-03-10", 14000, 11000), ("2026-03-11", 2000, 1500)):
        db._q("INSERT INTO garmin_daily_stats (date, steps, distance_m) VALUES (?, ?, ?)", (day, steps, metres))


def test_week_counts_today_in_total_but_not_in_average():
    week = movement.get_movement("week", 0)
    assert week["total"]["steps"] == 26000 and week["total"]["km"] == 20.5
    assert week["total"]["avg_steps"] == 12000
    assert week["today"] == {"steps": 2000, "km": 1.5}
    assert len(week["bars"]) == 7 and week["has_older"] is True


def test_running_week_compares_with_finished_days_of_previous_one():
    # Monday and Tuesday only, as today is still running.
    assert movement.get_movement("week", 0)["previous"]["steps"] == 5000
    assert movement.get_movement("week", 1)["total"]["steps"] == 102000


def test_year_has_a_bar_per_month():
    year = movement.get_movement("year", 0)
    assert len(year["bars"]) == 12 and year["bars"][2]["steps"] == 128000 and year["bars"][0]["steps"] is None


def test_history_is_long_only_on_first_sync(monkeypatch):
    spans = []

    class Api:
        def get_daily_steps(self, start, end):
            spans.append((date.fromisoformat(end) - date.fromisoformat(start)).days + 1)
            return [{"calendarDate": "2025-01-01", "totalSteps": 3000, "totalDistance": 2200},
                    {"calendarDate": "2025-01-02", "totalSteps": None}]

    monkeypatch.setattr(auth, "resume_client", lambda: Api())
    assert sync.sync_steps_history(30) == {"days": 1}
    sync.sync_steps_history(30)
    assert spans == [730, 30]
