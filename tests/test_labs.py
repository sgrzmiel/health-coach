"""Health records: blood pressure and lab results. Temp DB, no network."""

from datetime import date, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db, v2
from app.v2 import labs

TODAY = date(2026, 12, 24)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(db, "_conn", None)
    monkeypatch.setattr(labs, "_today", lambda: TODAY)

    def no_network(*a, **k):
        raise AssertionError("network call")

    monkeypatch.setattr(labs.httpx, "post", no_network)
    v2.init()
    app = FastAPI()
    app.include_router(labs.router, prefix="/api/v2")
    yield TestClient(app)
    db._conn.close()
    db._conn = None


def report(day, results, title="Badania", lab="Luxmed"):
    return {"reports": [{"date": day, "title": title, "lab": lab, "results": results}]}


def res(name, value, ref=None, unit=None, group=None):
    return {"name": name, "value_text": value, "ref_text": ref, "unit": unit, "group": group}


@pytest.mark.parametrize("name,unit,code", [
    ("Hemoglobina (HGB)", "g/dl", "hgb"), ("Cholesterol LDL", "", "ldl"), ("Cholesterol nie-HDL", "", "non_hdl"),
    ("Hemoglobina glikowana (HbA1c)", "%", "hba1c"), ("TSH (trzeciej generacji)", "", "tsh"),
    ("Neutrofile", "tys/µl", "neut"), ("Neutrofile %", "%", "neut_pct"), ("NEUT#", "", "neut"),
    ("PCT", "%", "pct_plt"), ("Aminotransferaza alaninowa (ALT)", "", "alt"), ("Witamina D3 25(OH)", "", "vit_d"),
    ("Mocznik", "", "urea"), ("Glukoza (mocz)", "", "urine_glukoza"),
    ("Glukoza po obciążeniu (po 2h)", "", "glukoza_po_obciazeniu_po_2h"), ("Dziwny Test X", "", "dziwny_test_x"),
])
def test_names(name, unit, code):
    assert labs.normalise_name(name, unit)[0] == code


@pytest.mark.parametrize("value,ref,unit,flag", [
    ("5,6", "3,5 - 5,1", "", "high"), ("3,4", "3,5-5,1", "", "low"), ("5,1", "3,5 – 5,1", "", "normal"),
    ("<5", "0 - 5", "", "normal"), ("<0,01", "0,27 - 4,2", "", "low"), ("<5", "1 - 10", "", None),
    (">90", ">60", "", "normal"), (">1000", "< 500", "", "high"), ("5", "< 5", "", "high"), ("5", "do 5", "", "normal"),
    ("12,1", "4,0 - 10,0 10^3/µl", "10^3/µl", "high"), ("250", "150 000 - 400 000", "", "low"),
    ("99", None, "", None), ("99", "<100 optymalne; 100-129 prawie optymalne", "", None),
    ("ujemny", "ujemny", "", "normal"), ("dodatni", "ujemny", "", None),
])
def test_flags(value, ref, unit, flag):
    assert labs.flag_for(value, ref, unit) == flag


def test_import_idempotent_and_grouped(client):
    body = report("2026-03-01", [res("Glukoza", "90", "70 - 99", "mg/dl"), res("Nieznane coś", "abc", group="Różne")])
    assert client.post("/api/v2/labs/import", json=body).json() == {"imported": 2, "skipped": 0}
    assert client.post("/api/v2/labs/import", json=body).json() == {"imported": 0, "skipped": 2}
    client.post("/api/v2/labs/import", json=report("2026-09-01", [res("Glukoza", "105", "70 - 99", "mg/dl")]))
    client.post("/api/v2/labs/import", json=report(
        "2026-09-01", [res("Glukoza", "nieobecna", "nieobecna")], title="Badanie ogólne moczu"))
    data = client.get("/api/v2/labs").json()
    assert [g["group"] for g in data["groups"]] == ["Glukoza i insulina", "Mocz", "Różne"]
    item = data["groups"][0]["items"][0]
    assert (item["latest"]["flag"], item["previous"]["value"], len(item["points"])) == ("high", 90, 2)
    assert data["out_of_range"] == 1 and len(data["reports"]) == 3
    assert data["groups"][2]["items"][0]["name"] == "Nieznane coś"
    assert len(client.get("/api/v2/labs/glucose").json()["history"]) == 2
    assert client.get("/api/v2/labs/nope").status_code == 404


def test_patch_and_delete(client):
    client.post("/api/v2/labs/import", json=report("2026-03-01", [res("TSH", "5,0", "0,27 - 4,2")]))
    rid = client.get("/api/v2/labs/tsh").json()["history"][0]["id"]
    patched = client.patch(f"/api/v2/labs/result/{rid}", json={"value_text": "2,0"}).json()
    assert (patched["value"], patched["flag"]) == (2.0, "normal")
    assert client.delete(f"/api/v2/labs/result/{rid}").status_code == 200
    assert client.delete(f"/api/v2/labs/result/{rid}").status_code == 404


