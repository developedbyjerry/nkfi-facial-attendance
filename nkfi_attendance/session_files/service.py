"""Session Files: how a closed Class Session gets from a Capture Device to the Central PC.

On the Capture Device, a closed Class Session is written out as a Session File: who, what
and when, every Attendance Mark with its scan time and any Manual Mark reason, and the
laptop's clock readings in the order it took them. It also lists every Class Session closed
on the laptop so far, so the Central PC learns which ones it has yet to receive. The file is
signed with an HMAC from the Device Key (ADR-0003).

On the Central PC, the HOD imports it: the signature must check out against a Capture Device
registered in their Department and not revoked. The Class Session's own identity makes a
second import of it change nothing. Suspicious timing is a Timing Flag, never a refusal
(ADR-0001): the HOD judges a clock reset after a power cut apart from back-dating.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal, get_args

from nkfi_attendance.class_sessions import service as class_sessions
from nkfi_attendance.class_sessions.service import ClockReading, Method, Status
from nkfi_attendance.db.database import Database
from nkfi_attendance.devices import service as devices
from nkfi_attendance.devices.keystore import KeyStore
from nkfi_attendance.devices.service import CaptureDevice
from nkfi_attendance.directory import service as directory
from nkfi_attendance.directory.service import Lecturer, Student

FORMAT = "nkfi-session-file/1"

# A laptop's clock this far ahead of the Central PC's is drift, not a Class Session dated
# after its import.
CLOCK_DRIFT = timedelta(minutes=5)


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


class ImportedElsewhere(Exception):
    """Another Department already imported this Class Session, from a laptop since
    registered to this one."""


Reading = ClockReading | Literal["saved"]
TimingFlag = Literal["clock_went_back", "dated_after_import"]


@dataclass(frozen=True)
class ClosedOnDevice:
    """A Class Session a Session File says was closed on its laptop."""

    uid: str
    course_code: str
    course_title: str
    opened_at: datetime
    closed_at: datetime


# --- On the Capture Device ----------------------------------------------------------------


@dataclass(frozen=True)
class SavedFile:
    name: str
    content: bytes


def save(db: Database, store: KeyStore, session_id: int, now: datetime) -> SavedFile:
    """The Session File of a closed Class Session on this laptop, signed with its Device
    Key. Raise class_sessions.NotFound, StillOpen, devices.NoDeviceKey or KeyUnreadable.
    It needs no Capture Pack: a laptop registered again, which drops its pack, can still
    hand over the Class Sessions it closed before."""
    session = class_sessions.get_class_session(db, None, session_id)
    if session.closed_at is None:
        raise StillOpen
    readings: list[tuple[Reading, datetime]] = [*class_sessions.clock_readings(db, session_id)]
    readings.append(("saved", now))
    body: dict[str, Any] = {
        "format": FORMAT,
        "capture_device_id": devices.this_device_id(db),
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
                for s in sorted(session.students, key=lambda s: s.id)
                if s.status is not None and s.marked_at is not None
            ],
            "clock_readings": readings_json(readings),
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
    signature = devices.sign_session_file(db, store, _canonical(body))
    content = json.dumps({**body, "signature": signature}, indent=1).encode()
    local = session.opened_at.astimezone()
    code = session.course_code.replace(" ", "")
    return SavedFile(f"{code}-{local:%Y-%m-%d-%H%M}.nkfisession", content)


def readings_json(readings: list[tuple[Reading, datetime]]) -> list[dict[str, str]]:
    """Clock readings, as a Session File and the API both write them."""
    return [{"reading": reading, "at": at.isoformat()} for reading, at in readings]


# --- On the Central PC --------------------------------------------------------------------


@dataclass(frozen=True)
class FileMark:
    student_id: int
    status: Status
    marked_at: datetime
    method: Method | None
    reason: str | None


@dataclass(frozen=True)
class FileClassSession:
    """The Class Session a Session File holds, as the laptop wrote it."""

    uid: str
    semester_id: int
    course_id: int
    lecturer_id: int
    opened_at: datetime
    closed_at: datetime
    outside_timetable: bool
    marks: tuple[FileMark, ...]
    readings: tuple[tuple[Reading, datetime], ...]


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
    clock_readings: tuple[tuple[Reading, datetime], ...]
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
        device = devices.check_session_file(
            db, department, device_id, _canonical(envelope), signature
        )
    except directory.NotFound:
        raise UnknownDevice from None
    except devices.BadSignature:
        raise Altered from None
    if device.revoked_at is not None:
        raise Revoked(device, device.revoked_at)
    try:
        session = _file_class_session(envelope["class_session"])
        closed = [_closed_on_device(c) for c in envelope["closed_on_this_device"]]
    except (ValueError, KeyError, TypeError):
        raise NotASessionFile from None  # signed, so written by a laptop of another version

    with db.connect() as conn:
        known = conn.execute(
            "SELECT id, department FROM central_class_sessions WHERE uid = ?", (session.uid,)
        ).fetchone()
    if known is not None and known["department"] != department:
        raise ImportedElsewhere
    if known is None:
        _check_in_records(db, department, session)
    with db.connect() as conn:
        if known is None:
            flags = _timing_flags(session, closed, now)
            session_id = _insert(conn, department, device, session, flags, now)
        else:
            session_id: int = known["id"]
        # What the file says the laptop has closed so far: news even in a file whose Class
        # Session was imported before, if the laptop saved it again later.
        conn.executemany(
            "INSERT OR IGNORE INTO closed_on_devices (capture_device_id, uid, course_code,"
            " course_title, opened_at, closed_at) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (
                    device.id,
                    c.uid,
                    c.course_code,
                    c.course_title,
                    c.opened_at.isoformat(),
                    c.closed_at.isoformat(),
                )
                for c in closed
            ],
        )
    return Imported(get_imported(db, department, session_id), already_imported=known is not None)


def _insert(
    conn: sqlite3.Connection,
    department: str,
    device: CaptureDevice,
    session: FileClassSession,
    flags: tuple[TimingFlag, ...],
    now: datetime,
) -> int:
    session_id: int = conn.execute(
        "INSERT INTO central_class_sessions (uid, department, capture_device_id, semester_id,"
        " course_id, lecturer_id, opened_at, closed_at, outside_timetable, clock_readings,"
        " imported_at, clock_went_back, dated_after_import)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
        (
            session.uid,
            department,
            device.id,
            session.semester_id,
            session.course_id,
            session.lecturer_id,
            session.opened_at.isoformat(),
            session.closed_at.isoformat(),
            session.outside_timetable,
            json.dumps(readings_json(list(session.readings))),
            now.isoformat(),
            "clock_went_back" in flags,
            "dated_after_import" in flags,
        ),
    ).fetchone()["id"]
    conn.executemany(
        "INSERT INTO central_attendance_marks (class_session_id, student_id, status,"
        " marked_at, method, manual_reason) VALUES (?, ?, ?, ?, ?, ?)",
        [
            (session_id, m.student_id, m.status, m.marked_at.isoformat(), m.method, m.reason)
            for m in session.marks
        ],
    )
    return session_id


def _file_class_session(fields: dict[str, Any]) -> FileClassSession:
    uid = fields["uid"]
    if not isinstance(uid, str) or not uid:
        raise ValueError("no identity")
    return FileClassSession(
        uid,
        int(fields["semester"]["id"]),
        int(fields["course"]["id"]),
        int(fields["lecturer"]["id"]),
        datetime.fromisoformat(fields["opened_at"]),
        datetime.fromisoformat(fields["closed_at"]),
        bool(fields["outside_timetable"]),
        tuple(_file_mark(m) for m in fields["marks"]),
        tuple(
            (_one_of(r["reading"], Reading), datetime.fromisoformat(r["at"]))
            for r in fields["clock_readings"]
        ),
    )


def _file_mark(fields: dict[str, Any]) -> FileMark:
    method = fields["method"]
    return FileMark(
        int(fields["student_id"]),
        _one_of(fields["status"], Status),
        datetime.fromisoformat(fields["marked_at"]),
        None if method is None else _one_of(method, Method),
        fields["reason"] if isinstance(fields["reason"], str) else None,
    )


def _one_of(value: object, literal: Any) -> Any:
    """`value`, if it is one of the strings the Literal type `literal` allows."""
    allowed = {a for arg in get_args(literal) for a in (get_args(arg) or (arg,))}
    if value not in allowed:
        raise ValueError(f"unknown value {value!r}")
    return value


def _closed_on_device(fields: dict[str, Any]) -> ClosedOnDevice:
    return ClosedOnDevice(
        str(fields["uid"]),
        str(fields["course_code"]),
        str(fields["course_title"]),
        datetime.fromisoformat(fields["opened_at"]),
        datetime.fromisoformat(fields["closed_at"]),
    )


def _check_in_records(db: Database, department: str, session: FileClassSession) -> None:
    try:
        with db.connect() as conn:
            directory.check_semester_course(
                conn, department, session.semester_id, session.course_id
            )
        directory.own_lecturer(db, department, session.lecturer_id)
        for mark in session.marks:
            directory.get_student(db, mark.student_id)
    except directory.NotFound:
        raise NotInRecords from None


def _timing_flags(
    session: FileClassSession, closed: list[ClosedOnDevice], now: datetime
) -> tuple[TimingFlag, ...]:
    """The laptop's clock went back: a reading earlier than the one before it, or this Class
    Session opened before the laptop's previous one closed. Dated after its import: a
    reading later than the Central PC's clock now, beyond CLOCK_DRIFT."""
    times = [at for _, at in session.readings]
    went_back = any(later < earlier for earlier, later in zip(times, times[1:], strict=False))
    position = next((i for i, c in enumerate(closed) if c.uid == session.uid), None)
    if position is not None and position > 0:
        went_back = went_back or session.opened_at < closed[position - 1].closed_at
    flags: list[TimingFlag] = []
    if went_back:
        flags.append("clock_went_back")
    if any(at > now + CLOCK_DRIFT for at in times):
        flags.append("dated_after_import")
    return tuple(flags)


