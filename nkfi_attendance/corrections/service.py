"""How an HOD fixes the master record on the Central PC once the Session Files are in.

A Correction changes one Attendance Mark of a Class Session, with a reason. The mark then
holds its new status, and the Correction joins a history nothing changes or removes: the
database itself refuses to.

A Void Class Session was opened by mistake. It stays in the record, with the reason, but
counts toward no one's Attendance Rate, and takes no more changes.

A Paper Class Session was taken on a paper sheet because the Capture Device failed. The HOD
types the sheet in, either alone, when the laptop's marks are lost, or on top of the Class
Session the laptop did hand over, keeping the marks already scanned. Every Present mark the
sheet adds is a Manual Mark, with the reason the device failed.

The Class Sessions and their marks belong to session_files; this module decides what may
change and keeps the Corrections.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime

from nkfi_attendance.class_sessions.service import Status
from nkfi_attendance.db.database import Database
from nkfi_attendance.directory import service as directory
from nkfi_attendance.directory.service import NotFound, Student
from nkfi_attendance.session_files import service as session_files
from nkfi_attendance.timetable import service as timetable

__all__ = ["NotFound"]


class IsVoid(Exception):
    """A Void Class Session takes no Corrections and no paper sheet."""


class AlreadyVoid(Exception):
    pass


class AlreadyOnPaper(Exception):
    """Its paper sheet has already been typed in."""


@dataclass
class AlreadyHeld(Exception):
    """The mark already has the status the Correction asks for."""

    status: Status


class TimesOutOfOrder(Exception):
    """A Class Session closes after it opens."""


class NotHappenedYet(Exception):
    """A paper sheet records a lecture already held, by the Central PC's clock."""


@dataclass
class NotRegistered(Exception):
    """The paper sheet names a Student not registered on the Course."""

    student_ids: tuple[int, ...]


class NoLecturer(Exception):
    """The Course has no Lecturer in the Semester, so no one ran its Class Session."""


@dataclass(frozen=True)
class Correction:
    id: int
    class_session_id: int
    student: Student
    status_before: Status
    status: Status
    reason: str
    corrected_at: datetime


def correct(
    db: Database,
    department: str,
    session_id: int,
    student_id: int,
    status: Status,
    reason: str,
    now: datetime,
) -> Correction:
    """Change a Student's mark in the Department's Class Session, keeping the Correction.
    Raise NotFound (no such Class Session, or no mark for the Student in it),
    IsVoid or AlreadyHeld. In a Class Session typed in from paper alone, a mark corrected
    to Present is a Manual Mark with the Correction's reason: no laptop made it."""
    with db.connect() as conn:
        state = session_files.held_state(conn, department, session_id)
        if state.void:
            raise IsVoid
        before = session_files.mark_status(conn, session_id, student_id)
        if before == status:
            raise AlreadyHeld(status)
        if state.paper_only and status == "present":
            session_files.mark_by_hand(conn, session_id, student_id, reason, now)
        else:
            session_files.set_mark_status(conn, session_id, student_id, status)
        correction_id: int = conn.execute(
            "INSERT INTO corrections (class_session_id, student_id, status_before, status,"
            " reason, corrected_at) VALUES (?, ?, ?, ?, ?, ?) RETURNING id",
            (session_id, student_id, before, status, reason, now.isoformat()),
        ).fetchone()["id"]
    return Correction(
        correction_id,
        session_id,
        directory.get_student(db, student_id),
        before,
        status,
        reason,
        now,
    )


def corrections_of(db: Database, session_ids: list[int]) -> list[Correction]:
    """The Corrections made to these Class Sessions, oldest first. Scoping them is the
    caller's job."""
    if not session_ids:
        return []
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM corrections WHERE class_session_id IN"
            " (SELECT value FROM json_each(?)) ORDER BY id",
            (json.dumps(session_ids),),
        ).fetchall()
    students: dict[int, Student] = {}
    found: list[Correction] = []
    for r in rows:
        student_id: int = r["student_id"]
        if student_id not in students:
            students[student_id] = directory.get_student(db, student_id)
        found.append(
            Correction(
                r["id"],
                r["class_session_id"],
                students[student_id],
                r["status_before"],
                r["status"],
                r["reason"],
                datetime.fromisoformat(r["corrected_at"]),
            )
        )
    return found


@dataclass(frozen=True)
class HeldWithCorrections:
    """A Class Session in the master record, with its names and Corrections."""

    class_session: session_files.ImportedClassSession
    corrections: tuple[Correction, ...]


