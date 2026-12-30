"""Sessions and sign-in modes. Sessions live in the owner's database for every profile."""

from __future__ import annotations

import hashlib
import os
import secrets
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Cookie, HTTPException, Request, Response

from . import db, profiles

COOKIE_NAME = "hc_session"
SESSION_TTL = timedelta(days=30)
# Written on the owner's first successful OAuth sign-in. A file, not a database row, so that
# copying a database over the server's one cannot switch password login back on.
CONFIRMED_PATH = profiles.ROOT / ".oauth_confirmed"

PROVIDER_KEYS = {
    "google": ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"),
    "apple": ("APPLE_CLIENT_ID", "APPLE_TEAM_ID", "APPLE_KEY_ID", "APPLE_PRIVATE_KEY"),
}


def providers() -> list[str]:
    """Sign-in providers that are fully configured (server-wide, the owner's keys)."""
    if not profiles.owner_email():
        return []
    return [name for name, keys in PROVIDER_KEYS.items() if all(os.environ.get(k, "").strip() for k in keys)]


def _password() -> str:
    return (os.environ.get("APP_PASSWORD") or "").strip()


def password_enabled() -> bool:
    """Password login works until OAuth has proven to work (or ALLOW_PASSWORD_LOGIN=1)."""
    if not _password():
        return False
    if os.environ.get("ALLOW_PASSWORD_LOGIN", "").strip() == "1":
        return True
    return not (CONFIRMED_PATH.exists() and providers())


def confirm_oauth() -> None:
    CONFIRMED_PATH.touch(mode=0o600)
    with profiles.use(None):
        db._q("DELETE FROM sessions WHERE email IS NULL")


def is_open_mode() -> bool:
    """No sign-in configured at all, and never was. Only local clients get in (see main._guard)."""
    return not _password() and not providers() and not CONFIRMED_PATH.exists()


def mode() -> str:
    if providers():
        return "oauth"
    if _password():
        return "password"
    return "open" if is_open_mode() else "oauth"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def is_https(request: Request) -> bool:
    forwarded = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return (request.url.scheme == "https" or forwarded == "https"
            or os.environ.get("PUBLIC_URL", "").startswith("https://"))


def session(token: Optional[str]) -> Optional[dict]:
    """{"email": str|None} for a valid session; None email means a password session (the owner)."""
    if not token:
        return None
    with profiles.use(None):
        row = db._qone("SELECT email FROM sessions WHERE token = ? AND expires_at > ?",
                       (digest(token), _now().isoformat()))
    if not row:
        return None
    email = row["email"]
    if email is None:
        return {"email": None} if password_enabled() else None
    return {"email": email} if email in profiles.allowed_emails() else None


def profile_of(found: dict) -> Optional[str]:
    return None if found["email"] is None else profiles.profile_id(found["email"])


def is_token_valid(token: Optional[str]) -> bool:
    return is_open_mode() or session(token) is not None


def create_session(request: Request, response: Response, email: Optional[str]) -> None:
    token = secrets.token_urlsafe(32)
    with profiles.use(None):
        db._q("DELETE FROM sessions WHERE expires_at < ?", (_now().isoformat(),))
        db._q("INSERT INTO sessions(token, expires_at, email) VALUES (?, ?, ?)",
              (digest(token), (_now() + SESSION_TTL).isoformat(), email))
    response.set_cookie(key=COOKIE_NAME, value=token, httponly=True, samesite="lax",
                        secure=is_https(request), max_age=int(SESSION_TTL.total_seconds()))


def login(password: str, request: Request, response: Response) -> bool:
    if is_open_mode():
        return True
    if not password_enabled():
        return False
    if not secrets.compare_digest(password.strip().encode(), _password().encode()):
        return False
    create_session(request, response, None)
    return True


def logout(token: Optional[str], response: Response) -> None:
    if token:
        with profiles.use(None):
            db._q("DELETE FROM sessions WHERE token = ?", (digest(token),))
    response.delete_cookie(COOKIE_NAME)


def current_status(token: Optional[str]) -> dict:
    opened = is_open_mode()
    found = None if opened else session(token)
    email = None
    if found:
        email = found["email"] or profiles.owner_email() or None
    return {"authenticated": opened or found is not None, "mode": mode(), "password": password_enabled(),
            "providers": providers(), "email": email}


def require_auth(hc_session: Optional[str] = Cookie(default=None, alias=COOKIE_NAME)) -> None:
    if not is_token_valid(hc_session):
        raise HTTPException(status_code=401, detail="authentication required")


# -- rate limiting (in memory, one process) -----------------------------------

_hits: dict[str, deque] = {}
LIMIT_PER_CLIENT = 20  # per minute and bucket
LIMIT_TOTAL = 200


def rate_limit(request: Request, bucket: str, limit: int = LIMIT_PER_CLIENT) -> None:
    # Behind the tunnel every request has the same peer address; Cloudflare adds the real one.
    client = request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "")
    now = time.monotonic()
    if len(_hits) > 5000:  # forget clients, never the totals: many addresses must not reset the overall cap
        for name in [n for n in list(_hits) if not n.endswith(":*")]:
            _hits.pop(name, None)
    checks = ((f"{bucket}:{client}", limit), (f"{bucket}:*", LIMIT_TOTAL))
    for name, cap in checks:
        seen = _hits.setdefault(name, deque())
        while seen and now - seen[0] > 60:
            seen.popleft()
        if len(seen) >= cap:
            raise HTTPException(status_code=429, detail="too many requests", headers={"Retry-After": "60"})
    for name, _ in checks:
        _hits.setdefault(name, deque()).append(now)
