"""English mode (X-Lang / cookie). Temp DB, fake data, no network."""

import json
import re
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import db, v2
from app.v2 import coach, core, guides, i18n, i18n_data, llm, plan, readiness, targets, training, variants
from app.v2 import performance
from app.v2.catalog import CATALOG, EQUIPMENT_LABELS
from app.v2.guides_en import GUIDES_EN

TODAY = date.today()
EN = {"X-Lang": "en"}
PL = re.compile("[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]")


def ago(days: int) -> str:
    return (TODAY - timedelta(days=days)).isoformat()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(db, "_conn", None)
    program = tmp_path / "program.json"
    monkeypatch.setattr(training, "PROGRAM_PATH", program)
    monkeypatch.setattr(plan, "PROGRAM_PATH", program)
    monkeypatch.setattr(llm, "ollama_available", lambda: False)
    monkeypatch.setattr(core.garmin_auth, "tokens_exist", lambda: False)
    monkeypatch.setattr(coach, "SEED_PATH", tmp_path / "no-seed.json")
    monkeypatch.setattr(coach, "PROFILE_PATH", tmp_path / "no-profile.md")
    from app import auth, main

    monkeypatch.setattr(auth, "is_open_mode", lambda: True)
    db.conn()
    v2.init()
    yield TestClient(main.app)
    db._conn.close()
    db._conn = None


def seed() -> None:
    for i in range(0, 40):
        db._q("INSERT INTO garmin_daily_stats (date, steps, sleep_hours, sleep_score, hrv_avg, resting_hr, stress_avg,"
              " sleep_deep_s, sleep_light_s, sleep_rem_s, sleep_respiration_avg, sleep_spo2_avg)"
              " VALUES (?, 9000, ?, 80, 45, 52, 30, 3600, 14000, 5000, 14, 95)", (ago(i), 6.0 if i < 10 else 8.0))
        db._q("INSERT INTO manual_weights (date, kg) VALUES (?, ?)", (ago(i), 85 + i * 0.1))
    for i, sport in enumerate(("strength_training", "indoor_cycling", "running") * 6):
        start = f"{ago(i * 2 + 1)} 20:30:00"
        db._q("INSERT INTO garmin_activities (activity_id, start_time_local, start_time_utc, sport, name, duration_s,"
              " distance_m, training_load, vo2max, hr_zones_json) VALUES (?, ?, ?, ?, 'Ride', 3600, 8000, 80, 45, ?)",
              (i + 1, start, start, sport, json.dumps([{"zone": 2, "minutes": 30}])))
    for i in range(4):
        db._q("INSERT INTO blood_pressure (date, time, sys, dia, pulse) VALUES (?, '08:00', 138, 88, 60)", (ago(i),))
    for i in range(12):
        db._q("INSERT INTO journal_entries (date, key, value) VALUES (?, 'alcohol', ?)", (ago(i + 1), i % 2))


def strings(value, path=""):
    if isinstance(value, dict):
        for key, item in value.items():
            # Garmin's own Polish exercise name and the bilingual name lookup are meant to hold Polish.
            if key in ("pl", "names"):
                continue
            yield from strings(item, f"{path}.{key}")
    elif isinstance(value, list):
        for item in value:
            yield from strings(item, path)
    elif isinstance(value, str) and not value.startswith("e1rm:"):  # a code built from the logged name
        yield path, value


def assert_english(response):
    assert response.status_code < 500, response.text
    found = [(p, s) for p, s in strings(response.json()) if PL.search(s)]
    assert not found, f"{response.request.url}: {found[:8]}"


def test_sweep_of_get_endpoints_has_no_polish(client):
    seed()
    client.post("/api/v2/labs/import", json={"reports": [{"date": ago(5), "title": "Panel", "results": [
        {"name": "TSH", "value_text": "9", "unit": "mIU/l", "ref_text": "0.4 - 4"}]}]})
    client.post("/api/v2/workouts", json={"date": ago(2), "sets": [{"exercise": "Przysiad bułgarski", "reps": 10,
                                                                    "weight_kg": 16}]})
    for key in ("z2_min_per_week", "e1rm:bss", "steps_avg", "resting_hr", "longest_run_km", "vo2max"):
        assert client.post("/api/v2/targets", json={"metric": key, "target_value": 100}).status_code == 200
    urls = ["today", "weight", "energy", "health", "goals", "readiness", "activities", "training/week",
            "workout/next", "workouts", "plan", "plan/settings", "targets", "targets/metrics", "sleep",
            "performance", "performance/history", "journal", "journal/insights", "report/weekly", "bp", "labs",
            "labs/tsh", "labs/documents", "equipment", "exercises", "exercises/garmin", "program", "chat", "memory",
            "meals", "meals/favorites", "settings", "push/settings"]
    urls += [f"workout/next?focus={f}" for f in variants.VARIANTS]
    urls += [f"exercises/{k}/guide" for k in CATALOG] + [f"plan?start={ago(-14)}"]
    for url in urls:
        response = client.get(f"/api/v2/{url}", headers=EN)
        assert response.status_code == 200, f"{url}: {response.text}"
        assert_english(response)
    for mode in ("sick", "travel", "break"):
        client.put("/api/v2/goals", json={"mode": mode})
        for url in ("today", "plan", "workout/next"):
            assert_english(client.get(f"/api/v2/{url}", headers=EN))


def test_empty_database_is_english(client):
    for url in ("today", "health", "sleep", "performance", "report/weekly", "bp", "targets", "plan"):
        assert_english(client.get(f"/api/v2/{url}", headers=EN))


