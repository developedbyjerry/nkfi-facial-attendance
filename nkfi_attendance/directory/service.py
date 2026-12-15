"""Directory: who and what attendance is about.

Departments now; Semesters, Courses, Lecturers, Course Registrations and Students
arrive with #6 and #7.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from nkfi_attendance.db.database import Database

DEPARTMENTS = [
    ("CS", "Computer Science"),
    ("EE", "Electrical/Electronic"),
    ("WF", "Welding/Fabrication"),
    ("AUT", "Automobile"),
    ("GNS", "General Studies"),
]


class UnknownDepartment(Exception):
    pass


@dataclass(frozen=True)
class Department:
    code: str
    name: str
    has_pin: bool


def create_departments(conn: sqlite3.Connection) -> None:
    conn.executemany("INSERT INTO departments (code, name) VALUES (?, ?)", DEPARTMENTS)


def list_departments(db: Database) -> list[Department]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT code, name, pin_hash FROM departments ORDER BY rowid"
        ).fetchall()
    return [Department(r["code"], r["name"], r["pin_hash"] is not None) for r in rows]


def get_department(db: Database, code: str) -> Department:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT code, name, pin_hash FROM departments WHERE code = ?", (code,)
        ).fetchone()
    if row is None:
        raise UnknownDepartment(code)
    return Department(row["code"], row["name"], row["pin_hash"] is not None)
