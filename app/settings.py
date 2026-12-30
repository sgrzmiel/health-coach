"""Server environment from .env and app config in SQLite. Keys are edited in keys.py."""

from __future__ import annotations

import os
from typing import Any

from . import db, profiles, vault

# Keys of the owner's .env that are refreshed into the process environment at start.
ENV_KEYS = {
    "ANTHROPIC_API_KEY", "DEEPSEEK_API_KEY", "GARMIN_EMAIL", "GARMIN_PASSWORD", "FITATU_EMAIL", "FITATU_PASSWORD",
    "WITHINGS_CLIENT_ID", "WITHINGS_CLIENT_SECRET", "APP_PASSWORD", "GARMIN_INITIAL_DAYS", "OLLAMA_BASE_URL",
    "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "APPLE_CLIENT_ID", "APPLE_TEAM_ID", "APPLE_KEY_ID",
    "APPLE_PRIVATE_KEY", "ALLOWED_EMAILS", "OWNER_EMAIL", "PUBLIC_URL",
}

CONFIG_KEYS = {
    "goal_weight_kg",
    "current_weight_kg",
    "goal_summary",
    "weekly_targets",
    "calorie_target",
    "protein_target_g",
    "sync_window_days",
    "claude_model",
    "ollama_model",
    "ollama_base_url",
    "llm_provider",
    "last_sync_at",
    "last_fitatu_sync_at",
}


def sync_env_from_disk() -> None:
    for k, v in profiles.read_env(profiles.ENV_PATH).items():
        if k not in ENV_KEYS:
            continue
        if v.strip() or not os.environ.get(k, "").strip():
            os.environ[k] = vault.decrypt(v.strip())


def get_status() -> dict[str, Any]:
    cfg = db.all_config()
    return {"env": {}, "config": {k: cfg.get(k, "") for k in CONFIG_KEYS}}


def update_config(updates: dict[str, str]) -> dict[str, Any]:
    for k, v in updates.items():
        if k not in CONFIG_KEYS or v is None:
            continue
        if k == "ollama_base_url" and not profiles.is_owner():
            continue  # a URL the server would call: owner only
        db.set_config(k, str(v))
    return get_status()
