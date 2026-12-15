"""Class Sessions on a Capture Device: open, scan, close.

A Lecturer opens a Class Session for one of their Courses running today, with their Lecturer
PIN, checked against the hash in the loaded Capture Pack. The Students registered on the
Course at that moment are the ones it expects. Each camera frame goes through the Face
Engine; once the face passes the Liveness Check (#10), the matcher looks for it among the
expected Students. A confident match marks that Student Present, once; an uncertain one
(#11) waits for the Lecturer to confirm which Student it is, or none. When recognition fails
for a Student who is there, the Lecturer sets a Manual Mark with a reason and their PIN.
Closing marks every other expected Student Absent, and a closed Class Session never changes
here again.

Every mark is written as it happens, so an open Class Session survives a restart.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from nkfi_attendance.access.service import Access
from nkfi_attendance.db.database import Database
from nkfi_attendance.devices.service import PackContents, PackCourseRun, PackStudent
from nkfi_attendance.face.engine import FaceEngine
from nkfi_attendance.face.liveness import LivenessChecks, Progress
from nkfi_attendance.face.matcher import MatchRules, match
from nkfi_attendance.timetable.service import DAYS


class NotOffered(Exception):
    """Not one of this Lecturer's Courses running today, as far as the Capture Pack knows."""


class AlreadyOpen(Exception):
    def __init__(self, course_code: str) -> None:
        self.course_code = course_code


class NotFound(Exception):
    pass


class Closed(Exception):
    pass


class NothingToConfirm(Exception):
    """No uncertain match is waiting for the Lecturer."""


@dataclass  # not frozen: Python sets an exception's __traceback__
class NotShown(Exception):
    """The Lecturer chose a Student who wasn't shown for the uncertain match."""

    name: str


class NotExpected(Exception):
    """The Class Session doesn't expect that Student."""


@dataclass
class AlreadyPresent(Exception):
    name: str


class NoPhoto(Exception):
    """The Student has no enrollment photo in the Capture Pack."""


Status = Literal["present", "absent"]


@dataclass(frozen=True)
class ExpectedStudent:
    """A Student the Class Session expects, with their Attendance Mark once they have one:
    `status` is None until they are marked."""

    id: int
    matric_number: str
    name: str
    status: Status | None
    marked_at: datetime | None
    # Present because the Lecturer confirmed an uncertain match.
    confirmed: bool = False
    # Present by a Manual Mark, for this reason.
    manual_reason: str | None = None

    @property
    def manual(self) -> bool:
        return self.manual_reason is not None


@dataclass(frozen=True)
class ClassSession:
    id: int
    semester_id: int
    semester_name: str
    course_id: int
    course_code: str
    course_title: str
    lecturer_id: int
    lecturer_name: str
    opened_at: datetime
    closed_at: datetime | None
    students: tuple[ExpectedStudent, ...]
    # Opened outside every Lecture Slot of its Course: a make-up or extra lecture.
    outside_timetable: bool = False

    @property
    def expected(self) -> int:
        return len(self.students)

    @property
    def present(self) -> int:
        return sum(1 for s in self.students if s.status == "present")


ScanResult = Literal[
    "no_face",
    "several_faces",
    "checking_liveness",
    "liveness_failed",
    "not_recognised",
    "needs_confirmation",
    "marked",
    "already_marked",
]


@dataclass(frozen=True)
class Scan:
    result: ScanResult
    student: ExpectedStudent | None
    session: ClassSession
    # Set while the Liveness Check is under way or has just failed.
    liveness: Progress | None = None
    # For needs_confirmation: the Students the face might be, closest first.
    candidates: tuple[ExpectedStudent, ...] = ()


def offered_courses(pack: PackContents, now: datetime) -> list[PackCourseRun]:
    """The Lecturer's Courses whose Semester is running today."""
    today = _local_date(now)
    return [c for c in pack.courses if c.starts_on <= today <= c.ends_on]


# A Lecturer opening a Class Session this soon before a Lecture Slot is opening that lecture.
EARLY_MINUTES = 15


def timetabled_now(run: PackCourseRun, now: datetime) -> bool:
    """Whether one of the Course's Lecture Slots is under way on this laptop's clock, or
    starts within EARLY_MINUTES."""
    local = now.astimezone()
    minute = local.hour * 60 + local.minute
    return any(
        local.weekday() < len(DAYS)  # nothing is timetabled on a Sunday
        and slot.day == DAYS[local.weekday()]
        and _minutes(slot.starts_at) - EARLY_MINUTES <= minute < _minutes(slot.ends_at)
        for slot in run.lecture_slots
    )


def _minutes(clock_time: str) -> int:
    hours, minutes = clock_time.split(":")
    return int(hours) * 60 + int(minutes)