def get_held(db: Database, department: str, session_id: int) -> HeldWithCorrections:
    """Raise NotFound for a Class Session outside the Department."""
    session = session_files.get_imported(db, department, session_id)
    return HeldWithCorrections(session, tuple(corrections_of(db, [session_id])))


@dataclass(frozen=True)
class HeldSummary:
    """One line of a Semester's Class Sessions, for the HOD to find the one to fix."""

    held: session_files.HeldClassSession
    course: directory.Course
    present: int
    expected: int
    corrections: int


def list_held(db: Database, department: str, semester_id: int) -> list[HeldSummary]:
    """The Department's Class Sessions in the Semester, newest first, void ones too. Raise
    NotFound for a Semester outside the Department."""
    directory.get_semester(db, department, semester_id)
    held = session_files.held_class_sessions(db, department, semester_id)
    courses = {c.id: c for c in directory.list_courses(db, department)}
    counts: dict[int, int] = {}
    for c in corrections_of(db, [h.id for h in held]):
        counts[c.class_session_id] = counts.get(c.class_session_id, 0) + 1
    return [
        HeldSummary(
            h,
            courses[h.course_id],
            sum(1 for m in h.marks if m.status == "present"),
            len(h.marks),
            counts.get(h.id, 0),
        )
        for h in reversed(held)
    ]


def void(db: Database, department: str, session_id: int, reason: str, now: datetime) -> None:
    """Raise NotFound or AlreadyVoid."""
    with db.connect() as conn:
        if session_files.held_state(conn, department, session_id).void:
            raise AlreadyVoid
        session_files.set_void(conn, session_id, reason, now)


def finish_on_paper(
    db: Database,
    department: str,
    session_id: int,
    present: frozenset[int],
    reason: str,
    now: datetime,
) -> None:
    """Type in the paper sheet of a Class Session the laptop handed over part-way: each
    Student the sheet shows Present who isn't already becomes a Manual Mark, and the marks
    already scanned stay. Raise NotFound, IsVoid, AlreadyOnPaper or
    NotRegistered (a Student the Class Session didn't expect)."""
    with db.connect() as conn:
        state = session_files.held_state(conn, department, session_id)
        if state.void:
            raise IsVoid
        if state.paper:
            raise AlreadyOnPaper
        statuses: dict[int, Status] = {}
        unknown: list[int] = []
        for student_id in sorted(present):
            try:
                statuses[student_id] = session_files.mark_status(conn, session_id, student_id)
            except NotFound:
                unknown.append(student_id)
        if unknown:
            raise NotRegistered(tuple(unknown))
        for student_id, status in statuses.items():
            if status == "absent":
                session_files.mark_on_paper(conn, session_id, student_id, reason, now)
        session_files.set_paper(conn, session_id, reason, now)


def enter_paper(
    db: Database,
    department: str,
    semester_id: int,
    course_id: int,
    opened_at: datetime,
    closed_at: datetime,
    present: frozenset[int],
    reason: str,
    now: datetime,
) -> int:
    """Type in a Paper Class Session whose laptop marks are lost: every Student registered
    on the Course gets a mark, Present (a Manual Mark) if the sheet shows them, else
    Absent. Its Lecturer is the Course's in the Semester. Raise NotFound (the Semester
    doesn't run the Course), TimesOutOfOrder, NotHappenedYet, NotRegistered or NoLecturer.
    """
    opened_at, closed_at = opened_at.astimezone(UTC), closed_at.astimezone(UTC)
    if closed_at <= opened_at:
        raise TimesOutOfOrder
    if closed_at > now:
        raise NotHappenedYet
    registered = {
        r.student.id
        for r in directory.list_course_registrations(db, department, semester_id, course_id)
    }
    unknown = tuple(sorted(present - registered))
    if unknown:
        raise NotRegistered(unknown)
    run = next(
        r
        for r in directory.semester_courses(db, department, semester_id)
        if r.course.id == course_id
    )
    if run.lecturer is None:
        raise NoLecturer
    slots = [s.times for s in timetable.course_slots(db, semester_id, course_id)]
    paper = session_files.PaperClassSession(
        semester_id,
        course_id,
        run.lecturer.id,
        opened_at,
        closed_at,
        bool(slots) and not timetable.timetabled_at(slots, opened_at),
        present,
        frozenset(registered - present),
        reason,
    )
    with db.connect() as conn:
        return session_files.insert_paper(conn, department, paper, now)
