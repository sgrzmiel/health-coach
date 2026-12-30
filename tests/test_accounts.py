"""Sign-in, per-profile keys and isolation between profiles. Temp files, fake provider, no network."""

import base64
import hashlib
import os
import time
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from fastapi.testclient import TestClient

from app import auth, coach as legacy_coach, db, oauth, profiles, v2, withings
from app.garmin import auth as garmin_auth, sync as garmin_sync
from app.v2 import coach, labs, llm, scheduler, training

OWNER, FRIEND, STRANGER = "owner@example.test", "friend@example.test", "stranger@example.test"
RSA_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def pem(key) -> str:
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption()).decode()


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(db, "_conn", None)
    from app.main import app
    v2.init()
    os.environ.update(OWNER_EMAIL=OWNER, ALLOWED_EMAILS=FRIEND, APP_PASSWORD="a-long-password",
                      GOOGLE_CLIENT_ID="google-client", GOOGLE_CLIENT_SECRET="google-secret")
    public = jwt.algorithms.RSAAlgorithm.to_jwk(RSA_KEY.public_key(), as_dict=True)
    monkeypatch.setattr(oauth, "_jwks", lambda provider: {"keys": [{**public, "kid": "k1", "alg": "RS256"}]})
    monkeypatch.setattr(llm, "ollama_available", lambda: False)
    yield app
    db._conn.close()


def client(app) -> TestClient:
    return TestClient(app, base_url="https://testserver", follow_redirects=False)


def sign_in(monkeypatch, c, email, provider="google", next_="web", challenge="", key=RSA_KEY, **claims):
    """Run start + callback against a fake provider and return the callback response."""
    started = c.get(f"/api/auth/{provider}/start", params={"next": next_, "challenge": challenge})
    assert started.status_code == 302
    query = parse_qs(urlsplit(started.headers["location"]).query)
    now = int(time.time())
    token = jwt.encode({
        "iss": oauth.PROVIDERS[provider]["issuers"][0], "aud": os.environ[f"{provider.upper()}_CLIENT_ID"],
        "sub": "1", "iat": now, "exp": now + 300, "nonce": query["nonce"][0], "email": email,
        "email_verified": True, **claims}, key, algorithm="RS256", headers={"kid": "k1"})
    monkeypatch.setattr(oauth, "_exchange_code", lambda *args: token)
    answer = {"code": "abc", "state": query["state"][0]}
    if provider == "apple":
        return c.post("/api/auth/apple/callback", data=answer, headers={"sec-fetch-site": "cross-site"})
    return c.get("/api/auth/google/callback", params=answer)


def signed_in(app, monkeypatch, email) -> TestClient:
    c = client(app)
    assert sign_in(monkeypatch, c, email).headers["location"] == "/"
    return c


# -- sign-in ------------------------------------------------------------------


def test_status_and_session_cookie(app, monkeypatch):
    c = client(app)
    assert c.get("/api/auth/status").json() == {
        "authenticated": False, "mode": "oauth", "password": True, "providers": ["google"], "email": None}
    response = sign_in(monkeypatch, c, FRIEND)
    cookie = next(h for h in response.headers.get_list("set-cookie") if h.startswith("hc_session="))
    assert "Secure" in cookie and "HttpOnly" in cookie and "Max-Age=2592000" in cookie
    assert c.get("/api/auth/status").json()["email"] == FRIEND
    c.post("/api/auth/logout")
    assert c.get("/api/v2/goals").status_code == 401


def test_only_the_allowlist(app, monkeypatch):
    c = client(app)
    assert sign_in(monkeypatch, c, STRANGER).headers["location"] == "/?auth_error=not_allowed"
    assert c.get("/api/v2/goals").status_code == 401


@pytest.mark.parametrize("bad", [
    {"nonce": "other"}, {"aud": "someone-else"}, {"iss": "https://evil.example"}, {"exp": 1},
    {"email_verified": False}, {"key": rsa.generate_private_key(public_exponent=65537, key_size=2048)},
])
def test_id_token_is_verified(app, monkeypatch, bad):
    c = client(app)
    assert sign_in(monkeypatch, c, OWNER, **bad).headers["location"] == "/?auth_error=failed"
    assert c.get("/api/v2/goals").status_code == 401
    assert not auth.CONFIRMED_PATH.exists()


def test_state_is_bound_to_the_browser_and_single_use(app, monkeypatch):
    monkeypatch.setattr(oauth, "_exchange_code", lambda *a: pytest.fail("must not reach the provider"))
    starter = client(app)
    state = parse_qs(urlsplit(starter.get("/api/auth/google/start").headers["location"]).query)["state"][0]
    other = client(app)
    assert other.get(f"/api/auth/google/callback?code=a&state={state}").headers["location"] == "/?auth_error=failed"
    assert starter.get(f"/api/auth/google/callback?code=a&state={state}").headers["location"] == "/?auth_error=failed"


