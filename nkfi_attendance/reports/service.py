"""Attendance Rate and Exam Eligibility: a Semester's summary per Course, counted on the
Central PC from the Class Sessions imported from Session Files (ADR-0001).

A Student's Attendance Rate in a Course is their Present marks divided by the Course's
Class Sessions they were expected at: every one held on or after the date of their Course
Registration, both dates read on the Central PC's local clock, so a Student registered at
noon counts that morning's Class Session too. Exam Eligibility needs a rate of at least 75%.

Only Class Sessions in the master record count: imported, or typed in from paper. One still
on a laptop isn't there yet. A Void Class Session counts for no one; the summary lists it
apart, with the Paper Class Sessions and each Student's Corrections, for the HOD to see. A
Paper Duplicate counts twice until the HOD voids one of the two, so the summary names both.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction
from typing import Literal

from nkfi_attendance.class_sessions.service import Status
from nkfi_attendance.corrections import service as corrections
from nkfi_attendance.db.database import Database
from nkfi_attendance.directory import service as directory
from nkfi_attendance.directory.service import Course, Semester, Student
from nkfi_attendance.machine import service as machine
from nkfi_attendance.session_files import service as session_files
from nkfi_attendance.timetable import service as timetable

EXAM_ELIGIBILITY = Fraction(3, 4)


@dataclass(frozen=True)
class ManualMark:
    """A Present mark a Lecturer set by hand: always shown as manual in reports."""

    opened_at: datetime  # of its Class Session
    reason: str | None
    paper: bool  # typed in from a Paper Class Session's sheet


@dataclass(frozen=True)
class StudentCorrection:
    opened_at: datetime  # of its Class Session
    status_before: Status
    status: Status
    reason: str
    corrected_at: datetime
    void: bool  # its Class Session was voided since, so it counts for no one


@dataclass(frozen=True)
class VoidNote:
    id: int
    opened_at: datetime
    reason: str
    voided_at: datetime


@dataclass(frozen=True)
class PaperNote:
    id: int
    opened_at: datetime
    reason: str


@dataclass(frozen=True)
class FlaggedClassSession:
    id: int
    opened_at: datetime
    timing_flags: tuple[session_files.TimingFlag, ...]


@dataclass(frozen=True)
class PaperDuplicateNote:
    """An imported Class Session and the Paper Class Session, typed in alone, of the same
    lecture: it counts twice until the HOD voids one."""

    id: int
    opened_at: datetime
    paper_id: int
    paper_opened_at: datetime


@dataclass(frozen=True)
class StudentAttendance:
    student: Student
    registered_at: datetime
    class_sessions: int  # those counted for this Student
    present: int
    manual_marks: tuple[ManualMark, ...]
    corrections: tuple[StudentCorrection, ...]

    @property
    def attendance_rate(self) -> Fraction | None:
        """None until a Class Session counts for the Student."""
        return Fraction(self.present, self.class_sessions) if self.class_sessions else None

    @property
    def exam_eligible(self) -> bool | None:
        """None until a Class Session counts: nothing decides it yet."""
        rate = self.attendance_rate
        return None if rate is None else rate >= EXAM_ELIGIBILITY


@dataclass(frozen=True)
class CourseAttendance:
    course: Course
    class_sessions: int  # not void
    flagged: tuple[FlaggedClassSession, ...]  # for the HOD to judge
    void: tuple[VoidNote, ...]
    paper: tuple[PaperNote, ...]
    paper_duplicates: tuple[PaperDuplicateNote, ...]
    students: tuple[StudentAttendance, ...]


@dataclass(frozen=True)
class TaughtByOthers:
    """Another Department's Course, run in one of its Semesters, as the HOD of the Students
    it is taught to sees it: only their own Students' attendance (ADR-0004)."""

    department: directory.Department  # that runs it
    semester: Semester
    attendance: CourseAttendance


