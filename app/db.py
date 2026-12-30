"""SQLite storage for health-coach - single WAL-mode DB."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Optional

from . import profiles

DB_PATH = Path(__file__).parent.parent / "health.db"
ROOT = DB_PATH.parent

class _Pool:
    """One connection per thread; a shared one breaks under concurrent requests."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path  # None: the owner's DB_PATH
        self.local = threading.local()
        self.lock = threading.Lock()
        self.opened: list[sqlite3.Connection] = []

    def get(self) -> sqlite3.Connection:
        c = getattr(self.local, "conn", None)
        if c is None:
            with self.lock:
                c = sqlite3.connect(str(self.path or DB_PATH), check_same_thread=False, isolation_level=None, timeout=15)
                c.row_factory = sqlite3.Row
                c.execute("PRAGMA journal_mode = WAL")
                c.execute("PRAGMA foreign_keys = ON")
                if not self.opened:
                    _ensure_schema(c)
                    if self.path is None:
                        _seed_defaults(c)
                    else:
                        _init_profile(c)
                self.opened.append(c)
            self.local.conn = c
        return c

    def close(self) -> None:
        for c in self.opened:
            c.close()
        self.opened.clear()
        self.local = threading.local()


_conn: Optional[_Pool] = None
_pools: dict[str, _Pool] = {}  # other profiles, one per database file
_pools_lock = threading.Lock()


def root() -> Path:
    """Folder that stored relative paths (raw_path) of the current profile start from."""
    return ROOT if profiles.is_owner() else profiles.root()


def conn() -> sqlite3.Connection:
    global _conn
    if not profiles.is_owner():
        path = profiles.root() / "health.db"
        with _pools_lock:
            pool = _pools.get(str(path))
            if pool is None:
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                pool = _pools[str(path)] = _Pool(path)
        return pool.get()
    if _conn is None:
        _conn = _Pool()
    return _conn.get()


def _q(sql: str, params: tuple = ()) -> sqlite3.Cursor:
    return conn().execute(sql, params)


def _qa(sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    return list(_q(sql, params).fetchall())


def _qone(sql: str, params: tuple = ()) -> Optional[sqlite3.Row]:
    return _q(sql, params).fetchone()


_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    token       TEXT PRIMARY KEY,
    expires_at  TEXT NOT NULL
);

