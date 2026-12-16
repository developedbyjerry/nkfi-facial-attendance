"""Backups (#17): the Central PC's whole record, encrypted with its Recovery Key, written to
the Backup Drive whenever a backup is due, and restored onto a fresh Central PC (ADR-0008).

A backup falls due a Backup Interval after the last one, counted in days on the Central PC's
clock. Nothing waits for a set hour: the Backup Timer checks when the app starts and every
few minutes while it runs, so a backup missed while the power was off is made as soon as the
PC is back on.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import os
import secrets
import sqlite3
import threading
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal, get_args

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from nkfi_attendance.backup.offsite import (
    OffsiteFactory,
    OffsiteSettings,
    OffsiteUnreachable,
)
from nkfi_attendance.clock import Clock
from nkfi_attendance.db.database import Database, NewerSchema, NotADatabase
from nkfi_attendance.machine import service as machine

log = logging.getLogger(__name__)

Interval = Literal["daily", "weekly", "fortnightly", "monthly"]
INTERVALS: tuple[Interval, ...] = get_args(Interval)
INTERVAL_DAYS: dict[Interval, int] = {"daily": 1, "weekly": 7, "fortnightly": 14, "monthly": 30}

Warning = Literal["not_set_up", "drive_missing", "never_backed_up", "overdue", "offsite_failed"]

KEEP_BACKUPS = 5  # older backups on the Backup Drive are deleted, with the face data they hold
FILE_PREFIX = "nkfi-backup-"
SUFFIX = ".nkfibackup"
OFFSITE_NAME = f"nkfi-attendance-latest{SUFFIX}"  # the Off-site Copy keeps only the newest
MAGIC = b"NKFI-BACKUP-1\n"
_NONCE = 12
_RECOVERY_SEED_NAME = "backup-recovery-key"
_BASE32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
_LOOK_ALIKES = str.maketrans({"0": "O", "1": "I", "8": "B"})


class FolderMissing(Exception):
    pass


class NotSetUp(Exception):
    pass


class DriveMissing(Exception):
    pass


class WriteFailed(Exception):
    pass


class NotABackup(Exception):
    pass


class WrongRecoveryKey(Exception):
    pass


class NewerVersion(Exception):
    pass


class NotFromACentralPc(Exception):
    pass


@dataclass(frozen=True)
class BackupSettings:
    folder: Path
    interval: Interval


@dataclass(frozen=True)
class Backup:
    made_at: datetime
    file_name: str


@dataclass(frozen=True)
class Attempt:
    attempted_at: datetime
    file_name: str | None
    problem: str | None
    offsite: str | None


@dataclass(frozen=True)
class BackupStatus:
    settings: BackupSettings | None
    offsite: OffsiteSettings | None
    drive_present: bool
    last_backup: Backup | None
    last_attempt: Attempt | None
    next_due_on: date | None
    warnings: tuple[Warning, ...]


# --- Recovery Key ---------------------------------------------------------------------


def recovery_key(db: Database) -> str:
    """The Central PC's Recovery Key, 24 letters and digits in groups of four. It opens every
    backup this PC makes, and comes back with a restore."""
    raw = machine.secret(db, _RECOVERY_SEED_NAME)[:15]  # 120 bits
    text = base64.b32encode(raw).decode()
    return "-".join(text[i : i + 4] for i in range(0, len(text), 4))


def _cipher(key_text: str) -> AESGCM:
    typed = key_text.upper().translate(_LOOK_ALIKES)
    letters = "".join(c for c in typed if c in _BASE32)
    return AESGCM(hashlib.sha256(b"NKFI backup v1\0" + letters.encode()).digest())


def _encrypt(plain: bytes, key_text: str) -> bytes:
    nonce = secrets.token_bytes(_NONCE)
    return MAGIC + nonce + _cipher(key_text).encrypt(nonce, plain, MAGIC)


def _decrypt(content: bytes, key_text: str) -> bytes:
    if not content.startswith(MAGIC) or len(content) < len(MAGIC) + _NONCE + 16:
        raise NotABackup
    nonce = content[len(MAGIC) : len(MAGIC) + _NONCE]
    try:
        return _cipher(key_text).decrypt(nonce, content[len(MAGIC) + _NONCE :], MAGIC)
    except InvalidTag:
        raise WrongRecoveryKey from None


# --- Settings -------------------------------------------------------------------------


def get_settings(db: Database) -> BackupSettings | None:
    with db.connect() as conn:
        row = conn.execute("SELECT folder, interval FROM backup_settings").fetchone()
    return BackupSettings(Path(row["folder"]), row["interval"]) if row else None


def set_settings(
    db: Database, folder: Path, interval: Interval, department: str, now: datetime
) -> None:
    """Raise FolderMissing unless `folder` is a folder that exists now, on a drive plugged in."""
    if not folder.is_absolute() or not folder.is_dir():
        raise FolderMissing
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO backup_settings (id, folder, interval, changed_by, changed_at)"
            " VALUES (1, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET folder = excluded.folder,"
            " interval = excluded.interval, changed_by = excluded.changed_by,"
            " changed_at = excluded.changed_at",
            (str(folder), interval, department, now.isoformat()),
        )


def get_offsite(db: Database) -> OffsiteSettings | None:
    with db.connect() as conn:
        row = conn.execute("SELECT url, bucket, key FROM offsite_settings").fetchone()
    return OffsiteSettings(row["url"], row["bucket"], row["key"]) if row else None


def set_offsite(db: Database, settings: OffsiteSettings) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO offsite_settings (id, url, bucket, key) VALUES (1, ?, ?, ?)"
            " ON CONFLICT (id) DO UPDATE SET url = excluded.url, bucket = excluded.bucket,"
            " key = excluded.key",
            (settings.url, settings.bucket, settings.key),
        )


def remove_offsite(db: Database) -> None:
    with db.connect() as conn:
        conn.execute("DELETE FROM offsite_settings")


# --- Status ---------------------------------------------------------------------------


def _local_date(at: datetime) -> date:
    """The date on the Central PC's own clock (Lokoja is UTC+1)."""
    return at.astimezone().date()


