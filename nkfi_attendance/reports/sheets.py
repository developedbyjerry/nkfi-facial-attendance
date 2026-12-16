"""What an Attendance Sheet says (#15): a Held Class Session, or a Semester's summary, as
text read from the master record. The Excel and PDF writers lay out the same Sheet, and its
Verification Code is computed from this text, so a sheet and its code always agree.

Times are shown on the Central PC's local clock, as everywhere else on its screens.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction

from nkfi_attendance.class_sessions.service import Status
from nkfi_attendance.corrections import service as corrections
from nkfi_attendance.db.database import Database
from nkfi_attendance.directory import service as directory
from nkfi_attendance.reports import service as reports
from nkfi_attendance.reports.service import SheetKind
from nkfi_attendance.session_files.service import ImportedMark, TimingFlag


@dataclass(frozen=True)
class Table:
    heading: str
    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]  # "" for an empty cell


@dataclass(frozen=True)
class Sheet:
    kind: SheetKind
    subject_id: int  # the Held Class Session's id, or the Semester's
    title: str
    details: tuple[tuple[str, str], ...]  # label, value
    tables: tuple[Table, ...]
    file_name: str  # without its extension

    def content(self) -> bytes:
        """Everything the sheet says, in one fixed order: what its Verification Code is
        computed from."""
        return json.dumps(
            {
                "kind": self.kind,
                "subject_id": self.subject_id,
                "title": self.title,
                "details": self.details,
                "tables": [[t.heading, t.columns, t.rows] for t in self.tables],
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode()


STATUS_NAMES: dict[Status, str] = {"present": "Present", "absent": "Absent"}
TIMING_FLAG_NAMES: dict[TimingFlag, str] = {
    "clock_went_back": "Clock went back",
    "dated_after_import": "Dated after import",
}


def day(at: datetime) -> str:
    return at.astimezone().strftime("%a %d %b %Y")


def time_of_day(at: datetime) -> str:
    return at.astimezone().strftime("%H:%M")


def course_name(course: directory.Course) -> str:
    return f"{course.code}: {course.title}"


def class_session_sheet(db: Database, department: str, session_id: int) -> Sheet:
    """Raise directory.NotFound for a Class Session outside the Department."""
    found = corrections.get_held(db, department, session_id)
    session = found.class_session
    details = [
        ("Department", directory.get_department(db, department).name),
        ("Course", course_name(session.course)),
        ("Semester", session.semester.name),
        ("Lecturer", session.lecturer.name),
        ("Date", day(session.opened_at)),
        ("Time", f"{time_of_day(session.opened_at)} to {time_of_day(session.closed_at)}"),
        (
            "Taken on",
            "Paper sheet" if session.capture_device is None else session.capture_device.name,
        ),
        ("Present", f"{session.present} of {session.expected}"),
    ]
    if session.void is not None:
        details.append(("Void Class Session", session.void.reason))
    if session.paper is not None:
        details.append(("Paper Class Session", session.paper.reason))
    if session.outside_timetable:
        details.append(("Outside the Timetable", "Yes"))
    if session.timing_flags:
        details.append(
            ("Timing Flags", "; ".join(TIMING_FLAG_NAMES[f] for f in session.timing_flags))
        )
    rows = tuple(
        (
            m.student.matric_number,
            m.student.name,
            STATUS_NAMES[m.status],
            _how_marked(m),
            "; ".join(
                _correction_text(c) for c in found.corrections if c.student.id == m.student.id
            ),
        )
        for m in session.marks
    )
    marks = Table(
        "Attendance Marks",
        ("Matric Number", "Name", "Status", "How marked", "Corrections"),
        rows,
    )
    return Sheet(
        "class_session",
        session.id,
        "Class Session attendance",
        tuple(details),
        (marks,),
        f"{session.course.code} {session.opened_at.astimezone():%Y-%m-%d %H%M} attendance",
    )


def _how_marked(mark: ImportedMark) -> str:
    if mark.status == "absent":
        return ""
    if mark.method == "manual":
        source = "Manual Mark from the paper sheet" if mark.on_paper else "Manual Mark"
        return f"{source}: {mark.manual_reason}" if mark.manual_reason else source
    if mark.method == "confirmed":
        return "Confirmed by the Lecturer"
    return "Recognised"


def _correction_text(c: corrections.Correction) -> str:
    return (
        f"{STATUS_NAMES[c.status_before]} to {STATUS_NAMES[c.status]} on {day(c.corrected_at)}:"
        f" {c.reason}"
    )


def semester_sheet(db: Database, department: str, semester_id: int) -> Sheet:
    """Raise directory.NotFound for a Semester outside the Department."""
    found = reports.semester_summary(db, department, semester_id)
    details = (
        ("Department", directory.get_department(db, department).name),
        ("Semester", found.semester.name),
        ("Exam Eligibility", "An Attendance Rate of at least 75%"),
    )
    tables: list[Table] = []
    for course in found.courses:
        tables.extend(_course_tables(course_name(course.course), course))
    for other in found.taught_by_others:
        heading = (
            f"{course_name(other.attendance.course)}, taught by {other.department.name}"
            f" ({other.semester.name})"
        )
        tables.extend(_course_tables(heading, other.attendance))
    return Sheet(
        "semester_summary",
        found.semester.id,
        "Semester attendance summary",
        details,
        tuple(tables),
        f"{found.semester.name} attendance summary",
    )


def _course_tables(heading: str, course: reports.CourseAttendance) -> list[Table]:
    held = (
        "1 Class Session"
        if course.class_sessions == 1
        else f"{course.class_sessions} Class Sessions"
    )
    students = Table(
        f"{heading}: {held}",
        (
            "Matric Number",
            "Name",
            "Department",
            "Present",
            "Class Sessions",
            "Attendance Rate",
            "Exam Eligibility",
        ),
        tuple(
            (
                s.student.matric_number,
                s.student.name,
                s.student.department,
                str(s.present),
                str(s.class_sessions),
                _rate(s.attendance_rate),
                _eligibility(s.exam_eligible),
            )
            for s in course.students
        ),
    )
    notes = _notes(course)
    if not notes:
        return [students]
    return [students, Table(f"{heading}: to note", ("Class Session", "Student", "Note"), notes)]


def _rate(rate: Fraction | None) -> str:
    """Rounded down, so a rate just short of 75% never shows as 75%."""
    return "" if rate is None else f"{int(rate * 100)}%"


def _eligibility(eligible: bool | None) -> str:
    if eligible is None:
        return "Not decided yet"
    return "Eligible" if eligible else "Not eligible"


def _notes(course: reports.CourseAttendance) -> tuple[tuple[str, ...], ...]:
    """Void, Paper and flagged Class Sessions, Manual Marks and Corrections, by date."""
    notes: list[tuple[datetime, str, str]] = []
    for v in course.void:
        notes.append((v.opened_at, "", f"Void Class Session: {v.reason}"))
    for p in course.paper:
        notes.append((p.opened_at, "", f"Paper Class Session: {p.reason}"))
    for f in course.flagged:
        flags = "; ".join(TIMING_FLAG_NAMES[flag] for flag in f.timing_flags)
        notes.append((f.opened_at, "", f"Timing Flags: {flags}"))
    for s in course.students:
        who = f"{s.student.matric_number} {s.student.name}"
        for m in s.manual_marks:
            source = "Manual Mark from the paper sheet" if m.paper else "Manual Mark"
            notes.append((m.opened_at, who, f"{source}: {m.reason}" if m.reason else source))
        for c in s.corrections:
            since = " (Class Session voided since)" if c.void else ""
            text = (
                f"Corrected {STATUS_NAMES[c.status_before]} to {STATUS_NAMES[c.status]} on"
                f" {day(c.corrected_at)}: {c.reason}{since}"
            )
            notes.append((c.opened_at, who, text))
    notes.sort(key=lambda n: n[0])
    return tuple((f"{day(at)} {time_of_day(at)}", who, text) for at, who, text in notes)


def sheet_of(db: Database, department: str, kind: SheetKind, subject_id: int) -> Sheet:
    if kind == "class_session":
        return class_session_sheet(db, department, subject_id)
    return semester_sheet(db, department, subject_id)


@dataclass(frozen=True)
class Checked:
    """A Verification Code checked against the record: the sheet as the record has it now,
    and whether that is still what the sheet with this code said."""

    issued: reports.IssuedSheet
    sheet: Sheet
    matches: bool


def check(db: Database, department: str, code: str) -> Checked:
    """Raise reports.UnknownCode for a code no sheet of the Department was exported with."""
    issued = reports.find_issued(db, department, code)
    now = sheet_of(db, department, issued.kind, issued.subject_id)
    matches = reports.verification_code(db, now.content()) == issued.verification_code
    return Checked(issued, now, matches)
