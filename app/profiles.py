"""Profiles: who the current request belongs to, where their files live, which keys they use.

Identity is a verified email. The owner (OWNER_EMAIL) keeps the original layout (health.db, data/,
.env, ...), so the current profile id `None` means "owner" and tests/CLI work unchanged. Everybody
else lives under profiles/<id>/. A contextvar carries the profile; note that contextvars do not
propagate into a bare threading.Thread.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Iterator, Optional

from dotenv import dotenv_values
from dotenv.parser import parse_stream

from . import vault

ROOT = Path(__file__).parent.parent
PROFILES_DIR = ROOT / "profiles"
ENV_PATH = ROOT / ".env"  # the owner's keys and the server-wide configuration
MULTILINE = {"APPLE_PRIVATE_KEY"}  # stored on one line with literal \n

_ID = re.compile(r"^[0-9a-f]{24}$")
_current: ContextVar[Optional[str]] = ContextVar("hc_profile", default=None)
_env_lock = threading.Lock()


# -- identity -----------------------------------------------------------------


def norm(email: str) -> str:
    return (email or "").strip().lower()


def owner_email() -> str:
    return norm(os.environ.get("OWNER_EMAIL", ""))


def allowed_emails() -> set[str]:
    """Who may sign in: the owner plus ALLOWED_EMAILS. Empty without OWNER_EMAIL."""
    owner = owner_email()
    if not owner:
        return set()
    extra = re.split(r"[,;\s]+", os.environ.get("ALLOWED_EMAILS", ""))
    return {owner, *(norm(e) for e in extra if "@" in e)}


def profile_id(email: str) -> Optional[str]:
    email = norm(email)
    if email == owner_email():
        return None
    return hashlib.sha256(email.encode()).hexdigest()[:24]


# -- current profile ----------------------------------------------------------


def current() -> Optional[str]:
    return _current.get()


def is_owner() -> bool:
    return _current.get() is None


@contextmanager
def use(pid: Optional[str]) -> Iterator[None]:
    if pid is not None and not _ID.match(pid):
        raise ValueError("bad profile id")
    token = _current.set(pid)
    try:
        yield
    finally:
        _current.reset(token)


def root(pid: Optional[str] = None) -> Path:
    pid = pid or current()
    return ROOT if pid is None else PROFILES_DIR / pid


def owned(owner_path: Path, *parts: str) -> Path:
    """`owner_path` for the owner, the same file inside the profile folder for anyone else."""
    return owner_path if is_owner() else root().joinpath(*parts)


def create(email: str) -> Optional[str]:
    pid = profile_id(email)
    if pid is not None:
        folder = PROFILES_DIR / pid
        PROFILES_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        folder.mkdir(mode=0o700, exist_ok=True)
        (folder / "email").write_text(norm(email) + "\n")
    return pid


def active_ids() -> list[Optional[str]]:
    """The owner and every existing profile that may still sign in."""
    ids: list[Optional[str]] = [None]
    for email in sorted(allowed_emails()):
        pid = profile_id(email)
        if pid and (PROFILES_DIR / pid).is_dir():
            ids.append(pid)
    return ids


# -- keys ---------------------------------------------------------------------


def env_file() -> Path:
    return ENV_PATH if is_owner() else root() / "profile.env"


def read_env(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    return {k: v or "" for k, v in dotenv_values(path, interpolate=False).items()}


def key(name: str) -> str:
    """A key of the current profile. Other profiles never fall back to the owner's keys."""
    value = os.environ.get(name, "") if is_owner() else read_env(env_file()).get(name, "")
    value = vault.decrypt(value.strip()).strip()
    return value.replace("\\n", "\n") if name in MULTILINE else value


def _line(name: str, value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_@.:/+=,\-]*", value):
        value = "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"
    return f"{name}={value}\n"


def write_env(updates: dict[str, str]) -> None:
    """Set keys of the current profile. "" stays as an empty line, so a deploy cannot bring it back."""
    values = {k: (v.replace("\r\n", "\n").replace("\n", "\\n") if k in MULTILINE else v) for k, v in updates.items()}
    rewrite_env(env_file(), {k: vault.encrypt(v) if k in vault.SECRET_KEYS else v for k, v in values.items()})
    if is_owner():
        for k, v in values.items():
            os.environ[k] = v  # in memory: plain text


def rewrite_env(path: Path, values: dict[str, str]) -> None:
    """Replace these keys in an env file, atomically; other lines stay as they are."""
    with _env_lock:
        text = path.read_text() if path.exists() else ""
        out, written = [], set()
        for binding in parse_stream(io.StringIO(text)):
            if binding.key in values:
                if binding.key not in written:
                    out.append(_line(binding.key, values[binding.key]))
                    written.add(binding.key)
            else:
                out.append(binding.original.string)
        body = "".join(out)
        if body and not body.endswith("\n"):
            body += "\n"
        body += "".join(_line(k, v) for k, v in values.items() if k not in written)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(".tmp.env")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(body)
        os.replace(tmp, path)