def _timing_flags_of(row: sqlite3.Row) -> tuple[TimingFlag, ...]:
    """Each Timing Flag is a column of its own."""
    return tuple(flag for flag in get_args(TimingFlag) if row[flag])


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
    semesters = {s.id: s for s in directory.list_semesters(db, department)}
    courses = {c.id: c for c in directory.list_courses(db, department)}
    capture_devices = {d.id: d for d in devices.list_devices(db, department)}
    imported_marks = [
        ImportedMark(
            directory.get_student(db, m["student_id"]),
            m["status"],
            datetime.fromisoformat(m["marked_at"]),
            m["method"],
            m["manual_reason"],
        )
        for m in marks
    ]
    return ImportedClassSession(
        row["id"],
        semesters[row["semester_id"]],
        courses[row["course_id"]],
        directory.own_lecturer(db, department, row["lecturer_id"]),
        capture_devices[row["capture_device_id"]],
        datetime.fromisoformat(row["opened_at"]),
        datetime.fromisoformat(row["closed_at"]),
        bool(row["outside_timetable"]),
        datetime.fromisoformat(row["imported_at"]),
        tuple(
            (r["reading"], datetime.fromisoformat(r["at"]))
            for r in json.loads(row["clock_readings"])
        ),
        _timing_flags_of(row),
        tuple(sorted(imported_marks, key=lambda m: (m.student.matric_number, m.student.id))),
    )