@dataclass(frozen=True)
class SemesterSummary:
    semester: Semester
    courses: tuple[CourseAttendance, ...]
    taught_by_others: tuple[TaughtByOthers, ...]


def semester_summary(db: Database, department: str, semester_id: int) -> SemesterSummary:
    """Each Course the Department's Semester runs, with each registered Student's Attendance
    Rate; and its own Students' on other Departments' Courses in Semesters overlapping this
    one. Raise directory.NotFound for a Semester outside the Department."""
    semester = directory.get_semester(db, department, semester_id)
    held = session_files.held_class_sessions(db, department, semester_id)
    courses = tuple(
        _course_attendance(
            db,
            run.course,
            held,
            directory.list_course_registrations(db, department, semester_id, run.course.id),
        )
        for run in directory.semester_courses(db, department, semester_id)
    )
    others = tuple(
        TaughtByOthers(
            directory.get_department(db, elsewhere.course.department),
            elsewhere.semester,
            _course_attendance(
                db,
                elsewhere.course,
                # Read on behalf of the Department that runs the Course: its master record.
                session_files.held_class_sessions(
                    db, elsewhere.course.department, elsewhere.semester.id
                ),
                list(elsewhere.registrations),
            ),
        )
        for elsewhere in directory.registered_elsewhere(db, department, semester_id)
    )
    return SemesterSummary(semester, courses, others)


def missed_lectures(
    db: Database, department: str, semester_id: int, now: datetime
) -> list[timetable.SlotOccurrence]:
    """The Semester's past Lecture Slot occurrences with no Class Session in the master
    record, by Lecturer and then by time. Each non-void Class Session holds one occurrence
    of its Course: the one under way when it opened, else the one it opened just before.
    Missed lectures count toward no one's Attendance Rate: only Class Sessions held do.
    Raise directory.NotFound for a Semester outside the Department."""
    due = timetable.occurrences_due(db, department, semester_id, now)
    held: set[int] = set()
    for session in session_files.held_class_sessions(db, department, semester_id):
        if session.void is not None:
            continue
        candidates = [
            i
            for i, o in enumerate(due)
            if o.slot.course.id == session.course_id and o.held_by(session.opened_at)
        ]
        under_way = [i for i in candidates if due[i].starts_at <= session.opened_at]
        if under_way or candidates:
            held.add((under_way or candidates)[0])
    missed = [o for i, o in enumerate(due) if i not in held]
    return sorted(
        missed,
        key=lambda o: (
            o.slot.lecturer is None,
            o.slot.lecturer.name if o.slot.lecturer else "",
            o.starts_at,
        ),
    )


def _course_attendance(
    db: Database,
    course: Course,
    held: list[session_files.HeldClassSession],
    registrations: list[directory.CourseRegistration],
) -> CourseAttendance:
    of_course = [h for h in held if h.course_id == course.id]
    sessions = [h for h in of_course if h.void is None]
    flagged = tuple(
        FlaggedClassSession(h.id, h.opened_at, h.timing_flags) for h in sessions if h.timing_flags
    )
    void = tuple(
        VoidNote(h.id, h.opened_at, h.void.reason, h.void.voided_at)
        for h in of_course
        if h.void is not None
    )
    paper = tuple(
        PaperNote(h.id, h.opened_at, h.paper.reason) for h in sessions if h.paper is not None
    )
    duplicates = tuple(
        PaperDuplicateNote(h.id, h.opened_at, d.id, d.opened_at)
        for h in sessions
        if (d := h.paper_duplicate_of) is not None
    )
    # Every Correction stays on reports, even in a Class Session voided afterwards.
    made = corrections.corrections_of(db, [s.id for s in of_course])
    students = tuple(_student_attendance(r, of_course, made) for r in registrations)
    return CourseAttendance(course, len(sessions), flagged, void, paper, duplicates, students)