def test_bad_date_writes_nothing(client):
    body = {"reports": report("2026-03-01", [res("TSH", "1")])["reports"] + report("x", [])["reports"]}
    assert client.post("/api/v2/labs/import", json=body).status_code == 400
    assert client.get("/api/v2/labs").json()["groups"] == []


def test_bp(client):
    assert labs.labs_context() == ""
    for day in ("2026-12-22", "2026-12-23"):
        client.post("/api/v2/bp", json={"date": day, "sys": 138, "dia": 86, "pulse": 60})
    assert client.get("/api/v2/bp").json()["category"] is None
    rid = client.post("/api/v2/bp", json={"date": "2026-12-24", "time": "08:00", "sys": 141, "dia": 89}).json()["id"]
    data = client.get("/api/v2/bp").json()
    assert data["category"]["key"] == "hypertension"
    assert data["avg_7d"] == {"sys": 139, "dia": 87, "pulse": 60}
    assert "139/87" in labs.labs_context()
    assert client.post("/api/v2/bp", json={"date": "2026-12-24", "sys": 80, "dia": 90}).status_code == 400
    assert client.delete(f"/api/v2/bp/{rid}").status_code == 200


def test_context_lists_only_latest_out_of_range(client):
    client.post("/api/v2/labs/import", json=report("2026-03-01", [res("TSH", "9", "0,27 - 4,2"),
                                                                  res("CRP", "12", "< 5", "mg/l")]))
    client.post("/api/v2/labs/import", json=report("2026-06-01", [res("TSH", "2", "0,27 - 4,2")]))
    text = labs.labs_context()
    assert "CRP: 12 mg/l" in text and "TSH" not in text


def test_withings_sync(client, monkeypatch):
    assert client.post("/api/v2/bp/sync").status_code == 400
    taken = int(datetime(2026, 12, 20, 7, 30).timestamp())
    measures = [{"type": 9, "value": 82, "unit": 0}, {"type": 10, "value": 128000, "unit": -3},
                {"type": 11, "value": 58, "unit": 0}]

    class Response:
        def json(self):
            return {"status": 0, "body": {"measuregrps": [
                {"date": taken, "measures": measures},
                {"date": taken + 60, "measures": measures[2:]},  # pulse only: ignored
            ]}}

    monkeypatch.setattr(labs.withings, "is_connected", lambda: True)
    monkeypatch.setattr(labs.withings, "_ensure_fresh_token", lambda: "token")
    monkeypatch.setattr(labs.httpx, "post", lambda *a, **k: Response())
    assert client.post("/api/v2/bp/sync").json() == {"imported": 1, "skipped": 0}
    assert client.post("/api/v2/bp/sync").json() == {"imported": 0, "skipped": 1}
    reading = client.get("/api/v2/bp").json()["readings"][0]
    assert (reading["date"], reading["time"], reading["sys"], reading["dia"], reading["pulse"], reading["source"]) == (
        "2026-12-20", "07:30", 128, 82, 58, "withings")


def test_two_labs_do_not_duplicate_and_combined_title_keeps_blood(client):
    title = "Morfologia, Badanie ogólne moczu"
    first = report("2026-05-01", [res("Leukocyty", "6,1", unit="tys/µl"), res("Leukocyty", "nie wykryto", group="Mocz"),
                                  res("Glukoza w moczu (pasek)", "nieobecna", group="Mocz"),
                                  res("Krew", "nie wykryto", group="Mocz"), res("NEUT-GI", "150"),
                                  res("EBV IgG", "5", unit="U/ml")], title=title)
    second = report("2026-05-01", [res("Glukoza", "nieobecna", group="Mocz"), res("Erytrocyty", "nie wykryto", group="Mocz"),
                                   res("Ziarnistości neutrofili", "150"),
                                   res("Przeciwciała w kl. IgG", "5", unit="U/ml", group="EBV / Mononukleoza")])
    assert client.post("/api/v2/labs/import", json=first).json() == {"imported": 6, "skipped": 0}
    assert client.post("/api/v2/labs/import", json=second).json() == {"imported": 0, "skipped": 4}


def test_documents_import_and_file_is_confined(client):
    body = {"documents": [{"date": "2026-01-02", "name": "USG", "lab": "X", "description": "opis",
                           "conclusion": "wniosek", "file": "../../../health.db"}]}
    assert client.post("/api/v2/labs/documents/import", json=body).json() == {"imported": 1, "skipped": 0}
    assert client.post("/api/v2/labs/documents/import", json=body).json() == {"imported": 0, "skipped": 1}
    item = client.get("/api/v2/labs/documents").json()["items"][0]
    assert item["has_file"] is False
    assert client.get(f"/api/v2/labs/documents/{item['id']}/file").status_code == 404
    assert "wniosek" in labs.labs_context()
