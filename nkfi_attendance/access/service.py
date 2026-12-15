"""Access: HOD PINs, HOD logins, Lecturer PINs and lockout after repeated wrong PINs."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta

from nkfi_attendance.db.database import Database

MAX_FAILED_ATTEMPTS = 5
LOCKOUT = timedelta(minutes=5)
LOGIN_LIFETIME = timedelta(hours=12)

# scrypt cost: deliberately slow, so a copied database can't be brute-forced cheaply.
# Tests inject a cheap cost. The cost is stored in each hash, so hashes made at
# any cost still verify.
DEFAULT_SCRYPT_COST = 2**14


class WrongPin(Exception):
    pass


class LockedOut(Exception):
    pass


class PinAlreadySet(Exception):
    pass


def _scrypt(pin: str, salt: bytes, cost: int) -> bytes:
    return hashlib.scrypt(pin.encode(), salt=salt, n=cost, r=8, p=1, dklen=32)


def hash_pin(pin: str, cost: int = DEFAULT_SCRYPT_COST) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt${cost}${salt.hex()}${_scrypt(pin, salt, cost).hex()}"


def verify_pin(pin: str, stored: str | None) -> bool:
    if not stored:
        return False
    _, cost, salt_hex, digest_hex = stored.split("$")
    digest = _scrypt(pin, bytes.fromhex(salt_hex), int(cost))
    return hmac.compare_digest(digest.hex(), digest_hex)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class _PinTable:
    """The SQL for one table of PIN holders, each with a failed-attempt count and lockout."""

    select: str
    reset: str
    lock: str
    count: str


_HOD_PINS = _PinTable(
    select="SELECT pin_hash, failed_attempts, locked_until FROM departments WHERE code = ?",
    reset="UPDATE departments SET failed_attempts = 0, locked_until = NULL WHERE code = ?",
    lock="UPDATE departments SET failed_attempts = 0, locked_until = ? WHERE code = ?",
    count="UPDATE departments SET failed_attempts = ? WHERE code = ?",
)

_LECTURER_PINS = _PinTable(
    select="SELECT pin_hash, failed_attempts, locked_until FROM lecturers WHERE id = ?",
    reset="UPDATE lecturers SET failed_attempts = 0, locked_until = NULL WHERE id = ?",
    lock="UPDATE lecturers SET failed_attempts = 0, locked_until = ? WHERE id = ?",
    count="UPDATE lecturers SET failed_attempts = ? WHERE id = ?",
)

# On a Capture Device: the Lecturer PIN's hash comes from the Capture Pack, and only the
# wrong attempts are kept here.
_DEVICE_LECTURER_PIN = _PinTable(
    # No hash here: NULL never verifies, so the pack's hash must be passed to _check_pin.
    select="SELECT NULL AS pin_hash, failed_attempts, locked_until"
    " FROM lecturer_pin_attempts WHERE one = ?",
    reset="UPDATE lecturer_pin_attempts SET failed_attempts = 0, locked_until = NULL WHERE one = ?",
    lock="UPDATE lecturer_pin_attempts SET failed_attempts = 0, locked_until = ? WHERE one = ?",
    count="UPDATE lecturer_pin_attempts SET failed_attempts = ? WHERE one = ?",
)


def _check_pin(
    conn: sqlite3.Connection,
    table: _PinTable,
    key: str | int,
    pin: str,
    now: datetime,
    pin_hash: str | None = None,
) -> None:
    """`pin_hash`, when given, is checked in place of the hash in the table's row."""
    row = conn.execute(table.select, (key,)).fetchone()
    if row is None:
        raise WrongPin
    if row["locked_until"] and datetime.fromisoformat(row["locked_until"]) > now:
        raise LockedOut
    if verify_pin(pin, pin_hash if pin_hash is not None else row["pin_hash"]):
        conn.execute(table.reset, (key,))
        return
    failed = row["failed_attempts"] + 1
    if failed >= MAX_FAILED_ATTEMPTS:
        conn.execute(table.lock, ((now + LOCKOUT).isoformat(), key))
    else:
        conn.execute(table.count, (failed, key))
    # Commit the count before raising: the connection's `with` would roll it back.
    conn.commit()
    raise WrongPin


