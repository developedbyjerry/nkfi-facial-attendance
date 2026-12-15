"""Machine: which role this computer plays, the Central PC or a Capture Device."""

from __future__ import annotations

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
        row = conn.execute("SELECT value FROM machine WHERE key = 'role'").fetchone()
    return row["value"] if row else None


def set_up(db: Database, role: Role) -> None:
    """First-run setup: record the role and create what that role starts with."""
    if get_role(db) is not None:
        raise AlreadySetUp
    with db.connect() as conn:
        conn.execute("INSERT INTO machine (key, value) VALUES ('role', ?)", (role,))
        if role == CENTRAL_PC:
            directory.create_departments(conn)