def test_password_is_disabled_after_the_owner_signs_in(app, monkeypatch):
    old = client(app)
    assert old.post("/api/auth/login", json={"password": "a-long-password"}).status_code == 200
    assert old.get("/api/v2/goals").status_code == 200
    signed_in(app, monkeypatch, FRIEND)
    assert old.get("/api/v2/goals").status_code == 200  # only the owner proves the setup works
    signed_in(app, monkeypatch, OWNER)
    assert old.get("/api/v2/goals").status_code == 401
    assert client(app).post("/api/auth/login", json={"password": "a-long-password"}).status_code == 401
    assert client(app).get("/api/auth/status").json()["password"] is False
    os.environ["ALLOW_PASSWORD_LOGIN"] = "1"  # the way back in after a broken secret
    assert client(app).post("/api/auth/login", json={"password": "a-long-password"}).status_code == 200


def test_removed_from_the_allowlist_loses_the_session(app, monkeypatch):
    c = signed_in(app, monkeypatch, FRIEND)
    os.environ["ALLOWED_EMAILS"] = ""
    assert c.get("/api/v2/goals").status_code == 401


def test_app_flow_needs_the_verifier(app, monkeypatch):
    verifier = "v" * 43
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    assert client(app).get("/api/auth/google/start?next=app").status_code == 400

    def code() -> str:
        location = sign_in(monkeypatch, client(app), FRIEND, next_="app", challenge=challenge).headers["location"]
        assert location.startswith("healthcoach://auth?code=")
        return location.split("=", 1)[1]

    native = client(app)
    assert native.post("/api/auth/exchange", json={"code": code(), "verifier": "wrong"}).status_code == 401
    good = {"code": code(), "verifier": verifier}
    assert native.post("/api/auth/exchange", json=good).json() == {"ok": True}
    assert native.get("/api/v2/goals").status_code == 200
    assert client(app).post("/api/auth/exchange", json=good).status_code == 401  # one time only
    refused = sign_in(monkeypatch, client(app), STRANGER, next_="app", challenge=challenge)
    assert refused.headers["location"] == "healthcoach://auth?error=not_allowed"


def test_apple_form_post_and_client_secret(app, monkeypatch):
    signing = ec.generate_private_key(ec.SECP256R1())
    owner = client(app)
    owner.post("/api/auth/login", json={"password": "a-long-password"})
    updates = {"APPLE_CLIENT_ID": "com.example.web", "APPLE_TEAM_ID": "TEAM", "APPLE_KEY_ID": "KEY",
               "APPLE_PRIVATE_KEY": pem(signing)}
    assert owner.put("/api/v2/keys", json={"updates": updates}).status_code == 200
    assert "\n-----" not in profiles.ENV_PATH.read_text()  # stored on one line
    assert client(app).get("/api/auth/status").json()["providers"] == ["google", "apple"]
    claims = jwt.decode(oauth._client_secret("apple"), signing.public_key(), algorithms=["ES256"],
                        audience="https://appleid.apple.com")
    assert claims["iss"] == "TEAM" and claims["sub"] == "com.example.web"
    c = client(app)
    assert sign_in(monkeypatch, c, FRIEND, provider="apple", email_verified="true").headers["location"] == "/"
    assert c.get("/api/v2/goals").status_code == 200


def test_oauth_without_password_is_not_open(app):
    os.environ["APP_PASSWORD"] = ""
    assert client(app).get("/api/v2/goals").status_code == 401
    assert client(app).get("/api/auth/status").json()["mode"] == "oauth"
    assert client(app).post("/api/auth/login", json={"password": ""}).status_code == 401


def test_open_mode_refuses_proxied_requests(app):
    for name in ("APP_PASSWORD", "OWNER_EMAIL"):
        del os.environ[name]
    assert TestClient(app).get("/api/v2/goals").status_code == 200
    assert TestClient(app).get("/api/v2/goals", headers={"x-forwarded-for": "203.0.113.5"}).status_code == 403


def test_every_private_route_needs_a_session(app):
    public = {"/api/health", "/api/withings/callback"}
    anonymous = client(app)
    checked = 0
    for path, operations in app.openapi()["paths"].items():  # works although /openapi.json is off
        if not path.startswith("/api/") or path.startswith("/api/auth/") or path in public:
            continue
        url = "/".join("1" if part.startswith("{") else part for part in path.split("/"))
        for method in operations:
            assert anonymous.request(method, url).status_code == 401, f"{method} {path}"
            checked += 1
    assert checked > 80
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert anonymous.get(path).status_code == 404