def _last_backup(conn: sqlite3.Connection) -> Backup | None:
    row = conn.execute(
        "SELECT attempted_at, file_name FROM backups WHERE file_name IS NOT NULL"
        " ORDER BY attempted_at DESC, id DESC LIMIT 1"
    ).fetchone()
    return Backup(datetime.fromisoformat(row["attempted_at"]), row["file_name"]) if row else None


def _last_attempt(conn: sqlite3.Connection) -> Attempt | None:
    row = conn.execute(
        "SELECT id, attempted_at, file_name, problem, offsite FROM backups"
        " ORDER BY attempted_at DESC, id DESC LIMIT 1"
    ).fetchone()
    if row is None:
        return None
    at = datetime.fromisoformat(row["attempted_at"])
    return Attempt(at, row["file_name"], row["problem"], row["offsite"])


def _next_due_on(settings: BackupSettings, last: Backup | None, now: datetime) -> date:
    if last is None:
        return _local_date(now)
    return _local_date(last.made_at) + timedelta(days=INTERVAL_DAYS[settings.interval])


def status(db: Database, now: datetime) -> BackupStatus:
    settings = get_settings(db)
    offsite = get_offsite(db)
    with db.connect() as conn:
        last = _last_backup(conn)
        attempt = _last_attempt(conn)
    if settings is None:
        return BackupStatus(None, offsite, False, last, attempt, None, ("not_set_up",))
    present = settings.folder.is_dir()
    due = _next_due_on(settings, last, now)
    warnings: list[Warning] = []
    if not present:
        warnings.append("drive_missing")
    if last is None:
        warnings.append("never_backed_up")
    elif _local_date(now) > due:
        warnings.append("overdue")
    if offsite is not None and attempt is not None and attempt.offsite == "failed":
        warnings.append("offsite_failed")
    return BackupStatus(settings, offsite, present, last, attempt, due, tuple(warnings))


# --- Backing up -----------------------------------------------------------------------


def _record_failure(db: Database, problem: str, now: datetime) -> None:
    """Note a failed attempt. A run of the same failure, as when the drive stays unplugged
    for days while the timer keeps checking, is kept as one row with its latest time."""
    with db.connect() as conn:
        last = conn.execute("SELECT id, problem FROM backups ORDER BY id DESC LIMIT 1").fetchone()
        if last is not None and last["problem"] == problem:
            conn.execute(
                "UPDATE backups SET attempted_at = ? WHERE id = ?", (now.isoformat(), last["id"])
            )
        else:
            conn.execute(
                "INSERT INTO backups (attempted_at, problem) VALUES (?, ?)",
                (now.isoformat(), problem),
            )


