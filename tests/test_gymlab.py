import json
from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db
from app.v2 import gymlab, training, variants
from app.v2.catalog import CATALOG, EQUIPMENT_LABELS, PATTERNS

TODAY = date.today()


def ago(days: int) -> str:
    return (TODAY - timedelta(days=days)).isoformat()


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(db, "_conn", None)
    monkeypatch.setattr(training, "PROGRAM_PATH", tmp_path / "program.json")
    db.conn()
    yield
    db._conn.close()


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(gymlab.router, prefix="/api/v2")
    app.include_router(training.router, prefix="/api/v2")
    return TestClient(app)


def garmin(activity_id: int, days: int, *sets):
    start = f"{ago(days)} 18:00:00"
    db._q("INSERT INTO garmin_activities (activity_id, start_time_local, start_time_utc, sport, "
          "exercise_sets_json) VALUES (?, ?, ?, 'strength_training', ?)",
          (activity_id, start, start, json.dumps(
              [{"name": n, "sets": 3, "reps": r, "max_weight_kg": w, "volume_kg": r * w} for n, r, w in sets])))


def workout(client, **params):
    return client.get("/api/v2/workout/next", params=params).json()


def keys(result):
    return [e["key"] for e in result["exercises"]]


def test_catalog_is_consistent():
    assert len(CATALOG) >= 50
    assert all(e["pattern"] in PATTERNS and set(e["equipment"]) <= set(EQUIPMENT_LABELS) for e in CATALOG.values())
    aliases = [a for e in CATALOG.values() for a in e["aliases"]]
    assert len(aliases) == len(set(aliases))
    used = {k for v in variants.VARIANTS.values() for slot, _ in v.get("slots", []) for k in slot.split()}
    assert used <= set(CATALOG)


def test_default_days_lead_with_split_squat(client):
    days = client.get("/api/v2/program").json()["days"]
    assert [d["id"] for d in days] == ["a", "b"]
    assert all(d["exercises"][0]["key"] == "split_squat" and d["exercises"][0]["rest_s"] > 0 for d in days)


def test_legacy_file_migrates_to_one_day_and_put_keeps_extras(client):
    legacy = {"title": "FBW", "exercises": [{**training.DEFAULT_PROGRAM["exercises"][0], "weight_kg": 16,
                                             "step_kg": 2, "skip_months": [1]}],
              "weekend_extras": [training._from_catalog("curl", weight_kg=18.5)]}
    training.PROGRAM_PATH.write_text(json.dumps(legacy))
    days = client.get("/api/v2/program").json()["days"]
    assert len(days) == 1 and days[0]["exercises"][0]["weight_kg"] == 16
    assert client.put("/api/v2/program", json={"days": days}).json()["days"] == days
    stored = json.loads(training.PROGRAM_PATH.read_text())
    first = stored["days"][0]["exercises"][0]
    assert (first["step_kg"], first["skip_months"], "weight_set_on" in first) == (2, [1], False)
    assert stored["weekend_extras"][0]["weight_kg"] == 18.5
    assert json.loads(training.PROGRAM_PATH.with_name("program.json.bak").read_text()) == legacy


def test_put_rejects_bad_programs_without_writing(client):
    days = client.get("/api/v2/program").json()["days"]
    a = days[0]["exercises"]
    for exercises in ([a[1], a[0]], [a[0], a[0]], [{**a[0], "key": "nope"}], [{**a[0], "sets": 0}], []):
        response = client.put("/api/v2/program", json={"days": [{**days[0], "exercises": exercises}]})
        assert response.status_code == 400, exercises
    assert not training.PROGRAM_PATH.exists()


def test_days_alternate_by_what_was_trained(client):
    assert workout(client)["day_id"] == "a"
    garmin(1, 4, ("BENCH_PRESS", 24, 40), ("ROMANIAN_DEADLIFT", 27, 50))
    assert workout(client)["day_id"] == "b"
    garmin(2, 2, ("LAT_PULLDOWN", 36, 20), ("FACE_PULL", 36, 16))
    result = workout(client)
    assert result["day_id"] == "a" and [d["id"] for d in result["days"]] == ["a", "b"]
    assert workout(client, day_id="b")["title"].startswith("FBW B")
    assert client.get("/api/v2/workout/next", params={"day_id": "x"}).status_code == 404


