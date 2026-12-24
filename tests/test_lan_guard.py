from fastapi.testclient import TestClient

from app import db


def test_no_password_means_local_only(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(db, "_conn", None)
    from app import auth
    from app.main import app

    monkeypatch.setattr(auth, "is_open_mode", lambda: True)
    lan = TestClient(app, client=("192.168.1.20", 5000))
    assert lan.get("/api/v2/goals").status_code == 403
    assert lan.get("/").status_code == 403
    assert TestClient(app).get("/api/v2/goals").status_code == 200
    db._conn.close()
