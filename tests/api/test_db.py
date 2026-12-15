"""Schema migrations: a Central PC upgrades in place and keeps its data."""

from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from nkfi_attendance.access.service import hash_pin
from nkfi_attendance.app import create_app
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
