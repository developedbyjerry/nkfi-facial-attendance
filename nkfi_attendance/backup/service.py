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
from typing import Literal

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from nkfi_attendance.backup.offsite import OffsiteFactory, OffsiteSettings, OffsiteUnreachable
from nkfi_attendance.clock import Clock
from nkfi_attendance.db.database import Database, NewerSchema, NotADatabase
from nkfi_attendance.machine import service as machine

log = logging.getLogger(__name__)

BackupInterval = Literal["daily", "weekly", "fortnightly", "monthly"]
INTERVAL_DAYS: dict[BackupInterval, int] = {
    "daily": 1,
    "weekly": 7,
    "fortnightly": 14,
    "monthly": 30,
}

BackupWarning = Literal[
    "not_set_up", "drive_missing", "never_backed_up", "overdue", "offsite_failed"
]
BackupProblem = Literal["drive_missing", "write_failed"]
OffsiteResult = Literal["copied", "failed"]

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
    interval: BackupInterval


@dataclass(frozen=True)
class Backup:
    made_at: datetime
    file_name: str
    offsite: OffsiteResult | None  # None: no Off-site Copy set up, or not tried yet


@dataclass(frozen=True)
class FailedAttempt:
    attempted_at: datetime
    problem: BackupProblem


@dataclass(frozen=True)
class BackupStatus:
    settings: BackupSettings | None
    offsite: OffsiteSettings | None
    drive_present: bool
    last_backup: Backup | None
    last_failure: FailedAttempt | None  # only when it came after the last backup
    next_due_on: date | None
    warnings: tuple[BackupWarning, ...]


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
    db: Database, folder: Path, interval: BackupInterval, department: str, now: datetime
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


def _last_backup(db: Database) -> Backup | None:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT attempted_at, file_name, offsite FROM backups WHERE file_name IS NOT NULL"
            " ORDER BY id DESC LIMIT 1"
        ).fetchone()
    if row is None:
        return None
    return Backup(datetime.fromisoformat(row["attempted_at"]), row["file_name"], row["offsite"])


def _last_failure(db: Database) -> FailedAttempt | None:
    """The newest attempt, if it failed."""
    with db.connect() as conn:
        row = conn.execute(
            "SELECT attempted_at, problem FROM backups ORDER BY id DESC LIMIT 1"
        ).fetchone()
    if row is None or row["problem"] is None:
        return None
    return FailedAttempt(datetime.fromisoformat(row["attempted_at"]), row["problem"])


def _next_due_on(settings: BackupSettings, last: Backup | None, now: datetime) -> date:
    today = _local_date(now)
    if last is None or _local_date(last.made_at) > today:
        # Never backed up, or the clock was set back (a flat CMOS battery): due at once.
        return today
    return _local_date(last.made_at) + timedelta(days=INTERVAL_DAYS[settings.interval])


def status(db: Database, now: datetime) -> BackupStatus:
    settings = get_settings(db)
    offsite = get_offsite(db)
    last = _last_backup(db)
    failure = _last_failure(db)
    if settings is None:
        return BackupStatus(None, offsite, False, last, failure, None, ("not_set_up",))
    present = settings.folder.is_dir()
    due = _next_due_on(settings, last, now)
    warnings: list[BackupWarning] = []
    if not present:
        warnings.append("drive_missing")
    if last is None:
        warnings.append("never_backed_up")
    elif _local_date(now) > due:
        warnings.append("overdue")
    if offsite is not None and last is not None and last.offsite == "failed":
        warnings.append("offsite_failed")
    return BackupStatus(settings, offsite, present, last, failure, due, tuple(warnings))


def due(db: Database, now: datetime) -> bool:
    settings = get_settings(db)
    if settings is None or machine.get_role(db) != machine.CENTRAL_PC:
        return False
    return _local_date(now) >= _next_due_on(settings, _last_backup(db), now)


# --- Backing up -----------------------------------------------------------------------


@dataclass(frozen=True)
class _Made:
    """A backup just written to the Backup Drive, with its row and encrypted bytes."""

    id: int
    backup: Backup
    content: bytes


def _record_failure(db: Database, problem: BackupProblem, now: datetime) -> None:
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


