"""Sign in with Google or Apple: server-side OAuth code flow with ID token verification."""

from __future__ import annotations

import base64
import hashlib
import logging
import os
import re
import secrets
import time
from typing import Optional
from urllib.parse import parse_qs, urlencode

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel

from . import auth, db, profiles

router = APIRouter()
log = logging.getLogger(__name__)

PROVIDERS = {
    "google": {
        "authorize": "https://accounts.google.com/o/oauth2/v2/auth",
        "token": "https://oauth2.googleapis.com/token",
        "jwks": "https://www.googleapis.com/oauth2/v3/certs",
        "issuers": ("https://accounts.google.com", "accounts.google.com"),
        "params": {"scope": "openid email", "prompt": "select_account"},
    },
    "apple": {
        "authorize": "https://appleid.apple.com/auth/authorize",
        "token": "https://appleid.apple.com/auth/token",
        "jwks": "https://appleid.apple.com/auth/keys",
        "issuers": ("https://appleid.apple.com",),
        "params": {"scope": "email", "response_mode": "form_post"},
    },
}
APP_REDIRECT = "healthcoach://auth"
BINDING_COOKIE = "hc_oauth"  # ties the state to the browser that started the flow
STATE_TTL = 600
CODE_TTL = 120
_CHALLENGE = re.compile(r"^[A-Za-z0-9_-]{43}$")


class _NotAllowed(Exception):
    pass


def _client_id(provider: str) -> str:
    return os.environ.get(f"{provider.upper()}_CLIENT_ID", "").strip()


def _client_secret(provider: str) -> str:
    if provider == "google":
        return os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
    with profiles.use(None):
        private_key = profiles.key("APPLE_PRIVATE_KEY")
    import jwt  # imported when used, so the app still starts before `pip install -r requirements.txt`

    now = int(time.time())
    return jwt.encode(
        {"iss": os.environ.get("APPLE_TEAM_ID", "").strip(), "iat": now, "exp": now + 300,
         "aud": "https://appleid.apple.com", "sub": _client_id("apple")},
        private_key, algorithm="ES256", headers={"kid": os.environ.get("APPLE_KEY_ID", "").strip()},
    )


def _exchange_code(provider: str, code: str, redirect_uri: str) -> str:
    """The provider's ID token for an authorization code."""
    r = httpx.post(PROVIDERS[provider]["token"], timeout=20.0, data={
        "grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri,
        "client_id": _client_id(provider), "client_secret": _client_secret(provider)})
    r.raise_for_status()
    return r.json()["id_token"]


def _jwks(provider: str) -> dict:
    r = httpx.get(PROVIDERS[provider]["jwks"], timeout=20.0)
    r.raise_for_status()
    return r.json()


def verify_id_token(provider: str, token: str, nonce: str) -> str:
    """Signature, issuer, audience, expiry, nonce and verified email. Returns the email."""
    import jwt

    kid = jwt.get_unverified_header(token).get("kid")
    key = next(k for k in jwt.PyJWKSet.from_dict(_jwks(provider)).keys if k.key_id == kid)
    claims = jwt.decode(token, key.key, algorithms=["RS256"], audience=_client_id(provider), leeway=60,
                        options={"require": ["exp", "iat", "iss", "aud", "sub"]})
    if claims["iss"] not in PROVIDERS[provider]["issuers"]:
        raise ValueError("issuer")
    if not secrets.compare_digest(str(claims.get("nonce", "")).encode(), nonce.encode()):
        raise ValueError("nonce")
    if claims.get("email_verified") not in (True, "true"):
        raise ValueError("email not verified")
    email = profiles.norm(claims.get("email", ""))
    if not email:
        raise ValueError("no email")
    return email


def _base_url(request: Request) -> str:
    configured = os.environ.get("PUBLIC_URL", "").strip().rstrip("/")
    if configured:
        return configured
    scheme = "https" if auth.is_https(request) else "http"
    return f"{scheme}://{request.headers.get('host', '')}"


def _enabled(provider: str) -> None:
    if provider not in auth.providers():
        raise HTTPException(status_code=404, detail="provider not configured")


