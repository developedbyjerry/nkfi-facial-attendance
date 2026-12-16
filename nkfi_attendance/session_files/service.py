"""Session Files: how a closed Class Session gets from a Capture Device to the Central PC.

On the Capture Device, a closed Class Session is written out as a Session File: who, what
and when, every Attendance Mark with its scan time and any Manual Mark reason, and the
laptop's clock readings in the order it took them. It also lists every Class Session closed
on the laptop so far, so the Central PC learns which ones it has yet to receive. The file is
signed with an HMAC from the Device Key (ADR-0003).

On the Central PC, the HOD imports it: the signature must check out against a Capture Device
registered in their Department and not revoked. The Class Session's own identity makes a
second import of it change nothing. Suspicious timing is flagged, never refused (ADR-0001):
the HOD judges a clock reset after a power cut apart from back-dating.
"""

from __future__ import annotations

import binascii
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from nkfi_attendance.class_sessions import service as class_sessions
from nkfi_attendance.class_sessions.service import Method, Status
from nkfi_attendance.db.database import Database
from nkfi_attendance.devices import crypto
from nkfi_attendance.devices import service as devices
from nkfi_attendance.devices.keystore import KeyStore
from nkfi_attendance.devices.service import CaptureDevice
from nkfi_attendance.directory import service as directory
from nkfi_attendance.directory.service import Lecturer, Student

FORMAT = "nkfi-session-file/1"


class StillOpen(Exception):
    """Only a closed Class Session has a Session File."""


class NotASessionFile(Exception):
    pass


class UnknownDevice(Exception):
    """Not from a Capture Device registered in the HOD's Department."""


class Altered(Exception):
    """The signature doesn't match: the file was changed after the laptop signed it."""


class Revoked(Exception):
    def __init__(self, device: CaptureDevice, revoked_at: datetime) -> None:
        self.device = device
        self.revoked_at = revoked_at


class NotInRecords(Exception):
    """Signed by the Department's device, but naming a Course, Semester, Lecturer or Student
    the Central PC's records don't have for this Department."""


# --- On the Capture Device ----------------------------------------------------------------


@dataclass(frozen=True)
class SavedFile:
    name: str
    content: bytes


def save(
    db: Database,
    store: KeyStore,
    pack: devices.PackContents,
    session_id: int,
    now: datetime,
) -> SavedFile:
    """The Session File of a closed Class Session on this laptop, signed with its Device
    Key. Raise class_sessions.NotFound, StillOpen, devices.NoDeviceKey or KeyUnreadable."""
    session = class_sessions.get_class_session(db, pack, session_id)
    if session.closed_at is None:
        raise StillOpen
    device_id, key = devices.signing_key(db, store)
    readings = class_sessions.clock_readings(db, session_id)
    marks = sorted(
        (s for s in session.students if s.status is not None and s.marked_at is not None),
        key=lambda s: s.id,
    )
    body: dict[str, Any] = {
        "format": FORMAT,
        "capture_device_id": device_id,
        "class_session": {
            "uid": session.uid,
            "semester": {"id": session.semester_id, "name": session.semester_name},
            "course": {
                "id": session.course_id,
                "code": session.course_code,
                "title": session.course_title,
            },
            "lecturer": {"id": session.lecturer_id, "name": session.lecturer_name},
            "opened_at": session.opened_at.isoformat(),
            "closed_at": session.closed_at.isoformat(),
            "outside_timetable": session.outside_timetable,
            "marks": [
                {
                    "student_id": s.id,
                    "status": s.status,
                    "marked_at": s.marked_at.isoformat(),
                    "method": s.method,
                    "reason": s.manual_reason,
                }
                for s in marks
                if s.marked_at is not None
            ],
            "clock_readings": [{"reading": r, "at": at.isoformat()} for r, at in readings]
            + [{"reading": "saved", "at": now.isoformat()}],
        },
        "closed_on_this_device": [
            {
                "uid": c.uid,
                "course_code": c.course_code,
                "course_title": c.course_title,
                "opened_at": c.opened_at.isoformat(),
                "closed_at": c.closed_at.isoformat(),
            }
            for c in class_sessions.closed_class_sessions(db)
        ],
    }
    signature = crypto.sign(key, _canonical(body))
    content = json.dumps({**body, "signature": signature}, indent=1).encode()
    local = session.opened_at.astimezone()
    code = session.course_code.replace(" ", "")
    return SavedFile(f"{code}-{local:%Y-%m-%d-%H%M}.nkfisession", content)


# --- On the Central PC --------------------------------------------------------------------

TimingFlag = Literal["clock_went_back", "dated_after_import"]


@dataclass(frozen=True)
class ImportedMark:
    student: Student
    status: Status
    marked_at: datetime
    method: Method | None
    manual_reason: str | None