@dataclass(frozen=True)
class Handover:
    """Where a Capture Device stands with its Session Files: when one was last imported,
    and the Class Sessions it has closed whose files haven't been, as far as the Session
    Files it has handed over say."""

    capture_device: CaptureDevice
    last_imported_at: datetime | None
    not_handed_over: tuple[ClosedOnDevice, ...]


def handovers(db: Database, department: str) -> list[Handover]:
    """Every Capture Device of the Department not revoked: revoked ones hand nothing over."""
    found: list[Handover] = []
    for device in devices.list_devices(db, department):
        if device.revoked_at is not None:
            continue
        with db.connect() as conn:
            last = conn.execute(
                "SELECT max(imported_at) AS at FROM central_class_sessions"
                " WHERE capture_device_id = ?",
                (device.id,),
            ).fetchone()["at"]
            rows = conn.execute(
                "SELECT * FROM closed_on_devices d WHERE capture_device_id = ? AND NOT EXISTS"
                " (SELECT 1 FROM central_class_sessions c WHERE c.uid = d.uid)"
                " ORDER BY opened_at",
                (device.id,),
            ).fetchall()
        found.append(
            Handover(
                device,
                datetime.fromisoformat(last) if last else None,
                tuple(
                    ClosedOnDevice(
                        r["uid"],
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


def _canonical(fields: dict[str, Any]) -> bytes:
    return json.dumps(fields, sort_keys=True, separators=(",", ":")).encode()


@dataclass(frozen=True)
class HeldMark:
    student_id: int
    status: Status
    method: Method | None
    manual_reason: str | None


@dataclass(frozen=True)
class HeldClassSession:
    """An imported Class Session as attendance counts it: when it was held, its Timing
    Flags and its Attendance Marks, without the names a report doesn't need."""

    id: int
    course_id: int
    opened_at: datetime
    timing_flags: tuple[TimingFlag, ...]
    marks: tuple[HeldMark, ...]


def held_class_sessions(db: Database, department: str, semester_id: int) -> list[HeldClassSession]:
    """Every Class Session of the Department's Semester imported so far, oldest first."""
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM central_class_sessions WHERE department = ? AND semester_id = ?"
            " ORDER BY opened_at",
            (department, semester_id),
        ).fetchall()
        marks = conn.execute(
            "SELECT m.* FROM central_attendance_marks m"
            " JOIN central_class_sessions c ON c.id = m.class_session_id"
            " WHERE c.department = ? AND c.semester_id = ?",
            (department, semester_id),
        ).fetchall()
    by_session: dict[int, list[HeldMark]] = {}
    for m in marks:
        by_session.setdefault(m["class_session_id"], []).append(
            HeldMark(m["student_id"], m["status"], m["method"], m["manual_reason"])
        )
    return [
        HeldClassSession(
            r["id"],
            r["course_id"],
            datetime.fromisoformat(r["opened_at"]),
            _timing_flags_of(r),
            tuple(by_session.get(r["id"], ())),
        )
        for r in rows
    ]
