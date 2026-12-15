"""Bring a database up to the newest schema, one numbered migration at a time.

Each file in migrations/ is named NNNN_<what>.sql and runs once, in order, in its own
transaction. SQLite's `user_version` records the last one applied. Change the schema by
adding a new file; a migration that has shipped is never edited.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

MIGRATIONS = Path(__file__).parent / "migrations"


def migrations() -> list[tuple[int, Path]]:
    found = sorted((int(p.name.split("_", 1)[0]), p) for p in MIGRATIONS.glob("*.sql"))
    numbers = [n for n, _ in found]
    if numbers != list(range(1, len(numbers) + 1)):
        raise RuntimeError(f"Migrations must be numbered 1, 2, 3… with no gaps: {numbers}")
    return found


def migrate(conn: sqlite3.Connection) -> None:
    version: int = conn.execute("PRAGMA user_version").fetchone()[0]
    for number, path in migrations():
        if number <= version:
            continue
        try:
            sql = path.read_text(encoding="utf-8")
            conn.executescript(f"BEGIN;\n{sql}\nPRAGMA user_version = {number};\nCOMMIT;")
        except sqlite3.Error:
            if conn.in_transaction:
                conn.rollback()
            raise