def _write(folder: Path, name: str, content: bytes, durable: bool) -> None:
    part = folder / f"{name}.part"
    with part.open("wb") as f:
        f.write(content)
        f.flush()
        if durable:
            os.fsync(f.fileno())
    os.replace(part, folder / name)


def _prune(folder: Path) -> None:
    made = sorted(folder.glob(f"{FILE_PREFIX}*{SUFFIX}"), key=lambda p: p.name)
    for old in made[:-KEEP_BACKUPS]:
        old.unlink(missing_ok=True)


def back_up(db: Database, now: datetime, offsite_factory: OffsiteFactory) -> Backup:
    """Write a backup to the Backup Drive now, then the Off-site Copy if one is set up.
    Raise NotSetUp, DriveMissing or WriteFailed. An Off-site Copy that fails is noted in the
    status and never fails the backup."""
    settings = get_settings(db)
    if settings is None:
        raise NotSetUp
    if not settings.folder.is_dir():
        _record_failure(db, "drive_missing", now)
        raise DriveMissing
    key = recovery_key(db)  # made first, so that even the first backup holds its own key
    content = _encrypt(db.snapshot(), key)
    name = f"{FILE_PREFIX}{now.astimezone():%Y-%m-%d-%H%M%S}{SUFFIX}"
    try:
        _write(settings.folder, name, content, db.durable)
        _prune(settings.folder)
    except OSError:
        _record_failure(db, "write_failed", now)
        raise WriteFailed from None

    offsite_result: str | None = None
    offsite = get_offsite(db)
    if offsite is not None:
        try:
            offsite_factory(offsite).upload(OFFSITE_NAME, content)
            offsite_result = "copied"
        except OffsiteUnreachable:
            offsite_result = "failed"
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO backups (attempted_at, file_name, offsite) VALUES (?, ?, ?)",
            (now.isoformat(), name, offsite_result),
        )
    return Backup(now, name)


def due(db: Database, now: datetime) -> bool:
    settings = get_settings(db)
    if settings is None or machine.get_role(db) != machine.CENTRAL_PC:
        return False
    with db.connect() as conn:
        last = _last_backup(conn)
    return _local_date(now) >= _next_due_on(settings, last, now)


class BackupTimer:
    """Makes a backup whenever one is due: at start-up and every `every_seconds` after.
    Its lock keeps two backups, such as the timer's and an HOD's Back up now, from
    running at once."""

    def __init__(
        self,
        db: Database,
        clock: Clock,
        offsite_factory: OffsiteFactory,
        every_seconds: float | None,
    ) -> None:
        self._db = db
        self._clock = clock
        self._offsite = offsite_factory
        self._every = every_seconds
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def back_up_now(self) -> Backup:
        with self._lock:
            return back_up(self._db, self._clock.now(), self._offsite)

    def check(self) -> Backup | None:
        """Make a backup if one is due; a backup that can't be made now waits for the next
        check, with its reason in the status."""
        with self._lock:
            now = self._clock.now()
            if not due(self._db, now):
                return None
            try:
                return back_up(self._db, now, self._offsite)
            except (DriveMissing, WriteFailed, NotSetUp):
                return None

    def _run(self) -> None:
        assert self._every is not None  # noqa: S101 - start() runs this only with an interval
        while True:
            try:
                self.check()
            except Exception:  # keep the timer alive; the status shows backups are late
                log.exception("The backup check failed")
            if self._stop.wait(self._every):
                return

    def start(self) -> None:
        if self._every is None or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="backup-timer", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None


# --- Restoring ------------------------------------------------------------------------


def restore(db: Database, content: bytes, key_text: str) -> None:
    """Make this fresh machine the Central PC the backup came from. Raise machine.AlreadySetUp,
    NotABackup, WrongRecoveryKey, NewerVersion or NotFromACentralPc."""
    if machine.get_role(db) is not None:
        raise machine.AlreadySetUp
    plain = _decrypt(content, key_text)

    def from_a_central_pc(conn: sqlite3.Connection) -> None:
        if machine.role_in(conn) != machine.CENTRAL_PC:
            raise NotFromACentralPc

    try:
        db.replace_with(plain, accept=from_a_central_pc)
    except NotADatabase:
        raise NotABackup from None
    except NewerSchema:
        raise NewerVersion from None