@dataclass(frozen=True)
class ImportedClassSession:
    id: int
    semester: directory.Semester
    course: directory.Course
    lecturer: Lecturer
    capture_device: CaptureDevice
    opened_at: datetime
    closed_at: datetime
    outside_timetable: bool
    imported_at: datetime
    clock_readings: tuple[tuple[str, datetime], ...]
    timing_flags: tuple[TimingFlag, ...]
    marks: tuple[ImportedMark, ...]

    @property
    def expected(self) -> int:
        return len(self.marks)

    @property
    def present(self) -> int:
        return sum(1 for m in self.marks if m.status == "present")


@dataclass(frozen=True)
class Imported:
    class_session: ImportedClassSession
    already_imported: bool


def import_file(db: Database, department: str, content: bytes, now: datetime) -> Imported:
    """Check a Session File and add its Class Session to the master record, once."""
    try:
        envelope = json.loads(content)
        if not isinstance(envelope, dict) or envelope.get("format") != FORMAT:
            raise NotASessionFile
        signature = envelope.pop("signature")
        device_id = int(envelope["capture_device_id"])
        if not isinstance(signature, str):
            raise NotASessionFile
    except (ValueError, KeyError, TypeError):
        raise NotASessionFile from None
    try:
        device, key = devices.session_file_key(db, department, device_id)
    except directory.NotFound:
        raise UnknownDevice from None
    if not crypto.signed_by(key, _canonical(envelope), signature):
        raise Altered
    if device.revoked_at is not None:
        raise Revoked(device, device.revoked_at)
    try:
        uid, row = _session_row(envelope["class_session"])
        ledger = [_ledger_row(c) for c in envelope["closed_on_this_device"]]
    except (ValueError, KeyError, TypeError, binascii.Error):
        raise NotASessionFile from None  # signed, so written by a laptop of another version

    with db.connect() as conn:
        known = conn.execute(
            "SELECT id FROM central_class_sessions WHERE uid = ?", (uid,)
        ).fetchone()
        conn.executemany(
            "INSERT OR IGNORE INTO closed_on_devices (capture_device_id, uid, course_code,"
            " course_title, opened_at, closed_at) VALUES (?, ?, ?, ?, ?, ?)",
            [(device.id, *entry) for entry in ledger],
        )
    if known is not None:
        return Imported(get_imported(db, department, known["id"]), already_imported=True)

    _check_in_records(db, department, row)
    readings: list[tuple[str, datetime]] = row["clock_readings"]
    flags = _timing_flags(readings, ledger, uid, now)
    with db.connect() as conn:
        session_id: int = conn.execute(
            "INSERT INTO central_class_sessions (uid, department, capture_device_id,"
            " semester_id, course_id, lecturer_id, opened_at, closed_at, outside_timetable,"
            " clock_readings, imported_at, clock_went_back, dated_after_import)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
            (
                uid,
                department,
                device.id,
                row["semester_id"],
                row["course_id"],
                row["lecturer_id"],
                row["opened_at"].isoformat(),
                row["closed_at"].isoformat(),
                row["outside_timetable"],
                json.dumps([{"reading": r, "at": at.isoformat()} for r, at in readings]),
                now.isoformat(),
                "clock_went_back" in flags,
                "dated_after_import" in flags,
            ),
        ).fetchone()["id"]
        conn.executemany(
            "INSERT INTO central_attendance_marks (class_session_id, student_id, status,"
            " marked_at, method, manual_reason) VALUES (?, ?, ?, ?, ?, ?)",
            [(session_id, *mark) for mark in row["marks"]],
        )
    return Imported(get_imported(db, department, session_id), already_imported=False)


