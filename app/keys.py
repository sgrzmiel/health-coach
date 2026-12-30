"""Per-profile integration keys, edited in Settings. Secrets are never returned."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import profiles, vault
from .v2.i18n import tr

router = APIRouter()

# key: (group, secret, show the last 4 characters)
_PROFILE_KEYS = {
    "ANTHROPIC_API_KEY": ("ai", True, True),
    "DEEPSEEK_API_KEY": ("ai", True, True),
    "GARMIN_EMAIL": ("garmin", False, False),
    "GARMIN_PASSWORD": ("garmin", True, False),
    "FITATU_EMAIL": ("fitatu", False, False),
    "FITATU_PASSWORD": ("fitatu", True, False),
    "WITHINGS_CLIENT_ID": ("withings", False, False),
    "WITHINGS_CLIENT_SECRET": ("withings", True, True),
}
_OWNER_KEYS = {
    "GOOGLE_CLIENT_ID": ("login", False, False),
    "GOOGLE_CLIENT_SECRET": ("login", True, True),
    "APPLE_CLIENT_ID": ("login", False, False),
    "APPLE_TEAM_ID": ("login", False, False),
    "APPLE_KEY_ID": ("login", False, False),
    "APPLE_PRIVATE_KEY": ("login", True, False),
    "ALLOWED_EMAILS": ("login", False, False),
}
ALL = {**_PROFILE_KEYS, **_OWNER_KEYS}


def _view() -> dict:
    owner = profiles.is_owner()
    items = []
    for name, (group, secret, preview) in (ALL if owner else _PROFILE_KEYS).items():
        value = profiles.key(name)
        items.append({
            "key": name, "group": group, "secret": secret, "set": bool(value),
            "value": (value or None) if not secret else None,
            "preview": value[-4:] if preview and len(value) >= 12 else None,
        })
    return {"owner": owner, "items": items}


def _private_key(value: str) -> str:
    """Reject a key that could not sign, so a bad paste is noticed now and not at sign-in."""
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    value = value.replace("\\n", "\n").replace("\r\n", "\n").strip() + "\n"
    try:
        if not isinstance(load_pem_private_key(value.encode(), password=None), ec.EllipticCurvePrivateKey):
            raise ValueError
    except Exception:
        raise HTTPException(400, tr("To nie jest klucz prywatny Apple (.p8).", "This is not an Apple private key (.p8)."))
    return value


class Updates(BaseModel):
    updates: dict[str, str]


@router.get("/keys")
def get_keys() -> dict:
    return _view()


@router.put("/keys")
def put_keys(body: Updates) -> dict:
    values = {}
    for name, value in body.updates.items():
        if name not in ALL:
            raise HTTPException(400, tr("Nieznany klucz.", "Unknown key."))
        if name in _OWNER_KEYS and not profiles.is_owner():
            raise HTTPException(403, tr("Ustawienia logowania zmienia tylko właściciel.",
                                        "Only the owner can change sign-in settings."))
        value = value.strip()
        if len(value) > 4000:
            raise HTTPException(400, tr("Za długa wartość.", "Value is too long."))
        if value.startswith(vault.PREFIX):
            raise HTTPException(400, tr("Nieprawidłowa wartość.", "Invalid value."))
        if name in profiles.MULTILINE:
            value = _private_key(value) if value else ""
        elif any(not c.isprintable() for c in value):
            raise HTTPException(400, tr("Wartość musi być w jednej linii.", "The value must be a single line."))
        values[name] = value
    if values:  # written only after everything validated
        profiles.write_env(values)
    return _view()
