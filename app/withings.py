"""Withings OAuth 2 + measurements sync."""

from __future__ import annotations

import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import httpx

from . import db, profiles, vault

AUTHORIZE_URL = "https://account.withings.com/oauth2_user/authorize2"
TOKEN_URL = "https://wbsapi.withings.net/v2/oauth2"
MEASURE_URL = "https://wbsapi.withings.net/measure"
REDIRECT_URI = "http://localhost:8001/api/withings/callback"
SCOPE = "user.metrics"

MEASURE_TYPES = "1,6,8,76,77"
TYPE_NAMES = {1: "weight_kg", 6: "fat_pct", 8: "fat_mass_kg", 76: "muscle_mass_kg", 77: "water_pct"}

STATE_TTL = 600
_states: dict[str, tuple[float, Optional[str]]] = {}  # OAuth state -> (expiry, profile)


def _creds() -> tuple[str, str]:
    cid = profiles.key("WITHINGS_CLIENT_ID")
    sec = profiles.key("WITHINGS_CLIENT_SECRET")
    if not cid or not sec:
        raise RuntimeError("Withings client_id / client_secret missing in Settings")
    return cid, sec


def redirect_uri() -> str:
    explicit = os.environ.get("WITHINGS_REDIRECT_URI", "").strip()
    public = os.environ.get("PUBLIC_URL", "").strip().rstrip("/")
    return explicit or (f"{public}/api/withings/callback" if public else REDIRECT_URI)


def authorize_url() -> tuple[str, str]:
    """(URL, state). The caller binds the state to the browser with a cookie."""
    cid, _ = _creds()
    now = time.time()
    for old in [s for s, (expires, _) in _states.items() if expires < now]:
        _states.pop(old, None)
    state = secrets.token_urlsafe(16)
    _states[state] = (now + STATE_TTL, profiles.current())
    params = {"response_type": "code", "client_id": cid, "state": state, "scope": SCOPE, "redirect_uri": redirect_uri()}
    return str(httpx.URL(AUTHORIZE_URL).copy_with(params=params)), state


def handle_callback(code: str, state: str) -> dict:
    """The callback is public: the state says whose account is being connected."""
    expires, pid = _states.pop(state, (0.0, None))
    if expires < time.time():
        raise RuntimeError("Invalid OAuth state (CSRF check). Restart the connection.")
    with profiles.use(pid):
        return _connect(code)


def _connect(code: str) -> dict:
    cid, sec = _creds()
    r = httpx.post(TOKEN_URL, data={"action": "requesttoken", "grant_type": "authorization_code", "client_id": cid, "client_secret": sec, "code": code, "redirect_uri": redirect_uri()}, timeout=30.0)
    payload = r.json()
    if payload.get("status") != 0:
        raise RuntimeError(f"Withings token exchange failed: {payload}")
    _save_tokens(payload["body"])
    return {"ok": True, "userid": payload["body"].get("userid")}


def _save_tokens(body: dict) -> None:
    access = body["access_token"]
    refresh = body["refresh_token"]
    expires_in = int(body["expires_in"])
    userid = str(body.get("userid", ""))
    expires_at = (datetime.now(timezone.utc) + timedelta(seconds=expires_in - 60)).isoformat()
    db._q(
        "INSERT INTO withings_tokens (id, access_token, refresh_token, expires_at, userid) VALUES (1, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET access_token=excluded.access_token, refresh_token=excluded.refresh_token, expires_at=excluded.expires_at, userid=excluded.userid",
        (vault.encrypt(access), vault.encrypt(refresh), expires_at, userid),
    )


def _load_tokens() -> Optional[dict]:
    row = db._qone("SELECT * FROM withings_tokens WHERE id = 1")
    if not row:
        return None
    return {**dict(row), "access_token": vault.decrypt(row["access_token"]),
            "refresh_token": vault.decrypt(row["refresh_token"])}


def is_connected() -> bool:
    return _load_tokens() is not None


def _refresh_tokens() -> dict:
    tokens = _load_tokens()
    if not tokens:
        raise RuntimeError("Not connected to Withings")
    cid, sec = _creds()
    r = httpx.post(TOKEN_URL, data={"action": "requesttoken", "grant_type": "refresh_token", "client_id": cid, "client_secret": sec, "refresh_token": tokens["refresh_token"]}, timeout=30.0)
    payload = r.json()
    if payload.get("status") != 0:
        raise RuntimeError(f"Withings refresh failed: {payload}")
    _save_tokens(payload["body"])
    return payload["body"]


def _ensure_fresh_token() -> str:
    tokens = _load_tokens()
    if not tokens:
        raise RuntimeError("Not connected to Withings")
    expires_at = datetime.fromisoformat(tokens["expires_at"])
    if datetime.now(timezone.utc) >= expires_at:
        tokens = _refresh_tokens()
        return tokens["access_token"]
    return tokens["access_token"]


def _decode_measure(m: dict) -> Optional[float]:
    try:
        return float(m["value"]) * (10 ** int(m["unit"]))
    except (KeyError, TypeError, ValueError):
        return None


def sync_measurements(days: int = 180) -> dict:
    access = _ensure_fresh_token()
    start = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())
    end = int(datetime.now(timezone.utc).timestamp())
    r = httpx.post(MEASURE_URL, headers={"Authorization": f"Bearer {access}"}, data={"action": "getmeas", "meastypes": MEASURE_TYPES, "startdate": start, "enddate": end}, timeout=60.0)
    payload = r.json()
    if payload.get("status") != 0:
        raise RuntimeError(f"Withings getmeas failed: {payload}")

    grps = payload.get("body", {}).get("measuregrps", [])
    daily: dict[str, dict] = {}
    for g in grps:
        d = datetime.fromtimestamp(g["date"], tz=timezone.utc).date().isoformat()
        slot = daily.setdefault(d, {})
        for m in g.get("measures", []):
            name = TYPE_NAMES.get(m["type"])
            if not name:
                continue
            val = _decode_measure(m)
            if val is None:
                continue
            slot[name] = val

    inserted = 0
    for d, vals in daily.items():
        if "weight_kg" not in vals:
            continue
        db._q(
            "INSERT OR REPLACE INTO withings_weights (date, weight_kg, fat_mass_kg, muscle_mass_kg, water_pct, raw_json) VALUES (?, ?, ?, ?, ?, ?)",
            (d, vals.get("weight_kg"), vals.get("fat_mass_kg"), vals.get("muscle_mass_kg"), vals.get("water_pct"), None),
        )
        inserted += 1

    if daily:
        latest = max(daily.keys())
        if "weight_kg" in daily[latest]:
            db.set_config("current_weight_kg", f"{daily[latest]['weight_kg']:.1f}")

    return {"inserted_days": inserted, "raw_groups": len(grps)}


def recent_weights(limit: int = 60) -> list[dict]:
    rows = db._qa("SELECT * FROM withings_weights ORDER BY date DESC LIMIT ?", (limit,))
    return [dict(r) for r in rows]


def status() -> dict:
    tokens = _load_tokens()
    if not tokens:
        return {"connected": False}
    return {"connected": True, "userid": tokens.get("userid"), "expires_at": tokens.get("expires_at")}


def disconnect() -> None:
    db._q("DELETE FROM withings_tokens WHERE id = 1")
