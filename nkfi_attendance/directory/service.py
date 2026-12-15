"""Directory: who and what attendance is about.

Departments now; Semesters, Courses, Lecturers, Course Registrations and Students
arrive with #6 and #7.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime

from nkfi_attendance.db.database import Database

DEPARTMENTS = [
    ("CS", "Computer Science"),
    ("EE", "Electrical/Electronic"),
    ("WF", "Welding/Fabrication"),
    ("AUT", "Automobile"),
    ("GNS", "General Studies"),
]


GENERAL_STUDIES = "GNS"


class UnknownDepartment(Exception):
    pass


class NoOwnStudents(Exception):
    """General Studies teaches other Departments' Students and has none of its own."""


@dataclass(frozen=True)
class Department:
    code: str
    name: str
    has_pin: bool


def create_departments(conn: sqlite3.Connection) -> None:
    conn.executemany("INSERT INTO departments (code, name) VALUES (?, ?)", DEPARTMENTS)


def list_departments(db: Database) -> list[Department]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT code, name, pin_hash FROM departments ORDER BY rowid"
        ).fetchall()
    return [Department(r["code"], r["name"], r["pin_hash"] is not None) for r in rows]


def get_department(db: Database, code: str) -> Department:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT code, name, pin_hash FROM departments WHERE code = ?", (code,)
        ).fetchone()
    if row is None:
        raise UnknownDepartment(code)
    return Department(row["code"], row["name"], row["pin_hash"] is not None)


# --- Semesters -----------------------------------------------------------------


class Duplicate(Exception):
    """Something with the same identifying name or number already exists."""


class NotFound(Exception):
    """No such record in the HOD's own Department."""


@dataclass(frozen=True)
class Semester:
    id: int
    name: str
    starts_on: date
    ends_on: date


def _semester(row: sqlite3.Row) -> Semester:
    return Semester(
        row["id"],
        row["name"],
        date.fromisoformat(row["starts_on"]),
        date.fromisoformat(row["ends_on"]),
    )


def create_semester(
    db: Database, department: str, name: str, starts_on: date, ends_on: date
) -> Semester:
    with db.connect() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO semesters (department, name, starts_on, ends_on) VALUES (?, ?, ?, ?)",
                (department, name, starts_on.isoformat(), ends_on.isoformat()),
            )
        except sqlite3.IntegrityError:
            raise Duplicate from None
    return Semester(_last_id(cur), name, starts_on, ends_on)


def list_semesters(db: Database, department: str) -> list[Semester]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM semesters WHERE department = ? ORDER BY starts_on DESC", (department,)
        ).fetchall()
    return [_semester(r) for r in rows]


# --- Courses -------------------------------------------------------------------

LEVELS = ("ND I", "ND II")


@dataclass(frozen=True)
class Course:
    id: int
    department: str
    code: str
    title: str
    level: str


def _course(row: sqlite3.Row) -> Course:
    return Course(row["id"], row["department"], row["code"], row["title"], row["level"])


def create_course(db: Database, department: str, code: str, title: str, level: str) -> Course:
    with db.connect() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO courses (department, code, title, level) VALUES (?, ?, ?, ?)",
                (department, code, title, level),
            )
        except sqlite3.IntegrityError:
            raise Duplicate from None
    return Course(_last_id(cur), department, code, title, level)


def list_courses(db: Database, department: str) -> list[Course]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM courses WHERE department = ? ORDER BY code", (department,)
        ).fetchall()
    return [_course(r) for r in rows]


# --- Lecturers -----------------------------------------------------------------


@dataclass(frozen=True)
class Lecturer:
    id: int
    name: str


def create_lecturer(db: Database, department: str, name: str, pin_hash: str) -> Lecturer:
    """`pin_hash` comes from Access: the Directory never sees a Lecturer PIN."""
    with db.connect() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO lecturers (department, name, pin_hash) VALUES (?, ?, ?)",
                (department, name, pin_hash),
            )
        except sqlite3.IntegrityError:
            raise Duplicate from None
    return Lecturer(_last_id(cur), name)


def list_lecturers(db: Database, department: str) -> list[Lecturer]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT id, name FROM lecturers WHERE department = ? ORDER BY name", (department,)
        ).fetchall()
    return [Lecturer(r["id"], r["name"]) for r in rows]


# --- A Semester's Courses and their Lecturers --------------------------------------


@dataclass(frozen=True)
class SemesterCourse:
    course: Course
    lecturer: Lecturer | None
    registered: int  # how many Students have a Course Registration


def _own(conn: sqlite3.Connection, table: str, record_id: int, department: str) -> None:
    """Raise NotFound unless the record belongs to `department`."""
    queries = {
        "semesters": "SELECT 1 FROM semesters WHERE id = ? AND department = ?",
        "courses": "SELECT 1 FROM courses WHERE id = ? AND department = ?",
        "lecturers": "SELECT 1 FROM lecturers WHERE id = ? AND department = ?",
        "students": "SELECT 1 FROM students WHERE id = ? AND department = ?",
    }
    if conn.execute(queries[table], (record_id, department)).fetchone() is None:
        raise NotFound(table)