def test_cross_site_writes_and_rate_limit(app, monkeypatch):
    c = signed_in(app, monkeypatch, FRIEND)
    for site in ("cross-site", "same-site"):
        assert c.post("/api/v2/memory", json={}, headers={"sec-fetch-site": site}).status_code == 403
    codes = [client(app).post("/api/auth/login", json={"password": "x"}).status_code for _ in range(12)]
    assert codes[0] == 401 and codes[-1] == 429


# -- keys ---------------------------------------------------------------------


def keys_of(c) -> dict:
    return {item["key"]: item for item in c.get("/api/v2/keys").json()["items"]}


def test_keys_are_per_profile(app, monkeypatch):
    owner, friend = signed_in(app, monkeypatch, OWNER), signed_in(app, monkeypatch, FRIEND)
    secrets_ = {"ANTHROPIC_API_KEY": "sk-owner-000000001234", "GARMIN_EMAIL": "o@example.test",
                "GARMIN_PASSWORD": "p'w #$ \\owner", "FITATU_PASSWORD": "fit-owner",
                "WITHINGS_CLIENT_ID": "wid", "WITHINGS_CLIENT_SECRET": "wsecret-owner-9999"}
    assert owner.put("/api/v2/keys", json={"updates": secrets_}).status_code == 200
    mine = keys_of(owner)
    assert mine["ANTHROPIC_API_KEY"] == {"key": "ANTHROPIC_API_KEY", "group": "ai", "secret": True, "set": True,
                                         "value": None, "preview": "1234"}
    assert mine["GARMIN_PASSWORD"]["preview"] is None and mine["GARMIN_EMAIL"]["value"] == "o@example.test"
    assert "owner-0" not in owner.get("/api/v2/keys").text + owner.get("/api/settings").text
    assert profiles.read_env(profiles.ENV_PATH)["GARMIN_PASSWORD"] == "p'w #$ \\owner"

    theirs = keys_of(friend)
    assert friend.get("/api/v2/keys").json()["owner"] is False
    assert not any(item["set"] for item in theirs.values()) and "GOOGLE_CLIENT_SECRET" not in theirs
    with profiles.use(profiles.profile_id(FRIEND)):
        assert llm._env("ANTHROPIC_API_KEY") == "" and not legacy_coach._use_anthropic()
        assert garmin_auth.env_credentials() == (None, None)
        with pytest.raises(RuntimeError):
            withings.authorize_url()
    assert friend.post("/api/garmin/login", json={}).status_code == 400
    assert friend.post("/api/fitatu/login", json={}).status_code == 400

    assert friend.put("/api/v2/keys", json={"updates": {"ANTHROPIC_API_KEY": "sk-friend-00005678"}}).status_code == 200
    assert os.environ["ANTHROPIC_API_KEY"] == "sk-owner-000000001234"
    with profiles.use(profiles.profile_id(FRIEND)):
        assert llm._env("ANTHROPIC_API_KEY") == "sk-friend-00005678"
    owner.put("/api/v2/keys", json={"updates": {"ANTHROPIC_API_KEY": ""}})
    assert not keys_of(owner)["ANTHROPIC_API_KEY"]["set"]
    assert "ANTHROPIC_API_KEY=\n" in profiles.ENV_PATH.read_text()


def test_keys_are_validated(app, monkeypatch):
    owner, friend = signed_in(app, monkeypatch, OWNER), signed_in(app, monkeypatch, FRIEND)
    put = lambda c, **updates: c.put("/api/v2/keys", json={"updates": updates}).status_code  # noqa: E731
    assert put(friend, ALLOWED_EMAILS=STRANGER) == 403
    assert put(friend, GOOGLE_CLIENT_SECRET="x") == 403
    assert put(owner, ANTHROPIC_API_KEY="a\nAPP_PASSWORD=x") == 400
    assert put(owner, APP_PASSWORD="x") == 400
    assert put(owner, OWNER_EMAIL=STRANGER) == 400
    assert put(owner, APPLE_PRIVATE_KEY="not a key") == 400
    assert owner.post("/api/settings/env", json={"updates": {"APP_PASSWORD": "x"}}).status_code == 410


# -- isolation ----------------------------------------------------------------


def test_data_does_not_cross_profiles(app, monkeypatch):
    owner, friend = signed_in(app, monkeypatch, OWNER), signed_in(app, monkeypatch, FRIEND)
    owner.post("/api/v2/memory", json={"category": "health", "text": "owner only"})
    owner.put("/api/v2/goals", json={"goal_weight_kg": 77})
    owner.post("/api/v2/weight", json={"date": "2026-12-01", "kg": 90})
    assert friend.get("/api/v2/memory").json()["items"] == []
    assert friend.get("/api/v2/equipment").json()["items"] == []
    assert friend.get("/api/v2/goals").json() != owner.get("/api/v2/goals").json()
    assert friend.get("/api/v2/weight?days=365").json()["points"] == []
    assert len(friend.get("/api/v2/targets").json()["items"]) == 1  # no seeded personal goals
    for path in ("/api/v2/today", "/api/v2/plan", "/api/v2/workout/next", "/api/v2/report/doctor"):
        response = friend.get(path)
        assert response.status_code == 200 and "owner only" not in response.text, path
    friend.post("/api/v2/memory", json={"category": "health", "text": "friend only"})
    assert [m["text"] for m in owner.get("/api/v2/memory").json()["items"]] == ["owner only"]


