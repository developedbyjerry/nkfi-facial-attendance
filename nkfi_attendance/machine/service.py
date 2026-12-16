"""Machine: which role this computer plays, the Central PC or a Capture Device."""

from __future__ import annotations

import secrets
import sqlite3
from typing import Literal

from nkfi_attendance.db.database import Database
from nkfi_attendance.directory import service as directory

CENTRAL_PC = "central_pc"
CAPTURE_DEVICE = "capture_device"
Role = Literal["central_pc", "capture_device"]


class AlreadySetUp(Exception):
    pass


def get_role(db: Database) -> str | None:
    with db.connect() as conn:
        return role_in(conn)


def role_in(conn: sqlite3.Connection) -> str | None:
    """The role recorded in a database, such as a backup being restored."""
    row = conn.execute("SELECT value FROM machine WHERE key = 'role'").fetchone()
    return row[0] if row else None


def set_up(db: Database, role: Role) -> None:
    """First-run setup: record the role and create what that role starts with."""
    if get_role(db) is not None:
        raise AlreadySetUp
    with db.connect() as conn:
        conn.execute("INSERT INTO machine (key, value) VALUES ('role', ?)", (role,))
        if role == CENTRAL_PC:
            directory.create_departments(conn)


def secret(db: Database, name: str) -> bytes:
    """This machine's own random secret called `name`, made the first time it is asked for
    and kept from then on. It never leaves the machine."""
    key = f"secret:{name}"
    with db.connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO machine (key, value) VALUES (?, ?)",
            (key, secrets.token_hex(32)),
        )
        row = conn.execute("SELECT value FROM machine WHERE key = ?", (key,)).fetchone()
    return bytes.fromhex(row["value"])