def semester_courses(db: Database, department: str, semester_id: int) -> list[SemesterCourse]:
    """Every Course of the Department, with its Lecturer and registrations this Semester."""
    with db.connect() as conn:
        _own(conn, "semesters", semester_id, department)
        rows = conn.execute(
            """
            SELECT c.*, l.id AS lecturer_id, l.name AS lecturer_name,
                   (SELECT COUNT(*) FROM course_registrations r
                     WHERE r.semester_id = :semester AND r.course_id = c.id) AS registered
              FROM courses c
              LEFT JOIN course_lecturers cl ON cl.course_id = c.id AND cl.semester_id = :semester
              LEFT JOIN lecturers l ON l.id = cl.lecturer_id
             WHERE c.department = :department
             ORDER BY c.code
            """,
            {"semester": semester_id, "department": department},
        ).fetchall()
    return [
        SemesterCourse(
            _course(r),
            Lecturer(r["lecturer_id"], r["lecturer_name"]) if r["lecturer_id"] else None,
            r["registered"],
        )
        for r in rows
    ]


def assign_lecturer(
    db: Database, department: str, semester_id: int, course_id: int, lecturer_id: int
) -> None:
    """Make `lecturer_id` the Course's one Lecturer for the Semester, replacing any other."""
    with db.connect() as conn:
        _own(conn, "semesters", semester_id, department)
        _own(conn, "courses", course_id, department)
        _own(conn, "lecturers", lecturer_id, department)
        conn.execute(
            """
            INSERT INTO course_lecturers (semester_id, course_id, lecturer_id) VALUES (?, ?, ?)
            ON CONFLICT (semester_id, course_id) DO UPDATE SET lecturer_id = excluded.lecturer_id
            """,
            (semester_id, course_id, lecturer_id),
        )


# --- Students --------------------------------------------------------------------


@dataclass(frozen=True)
class Student:
    id: int
    matric_number: str
    name: str
    department: str
    level: str


def _student(row: sqlite3.Row) -> Student:
    return Student(row["id"], row["matric_number"], row["name"], row["department"], row["level"])


def create_student(
    db: Database, department: str, matric_number: str, name: str, level: str
) -> Student:
    if department == GENERAL_STUDIES:
        raise NoOwnStudents
    with db.connect() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO students (matric_number, name, department, level) VALUES (?, ?, ?, ?)",
                (matric_number, name, department, level),
            )
        except sqlite3.IntegrityError:
            raise Duplicate from None
    return Student(_last_id(cur), matric_number, name, department, level)


def list_students(db: Database, department: str) -> list[Student]:
    """The HOD's own Students. General Studies sees every Department's Students,
    because it registers them onto its Courses."""
    with db.connect() as conn:
        if department == GENERAL_STUDIES:
            rows = conn.execute("SELECT * FROM students ORDER BY matric_number").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM students WHERE department = ? ORDER BY matric_number",
                (department,),
            ).fetchall()
    return [_student(r) for r in rows]


# --- Course Registrations ------------------------------------------------------------


@dataclass(frozen=True)
class Registration:
    student: Student
    registered_at: datetime


def _check_offering(
    conn: sqlite3.Connection, department: str, semester_id: int, course_id: int
) -> None:
    _own(conn, "semesters", semester_id, department)
    _own(conn, "courses", course_id, department)


def _can_register(conn: sqlite3.Connection, department: str, student_id: int) -> None:
    """A Department registers its own Students; General Studies registers anyone's."""
    if department == GENERAL_STUDIES:
        if conn.execute("SELECT 1 FROM students WHERE id = ?", (student_id,)).fetchone() is None:
            raise NotFound("students")
    else:
        _own(conn, "students", student_id, department)


def list_registrations(
    db: Database, department: str, semester_id: int, course_id: int
) -> list[Registration]:
    with db.connect() as conn:
        _check_offering(conn, department, semester_id, course_id)
        rows = conn.execute(
            """
            SELECT s.*, r.registered_at FROM course_registrations r
              JOIN students s ON s.id = r.student_id
             WHERE r.semester_id = ? AND r.course_id = ?
             ORDER BY s.matric_number
            """,
            (semester_id, course_id),
        ).fetchall()
    return [Registration(_student(r), datetime.fromisoformat(r["registered_at"])) for r in rows]


def prefill_registrations(
    db: Database, department: str, semester_id: int, course_id: int, now: datetime
) -> int:
    """Register every Student at the Course's Level: the Course's own Department's Students,
    or every Department's for a General Studies Course. Returns how many were added;
    existing registrations keep their date."""
    with db.connect() as conn:
        _check_offering(conn, department, semester_id, course_id)
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO course_registrations
                   (semester_id, course_id, student_id, registered_at)
            SELECT :semester, c.id, s.id, :now
              FROM courses c
              JOIN students s ON s.level = c.level
                             AND (c.department = :gns OR s.department = c.department)
             WHERE c.id = :course
            """,
            {
                "semester": semester_id,
                "course": course_id,
                "now": now.isoformat(),
                "gns": GENERAL_STUDIES,
            },
        )
    return cur.rowcount


def register(
    db: Database,
    department: str,
    semester_id: int,
    course_id: int,
    student_id: int,
    now: datetime,
) -> None:
    """Register one Student, such as a carryover. Registering twice changes nothing."""
    with db.connect() as conn:
        _check_offering(conn, department, semester_id, course_id)
        _can_register(conn, department, student_id)
        conn.execute(
            "INSERT OR IGNORE INTO course_registrations VALUES (?, ?, ?, ?)",
            (semester_id, course_id, student_id, now.isoformat()),
        )


def unregister(
    db: Database, department: str, semester_id: int, course_id: int, student_id: int
) -> None:
    with db.connect() as conn:
        _check_offering(conn, department, semester_id, course_id)
        conn.execute(
            "DELETE FROM course_registrations"
            " WHERE semester_id = ? AND course_id = ? AND student_id = ?",
            (semester_id, course_id, student_id),
        )


def _last_id(cur: sqlite3.Cursor) -> int:
    assert cur.lastrowid is not None  # noqa: S101 - set by every INSERT into a rowid table
    return cur.lastrowid