def _local_date(now: datetime) -> date:
    """Today on this laptop's own clock (Lokoja is UTC+1): just after midnight it is
    already the next day there, though not yet in UTC."""
    return now.astimezone().date()


def open_class_session(
    db: Database,
    access: Access,
    pack: PackContents,
    semester_id: int,
    course_id: int,
    pin: str,
    now: datetime,
) -> ClassSession:
    """Raise WrongPin or LockedOut for a bad Lecturer PIN, NotOffered for a Course this
    Lecturer can't run today, AlreadyOpen while another Class Session is open."""
    access.check_lecturer_pin_on_device(pack.lecturer_pin_hash, pin, now)
    run = next(
        (
            c
            for c in offered_courses(pack, now)
            if (c.semester_id, c.course_id) == (semester_id, course_id)
        ),
        None,
    )
    if run is None:
        raise NotOffered
    with db.connect() as conn:
        open_now = _open_row(conn)
        if open_now is not None:
            raise AlreadyOpen(open_now["course_code"])
        session_id: int = conn.execute(
            "INSERT INTO class_sessions (semester_id, semester_name, course_id, course_code,"
            " course_title, lecturer_id, lecturer_name, opened_at, outside_timetable)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
            (
                run.semester_id,
                run.semester_name,
                run.course_id,
                run.code,
                run.title,
                pack.lecturer.id,
                pack.lecturer.name,
                now.isoformat(),
                bool(run.lecture_slots) and not timetabled_now(run, now),
            ),
        ).fetchone()["id"]
        conn.executemany(
            "INSERT INTO expected_students (class_session_id, student_id) VALUES (?, ?)",
            [(session_id, s) for s in run.student_ids],
        )
    return get_class_session(db, pack, session_id)


def open_class_session_now(db: Database, pack: PackContents) -> ClassSession | None:
    """The Class Session open on this Capture Device, if any."""
    with db.connect() as conn:
        row = _open_row(conn)
    return None if row is None else get_class_session(db, pack, row["id"])


def get_class_session(db: Database, pack: PackContents, session_id: int) -> ClassSession:
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM class_sessions WHERE id = ?", (session_id,)).fetchone()
        if row is None:
            raise NotFound
        marks = conn.execute(
            "SELECT e.student_id, m.status, m.marked_at, m.confirmed, m.manual_reason"
            " FROM expected_students e"
            " LEFT JOIN attendance_marks m USING (class_session_id, student_id)"
            " WHERE e.class_session_id = ?",
            (session_id,),
        ).fetchall()
    return ClassSession(
        row["id"],
        row["semester_id"],
        row["semester_name"],
        row["course_id"],
        row["course_code"],
        row["course_title"],
        row["lecturer_id"],
        row["lecturer_name"],
        datetime.fromisoformat(row["opened_at"]),
        datetime.fromisoformat(row["closed_at"]) if row["closed_at"] else None,
        tuple(
            sorted((_expected(m, pack.students.get(m["student_id"])) for m in marks), key=_order)
        ),
        bool(row["outside_timetable"]),
    )


def scan(
    db: Database,
    pack: PackContents,
    engine: FaceEngine,
    rules: MatchRules,
    liveness: LivenessChecks,
    session_id: int,
    frame: bytes,
    now: datetime,
) -> Scan:
    """Follow one camera frame through the Liveness Check, and once it passes, look for an
    expected Student and mark them Present if found."""
    session = get_class_session(db, pack, session_id)
    if session.closed_at is not None:
        raise Closed
    face = engine.observe(frame)
    if not face.found:
        # The check carries on: a turned head can drop out of a frame or two.
        return Scan("no_face", None, session)
    if face.faces > 1:
        liveness.forget(session_id)
        return Scan("several_faces", None, session)
    progress = liveness.observe(session_id, face, now)
    if progress.failure:
        return Scan("liveness_failed", None, session, progress)
    if not progress.passed:
        return Scan("checking_liveness", None, session, progress)
    candidates = {
        s.id: [(v.model_version, v.vector) for v in student.vectors]
        for s in session.students
        if (student := pack.students.get(s.id))
    }
    found = match(face, candidates, rules)
    if found.band == "unknown":
        return Scan("not_recognised", None, session)
    if found.band == "confident":
        return _mark_present(db, pack, session_id, found.candidates[0].student_id, now)
    ids = [c.student_id for c in found.candidates]
    with db.connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO uncertain_matches VALUES (?, ?, ?)",
            (session_id, json.dumps(ids), now.isoformat()),
        )
    shown = tuple(s for i in ids for s in session.students if s.id == i)
    return Scan("needs_confirmation", None, session, candidates=shown)


