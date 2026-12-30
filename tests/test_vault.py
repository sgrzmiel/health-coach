"""Secrets at rest: stored encrypted, read back as before, never destroyed by a wrong key."""

import os

import pytest

from app import db, fitatu, profiles, settings, vault, withings

KEY = "test-master-key-0123456789-abcdefghij"
FRIEND = "a" * 24


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(db, "_conn", None)
    yield
    if db._conn:
        db._conn.close()


def _raw(table="withings_tokens"):
    return dict(db._qone(f"SELECT * FROM {table} WHERE id = 1"))


def _save_tokens():
    withings._save_tokens({"access_token": "w-access", "refresh_token": "w-refresh", "expires_in": 3600, "userid": 7})
    fitatu._save_tokens("f-access", "42", "f-refresh")


def test_roundtrip_and_tampering(monkeypatch):
    assert vault.encrypt("secret") == "secret"  # no key: as before
    monkeypatch.setenv("HC_SECRET_KEY", KEY)
    stored = vault.encrypt("secret")
    assert stored.startswith(vault.PREFIX) and "secret" not in stored
    assert vault.decrypt(stored) == "secret" and vault.decrypt("plain") == "plain"
    assert vault.encrypt("secret") != stored and vault.encrypt("") == ""
    with pytest.raises(vault.SecretError):
        vault.decrypt(stored[:-4] + ("AAAA" if stored[-4:] != "AAAA" else "BBBB"))


def test_key_file(tmp_path, monkeypatch):
    path = tmp_path / "secret.key"
    monkeypatch.setenv("HC_SECRET_KEY_FILE", str(path))
    with pytest.raises(vault.SecretError):
        vault.encrypt("x")  # configured but missing: never silently plain text
    path.write_text("short\n")
    with pytest.raises(vault.SecretError):
        vault.encrypt("x")
    path.write_text(KEY + "\n")
    assert vault.decrypt(vault.encrypt("x")) == "x"


def test_settings_and_tokens_are_stored_encrypted(monkeypatch):
    monkeypatch.setenv("HC_SECRET_KEY", KEY)
    profiles.write_env({"GOOGLE_CLIENT_SECRET": "g-secret", "GARMIN_EMAIL": "me@example.com"})
    text = profiles.ENV_PATH.read_text()
    assert "g-secret" not in text and vault.PREFIX in text and "me@example.com" in text
    assert profiles.key("GOOGLE_CLIENT_SECRET") == "g-secret"
    del os.environ["GOOGLE_CLIENT_SECRET"]
    settings.sync_env_from_disk()
    assert os.environ["GOOGLE_CLIENT_SECRET"] == "g-secret"
    with profiles.use(FRIEND):
        profiles.write_env({"FITATU_PASSWORD": "friend-pass"})
        assert "friend-pass" not in profiles.env_file().read_text()
        assert profiles.key("FITATU_PASSWORD") == "friend-pass"
    _save_tokens()
    assert _raw()["access_token"].startswith(vault.PREFIX)
    assert _raw("fitatu_tokens")["refresh_token"].startswith(vault.PREFIX)
    assert withings._load_tokens()["refresh_token"] == "w-refresh"
    assert fitatu._load_tokens()["access_token"] == "f-access"


def _plain_install():
    profiles.ENV_PATH.write_text("# mine\nAPP_PASSWORD=owner-password\nPUBLIC_URL=https://example.com\n"
                                 "APPLE_PRIVATE_KEY='line1\\nline2'\nDEEPSEEK_API_KEY=\n")
    _save_tokens()
    with profiles.use(FRIEND):
        profiles.write_env({"GARMIN_PASSWORD": "friend-pass"})
        _save_tokens()


def _snapshot():
    files = [profiles.ENV_PATH.read_text(), (profiles.PROFILES_DIR / FRIEND / "profile.env").read_text()]
    with profiles.use(FRIEND):
        friend = (_raw(), _raw("fitatu_tokens"))
    return files, _raw(), _raw("fitatu_tokens"), friend


def test_migration_is_complete_and_idempotent(monkeypatch):
    _plain_install()
    before = _snapshot()
    vault.migrate()  # no key: nothing happens
    assert _snapshot() == before

    monkeypatch.setenv("HC_SECRET_KEY", KEY)
    vault.migrate()
    after = _snapshot()
    for secret in ("owner-password", "line1", "friend-pass", "w-access", "w-refresh", "f-access", "f-refresh"):
        assert secret not in str(after)
    assert "# mine\n" in after[0][0] and "PUBLIC_URL=https://example.com\n" in after[0][0]
    assert "DEEPSEEK_API_KEY=\n" in after[0][0]
    vault.migrate()
    assert _snapshot() == after

    settings.sync_env_from_disk()
    assert os.environ["APP_PASSWORD"] == "owner-password"
    assert profiles.key("APPLE_PRIVATE_KEY") == "line1\nline2"
    with profiles.use(FRIEND):
        assert profiles.key("GARMIN_PASSWORD") == "friend-pass"
        assert withings._load_tokens()["access_token"] == "w-access"
    assert "owner-password" not in profiles.ENV_PATH.read_text()


@pytest.mark.parametrize("bad", ["another-master-key-0123456789-abcdefgh", ""])
def test_wrong_or_missing_key_changes_nothing(monkeypatch, bad):
    _plain_install()
    monkeypatch.setenv("HC_SECRET_KEY", KEY)
    with profiles.use(FRIEND):
        profiles.write_env({"FITATU_PASSWORD": "encrypted-already"})  # the rest is still plain
    before = _snapshot()
    monkeypatch.setenv("HC_SECRET_KEY", bad)
    with pytest.raises(vault.SecretError) as error:
        vault.migrate()
    assert "encrypted-already" not in str(error.value)
    assert _snapshot() == before


def test_app_start_migrates_and_api_hides_values(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.setenv("HC_SECRET_KEY", KEY)
    profiles.ENV_PATH.write_text("GARMIN_PASSWORD=plain-from-mac\n")
    with TestClient(app) as client:
        assert "plain-from-mac" not in profiles.ENV_PATH.read_text()
        settings.sync_env_from_disk()
        response = client.get("/api/v2/keys")
        assert response.status_code == 200
        assert "plain-from-mac" not in response.text and vault.PREFIX not in response.text
        assert client.put("/api/v2/keys", json={"updates": {"GARMIN_PASSWORD": "enc:v1:abc"}}).status_code == 400