def test_files_and_garmin_are_per_profile(app, tmp_path, monkeypatch):
    for name, content in (("program.json", '{"title": "owner"}'), ("profile.md", "owner profile"),
                          ("seed.json", '[{"category": "health", "text": "owner seed"}]')):
        (tmp_path / name).write_text(content)
    monkeypatch.setattr(training, "PROGRAM_PATH", tmp_path / "program.json")
    monkeypatch.setattr(coach, "PROFILE_PATH", tmp_path / "profile.md")
    monkeypatch.setattr(coach, "SEED_PATH", tmp_path / "seed.json")
    monkeypatch.setattr(legacy_coach, "PROMPT_DIR", tmp_path)
    monkeypatch.setattr(labs, "_PDF_DIRS", [tmp_path / "luxmed-pdf"])
    (tmp_path / "luxmed-pdf").mkdir()
    (tmp_path / "luxmed-pdf" / "a.pdf").write_bytes(b"%PDF")
    tokens = tmp_path / "garmin-owner"
    tokens.mkdir()
    (tokens / "garmin_tokens.json").write_text('{"di_token": "owner"}')
    monkeypatch.setattr(garmin_auth, "GARTH_TOKEN_DIR", tokens)
    folders = []
    monkeypatch.setattr(garmin_auth, "_do_login", lambda email, password, st, folder: folders.append(folder))
    monkeypatch.setattr(garmin_auth, "_states", {})

    assert legacy_coach._profile() == "owner profile" and labs._pdf_path("a.pdf")
    garmin_auth.start_login("o@example.test", "x")
    pid = profiles.create(FRIEND)
    with profiles.use(pid):
        home = profiles.PROFILES_DIR / pid
        assert training.program_path() == home / "data" / "training_program.json"
        assert training.load_program()["title"] != "owner"
        assert legacy_coach._profile() == ""
        assert coach._memory() == [] and "owner" not in coach._stable_prompt([])
        assert labs._pdf_path("a.pdf") is None
        assert not garmin_auth.tokens_exist() and not garmin_auth.is_logged_in()
        assert garmin_auth.login_status()["status"] == "idle"
        garmin_auth.start_login("f@example.test", "x")
        raw = garmin_sync._dump_raw("daily", "d.json", {})
        assert (home / raw).is_file() and db.root() == home
    assert folders == [tokens, home / "garmin"]  # the login thread got the right folder


def test_withings_callback_goes_to_the_profile_that_started(app, monkeypatch):
    friend = signed_in(app, monkeypatch, FRIEND)
    friend.put("/api/v2/keys", json={"updates": {"WITHINGS_CLIENT_ID": "i", "WITHINGS_CLIENT_SECRET": "s"}})
    connected = []
    monkeypatch.setattr(withings, "_connect", lambda code: connected.append(profiles.current()))
    location = friend.get("/api/withings/authorize").headers["location"]
    state = parse_qs(urlsplit(location).query)["state"][0]
    stranger = client(app)
    assert stranger.get(f"/api/withings/callback?code=c&state={state}").status_code == 400
    assert friend.get(f"/api/withings/callback?code=c&state={state}").status_code == 302
    assert connected == [profiles.profile_id(FRIEND)]


def test_auto_sync_visits_every_profile(app):
    pid = profiles.create(FRIEND)
    profiles.create(STRANGER)  # not allowed any more: left alone
    seen = []
    scheduler.run_all(lambda: seen.append(profiles.current()) or {"results": []})
    assert seen == [None, pid]


@pytest.mark.parametrize("host", ["testserver/api/health?x=", "testserver/api/auth/status#", "testserver/?x="])
def test_host_header_cannot_make_a_private_path_public(app, host):
    assert client(app).get("/api/v2/goals", headers={"host": host}).status_code in (400, 401)


def test_many_addresses_do_not_reset_the_overall_limit(app):
    anonymous = client(app)

    def attempt(address: str) -> int:
        return anonymous.post("/api/auth/login", json={"password": "x"},
                              headers={"cf-connecting-ip": address}).status_code

    assert [attempt(f"a{i}") for i in range(auth.LIMIT_TOTAL)] == [401] * auth.LIMIT_TOTAL
    for i in range(5100):  # enough different clients to trigger the clean-up
        auth._hits[f"login:b{i}"] = auth.deque()
    assert attempt("c") == 429 and attempt("d") == 429