def test_history_e1rm_and_outliers(client):
    for i, weight in enumerate((40, 42.5, 45)):
        garmin(i + 1, 10 - i, ("BENCH_PRESS", 24, weight))
    garmin(9, 1, ("BENCH_PRESS", 24, 120))  # mislabelled
    points = client.get("/api/v2/exercises/bench_press/history").json()["points"]
    assert [p["top_weight_kg"] for p in points] == [40, 42.5, 45]
    assert points[-1]["e1rm_kg"] == 57.0 and points[-1]["volume_kg"] == 1080
    item = {e["key"]: e for e in client.get("/api/v2/exercises").json()["items"]}["bench_press"]
    assert item["best"]["e1rm_kg"] == 57.0 and item["last"]["weight_kg"] == 45
    assert item["available"] and item["in_program"]
    assert client.get("/api/v2/exercises/nope/history").status_code == 404


def test_edited_load_beats_older_log(client):
    garmin(1, 3, ("DUMBBELL_BULGARIAN_SPLIT_SQUAT", 30, 16))
    days = client.get("/api/v2/program").json()["days"]
    days[0]["exercises"][0]["weight_kg"] = 18
    client.put("/api/v2/program", json={"days": days})
    assert [workout(client, day_id=d)["exercises"][0]["weight_kg"] for d in ("a", "b")] == [18, 18]


def test_custom_exercise_and_equipment(client):
    created = client.post("/api/v2/exercises", json={"name": "Wiosło Pendlaya", "pattern": "horizontal_pull",
                                                     "equipment": ["sztanga"]}).json()
    assert created["key"] == "wioslo_pendlaya" and created["available"]
    assert client.post("/api/v2/exercises", json={"name": "Wiosło Pendlaya", "pattern": "core"}).status_code == 400

    def slam_available():
        return {e["key"]: e for e in client.get("/api/v2/exercises").json()["items"]}["ball_slam"]["available"]

    assert not slam_available()
    item = client.post("/api/v2/equipment", json={"name": "Slam ball 8 kg"}).json()
    assert slam_available()
    assert client.patch(f"/api/v2/equipment/{item['id']}", json={"detail": "x"}).json()["detail"] == "x"
    assert client.delete(f"/api/v2/equipment/{item['id']}").status_code == 200
    assert client.delete(f"/api/v2/equipment/{item['id']}").status_code == 404


LEG_PATTERNS = {"squat", "lunge", "hinge", "calf"}


def patterns(result):
    return [CATALOG["bss" if k == "split_squat" else k]["pattern"] for k in keys(result)]


def test_variants_are_balanced_sessions(client):
    full = workout(client)
    assert full["focus"] == "full" and [o["key"] for o in full["focus_options"]] == list(variants.VARIANTS)

    no_legs = workout(client, focus="no_legs")
    found = set(patterns(no_legs))
    assert not found & LEG_PATTERNS and "copenhagen" not in keys(no_legs)
    assert {"horizontal_push", "vertical_push", "horizontal_pull", "vertical_pull", "core"} <= found
    assert len(no_legs["exercises"]) >= 8 and no_legs["focus_note"]

    assert not set(patterns(workout(client, focus="upper"))) & (LEG_PATTERNS | {"core"})
    assert set(patterns(workout(client, focus="core"))) <= {"core", "carry"}
    for focus in ("legs", "short", "light"):
        assert workout(client, focus=focus)["exercises"][0]["key"] == "split_squat"
    short = workout(client, focus="short")["exercises"]
    assert len(short) == 4 and sum(e["sets"] for e in short) <= 10 and max(e["rest_s"] for e in short) <= 90
    assert client.get("/api/v2/workout/next", params={"focus": "arms"}).status_code == 400


def test_variants_respect_equipment(client):
    db._q("DELETE FROM equipment WHERE kind = 'cable'")
    result = workout(client, focus="upper")
    assert not {"lat_pulldown", "face_pull", "pushdown"} & set(keys(result))
    assert {"ring_row", "reverse_fly"} <= set(keys(result))


def test_light_variant_is_lighter_without_progression(client):
    garmin(1, 3, ("BENCH_PRESS", 30, 45))  # top of the range: full would add weight
    bench = {e["key"]: e for e in workout(client, focus="light")["exercises"]}["bench_press"]
    assert (bench["sets"], bench["weight_kg"], bench["reps"]) == (2, 35, "6-10")