def _student_attendance(
    registration: directory.CourseRegistration,
    of_course: list[session_files.HeldClassSession],
    made: list[corrections.Correction],
) -> StudentAttendance:
    """Void Class Sessions count for no one, but their Corrections still show."""
    student = registration.student
    registered_on = registration.registered_at.astimezone().date()
    expected = [
        s
        for s in of_course
        if s.opened_at.astimezone().date() >= registered_on
        # A Student who has left is expected at nothing held afterwards.
        and (student.left is None or s.opened_at < student.left.left_at)
    ]
    counted = [s for s in expected if s.void is None]
    present = 0
    manual: list[ManualMark] = []
    for session in counted:
        for mark in session.marks:
            if mark.student_id != student.id or mark.status != "present":
                continue
            present += 1
            if mark.method == "manual":
                manual.append(ManualMark(session.opened_at, mark.manual_reason, mark.on_paper))
    expected_by_id = {s.id: s for s in expected}
    corrected = tuple(
        StudentCorrection(
            expected_by_id[c.class_session_id].opened_at,
            c.status_before,
            c.status,
            c.reason,
            c.corrected_at,
            expected_by_id[c.class_session_id].void is not None,
        )
        for c in made
        if c.student.id == student.id and c.class_session_id in expected_by_id
    )
    return StudentAttendance(
        student, registration.registered_at, len(counted), present, tuple(manual), corrected
    )


# --- Verification Codes (#15) -----------------------------------------------------------------
# A Verification Code is computed from everything its Attendance Sheet says, keyed with a
# secret only this Central PC holds, so no one can make up a code for an edited sheet. Each
# code issued is kept with the sheet it names, so checking it can read that sheet from the
# record again and compare.

SheetKind = Literal["class_session", "semester_summary"]

_CODE_SECRET = "verification-codes"  # noqa: S105  (the name it is kept under)
_CODE_LETTERS = 10  # 50 bits, in Crockford's Base32: no I, L, O or U to misread
_BASE32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


class UnknownCode(Exception):
    """No Attendance Sheet of the Department was exported with this code."""


@dataclass(frozen=True)
class IssuedSheet:
    verification_code: str
    kind: SheetKind
    source_id: int
    exported_at: datetime  # the first time


def verification_code(db: Database, content: bytes) -> str:
    """The code of a sheet saying `content`: ten letters and digits, shown as XXXXX-XXXXX."""
    digest = hmac.new(machine.secret(db, _CODE_SECRET), content, hashlib.sha256).digest()
    letters = base64.b32encode(digest)[:_CODE_LETTERS].decode()
    code = letters.translate(str.maketrans(_BASE32, _CROCKFORD))
    return _dashed(code)


def _dashed(letters: str) -> str:
    return f"{letters[:5]}-{letters[5:]}"


def issue(
    db: Database, department: str, kind: SheetKind, source_id: int, content: bytes, now: datetime
) -> IssuedSheet:
    """Record an Attendance Sheet as exported: its code, and the first time it was."""
    code = verification_code(db, content)
    with db.connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO attendance_sheets"
            " (verification_code, department, kind, source_id, exported_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (code, department, kind, source_id, now.isoformat()),
        )
    return find_issued(db, department, code)


def find_issued(db: Database, department: str, code: str) -> IssuedSheet:
    """The Department's sheet exported with `code`, as an HOD typed it: any case, with or
    without its dash, an O for a 0 and an I or L for a 1. Raise UnknownCode."""
    typed = "".join(code.upper().split()).replace("-", "")
    typed = typed.translate(str.maketrans("OIL", "011"))
    if len(typed) != _CODE_LETTERS:
        raise UnknownCode
    with db.connect() as conn:
        row = conn.execute(
            "SELECT * FROM attendance_sheets WHERE verification_code = ? AND department = ?",
            (_dashed(typed), department),
        ).fetchone()
    if row is None:
        raise UnknownCode
    return IssuedSheet(
        row["verification_code"],
        row["kind"],
        row["source_id"],
        datetime.fromisoformat(row["exported_at"]),
    )