def _prune(folder: Path, keep: str) -> None:
    """Delete all but the newest backups by name, never `keep`, the one just written: under a
    clock set back, its name sorts before the others."""
    made = sorted(p for p in folder.glob(f"{FILE_PREFIX}*{SUFFIX}") if p.name != keep)
    for old in made[: max(len(made) - (KEEP_BACKUPS - 1), 0)]:
        old.unlink(missing_ok=True)


def _back_up_to_drive(db: Database, now: datetime) -> _Made:
    settings = get_settings(db)
    if settings is None:
        raise NotSetUp
    if not settings.folder.is_dir():
        _record_failure(db, "drive_missing", now)
        raise DriveMissing
    key = recovery_key(db)  # made first, so that even the first backup holds its own key
    content = _encrypt(db.dump(), key)
    name = f"{FILE_PREFIX}{now.astimezone():%Y-%m-%d-%H%M%S}{SUFFIX}"
    try:
        _write(settings.folder, name, content, db.durable)
        _prune(settings.folder, keep=name)
    except OSError:
        _record_failure(db, "write_failed", now)
        raise WriteFailed from None
    with db.connect() as conn:
        cursor = conn.execute(
            "INSERT INTO backups (attempted_at, file_name) VALUES (?, ?)", (now.isoformat(), name)
        )
    assert cursor.lastrowid is not None  # noqa: S101 - an INSERT always has a row id
    return _Made(cursor.lastrowid, Backup(now, name, None), content)


def _copy_offsite(db: Database, made: _Made, offsite_factory: OffsiteFactory) -> None:
    """Upload a backup already on the drive, if an Off-site Copy is set up. Nothing here can
    cost the USB backup: any error is noted as a failed copy."""
    offsite = get_offsite(db)
    if offsite is None:
        return
    result: OffsiteResult = "copied"
    try:
        offsite_factory(offsite).upload(OFFSITE_NAME, made.content)
    except OffsiteUnreachable:
        result = "failed"
    except Exception:  # an error nobody foresaw, such as a mistyped address
        log.exception("The Off-site Copy failed")
        result = "failed"
    with db.connect() as conn:
        conn.execute("UPDATE backups SET offsite = ? WHERE id = ?", (result, made.id))


class BackupTimer:
    """Makes a backup whenever one is due: at start-up and every `every_seconds` after. Its
    lock keeps two backups, such as the timer's and an HOD's Back up now, from running at
    once. With `offsite_in_background`, an HOD's request returns once the USB backup is
    written, and the Off-site Copy uploads on its own thread; tests turn it off."""

    def __init__(
        self,
        db: Database,
        clock: Clock,
        offsite_factory: OffsiteFactory,
        every_seconds: float | None,
        offsite_in_background: bool = True,
    ) -> None:
        self._db = db
        self._clock = clock
        self._offsite = offsite_factory
        self._every = every_seconds
        self._offsite_in_background = offsite_in_background
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _then_copy_offsite(self, made: _Made, wait: bool) -> Backup:
        if wait or not self._offsite_in_background:
            _copy_offsite(self._db, made, self._offsite)
        else:
            threading.Thread(
                target=_copy_offsite,
                args=(self._db, made, self._offsite),
                name="offsite-copy",
                daemon=True,
            ).start()
        return made.backup

    def back_up_now(self) -> Backup:
        """Raise NotSetUp, DriveMissing or WriteFailed."""
        with self._lock:
            made = _back_up_to_drive(self._db, self._clock.now())
        return self._then_copy_offsite(made, wait=False)

    def check(self, wait: bool = False) -> Backup | None:
        """Make a backup if one is due; a backup that can't be made now waits for the next
        check, with its reason in the status. `wait` uploads the Off-site Copy before
        returning, as the timer's own thread does."""
        with self._lock:
            now = self._clock.now()
            if not due(self._db, now):
                return None
            try:
                made = _back_up_to_drive(self._db, now)
            except (DriveMissing, WriteFailed, NotSetUp):
                return None
        return self._then_copy_offsite(made, wait)

    def _run(self) -> None:
        assert self._every is not None  # noqa: S101 - start() runs this only with an interval
        while True:
            try:
                self.check(wait=True)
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
