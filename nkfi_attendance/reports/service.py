"""Attendance Rate and Exam Eligibility: a Semester's summary per Course, counted on the
Central PC from the Class Sessions imported from Session Files (ADR-0001).

A Student's Attendance Rate in a Course is their Present marks divided by the Course's
Class Sessions they were expected at: every one held on or after the date of their Course
Registration, both dates read on the Central PC's local clock, so a Student registered at
noon counts that morning's Class Session too. Exam Eligibility needs a rate of at least 75%.

Only imported Class Sessions count: one still on a laptop isn't in the master record yet.
Void Class Sessions (#14) are to drop out in session_files.held_class_sessions.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction

from nkfi_attendance.db.database import Database
from nkfi_attendance.directory import service as directory
from nkfi_attendance.directory.service import Course, Semester, Student
from nkfi_attendance.session_files import service as session_files

EXAM_ELIGIBILITY = Fraction(3, 4)


@dataclass(frozen=True)
class ManualMark:
    """A Present mark a Lecturer set by hand: always shown as manual in reports."""

    opened_at: datetime  # of its Class Session
    reason: str | None


@dataclass(frozen=True)
class FlaggedClassSession:
    id: int
    opened_at: datetime
    timing_flags: tuple[session_files.TimingFlag, ...]


@dataclass(frozen=True)
class StudentAttendance:
    student: Student
    registered_at: datetime
    class_sessions: int  # those counted for this Student
    present: int
    manual_marks: tuple[ManualMark, ...]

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
    class_sessions: int
    flagged: tuple[FlaggedClassSession, ...]  # for the HOD to judge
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


def _course_attendance(
    course: Course,
    held: list[session_files.HeldClassSession],
    registrations: list[directory.CourseRegistration],
) -> CourseAttendance:
    sessions = [h for h in held if h.course_id == course.id]
    flagged = tuple(
        FlaggedClassSession(h.id, h.opened_at, h.timing_flags) for h in sessions if h.timing_flags
    )
    students = tuple(_student_attendance(r, sessions) for r in registrations)
    return CourseAttendance(course, len(sessions), flagged, students)


def _student_attendance(
    registration: directory.CourseRegistration, sessions: list[session_files.HeldClassSession]
) -> StudentAttendance:
    student = registration.student
    registered_on = registration.registered_at.astimezone().date()
    counted = [s for s in sessions if s.opened_at.astimezone().date() >= registered_on]
    present = 0
    manual: list[ManualMark] = []
    for session in counted:
        for mark in session.marks:
            if mark.student_id != student.id or mark.status != "present":
                continue
            present += 1
            if mark.method == "manual":
                manual.append(ManualMark(session.opened_at, mark.manual_reason))
    return StudentAttendance(
        student, registration.registered_at, len(counted), present, tuple(manual)
    )