def _session_row(fields: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    uid = fields["uid"]
    if not isinstance(uid, str) or not uid:
        raise ValueError("no identity")
    marks = []
    for m in fields["marks"]:
        if m["status"] not in ("present", "absent") or m["method"] not in (
            None,
            "matched",
            "confirmed",
            "manual",
        ):
            raise ValueError("unknown mark")
        marked_at = datetime.fromisoformat(m["marked_at"]).isoformat()
        reason = m["reason"] if isinstance(m["reason"], str) else None
        marks.append((int(m["student_id"]), m["status"], marked_at, m["method"], reason))
    return uid, {
        "semester_id": int(fields["semester"]["id"]),
        "course_id": int(fields["course"]["id"]),
        "lecturer_id": int(fields["lecturer"]["id"]),
        "opened_at": datetime.fromisoformat(fields["opened_at"]),
        "closed_at": datetime.fromisoformat(fields["closed_at"]),
        "outside_timetable": bool(fields["outside_timetable"]),
        "marks": marks,
        "clock_readings": [
            (str(r["reading"]), datetime.fromisoformat(r["at"])) for r in fields["clock_readings"]
        ],
    }


def _ledger_row(entry: dict[str, Any]) -> tuple[str, str, str, str, str]:
    return (
        str(entry["uid"]),
        str(entry["course_code"]),
        str(entry["course_title"]),
        datetime.fromisoformat(entry["opened_at"]).isoformat(),
        datetime.fromisoformat(entry["closed_at"]).isoformat(),
    )


def _check_in_records(db: Database, department: str, row: dict[str, Any]) -> None:
    try:
        with db.connect() as conn:
            directory.check_semester_course(conn, department, row["semester_id"], row["course_id"])
        directory.own_lecturer(db, department, row["lecturer_id"])
        for mark in row["marks"]:
            directory.get_student(db, mark[0])
    except directory.NotFound:
        raise NotInRecords from None


def _timing_flags(
    readings: list[tuple[str, datetime]],
    ledger: list[tuple[str, str, str, str, str]],
    uid: str,
    now: datetime,
) -> tuple[TimingFlag, ...]:
    """The laptop's clock went back: a reading earlier than the one before it, or this Class
    Session opened before the laptop's previous one closed. Dated after its import: a
    reading later than the Central PC's clock now."""
    times = [at for _, at in readings]
    went_back = any(later < earlier for earlier, later in zip(times, times[1:], strict=False))
    position = next((i for i, entry in enumerate(ledger) if entry[0] == uid), None)
    if position and times:
        previous_closed = datetime.fromisoformat(ledger[position - 1][4])
        went_back = went_back or times[0] < previous_closed
    flags: list[TimingFlag] = []
    if went_back:
        flags.append("clock_went_back")
    if any(at > now for at in times):
        flags.append("dated_after_import")
    return tuple(flags)


def get_imported(db: Database, department: str, session_id: int) -> ImportedClassSession:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT * FROM central_class_sessions WHERE id = ? AND department = ?",
            (session_id, department),
        ).fetchone()
        if row is None:
            raise directory.NotFound
        marks = conn.execute(
            "SELECT * FROM central_attendance_marks WHERE class_session_id = ?", (session_id,)
        ).fetchall()
    semester = next(
        s for s in directory.list_semesters(db, department) if s.id == row["semester_id"]
    )
    course = next(c for c in directory.list_courses(db, department) if c.id == row["course_id"])
    device = next(
        d for d in devices.list_devices(db, department) if d.id == row["capture_device_id"]
    )
    flags: list[TimingFlag] = []
    if row["clock_went_back"]:
        flags.append("clock_went_back")
    if row["dated_after_import"]:
        flags.append("dated_after_import")
    imported_marks = sorted(
        (_mark(db, m) for m in marks), key=lambda m: (m.student.matric_number, m.student.id)
    )
    return ImportedClassSession(
        row["id"],
        semester,
        course,
        directory.own_lecturer(db, department, row["lecturer_id"]),
        device,
        datetime.fromisoformat(row["opened_at"]),
        datetime.fromisoformat(row["closed_at"]),
        bool(row["outside_timetable"]),
        datetime.fromisoformat(row["imported_at"]),
        tuple(
            (r["reading"], datetime.fromisoformat(r["at"]))
            for r in json.loads(row["clock_readings"])
        ),
        tuple(flags),
        tuple(imported_marks),
    )


@dataclass(frozen=True)
class AwaitedClassSession:
    course_code: str
    course_title: str
    opened_at: datetime
    closed_at: datetime


@dataclass(frozen=True)
class Awaited:
    """A Capture Device's Class Sessions it has closed but whose Session Files aren't
    imported, as far as the Session Files it has handed over say."""

    capture_device: CaptureDevice
    class_sessions: tuple[AwaitedClassSession, ...]


def awaited(db: Database, department: str) -> list[Awaited]:
    found: list[Awaited] = []
    for device in devices.list_devices(db, department):
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM closed_on_devices d WHERE capture_device_id = ? AND NOT EXISTS"
                " (SELECT 1 FROM central_class_sessions c WHERE c.uid = d.uid)"
                " ORDER BY opened_at",
                (device.id,),
            ).fetchall()
        if rows:
            found.append(
                Awaited(
                    device,
                    tuple(
                        AwaitedClassSession(
                            r["course_code"],
                            r["course_title"],
                            datetime.fromisoformat(r["opened_at"]),
                            datetime.fromisoformat(r["closed_at"]),
                        )
                        for r in rows
                    ),
                )
            )
    return found


def _mark(db: Database, row: sqlite3.Row) -> ImportedMark:
    return ImportedMark(
        directory.get_student(db, row["student_id"]),
        row["status"],
        datetime.fromisoformat(row["marked_at"]),
        row["method"],
        row["manual_reason"],
    )


def _canonical(fields: dict[str, Any]) -> bytes:
    return json.dumps(fields, sort_keys=True, separators=(",", ":")).encode()
