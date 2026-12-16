"""SQLite storage. Each machine has one database file in its data directory."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from nkfi_attendance.db.migrate import migrate, migrations


class NotADatabase(Exception):
    pass


class NewerSchema(Exception):
    """The snapshot comes from a newer version of the app than this one."""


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

    def snapshot(self) -> bytes:
        """The whole database as one consistent file's bytes, taken while the app runs."""
        copy = sqlite3.connect(":memory:")
        try:
            with self.connect() as conn:
                conn.backup(copy)
            return copy.serialize()
        finally:
            copy.close()

    def replace_with(self, snapshot: bytes, accept: Callable[[sqlite3.Connection], None]) -> None:
        """Make the database a copy of `snapshot`, brought up to this version's schema.
        `accept` sees the copy first and raises to refuse it. Raise NotADatabase or
        NewerSchema if it can't be used."""
        copy = sqlite3.connect(":memory:")
        try:
            try:
                copy.deserialize(snapshot)
                [check] = copy.execute("PRAGMA quick_check").fetchone()
                version: int = copy.execute("PRAGMA user_version").fetchone()[0]
            except sqlite3.DatabaseError:
                raise NotADatabase from None
            if check != "ok":
                raise NotADatabase
            if version > len(migrations()):
                raise NewerSchema
            migrate(copy)
            copy.row_factory = sqlite3.Row
            accept(copy)
            target = sqlite3.connect(self.path)
            try:
                copy.backup(target)
            finally:
                target.close()
        finally:
            copy.close()
