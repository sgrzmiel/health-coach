import os

os.environ["HC_AUTOSYNC"] = "0"  # tests must never reach real services

import dotenv
import pytest

dotenv.load_dotenv = lambda *args, **kwargs: False  # the personal .env stays out of tests

_PRIVATE_ENV = (
    "APP_PASSWORD", "OWNER_EMAIL", "ALLOWED_EMAILS", "PUBLIC_URL", "ALLOW_PASSWORD_LOGIN", "OLLAMA_BASE_URL",
    "ANTHROPIC_API_KEY", "DEEPSEEK_API_KEY", "GARMIN_EMAIL", "GARMIN_PASSWORD", "FITATU_EMAIL", "FITATU_PASSWORD",
    "WITHINGS_CLIENT_ID", "WITHINGS_CLIENT_SECRET", "WITHINGS_REDIRECT_URI", "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET", "APPLE_CLIENT_ID", "APPLE_TEAM_ID", "APPLE_KEY_ID", "APPLE_PRIVATE_KEY",
    "HC_SECRET_KEY", "HC_SECRET_KEY_FILE",
)


@pytest.fixture(autouse=True)
def isolated_profiles(tmp_path, monkeypatch):
    """No test may read or write the real .env, profiles/ or sign-in marker."""
    from app import auth, db, profiles, withings

    saved = dict(os.environ)
    for name in _PRIVATE_ENV:
        os.environ.pop(name, None)
    monkeypatch.setattr(profiles, "ENV_PATH", tmp_path / "owner.env")
    monkeypatch.setattr(profiles, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(auth, "CONFIRMED_PATH", tmp_path / "oauth-confirmed")
    # Owner-profile files are personal too: tests get empty stand-ins.
    from app.v2 import coach, labs, plan, training

    private = tmp_path / "no-private"
    monkeypatch.setattr(coach, "SEED_PATH", private / "memory_seed.json")
    monkeypatch.setattr(coach, "PROFILE_PATH", private / "profile.md")
    monkeypatch.setattr(training, "PROGRAM_PATH", private / "training_program.json")
    monkeypatch.setattr(plan, "PROGRAM_PATH", private / "training_program.json")
    monkeypatch.setattr(labs, "_PDF_DIRS", [private / "luxmed-pdf"])
    auth._hits.clear()
    withings._states.clear()
    yield
    for pool in db._pools.values():
        pool.close()
    db._pools.clear()
    os.environ.clear()
    os.environ.update(saved)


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
