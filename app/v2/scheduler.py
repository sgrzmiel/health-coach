"""Forced sync every 6 hours while the server runs, independent of any request."""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timedelta, timezone

from .. import db, profiles

INTERVAL = timedelta(hours=6)
CHECK_SECONDS = 300  # wall-clock check, so a Mac that slept catches up within minutes
KEY = "last_auto_sync_at"

log = logging.getLogger(__name__)


def enabled() -> bool:
    return os.environ.get("HC_AUTOSYNC", "1") != "0"


def due(now: datetime) -> bool:
    last = db.get_config(KEY)
    try:
        return not last or now - datetime.fromisoformat(last) >= INTERVAL
    except (ValueError, TypeError):
        return True


def run_if_due(sync) -> bool:
    now = datetime.now(timezone.utc)
    if not due(now):
        return False
    db.set_config(KEY, now.isoformat())  # set first: a failing source must not retry every 5 minutes
    for r in sync()["results"]:
        log.warning("auto sync %s: %s", r["source"], "ok" if r["ok"] else "failed")
    return True


def run_all(sync) -> None:
    """Each profile has its own data, keys and schedule."""
    for pid in profiles.active_ids():
        try:
            with profiles.use(pid):
                run_if_due(sync)
        except Exception as exc:
            log.warning("auto sync error: %s", type(exc).__name__)


async def loop(sync) -> None:
    while True:
        try:
            await asyncio.to_thread(run_all, sync)
        except Exception as exc:
            log.warning("auto sync error: %s", type(exc).__name__)
        await asyncio.sleep(CHECK_SECONDS)