def test_language_selection_and_errors(client):
    url = "/api/v2/workout/next?focus=nope"
    assert client.get(url).json()["detail"] == "Nieznany wariant treningu"
    assert client.get(url, headers={"X-Lang": "de"}).json()["detail"] == "Nieznany wariant treningu"
    assert client.get(url, headers=EN).json()["detail"] == "Unknown workout variant"
    client.cookies.set("lang", "en")
    assert client.get(url).json()["detail"] == "Unknown workout variant"
    assert client.get(url, headers={"X-Lang": "pl"}).json()["detail"] == "Nieznany wariant treningu"
    client.cookies.clear()
    assert i18n.lang() == "pl"  # nothing leaks out of a request


def test_every_table_entry_is_translated():
    for key, entry in CATALOG.items():
        for text, table in [(entry["name"], i18n_data.EXERCISES), (entry["cue"], i18n_data.CUES)]:
            assert text is None or text in table, key
        assert set(entry["muscles"]) <= set(i18n_data.MUSCLES), key
    names = [e["name"] for d in training.DEFAULT_PROGRAM["days"] for e in d["exercises"]]
    assert set(names) <= set(i18n_data.EXERCISES)
    labels = [label for label in EQUIPMENT_LABELS.values() if PL.search(label)]
    labels += [m[1] for m in core._METRICS] + [label for _, label, _ in performance.JOURNAL]
    labels += [m[1] for m in performance.MONITOR] + [m[0] for m in targets.METRICS.values()]
    labels += [v.get(k) for v in variants.VARIANTS.values() for k in ("label", "note") if v.get(k)]
    labels += list(readiness.TITLES.values())
    with i18n.use("en"):
        assert not [x for x in labels if PL.search(i18n.t(x))]
    assert set(GUIDES_EN) == set(guides.GUIDES)
    for key, guide in GUIDES_EN.items():
        assert not PL.search(json.dumps(guide, ensure_ascii=False)), key
        assert len(guide["steps"]) == len(guides.GUIDES[key]["steps"]), key
        assert len(guide["mistakes"]) == len(guides.GUIDES[key]["mistakes"]), key


def test_english_names_round_trip_to_stored_polish(client):
    program = client.get("/api/v2/program", headers=EN).json()
    assert program["days"][0]["exercises"][0]["name"] == "Bulgarian split squat"
    assert client.put("/api/v2/program", headers=EN, json=program).status_code == 200
    stored = client.get("/api/v2/program").json()["days"][0]["exercises"]
    assert [e["name"] for e in stored][:2] == ["Przysiad bułgarski", "Wiosłowanie"]

    client.post("/api/v2/workouts", headers=EN, json={"date": ago(3), "sets": [
        {"exercise": "Bulgarian split squat", "reps": 10, "weight_kg": 16}]})
    assert db._qone("SELECT exercise FROM gym_sets")["exercise"] == "Przysiad bułgarski"
    assert client.get("/api/v2/workouts", headers=EN).json()["items"][0]["sets"][0]["exercise"] == \
        "Bulgarian split squat"
    assert client.get("/api/v2/exercises/bss/history").json()["points"]

    item = client.get("/api/v2/equipment", headers=EN).json()["items"][0]
    client.patch(f"/api/v2/equipment/{item['id']}", headers=EN, json={"name": item["name"]})
    assert client.get("/api/v2/equipment").json()["items"][0]["name"] == "Składany rack"


def test_generated_goal_and_plan_texts_are_stored_in_polish(client):
    created = client.post("/api/v2/targets", headers=EN, json={"metric": "steps_avg", "target_value": 9000}).json()
    assert created["title"] == "Steps (7-day average)" and created["unit"] == "steps"
    client.patch(f"/api/v2/targets/{created['id']}", headers=EN, json={"title": created["title"]})
    row = db._qone("SELECT title, unit FROM targets WHERE id = ?", (created["id"],))
    assert (row["title"], row["unit"]) == ("Kroki (średnia 7 dni)", "kroki")

    week = client.get("/api/v2/plan", headers=EN).json()["days"]
    day = next(d for d in week if d["kind"] == "strength" and d["date"] >= TODAY.isoformat()) if any(
        d["kind"] == "strength" and d["date"] >= TODAY.isoformat() for d in week) else week[-1]
    body = {k: day[k] for k in ("date", "kind", "title", "detail", "duration_min", "zone", "day_id")}
    saved = client.put("/api/v2/plan/day", headers=EN, json=body).json()
    assert (saved["title"], saved["detail"]) == (day["title"], day["detail"])
    stored = db._qone("SELECT title, detail FROM plan_overrides")
    assert stored["title"] != day["title"] or day["title"] == "Cardio"
    custom = {**body, "title": "Basen z dziećmi", "detail": "własny opis"}
    assert client.put("/api/v2/plan/day", headers=EN, json=custom).json()["title"] == "Basen z dziećmi"


def test_coach_replies_in_the_selected_language(client, monkeypatch):
    prompts = []

    def fake(system, dynamic, history, text, image=None):
        prompts.append(system)
        return llm.ChatOutput(intent="log", reply="ok", meals=[llm.MealOp(op="add", name="Egg", kcal=80,
                                                                         protein_g=7)]), "fake", ""

    monkeypatch.setattr(llm, "complete", fake)
    reply = client.post("/api/v2/chat", headers=EN, json={"text": "an egg"}).json()["reply"]["text"]
    assert "Today: 80 kcal, protein 7 g" in reply and not PL.search(reply)
    assert "in English" in prompts[-1]
    client.post("/api/v2/chat", json={"text": "jajko"})
    assert "in English" not in prompts[-1]