@router.get("/{provider}/start")
def start(provider: str, request: Request, next: str = "web", challenge: str = "") -> RedirectResponse:  # noqa: A002
    auth.rate_limit(request, "start")
    _enabled(provider)
    if next not in ("web", "app") or (next == "app" and not _CHALLENGE.match(challenge)):
        raise HTTPException(status_code=400, detail="bad next or challenge")
    state, binding, nonce = (secrets.token_urlsafe(32) for _ in range(3))
    redirect_uri = f"{_base_url(request)}/api/auth/{provider}/callback"
    now = int(time.time())
    with profiles.use(None):
        db._q("DELETE FROM oauth_states WHERE expires_at < ?", (now,))
        db._q("DELETE FROM oauth_states WHERE rowid <= (SELECT MAX(rowid) FROM oauth_states) - 500")
        db._q("INSERT INTO oauth_states (state, provider, binding, nonce, next, challenge, redirect_uri, expires_at) "
              "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
              (auth.digest(state), provider, auth.digest(binding), nonce, next, challenge, redirect_uri, now + STATE_TTL))
    params = {"response_type": "code", "client_id": _client_id(provider), "redirect_uri": redirect_uri,
              "state": state, "nonce": nonce, **PROVIDERS[provider]["params"]}
    response = RedirectResponse(f"{PROVIDERS[provider]['authorize']}?{urlencode(params)}", status_code=302)
    # Apple answers with a cross-site POST, which only carries a SameSite=None (hence Secure) cookie.
    cross_site = provider == "apple"
    response.set_cookie(BINDING_COOKIE, binding, max_age=STATE_TTL, path="/api/auth", httponly=True,
                        samesite="none" if cross_site else "lax", secure=cross_site or auth.is_https(request))
    return response


def _take(table: str, column: str, value: str) -> Optional[dict]:
    """Read and delete a single-use row; only one caller can win."""
    with profiles.use(None):
        row = db._qone(f"SELECT * FROM {table} WHERE {column} = ?", (auth.digest(value),))
        if not row or not db._q(f"DELETE FROM {table} WHERE {column} = ?", (auth.digest(value),)).rowcount:
            return None
    return dict(row) if row["expires_at"] >= int(time.time()) else None


def _finish(request: Request, provider: str, params: dict) -> RedirectResponse:
    state = _take("oauth_states", "state", params.get("state", ""))
    to_app = bool(state) and state["next"] == "app"

    def fail(code: str) -> RedirectResponse:
        url = f"{APP_REDIRECT}?error={code}" if to_app else f"/?auth_error={code}"
        return RedirectResponse(url, status_code=302)

    binding = request.cookies.get(BINDING_COOKIE, "")
    if (not state or state["provider"] != provider or not params.get("code")
            or not secrets.compare_digest(auth.digest(binding), state["binding"])):
        return fail("failed")
    try:
        token = _exchange_code(provider, params["code"], state["redirect_uri"])
        email = verify_id_token(provider, token, state["nonce"])
        if email not in profiles.allowed_emails():
            raise _NotAllowed
        profiles.create(email)
    except _NotAllowed:
        return fail("not_allowed")
    except Exception as exc:  # messages can carry tokens or response bodies: log the type only
        log.warning("%s sign-in failed: %s", provider, type(exc).__name__)
        return fail("failed")
    if email == profiles.owner_email():
        auth.confirm_oauth()
    if to_app:
        code = secrets.token_urlsafe(32)
        with profiles.use(None):
            db._q("DELETE FROM oauth_codes WHERE expires_at < ?", (int(time.time()),))
            db._q("INSERT INTO oauth_codes (code, email, challenge, expires_at) VALUES (?, ?, ?, ?)",
                  (auth.digest(code), email, state["challenge"], int(time.time()) + CODE_TTL))
        response = RedirectResponse(f"{APP_REDIRECT}?code={code}", status_code=302)
    else:
        response = RedirectResponse("/", status_code=302)
        auth.create_session(request, response, email)
    response.delete_cookie(BINDING_COOKIE, path="/api/auth")
    return response


@router.api_route("/{provider}/callback", methods=["GET", "POST"])
async def callback(provider: str, request: Request) -> RedirectResponse:
    auth.rate_limit(request, "callback")
    _enabled(provider)
    if request.method == "POST":
        body = b""
        async for chunk in request.stream():
            body += chunk
            if len(body) > 20_000:
                raise HTTPException(status_code=413, detail="too large")
        params = {k: v[0] for k, v in parse_qs(body.decode("utf-8", "replace")).items()}
    else:
        params = dict(request.query_params)
    return await run_in_threadpool(_finish, request, provider, params)


class Exchange(BaseModel):
    code: str
    verifier: str


@router.post("/exchange")
def exchange(body: Exchange, request: Request) -> JSONResponse:
    """The native app trades the one-time code from the redirect for a session cookie."""
    auth.rate_limit(request, "exchange")
    row = _take("oauth_codes", "code", body.code)
    expected = base64.urlsafe_b64encode(hashlib.sha256(body.verifier.encode()).digest()).rstrip(b"=").decode()
    if (not row or not secrets.compare_digest(expected, row["challenge"])
            or row["email"] not in profiles.allowed_emails()):
        raise HTTPException(status_code=401, detail="invalid code")
    response = JSONResponse({"ok": True})
    auth.create_session(request, response, row["email"])
    return response
