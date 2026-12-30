"""Doctor report. Synthetic data only, temp DB, no network."""

from datetime import date

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app import db, v2
from app.v2 import i18n, labs, report

TODAY = date(2026, 6, 30)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(db, "_conn", None)
    monkeypatch.setattr(report, "_today", lambda: TODAY)
    v2.init()
    app = FastAPI()

    @app.middleware("http")
    async def language(request: Request, call_next):
        with i18n.use(i18n.from_request(request)):
            return await call_next(request)

    app.include_router(labs.router, prefix="/api/v2")
    app.include_router(report.router, prefix="/api/v2")
    yield TestClient(app)
    db._conn.close()
    db._conn = None


def _seed(client):
    for day, value in (("2026-01-10", "7,5"), ("2026-05-10", "4,0")):
        client.post("/api/v2/labs/import", json={"reports": [{"date": day, "title": "Test", "lab": "Lab X", "results": [
            {"name": "Analit Alfa", "value_text": value, "ref_text": "3,0 - 5,0", "unit": "u"},
            {"name": "Analit Beta", "value_text": "9,9", "ref_text": "1 - 2", "unit": "u"},
            {"name": "Analit Gamma", "value_text": "ujemny"},
        ]}]})
    client.post("/api/v2/labs/documents/import", json={"documents": [
        {"date": "2026-04-01", "name": "USG testowe", "lab": "Lab X", "description": "Opis <script>x</script>",
         "conclusion": "Wniosek testowy"}]})
    db._q("INSERT INTO blood_pressure (date, time, sys, dia, pulse, source, note) VALUES "
          "('2026-06-29', '08:00', 121, 79, 60, 'manual', '')")
    db._q("INSERT INTO withings_weights (date, weight_kg) VALUES ('2026-06-28', 77.7)")
    db._q("INSERT INTO garmin_daily_stats (date, resting_hr, hrv_avg, sleep_hours, steps, training_readiness, sleep_score) "
          "VALUES ('2026-06-28', 55, 44, 7.1, 8000, 91, 93)")
    db._q("INSERT INTO memory_items (category, text, updated_at) VALUES ('health', 'Recepta na lek testowy', '2026-06-01')")
    db._q("INSERT INTO memory_items (category, text, updated_at) VALUES ('profile', 'Sekretny Profil', '2026-06-01')")


def test_report_content(client):
    _seed(client)
    response = client.get("/api/v2/report/doctor")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    html = response.text
    summary, detail = html.split('<section class="page-break">', 1)
    # page 1: only tests whose latest result is out of range
    assert "Analit Beta" in summary and "Analit Alfa" not in summary and "Analit Gamma" not in summary
    # the full section has everything, in range and without a printed range included
    full = detail.split("Wszystkie wyniki laboratoryjne")[1]
    assert all(name in full for name in ("Analit Alfa", "Analit Beta", "Analit Gamma"))
    assert "Wniosek testowy" in summary and "Recepta na lek testowy" in summary and "do potwierdzenia" in summary
    assert "121/79" in html and "Zapisz PDF / Drukuj" in html
    assert "<script>x" not in html and "&lt;script&gt;" in html
    assert "Sekretny Profil" not in html
    assert not any(word in html.lower() for word in ("recovery", "strain", "readiness", "regeneracja"))
    assert "http://" not in html and "https://" not in html  # self-contained


def test_report_language_cookie(client):
    _seed(client)
    client.cookies.set("lang", "en")
    html = client.get("/api/v2/report/doctor").text
    assert '<html lang="en">' in html and "Save PDF / Print" in html and "to be confirmed" in html


def test_report_without_data(client):
    html = client.get("/api/v2/report/doctor").text
    assert "Brak pomiarów" in html and "Brak wyników" in html


def test_report_requires_session(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(db, "_conn", None)
    from app import auth
    from app.main import app

    monkeypatch.setattr(auth, "is_open_mode", lambda: False)
    assert TestClient(app).get("/api/v2/report/doctor").status_code == 401
    if db._conn:
        db._conn.close()
