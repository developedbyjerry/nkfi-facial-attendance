"""Access: HOD PINs, HOD logins and lockout after repeated wrong PINs."""

from __future__ import annotations

import hashlib
import hmac
import secrets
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
            row = conn.execute(
                "SELECT pin_hash, failed_attempts, locked_until FROM departments WHERE code = ?",
                (department,),
            ).fetchone()
            if row["locked_until"] and datetime.fromisoformat(row["locked_until"]) > now:
                raise LockedOut
            if verify_pin(pin, row["pin_hash"]):
                conn.execute(
                    "UPDATE departments SET failed_attempts = 0, locked_until = NULL"
                    " WHERE code = ?",
                    (department,),
                )
                return
            failed = row["failed_attempts"] + 1
            if failed >= MAX_FAILED_ATTEMPTS:
                conn.execute(
                    "UPDATE departments SET failed_attempts = 0, locked_until = ? WHERE code = ?",
                    ((now + LOCKOUT).isoformat(), department),
                )
            else:
                conn.execute(
                    "UPDATE departments SET failed_attempts = ? WHERE code = ?",
                    (failed, department),
                )
        raise WrongPin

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
