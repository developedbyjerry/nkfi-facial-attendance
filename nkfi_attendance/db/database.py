"""SQLite storage. Each machine has one database file in its data directory."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from nkfi_attendance.db.migrate import migrate


class Database:
    def __init__(self, path: Path, durable: bool = True) -> None:
        """`durable=False` skips waiting for the disk on each commit. Tests only: on the
        Central PC a power cut could otherwise lose Attendance Marks already shown as saved."""
        self.path = path
        self.durable = durable
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path)
        try:
            if not durable:
                conn.execute("PRAGMA synchronous = OFF")
            migrate(conn)
        finally:
            conn.close()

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
