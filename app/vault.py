"""Encryption of stored secrets (keys in .env / profile.env, integration tokens in SQLite).

The master key is HC_SECRET_KEY, or the file named by HC_SECRET_KEY_FILE; it must live outside the
app directory. Without one, values are stored in plain text (local development, tests). Encrypted
values look like enc:v1:<base64 of nonce + AES-256-GCM ciphertext>; plain ones are accepted on
read and encrypted by migrate() at the next start. Errors never contain keys or values.
"""

from __future__ import annotations

import base64
import hashlib
import os
import sqlite3
from pathlib import Path
from typing import Optional

PREFIX = "enc:v1:"
# The keys whose values are secrets; e-mails and client IDs stay readable.
SECRET_KEYS = {
    "ANTHROPIC_API_KEY", "DEEPSEEK_API_KEY", "GARMIN_PASSWORD", "FITATU_PASSWORD", "WITHINGS_CLIENT_SECRET",
    "GOOGLE_CLIENT_SECRET", "APPLE_PRIVATE_KEY", "APP_PASSWORD",
}
_TOKEN_TABLES = ("withings_tokens", "fitatu_tokens")
_TOKEN_COLUMNS = ("access_token", "refresh_token")


class SecretError(RuntimeError):
    pass


def _master_key() -> Optional[bytes]:
    value = os.environ.get("HC_SECRET_KEY", "").strip()
    if not value:
        path = os.environ.get("HC_SECRET_KEY_FILE", "").strip()
        if not path:
            return None
        try:
            value = Path(path).read_text().strip()
        except (OSError, UnicodeError) as exc:
            raise SecretError(f"cannot read the secret key file {path}: {type(exc).__name__}") from None
    if len(value) < 32:
        raise SecretError("the secret key is shorter than 32 characters")
    return hashlib.sha256(value.encode()).digest()


def encrypt(value: str) -> str:
    """The form to store. Empty values, and everything when there is no key, stay as they are."""
    key = _master_key()
    if key is None or not value:
        return value
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = os.urandom(12)
    data = nonce + AESGCM(key).encrypt(nonce, value.encode(), PREFIX.encode())
    return PREFIX + base64.urlsafe_b64encode(data).decode()


def decrypt(value: str) -> str:
    """Plain text of a stored value; a value without the prefix is returned unchanged."""
    if not value.startswith(PREFIX):
        return value
    key = _master_key()
    if key is None:
        raise SecretError("encrypted values are stored, but HC_SECRET_KEY / HC_SECRET_KEY_FILE is not set")
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    try:
        data = base64.urlsafe_b64decode(value[len(PREFIX):].encode())
        return AESGCM(key).decrypt(data[:12], data[12:], PREFIX.encode()).decode()
    except (InvalidTag, ValueError):
        raise SecretError("cannot decrypt a stored secret: wrong key or damaged value") from None


# -- migration ----------------------------------------------------------------


def _token_values(path: Path) -> list[tuple[str, str, str]]:
    """(table, column, value) of every stored token in one database."""
    c = sqlite3.connect(str(path), timeout=15)
    try:
        tables = {row[0] for row in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        return [(table, column, value)
                for table in _TOKEN_TABLES if table in tables
                for column in _TOKEN_COLUMNS
                for (value,) in c.execute(f"SELECT {column} FROM {table} WHERE id = 1")
                if value]
    finally:
        c.close()


def _encrypt_database(path: Path, plain: list[tuple[str, str, str]]) -> None:
    c = sqlite3.connect(str(path), timeout=15, isolation_level=None)
    try:
        c.execute("PRAGMA secure_delete = ON")
        c.execute("BEGIN IMMEDIATE")
        for table, column, value in plain:
            c.execute(f"UPDATE {table} SET {column} = ? WHERE id = 1 AND {column} = ?", (encrypt(value), value))
        c.execute("COMMIT")
        # Older copies of the tokens can linger in free pages and in the write-ahead log.
        c.execute("VACUUM")
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        c.close()  # an unfinished transaction is rolled back


def migrate() -> None:
    """Encrypt the plain-text secrets of every profile. Safe to run at every start.

    Everything already encrypted is decrypted first, so a wrong or missing key stops the start
    before anything is written.
    """
    from . import db, profiles

    folders = sorted(p for p in profiles.PROFILES_DIR.glob("*") if p.is_dir())
    env_files = [profiles.ENV_PATH, *(f / "profile.env" for f in folders)]
    databases = [db.DB_PATH, *(f / "health.db" for f in folders)]

    env_plain: list[tuple[Path, dict[str, str]]] = []
    db_plain: list[tuple[Path, list[tuple[str, str, str]]]] = []
    for path in env_files:
        plain = {}
        for name, value in profiles.read_env(path).items():
            if name not in SECRET_KEYS or not value:
                continue
            if value.startswith(PREFIX):
                _check(value, f"{name} in {path}")
            else:
                plain[name] = value
        if plain:
            env_plain.append((path, plain))
    for path in databases:
        if not path.exists():
            continue
        plain_tokens = []
        for table, column, value in _token_values(path):
            if value.startswith(PREFIX):
                _check(value, f"{table}.{column} in {path}")
            else:
                plain_tokens.append((table, column, value))
        if plain_tokens:
            db_plain.append((path, plain_tokens))

    if _master_key() is None:
        return
    for path, plain in env_plain:
        profiles.rewrite_env(path, {name: encrypt(value) for name, value in plain.items()})
    for path, plain_tokens in db_plain:
        _encrypt_database(path, plain_tokens)


def _check(value: str, where: str) -> None:
    try:
        decrypt(value)
    except SecretError as exc:
        raise SecretError(f"{exc} ({where}). Nothing was changed; restore the right key.") from None