class Access:
    def __init__(self, db: Database, scrypt_cost: int = DEFAULT_SCRYPT_COST) -> None:
        self.db = db
        self.scrypt_cost = scrypt_cost

    def set_initial_pin(self, department: str, pin: str) -> None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT pin_hash FROM departments WHERE code = ?", (department,)
            ).fetchone()
            if row["pin_hash"]:
                raise PinAlreadySet
            conn.execute(
                "UPDATE departments SET pin_hash = ? WHERE code = ?",
                (hash_pin(pin, self.scrypt_cost), department),
            )

    def check_pin(self, department: str, pin: str, now: datetime) -> None:
        """Raise LockedOut or WrongPin unless `pin` is the department's HOD PIN."""
        with self.db.connect() as conn:
            _check_pin(conn, _HOD_PINS, department, pin, now)

    def check_lecturer_pin(self, lecturer_id: int, pin: str, now: datetime) -> None:
        """Raise LockedOut or WrongPin unless `pin` is the Lecturer's PIN.

        An unknown Lecturer gets WrongPin too, so guessing ids reveals nothing."""
        with self.db.connect() as conn:
            _check_pin(conn, _LECTURER_PINS, lecturer_id, pin, now)

    def lecturer_pin_hash(self, lecturer_id: int) -> str:
        """The Lecturer PIN's hash, for the Lecturer's Capture Packs. Never the PIN."""
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT pin_hash FROM lecturers WHERE id = ?", (lecturer_id,)
            ).fetchone()
        return row["pin_hash"]

    def check_lecturer_pin_on_device(self, pin_hash: str, pin: str, now: datetime) -> None:
        """On a Capture Device: raise LockedOut or WrongPin unless `pin` matches the
        Lecturer PIN hash from the loaded Capture Pack."""
        with self.db.connect() as conn:
            conn.execute("INSERT OR IGNORE INTO lecturer_pin_attempts (one) VALUES (1)")
            _check_pin(conn, _DEVICE_LECTURER_PIN, 1, pin, now, pin_hash)

    def change_lecturer_pin(
        self, lecturer_id: int, current_pin: str, new_pin: str, now: datetime
    ) -> None:
        self.check_lecturer_pin(lecturer_id, current_pin, now)
        with self.db.connect() as conn:
            conn.execute(
                "UPDATE lecturers SET pin_hash = ? WHERE id = ?",
                (hash_pin(new_pin, self.scrypt_cost), lecturer_id),
            )

    def hash_new_pin(self, pin: str) -> str:
        return hash_pin(pin, self.scrypt_cost)

    def log_in(self, department: str, pin: str, now: datetime) -> str:
        self.check_pin(department, pin, now)
        token = secrets.token_urlsafe(32)
        with self.db.connect() as conn:
            conn.execute("DELETE FROM hod_logins WHERE expires_at <= ?", (now.isoformat(),))
            conn.execute(
                "INSERT INTO hod_logins (token_hash, department, expires_at) VALUES (?, ?, ?)",
                (_token_hash(token), department, (now + LOGIN_LIFETIME).isoformat()),
            )
        return token

    def department_for(self, token: str, now: datetime) -> str | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT department, expires_at FROM hod_logins WHERE token_hash = ?",
                (_token_hash(token),),
            ).fetchone()
        if row is None or datetime.fromisoformat(row["expires_at"]) <= now:
            return None
        return row["department"]

    def log_out(self, token: str) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM hod_logins WHERE token_hash = ?", (_token_hash(token),))

    def change_pin(
        self, department: str, current_pin: str, new_pin: str, keep_token: str, now: datetime
    ) -> None:
        """Change the HOD PIN and end every other login for the department."""
        self.check_pin(department, current_pin, now)
        with self.db.connect() as conn:
            conn.execute(
                "UPDATE departments SET pin_hash = ? WHERE code = ?",
                (hash_pin(new_pin, self.scrypt_cost), department),
            )
            conn.execute(
                "DELETE FROM hod_logins WHERE department = ? AND token_hash != ?",
                (department, _token_hash(keep_token)),
            )
