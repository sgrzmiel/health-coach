import os

os.environ["HC_AUTOSYNC"] = "0"  # tests must never reach real services

import pytest


@pytest.fixture(autouse=True)
def no_real_garmin(tmp_path, monkeypatch):
    """No test may reach the owner's Garmin account: no tokens, no client, no requests."""
    import garminconnect
    from garminconnect.client import Client

    from app.garmin import auth

    def blocked(*args, **kwargs):
        raise AssertionError("real Garmin access in tests")

    monkeypatch.setattr(auth, "GARTH_TOKEN_DIR", tmp_path / "no-garmin-tokens")
    monkeypatch.setattr(auth, "resume_client", blocked)
    monkeypatch.setattr(garminconnect.Garmin, "__init__", blocked)
    for name in ("_run_request", "request", "load", "login"):
        if hasattr(Client, name):
            monkeypatch.setattr(Client, name, blocked)
