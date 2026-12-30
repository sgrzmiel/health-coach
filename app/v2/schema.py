"""v2 tables. Additive only: the legacy schema in app/db.py is untouched."""

from __future__ import annotations

import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS meals (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    date        TEXT NOT NULL,
    time        TEXT,
    name        TEXT NOT NULL,
    kcal        REAL NOT NULL,
    protein_g   REAL NOT NULL DEFAULT 0,
    carbs_g     REAL,
    fat_g       REAL,
    confidence  TEXT NOT NULL DEFAULT 'medium',
    origin      TEXT NOT NULL DEFAULT 'manual',
    message_id  INTEGER,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_meals_date ON meals(date);

CREATE TABLE IF NOT EXISTS chat_messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    role        TEXT NOT NULL,
    text        TEXT NOT NULL,
    model       TEXT,
    has_image   INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memory_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    category    TEXT NOT NULL,
    text        TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS manual_weights (
    date        TEXT PRIMARY KEY,
    kg          REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS targets (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    kind         TEXT NOT NULL,
    title        TEXT NOT NULL,
    metric       TEXT NOT NULL,
    unit         TEXT NOT NULL DEFAULT '',
    start_value  REAL,
    target_value REAL NOT NULL,
    manual_value REAL,
    start_date   TEXT NOT NULL,
    deadline     TEXT,
    status       TEXT NOT NULL DEFAULT 'active',
    note         TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS plan_overrides (
    date         TEXT PRIMARY KEY,
    kind         TEXT NOT NULL,
    title        TEXT NOT NULL,
    detail       TEXT NOT NULL DEFAULT '',
    duration_min INTEGER,
    zone         INTEGER,
    day_id       TEXT
);

CREATE TABLE IF NOT EXISTS journal_entries (
    date   TEXT NOT NULL,
    key    TEXT NOT NULL,
    value  REAL NOT NULL,
    PRIMARY KEY (date, key)
);

CREATE TABLE IF NOT EXISTS blood_pressure (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    date   TEXT NOT NULL,
    time   TEXT,
    sys    INTEGER NOT NULL,
    dia    INTEGER NOT NULL,
    pulse  INTEGER,
    source TEXT NOT NULL DEFAULT 'manual',
    note   TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS lab_results (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    date       TEXT NOT NULL,
    report     TEXT NOT NULL DEFAULT '',
    lab        TEXT NOT NULL DEFAULT '',
    grp        TEXT NOT NULL DEFAULT '',
    code       TEXT NOT NULL,
    name       TEXT NOT NULL,
    value      REAL,
    value_text TEXT NOT NULL,
    unit       TEXT NOT NULL DEFAULT '',
    ref_low    REAL,
    ref_high   REAL,
    ref_text   TEXT,
    flag       TEXT,
    UNIQUE (date, code)
);

CREATE TABLE IF NOT EXISTS lab_documents (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    date        TEXT NOT NULL,
    name        TEXT NOT NULL,
    lab         TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    conclusion  TEXT NOT NULL DEFAULT '',
    file        TEXT NOT NULL DEFAULT '',
    UNIQUE (date, name, lab)
);

CREATE TABLE IF NOT EXISTS burn_overrides (
    date        TEXT PRIMARY KEY,
    kcal        REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS workout_reviews (
    key         TEXT PRIMARY KEY,
    date        TEXT NOT NULL,
    sport       TEXT NOT NULL,
    text        TEXT NOT NULL,
    model       TEXT,
    created_at  TEXT NOT NULL
);
"""


def ensure(c: sqlite3.Connection) -> None:
    c.executescript(SCHEMA)
