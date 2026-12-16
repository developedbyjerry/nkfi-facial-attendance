"""Schema migrations: a Central PC upgrades in place and keeps its data."""

from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from nkfi_attendance.access.service import hash_pin
from nkfi_attendance.app import create_app
from nkfi_attendance.db.migrate import migrations
from tests.conftest import TEST_SCRYPT_COST, login

# The schema the walking skeleton (#5) created, before migrations existed.
WALKING_SKELETON_SCHEMA = """
CREATE TABLE machine (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE departments (
    code TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, pin_hash TEXT,
    failed_attempts INTEGER NOT NULL DEFAULT 0, locked_until TEXT
);
CREATE TABLE hod_logins (
    token_hash TEXT PRIMARY KEY,
    department TEXT NOT NULL REFERENCES departments(code),
    expires_at TEXT NOT NULL
);
"""


def test_a_walking_skeleton_central_pc_upgrades_and_keeps_its_hod_pins(tmp_path):
    with sqlite3.connect(tmp_path / "attendance.db") as conn:
        conn.executescript(WALKING_SKELETON_SCHEMA)
        conn.execute("INSERT INTO machine VALUES ('role', 'central_pc')")
        conn.execute(
            "INSERT INTO departments (code, name, pin_hash) VALUES ('CS', 'Computer Science', ?)",
            (hash_pin("4821", TEST_SCRYPT_COST),),
        )

    app = create_app(data_dir=tmp_path, scrypt_cost=TEST_SCRYPT_COST, durable_writes=False)
    with TestClient(app) as client:
        headers = login(client, "CS", "4821")
        assert client.get("/api/semesters", headers=headers).status_code == 200


def test_upgrading_twice_changes_nothing(tmp_path):
    for _ in range(2):
        app = create_app(data_dir=tmp_path, scrypt_cost=TEST_SCRYPT_COST, durable_writes=False)
        with TestClient(app) as client:
            if not client.get("/api/setup").json()["configured"]:
                client.post("/api/setup", json={"role": "central_pc"})
                client.put("/api/departments/CS/pin", json={"pin": "4821"})
            headers = login(client, "CS", "4821")
            assert client.get("/api/semesters", headers=headers).status_code == 200


def test_a_central_pc_with_imported_class_sessions_keeps_them_and_their_marks_on_upgrade(
    tmp_path,
):
    """0009 rebuilds the Class Sessions table so a Paper Class Session needs no laptop."""
    with sqlite3.connect(tmp_path / "attendance.db") as conn:
        for number, path in migrations():
            if number < 9:
                conn.executescript(path.read_text(encoding="utf-8"))
                conn.execute(f"PRAGMA user_version = {number}")
        conn.execute(
            "INSERT INTO central_class_sessions (id, uid, department, capture_device_id,"
            " semester_id, course_id, lecturer_id, opened_at, closed_at, outside_timetable,"
            " clock_readings, imported_at, clock_went_back, dated_after_import)"
            " VALUES (7, 'abc', 'CS', 1, 1, 1, 1, '2027-01-11T08:00:00+00:00',"
            " '2027-01-11T09:30:00+00:00', 0, '[]', '2027-01-11T10:00:00+00:00', 1, 0)"
        )
        conn.execute(
            "INSERT INTO central_attendance_marks VALUES"
            " (7, 3, 'present', '2027-01-11T08:05:00+00:00', 'matched', NULL)"
        )

    create_app(data_dir=tmp_path, scrypt_cost=TEST_SCRYPT_COST, durable_writes=False)

    with sqlite3.connect(tmp_path / "attendance.db") as conn:
        session = conn.execute(
            "SELECT uid, clock_went_back, void_reason, paper_reason FROM central_class_sessions"
        ).fetchall()
        marks = conn.execute(
            "SELECT class_session_id, student_id, status, on_paper FROM central_attendance_marks"
        ).fetchall()
    assert session == [("abc", 1, None, None)]
    assert marks == [(7, 3, "present", 0)]
