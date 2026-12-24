"""Coach router: LLM mocked, temp DB, no network."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db, v2
from app.v2 import coach, llm

TODAY = date.today().isoformat()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(db, "_conn", None)
    monkeypatch.setattr(coach, "SEED_PATH", tmp_path / "seed.json")
    monkeypatch.setattr(coach, "PROFILE_PATH", tmp_path / "profile.md")
    monkeypatch.setattr(coach, "_today_summary", lambda day: {"energy": {"budget_kcal": 2000}})
    monkeypatch.setattr(llm, "ollama_available", lambda: False)
    for key in ("ANTHROPIC_API_KEY", "DEEPSEEK_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    v2.init()
    app = FastAPI()
    app.include_router(coach.router, prefix="/api/v2")
    yield TestClient(app)
    db._conn.close()


@pytest.fixture
def answer(monkeypatch):
    """Queue the next model output; returns the recorded calls."""
    calls: list = []
    queue: list = []

    def fake(stable, dynamic, history, text, image=None):
        calls.append({"stable": stable, "dynamic": dynamic, "history": history, "text": text})
        return queue.pop(0), "mock-model", ""

    monkeypatch.setattr(llm, "complete", fake)

    def push(intent="log", reply="OK", meals=(), memory=()):
        queue.append(llm.ChatOutput(intent=intent, reply=reply, meals=list(meals), memory=list(memory)))
        return calls

    return push


def meal(op="add", **kw):
    return llm.MealOp(op=op, **kw)


def send(client, text):
    r = client.post("/api/v2/chat", json={"text": text})
    assert r.status_code == 200, r.text
    return r.json()


def day_meals(client):
    return client.get("/api/v2/meals", params={"date": TODAY}).json()


def test_log_stores_meal_and_code_computes_totals(client, answer):
    answer(meals=[meal(name="Skyr", kcal=200, protein_g=25)])
    reply = send(client, "wleciał skyr")["reply"]
    assert reply["meals"][0]["origin"] == "chat"
    assert "200 kcal" in reply["text"] and "1800 kcal" in reply["text"]
    assert day_meals(client)["total"]["kcal"] == 200
    assert [m["role"] for m in client.get("/api/v2/chat").json()["messages"]] == ["user", "assistant"]


def test_question_never_logs(client, answer):
    answer(intent="question", meals=[meal(name="Pizza", kcal=900, protein_g=35)])
    reply = send(client, "czy zmieści się pizza?")["reply"]
    assert reply["meals"] == [] and day_meals(client)["meals"] == []
    assert "1100 kcal" in reply["text"] and "nie zapisuję" in reply["text"]


def test_correction_updates_instead_of_adding(client, answer):
    answer(meals=[meal(name="Kurczak", kcal=330, protein_g=60)])
    meal_id = send(client, "kurczak 300 g")["reply"]["meals"][0]["id"]
    answer(intent="correction", meals=[meal("update", meal_id=meal_id, kcal=220, protein_g=40)])
    reply = send(client, "to było 200 g, nie 300")["reply"]
    assert [m["id"] for m in reply["meals"]] == [meal_id]
    assert day_meals(client)["total"] == {"kcal": 220, "protein_g": 40, "carbs_g": None, "fat_g": None}
    # A model that wrongly says "add" for a correction still does not duplicate.
    answer(intent="correction", meals=[meal(name="kurczak", kcal=250, protein_g=45)])
    send(client, "jednak 230 g")
    assert len(day_meals(client)["meals"]) == 1


def test_delete_and_unknown_id(client, answer):
    answer(meals=[meal(name="Kawa", kcal=60, protein_g=3)])
    meal_id = send(client, "kawa")["reply"]["meals"][0]["id"]
    answer(intent="correction", meals=[meal("update", meal_id=999, kcal=1)])
    assert "Nie znalazłem" in send(client, "popraw")["reply"]["text"]
    answer(intent="correction", meals=[meal("delete", meal_id=meal_id)])
    send(client, "usuń kawę")
    assert day_meals(client)["meals"] == []


def test_fitatu_and_app_are_not_summed(client, answer):
    db._q("INSERT INTO fitatu_diary (date, calories, protein_g) VALUES (?, 1500, 90)", (TODAY,))
    answer(meals=[meal(name="Skyr", kcal=200, protein_g=25)])
    assert "1500 kcal" in send(client, "skyr")["reply"]["text"]


def test_llm_failure_stores_nothing(client, monkeypatch):
    def boom(*args):
        raise llm.LLMError("Brak połączenia.")

    monkeypatch.setattr(llm, "complete", boom)
    r = client.post("/api/v2/chat", json={"text": "skyr"})
    assert r.status_code == 502 and r.json()["detail"] == "Brak połączenia."
    assert client.get("/api/v2/chat").json()["messages"] == []


def test_memory_seed_once_dedupe_and_crud(client, answer):
    coach.SEED_PATH.write_text('[{"category":"preference","text":"Lubi konkret"}]')
    items = client.get("/api/v2/memory").json()["items"]
    assert [i["text"] for i in items] == ["Lubi konkret"]
    calls = answer(memory=[llm.MemoryOp(category="preference", text="lubi konkret"),
                           llm.MemoryOp(category="goal", text="Półmaraton")])
    send(client, "chcę półmaraton")
    assert "Lubi konkret" in calls[0]["stable"]
    items = client.get("/api/v2/memory").json()["items"]
    assert len(items) == 2
    for item in items:
        assert client.delete(f"/api/v2/memory/{item['id']}").status_code == 200
    assert client.get("/api/v2/memory").json()["items"] == []  # no reseed
    created = client.post("/api/v2/memory", json={"category": "health", "text": "x"}).json()
    assert client.patch(f"/api/v2/memory/{created['id']}", json={"text": "y"}).json()["text"] == "y"
    assert client.post("/api/v2/memory", json={"category": "zzz", "text": "x"}).status_code == 400


def test_meals_crud_and_favorites(client):
    body = {"date": TODAY, "name": "Skyr", "kcal": 200, "protein_g": 25}
    first = client.post("/api/v2/meals", json=body).json()
    client.post("/api/v2/meals", json=body)
    fav = client.get("/api/v2/meals/favorites").json()["items"]
    assert fav[0]["name"] == "Skyr" and fav[0]["origin"] == "favorite" and "id" not in fav[0]
    assert client.patch(f"/api/v2/meals/{first['id']}", json={"kcal": 180}).json()["kcal"] == 180
    assert client.patch(f"/api/v2/meals/{first['id']}", json={"kcal": -1}).status_code == 400
    assert client.delete(f"/api/v2/meals/{first['id']}").status_code == 200
    assert client.delete(f"/api/v2/meals/{first['id']}").status_code == 404


def test_provider_selection_and_settings(client, monkeypatch):
    assert llm.resolve_provider() == "ollama"
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    assert llm.resolve_provider() == "ollama"  # never DeepSeek on auto
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    assert llm.resolve_provider() == "anthropic"
    db.set_config("claude_model", "")
    body = client.put("/api/v2/settings", json={"provider": "deepseek"}).json()["llm"]
    assert body["provider"] == "deepseek" and body["anthropic_model"] == "claude-sonnet-5-6"
    assert body["available"] == {"anthropic": True, "deepseek": True, "ollama": False}
    assert client.put("/api/v2/settings", json={"provider": "x"}).status_code == 400


def test_images(client, monkeypatch):
    image = {"media_type": "image/jpeg", "data_base64": "aGVq"}
    out = llm.ChatOutput(reply="ok").model_dump_json()
    seen = {}
    monkeypatch.setattr(llm, "_anthropic", lambda *a: seen.setdefault("image", a[-1]) and out)
    db.set_config("llm_provider", "ollama")
    assert client.post("/api/v2/chat", json={"image": image}).status_code == 400
    db.set_config("llm_provider", "deepseek")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    r = client.post("/api/v2/chat", json={"image": image})
    assert r.status_code == 200 and "Claude" in r.json()["reply"]["text"]
    assert r.json()["message"]["has_image"] and seen["image"] == image
    bad = {"media_type": "image/heic", "data_base64": "aGVq"}
    assert client.post("/api/v2/chat", json={"image": bad}).status_code == 400


def test_anthropic_request_shape(client, monkeypatch):
    import anthropic

    captured = {}

    class Block:
        type = "text"
        text = llm.ChatOutput(reply="hej").model_dump_json()

    class Response:
        stop_reason = "end_turn"
        content = [Block()]

    class Messages:
        def create(self, **kwargs):
            captured.update(kwargs)
            return Response()

    class Fake:
        def __init__(self, **kwargs):
            self.messages = Messages()
            self.beta = type("Beta", (), {"messages": Messages()})()

    monkeypatch.setattr(anthropic, "Anthropic", Fake)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    db.set_config("claude_model", "")
    output, model, _ = llm.complete("a", "b", [], "hej")
    assert output.reply == "hej" and model == "claude-sonnet-5-6"
    assert captured["fallbacks"] == "default" and captured["output_config"]["effort"] == "medium"
