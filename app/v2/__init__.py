"""v2 API package. Contract: docs/ARCHITECTURE.md."""

from __future__ import annotations

from .. import db
from .schema import ensure

GOAL_DEFAULTS = {
    "goal_weight_kg": "80",
    "goal_date": "",
    "deficit_kcal": "400",
    "protein_target_g": "120",
    "height_cm": "175",
    "birth_year": "1990",
    "mode": "normal",
}


def init() -> None:
    """Create v2 tables and seed missing config keys. Idempotent."""
    ensure(db.conn())
    for key, value in GOAL_DEFAULTS.items():
        db._q("INSERT OR IGNORE INTO app_config (key, value) VALUES (?, ?)", (key, value))
