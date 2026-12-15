"""SQLite storage. Each machine has one database file in its data directory."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS machine (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS departments (
    code            TEXT PRIMARY KEY,
    name            TEXT NOT NULL UNIQUE,
    pin_hash        TEXT,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until    TEXT
);

CREATE TABLE IF NOT EXISTS hod_logins (
    token_hash TEXT PRIMARY KEY,
    department TEXT NOT NULL REFERENCES departments(code),
    expires_at TEXT NOT NULL
);
"""


class Database:
    def __init__(self, path: Path, durable: bool = True) -> None:
        """`durable=False` skips waiting for the disk on each commit. Tests only: on the
        Central PC a power cut could otherwise lose Attendance Marks already shown as saved."""
        self.path = path
        self.durable = durable
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        if not self.durable:
            conn.execute("PRAGMA synchronous = OFF")
        try:
            with conn:
                yield conn
        finally:
            conn.close()