def confirm(
    db: Database, pack: PackContents, session_id: int, student_id: int, now: datetime
) -> Scan:
    """The Lecturer says the uncertain match is `student_id`, one of the Students shown."""
    session = _open(db, pack, session_id)
    with db.connect() as conn:
        row = conn.execute(
            "SELECT student_ids FROM uncertain_matches WHERE class_session_id = ?", (session_id,)
        ).fetchone()
        if row is None:
            raise NothingToConfirm
        if student_id not in json.loads(row["student_ids"]):
            raise NotShown(_name(session, student_id))
        conn.execute("DELETE FROM uncertain_matches WHERE class_session_id = ?", (session_id,))
    return _mark_present(db, pack, session_id, student_id, now, confirmed=True)


def reject(db: Database, pack: PackContents, session_id: int) -> None:
    """The Lecturer says the uncertain match is none of the Students shown."""
    _open(db, pack, session_id)
    with db.connect() as conn:
        conn.execute("DELETE FROM uncertain_matches WHERE class_session_id = ?", (session_id,))


def manual_mark(
    db: Database,
    access: Access,
    pack: PackContents,
    session_id: int,
    student_id: int,
    reason: str,
    pin: str,
    now: datetime,
) -> ClassSession:
    """Mark an expected Student Present by hand, with the Lecturer's reason and PIN."""
    session = _open(db, pack, session_id)
    access.check_lecturer_pin_on_device(pack.lecturer_pin_hash, pin, now)
    student = next((s for s in session.students if s.id == student_id), None)
    if student is None:
        raise NotExpected
    if student.status == "present":
        raise AlreadyPresent(student.name)
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO attendance_marks"
            " (class_session_id, student_id, status, marked_at, manual_reason)"
            " VALUES (?, ?, 'present', ?, ?)",
            (session_id, student_id, now.isoformat(), reason),
        )
    return get_class_session(db, pack, session_id)


def face_photo(db: Database, pack: PackContents, session_id: int, student_id: int) -> bytes:
    """The enrollment photo of a Student the Class Session expects, for the Lecturer to
    compare faces."""
    session = get_class_session(db, pack, session_id)
    if not any(s.id == student_id for s in session.students):
        raise NotExpected
    student = pack.students.get(student_id)
    if student is None or student.photo is None:
        raise NoPhoto
    return student.photo


def _open(db: Database, pack: PackContents, session_id: int) -> ClassSession:
    session = get_class_session(db, pack, session_id)
    if session.closed_at is not None:
        raise Closed
    return session


def _name(session: ClassSession, student_id: int) -> str:
    return next((s.name for s in session.students if s.id == student_id), "That Student")


def _mark_present(
    db: Database,
    pack: PackContents,
    session_id: int,
    student_id: int,
    now: datetime,
    confirmed: bool = False,
) -> Scan:
    with db.connect() as conn:
        added = conn.execute(
            "INSERT OR IGNORE INTO attendance_marks"
            " (class_session_id, student_id, status, marked_at, confirmed)"
            " VALUES (?, ?, 'present', ?, ?)",
            (session_id, student_id, now.isoformat(), confirmed),
        ).rowcount
    session = get_class_session(db, pack, session_id)
    student = next(s for s in session.students if s.id == student_id)
    return Scan("marked" if added else "already_marked", student, session)


def close(db: Database, pack: PackContents, session_id: int, now: datetime) -> ClassSession:
    """Mark every expected Student not yet marked Absent, and close the Class Session."""
    with db.connect() as conn:
        row = conn.execute(
            "SELECT closed_at FROM class_sessions WHERE id = ?", (session_id,)
        ).fetchone()
        if row is None:
            raise NotFound
        if row["closed_at"] is not None:
            raise Closed
        conn.execute(
            "INSERT INTO attendance_marks (class_session_id, student_id, status, marked_at)"
            " SELECT class_session_id, student_id, 'absent', ? FROM expected_students"
            " WHERE class_session_id = ? AND student_id NOT IN"
            " (SELECT student_id FROM attendance_marks WHERE class_session_id = ?)",
            (now.isoformat(), session_id, session_id),
        )
        conn.execute(
            "UPDATE class_sessions SET closed_at = ? WHERE id = ?", (now.isoformat(), session_id)
        )
        conn.execute("DELETE FROM uncertain_matches WHERE class_session_id = ?", (session_id,))
    return get_class_session(db, pack, session_id)


def _open_row(conn: sqlite3.Connection) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM class_sessions WHERE closed_at IS NULL").fetchone()


def _expected(row: sqlite3.Row, student: PackStudent | None) -> ExpectedStudent:
    return ExpectedStudent(
        row["student_id"],
        student.matric_number if student else "",
        student.name if student else "A Student no longer in the Capture Pack",
        row["status"],
        datetime.fromisoformat(row["marked_at"]) if row["marked_at"] else None,
        bool(row["confirmed"]),
        row["manual_reason"],
    )


def _order(student: ExpectedStudent) -> tuple[str, int]:
    return (student.matric_number, student.id)