-- sign-in (used in the owner's database only); values named state/binding/code are hashes
CREATE TABLE IF NOT EXISTS oauth_states (
    state           TEXT PRIMARY KEY,
    provider        TEXT NOT NULL,
    binding         TEXT NOT NULL,
    nonce           TEXT NOT NULL,
    next            TEXT NOT NULL,
    challenge       TEXT NOT NULL,
    redirect_uri    TEXT NOT NULL,
    expires_at      INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS oauth_codes (
    code        TEXT PRIMARY KEY,
    email       TEXT NOT NULL,
    challenge   TEXT NOT NULL,
    expires_at  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS app_config (
    key     TEXT PRIMARY KEY,
    value   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS equipment (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    kind        TEXT NOT NULL DEFAULT 'other',
    detail      TEXT NOT NULL DEFAULT '',
    position    INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_equipment_position ON equipment(position);

CREATE TABLE IF NOT EXISTS garmin_activities (
    activity_id             INTEGER PRIMARY KEY,
    start_time_local        TEXT NOT NULL,
    start_time_utc          TEXT NOT NULL,
    sport                   TEXT NOT NULL,
    sub_sport               TEXT,
    name                    TEXT,
    duration_s              REAL,
    distance_m              REAL,
    calories                REAL,
    avg_hr                  REAL,
    max_hr                  REAL,
    avg_pace_min_per_km     REAL,
    elevation_gain_m        REAL,
    training_effect_aerobic REAL,
    training_effect_anaerobic REAL,
    training_load           REAL,
    vo2max                  REAL,
    raw_path                TEXT
);
CREATE INDEX IF NOT EXISTS idx_activities_start ON garmin_activities(start_time_utc DESC);
CREATE INDEX IF NOT EXISTS idx_activities_sport ON garmin_activities(sport);

CREATE TABLE IF NOT EXISTS garmin_activity_laps (
    activity_id         INTEGER NOT NULL REFERENCES garmin_activities(activity_id) ON DELETE CASCADE,
    lap_idx             INTEGER NOT NULL,
    distance_m          REAL,
    duration_s          REAL,
    moving_duration_s   REAL,
    avg_hr              REAL,
    max_hr              REAL,
    avg_pace_min_per_km REAL,
    avg_speed_mps       REAL,
    elevation_gain_m    REAL,
    elevation_loss_m    REAL,
    avg_cadence         REAL,
    avg_power           REAL,
    PRIMARY KEY (activity_id, lap_idx)
);
CREATE INDEX IF NOT EXISTS idx_activity_laps_activity ON garmin_activity_laps(activity_id);

CREATE TABLE IF NOT EXISTS garmin_daily_stats (
    date                    TEXT PRIMARY KEY,
    body_battery_max        INTEGER,
    body_battery_min        INTEGER,
    hrv_avg                 REAL,
    hrv_status              TEXT,
    sleep_hours             REAL,
    sleep_score             INTEGER,
    training_readiness      INTEGER,
    resting_hr              INTEGER,
    steps                   INTEGER,
    stress_avg              INTEGER,
    weight_kg               REAL,
    raw_path                TEXT
);

CREATE TABLE IF NOT EXISTS gym_sessions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    date            TEXT NOT NULL,
    duration_min    INTEGER,
    rpe             INTEGER,
    notes           TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_gym_sessions_date ON gym_sessions(date DESC);

CREATE TABLE IF NOT EXISTS gym_sets (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      INTEGER NOT NULL REFERENCES gym_sessions(id) ON DELETE CASCADE,
    exercise        TEXT NOT NULL,
    set_idx         INTEGER NOT NULL,
    reps            INTEGER,
    weight_kg       REAL,
    rpe             REAL,
    notes           TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_gym_sets_session ON gym_sets(session_id);
CREATE INDEX IF NOT EXISTS idx_gym_sets_exercise ON gym_sets(exercise);

CREATE TABLE IF NOT EXISTS withings_weights (
    date            TEXT PRIMARY KEY,
    weight_kg       REAL NOT NULL,
    fat_mass_kg     REAL,
    muscle_mass_kg  REAL,
    water_pct       REAL,
    raw_json        TEXT
);

CREATE TABLE IF NOT EXISTS withings_tokens (
    id              INTEGER PRIMARY KEY CHECK (id = 1),
    access_token    TEXT NOT NULL,
    refresh_token   TEXT NOT NULL,
    expires_at      TEXT NOT NULL,
    userid          TEXT
);

CREATE TABLE IF NOT EXISTS fitatu_tokens (
    id              INTEGER PRIMARY KEY CHECK (id = 1),
    access_token    TEXT NOT NULL,
    refresh_token   TEXT,
    user_id         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fitatu_diary (
    date            TEXT PRIMARY KEY,
    calories        REAL,
    protein_g       REAL,
    carbs_g         REAL,
    fat_g           REAL,
    fiber_g         REAL,
    water_ml        REAL,
    raw_json        TEXT
);
CREATE INDEX IF NOT EXISTS idx_fitatu_diary_date ON fitatu_diary(date DESC);

CREATE TABLE IF NOT EXISTS coach_responses (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at      TEXT NOT NULL,
    kind            TEXT NOT NULL,
    model           TEXT NOT NULL,
    payload_json    TEXT NOT NULL,
    text            TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_coach_responses_created ON coach_responses(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_coach_responses_kind ON coach_responses(kind);
"""


_MIGRATIONS = [
    "ALTER TABLE sessions ADD COLUMN email TEXT",
    "ALTER TABLE garmin_daily_stats ADD COLUMN distance_m REAL",
    "ALTER TABLE garmin_daily_stats ADD COLUMN sleep_deep_s INTEGER",
    "ALTER TABLE garmin_daily_stats ADD COLUMN sleep_light_s INTEGER",
    "ALTER TABLE garmin_daily_stats ADD COLUMN sleep_rem_s INTEGER",
    "ALTER TABLE garmin_daily_stats ADD COLUMN sleep_awake_s INTEGER",
    "ALTER TABLE garmin_daily_stats ADD COLUMN sleep_spo2_avg REAL",
    "ALTER TABLE garmin_daily_stats ADD COLUMN sleep_respiration_avg REAL",
    "ALTER TABLE garmin_daily_stats ADD COLUMN sleep_stress_avg REAL",
    "ALTER TABLE garmin_daily_stats ADD COLUMN sleep_score_feedback TEXT",
    "ALTER TABLE garmin_activities ADD COLUMN exercise_sets_json TEXT",
    # Richer activity summary metrics (from per-activity detail DTO)
    "ALTER TABLE garmin_activities ADD COLUMN min_hr REAL",
    "ALTER TABLE garmin_activities ADD COLUMN avg_speed_mps REAL",
    "ALTER TABLE garmin_activities ADD COLUMN max_speed_mps REAL",
    "ALTER TABLE garmin_activities ADD COLUMN avg_cadence REAL",
    "ALTER TABLE garmin_activities ADD COLUMN max_cadence REAL",
    "ALTER TABLE garmin_activities ADD COLUMN avg_power REAL",
    "ALTER TABLE garmin_activities ADD COLUMN norm_power REAL",
    "ALTER TABLE garmin_activities ADD COLUMN max_power REAL",
    "ALTER TABLE garmin_activities ADD COLUMN avg_respiration REAL",
    "ALTER TABLE garmin_activities ADD COLUMN moving_duration_s REAL",
    "ALTER TABLE garmin_activities ADD COLUMN elevation_loss_m REAL",
    "ALTER TABLE garmin_activities ADD COLUMN start_lat REAL",
    "ALTER TABLE garmin_activities ADD COLUMN start_lon REAL",
    # Detail layers: HR zones, splits, weather (compact JSON) + derived drift
    "ALTER TABLE garmin_activities ADD COLUMN hr_zones_json TEXT",
    "ALTER TABLE garmin_activities ADD COLUMN splits_json TEXT",
    "ALTER TABLE garmin_activities ADD COLUMN weather_json TEXT",
    "ALTER TABLE garmin_activities ADD COLUMN hr_drift_pct REAL",
    "ALTER TABLE garmin_activities ADD COLUMN detail_path TEXT",
]


def _ensure_schema(c: sqlite3.Connection) -> None:
    c.executescript(_SCHEMA)
    for sql in _MIGRATIONS:
        try:
            c.execute(sql)
        except sqlite3.OperationalError:
            pass


_DEFAULT_EQUIPMENT = [
    ("Składany rack", "rack", ""),
    ("Ławka regulowana/łamana", "bench", ""),
    ("Sztanga prosta 10 kg", "barbell", "max ~80-90 kg na sztandze"),
    ("Krótkie gryfy do hantli", "dumbbell", "2 kg każdy"),
    ("Obciążenia", "plates", "4x1.25, 4x2.5, 8x5, 4x10 kg"),
    ("Kettlebell 6 kg", "kettlebell", ""),
    ("Wyciąg na talerze z linką", "cable", ""),
    ("Landmine", "landmine", ""),
    ("Kółka gimnastyczne", "rings", ""),
    ("Paski do martwego ciągu", "straps", ""),
    ("Gumy oporowe", "bands", ""),
    ("Mata", "mat", ""),
    ("Trenażer rowerowy", "bike", ""),
]

_DEFAULT_CONFIG = {
    "goal_weight_kg": "80",
    "current_weight_kg": "85",
    "goal_summary": "spokojna redukcja, zdrowie, baza tlenowa i sila",
    "weekly_targets": "2-3x silownia FBW, 2-3x rower/bieganie, codzienny spacer",
    "calorie_target": "2200",
    "protein_target_g": "120",
    "sync_window_days": "90",
    "claude_model": "claude-sonnet-4-6",
    "ollama_model": "qwen2.5:14b",
    "ollama_base_url": "http://localhost:11434",
    "llm_provider": "auto",
}


def _seed_defaults(c: sqlite3.Connection) -> None:
    cur = c.execute("SELECT COUNT(*) FROM equipment")
    if cur.fetchone()[0] == 0:
        for pos, (name, kind, detail) in enumerate(_DEFAULT_EQUIPMENT):
            c.execute(
                "INSERT INTO equipment (name, kind, detail, position) VALUES (?, ?, ?, ?)",
                (name, kind, detail, pos),
            )
    for k, v in _DEFAULT_CONFIG.items():
        c.execute(
            "INSERT OR IGNORE INTO app_config (key, value) VALUES (?, ?)",
            (k, v),
        )


def _init_profile(c: sqlite3.Connection) -> None:
    """A new person's database: neutral defaults only, none of the owner's equipment or goals."""
    from .v2 import GOAL_DEFAULTS
    from .v2.schema import ensure

    ensure(c)
    skip = {"current_weight_kg", "goal_summary", "weekly_targets"}
    values = {**{k: v for k, v in _DEFAULT_CONFIG.items() if k not in skip}, **GOAL_DEFAULTS, "targets_seeded": "1"}
    for k, v in values.items():
        c.execute("INSERT OR IGNORE INTO app_config (key, value) VALUES (?, ?)", (k, v))


def get_config(key: str, default: Optional[str] = None) -> Optional[str]:
    row = _qone("SELECT value FROM app_config WHERE key = ?", (key,))
    return row["value"] if row else default


def set_config(key: str, value: str) -> None:
    _q(
        "INSERT INTO app_config (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def all_config() -> dict[str, str]:
    return {row["key"]: row["value"] for row in _qa("SELECT key, value FROM app_config")}
