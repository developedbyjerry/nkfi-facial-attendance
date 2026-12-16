"""Directory: the Departments, Semesters, Courses, Lecturers and Students attendance is about,
and the Course Registrations that say which Students each Course expects.

Every function takes the logged-in HOD's Department and touches only its records; anything
else raises NotFound, as if it did not exist. A Course is taught to the Students of the
Departments it names: its own by default, but any Department can teach other Departments'
Students, such as Computer Science's ICT 101 for Welding/Fabrication. General Studies has no
Students of its own, teaches every Department's, and sees them all.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Literal

from nkfi_attendance.db.database import Database

DEPARTMENTS = [
    ("CS", "Computer Science"),
    ("EE", "Electrical/Electronic"),
    ("WF", "Welding/Fabrication"),
    ("AUT", "Automobile"),
    ("GNS", "General Studies"),
]

GENERAL_STUDIES = "GNS"
STUDENT_DEPARTMENTS = tuple(code for code, _ in DEPARTMENTS if code != GENERAL_STUDIES)

Level = Literal["ND I", "ND II"]
LeftReason = Literal["graduated", "withdrawn", "expelled"]


class UnknownDepartment(Exception):
    pass


class Duplicate(Exception):
    """Something with the same identifying name or number already exists."""


class NotFound(Exception):
    """No such record in the HOD's own Department."""


class NoOwnStudents(Exception):
    """General Studies teaches other Departments' Students and has none of its own."""


class HasLeft(Exception):
    """The Student has left NKFI: nothing new can be done for them."""

    def __init__(self, student: Student) -> None:
        assert student.left is not None  # noqa: S101 - raised only for Students who have left
        self.student = student
        # Who, and how they left, for the HOD: "Ngozi Eze (ND/CS/24/001) has left NKFI
        # (graduated)".
        self.who = f"{student.name} ({student.matric_number}) has left NKFI ({student.left.reason})"


def check_still_here(student: Student) -> None:
    """Raise HasLeft for a Student who has left NKFI."""
    if student.left:
        raise HasLeft(student)


def sees_every_department(department: str) -> bool:
    """Whether this Department's HOD works with every Department's Students."""
    return department == GENERAL_STUDIES


# --- Departments -----------------------------------------------------------------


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


# --- Semesters -------------------------------------------------------------------


@dataclass(frozen=True)
class Semester:
    id: int
    name: str
    starts_on: date
    ends_on: date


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
    return Semester(_new_id(cur), name, starts_on, ends_on)


def get_semester(db: Database, department: str, semester_id: int) -> Semester:
    """One of the Department's Semesters. Raise NotFound for any other."""
    with db.connect() as conn:
        row = conn.execute(
            "SELECT * FROM semesters WHERE id = ? AND department = ?", (semester_id, department)
        ).fetchone()
    if row is None:
        raise NotFound
    return _semester(row)


def _semester(row: sqlite3.Row) -> Semester:
    return Semester(
        row["id"],
        row["name"],
        date.fromisoformat(row["starts_on"]),
        date.fromisoformat(row["ends_on"]),
    )


def list_semesters(db: Database, department: str) -> list[Semester]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM semesters WHERE department = ? ORDER BY starts_on DESC", (department,)
        ).fetchall()
    return [_semester(r) for r in rows]


# --- Courses ---------------------------------------------------------------------


@dataclass(frozen=True)
class Course:
    id: int
    department: str
    code: str
    title: str
    level: Level
    # The Departments whose Students it is taught to, in DEPARTMENTS order
    # (read through the courses_with_taught_to view).
    taught_to: tuple[str, ...]


def _in_order(departments: Iterable[str]) -> tuple[str, ...]:
    chosen = set(departments)
    return tuple(code for code in STUDENT_DEPARTMENTS if code in chosen)


def _course(row: sqlite3.Row) -> Course:
    taught_to = _in_order((row["taught_to"] or "").split(","))
    return Course(row["id"], row["department"], row["code"], row["title"], row["level"], taught_to)


def default_taught_to(department: str) -> tuple[str, ...]:
    """Who a new Course is taught to unless the HOD says otherwise."""
    return STUDENT_DEPARTMENTS if department == GENERAL_STUDIES else (department,)


def create_course(
    db: Database,
    department: str,
    code: str,
    title: str,
    level: Level,
    taught_to: Iterable[str] | None = None,
) -> Course:
    """`taught_to` names Departments with Students; unknown codes raise UnknownDepartment."""
    departments = (
        _students_of(taught_to) if taught_to is not None else default_taught_to(department)
    )
    with db.connect() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO courses (department, code, title, level) VALUES (?, ?, ?, ?)",
                (department, code, title, level),
            )
        except sqlite3.IntegrityError:
            raise Duplicate from None
        _set_taught_to(conn, _new_id(cur), departments)
    return Course(_new_id(cur), department, code, title, level, departments)


def change_taught_to(
    db: Database, department: str, course_id: int, taught_to: Iterable[str]
) -> Course:
    """Teach one of the Department's Courses to other Departments' Students. Course
    Registrations already made stay."""
    departments = _students_of(taught_to)
    with db.connect() as conn:
        _check_course(conn, department, course_id)
        conn.execute("DELETE FROM course_taught_to WHERE course_id = ?", (course_id,))
        _set_taught_to(conn, course_id, departments)
        row = conn.execute(
            "SELECT * FROM courses_with_taught_to WHERE id = ?", (course_id,)
        ).fetchone()
    return _course(row)


def _students_of(taught_to: Iterable[str]) -> tuple[str, ...]:
    """The Departments named, in order, if each has Students; otherwise UnknownDepartment."""
    named = list(taught_to)
    if not named or set(named) - set(STUDENT_DEPARTMENTS):
        raise UnknownDepartment(",".join(named))
    return _in_order(named)


def _set_taught_to(conn: sqlite3.Connection, course_id: int, departments: Iterable[str]) -> None:
    conn.executemany(
        "INSERT INTO course_taught_to (course_id, department) VALUES (?, ?)",
        [(course_id, d) for d in departments],
    )


def list_courses(db: Database, department: str) -> list[Course]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM courses_with_taught_to WHERE department = ? ORDER BY code",
            (department,),
        ).fetchall()
    return [_course(r) for r in rows]


# --- Lecturers -------------------------------------------------------------------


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
    return Lecturer(_new_id(cur), name)


def own_lecturer(db: Database, department: str, lecturer_id: int) -> Lecturer:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT id, name FROM lecturers WHERE id = ? AND department = ?",
            (lecturer_id, department),
        ).fetchone()
    if row is None:
        raise NotFound
    return Lecturer(row["id"], row["name"])


def list_lecturers(db: Database, department: str) -> list[Lecturer]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT id, name FROM lecturers WHERE department = ? ORDER BY name", (department,)
        ).fetchall()
    return [Lecturer(r["id"], r["name"]) for r in rows]


# --- The Courses a Semester runs ---------------------------------------------------


@dataclass(frozen=True)
class SemesterCourse:
    """A Course the Semester runs: its one Lecturer, and how many Students it expects."""

    course: Course
    lecturer: Lecturer | None
    registered: int


def _check_own(conn: sqlite3.Connection, sql: str, record_id: int, department: str) -> None:
    if conn.execute(sql, (record_id, department)).fetchone() is None:
        raise NotFound


def check_semester(conn: sqlite3.Connection, department: str, semester_id: int) -> None:
    _check_own(
        conn, "SELECT 1 FROM semesters WHERE id = ? AND department = ?", semester_id, department
    )


def _check_course(conn: sqlite3.Connection, department: str, course_id: int) -> None:
    _check_own(conn, "SELECT 1 FROM courses WHERE id = ? AND department = ?", course_id, department)


def check_semester_course(
    conn: sqlite3.Connection, department: str, semester_id: int, course_id: int
) -> None:
    """Raise NotFound unless the HOD's Semester runs the HOD's Course."""
    check_semester(conn, department, semester_id)
    runs = conn.execute(
        "SELECT 1 FROM semester_courses WHERE semester_id = ? AND course_id = ?",
        (semester_id, course_id),
    ).fetchone()
    if runs is None:
        raise NotFound


def add_course_to_semester(db: Database, department: str, semester_id: int, course_id: int) -> None:
    """The Semester runs this Course. Adding it again changes nothing."""
    with db.connect() as conn:
        check_semester(conn, department, semester_id)
        _check_course(conn, department, course_id)
        conn.execute(
            "INSERT OR IGNORE INTO semester_courses (semester_id, course_id) VALUES (?, ?)",
            (semester_id, course_id),
        )


def semester_courses(db: Database, department: str, semester_id: int) -> list[SemesterCourse]:
    with db.connect() as conn:
        check_semester(conn, department, semester_id)
        rows = conn.execute(
            """
            SELECT c.*, l.id AS lecturer_id, l.name AS lecturer_name,
                   (SELECT COUNT(*) FROM course_registrations r
                     WHERE r.semester_id = sc.semester_id AND r.course_id = c.id) AS registered
              FROM semester_courses sc
              JOIN courses_with_taught_to c ON c.id = sc.course_id
              LEFT JOIN lecturers l ON l.id = sc.lecturer_id
             WHERE sc.semester_id = ?
             ORDER BY c.code
            """,
            (semester_id,),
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
        check_semester_course(conn, department, semester_id, course_id)
        _check_own(
            conn,
            "SELECT 1 FROM lecturers WHERE id = ? AND department = ?",
            lecturer_id,
            department,
        )
        # The Timetable builds on the directory, so it is imported here, not at the top.
        from nkfi_attendance.timetable import service as timetable

        timetable.check_lecturer_free(conn, semester_id, course_id, lecturer_id)
        conn.execute(
            "UPDATE semester_courses SET lecturer_id = ? WHERE semester_id = ? AND course_id = ?",
            (lecturer_id, semester_id, course_id),
        )


@dataclass(frozen=True)
class CourseRun:
    """A Course a Semester runs, and its Lecturer once chosen."""

    course: Course
    lecturer: Lecturer | None


def course_runs(
    conn: sqlite3.Connection, runs: Iterable[tuple[int, int]]
) -> dict[tuple[int, int], CourseRun]:
    """Each (Semester, Course) pair's Course and Lecturer, for modules building on Semesters."""
    rows = conn.execute(
        """
        SELECT sc.semester_id, c.*, l.id AS lecturer_id, l.name AS lecturer_name
          FROM semester_courses sc
          JOIN courses_with_taught_to c ON c.id = sc.course_id
          LEFT JOIN lecturers l ON l.id = sc.lecturer_id
         WHERE (sc.semester_id, sc.course_id) IN
               (SELECT json_extract(value, '$[0]'), json_extract(value, '$[1]') FROM json_each(?))
        """,
        (json.dumps(list(runs)),),
    ).fetchall()
    return {
        (r["semester_id"], r["id"]): CourseRun(
            _course(r),
            Lecturer(r["lecturer_id"], r["lecturer_name"]) if r["lecturer_id"] else None,
        )
        for r in rows
    }


def overlapping_semesters(conn: sqlite3.Connection, semester_id: int) -> list[int]:
    """Every Semester, of any Department, whose dates overlap this one's, itself included."""
    rows = conn.execute(
        "SELECT s.id FROM semesters s JOIN semesters this ON this.id = ?"
        " WHERE s.starts_on <= this.ends_on AND this.starts_on <= s.ends_on",
        (semester_id,),
    ).fetchall()
    return [r["id"] for r in rows]


@dataclass(frozen=True)
class TaughtCourse:
    """A Course a Lecturer teaches in a Semester, with the Students registered on it."""

    semester: Semester
    course: Course
    students: tuple[Student, ...]


def courses_taught_by(
    db: Database, department: str, lecturer_id: int, running_on_or_after: date
) -> list[TaughtCourse]:
    """The Lecturer's Courses in Semesters that haven't ended by `running_on_or_after`,
    earliest Semester first. Registered Students may come from any Department (GNS); those
    who have left are left out."""
    with db.connect() as conn:
        _check_own(
            conn,
            "SELECT 1 FROM lecturers WHERE id = ? AND department = ?",
            lecturer_id,
            department,
        )
        rows = conn.execute(
            """
            SELECT s.id AS semester_id, s.name AS semester_name, s.starts_on, s.ends_on, c.*
              FROM semester_courses sc
              JOIN semesters s ON s.id = sc.semester_id
              JOIN courses_with_taught_to c ON c.id = sc.course_id
             WHERE sc.lecturer_id = ? AND s.department = ? AND s.ends_on >= ?
             ORDER BY s.starts_on, c.code
            """,
            (lecturer_id, department, running_on_or_after.isoformat()),
        ).fetchall()
        taught = []
        for r in rows:
            students = conn.execute(
                """
                SELECT st.* FROM course_registrations cr
                  JOIN students st ON st.id = cr.student_id
                 WHERE cr.semester_id = ? AND cr.course_id = ? AND st.left_at IS NULL
                 ORDER BY st.matric_number
                """,
                (r["semester_id"], r["id"]),
            ).fetchall()
            semester = Semester(
                r["semester_id"],
                r["semester_name"],
                date.fromisoformat(r["starts_on"]),
                date.fromisoformat(r["ends_on"]),
            )
            taught.append(TaughtCourse(semester, _course(r), tuple(map(_student, students))))
    return taught


# --- Students --------------------------------------------------------------------


@dataclass(frozen=True)
class Departure:
    """How and when a Student left NKFI."""

    reason: LeftReason
    left_at: datetime


@dataclass(frozen=True)
class Student:
    id: int
    matric_number: str
    name: str
    department: str
    level: Level
    # Set once they have left. They stay on record, under their Matric Number, for the
    # attendance history; their face data is gone.
    left: Departure | None = None


def _student(row: sqlite3.Row) -> Student:
    left = (
        Departure(row["left_reason"], datetime.fromisoformat(row["left_at"]))
        if row["left_at"]
        else None
    )
    return Student(
        row["id"], row["matric_number"], row["name"], row["department"], row["level"], left
    )


def create_student(
    db: Database, department: str, matric_number: str, name: str, level: Level
) -> Student:
    if sees_every_department(department):
        raise NoOwnStudents
    with db.connect() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO students (matric_number, name, department, level) VALUES (?, ?, ?, ?)",
                (matric_number, name, department, level),
            )
        except sqlite3.IntegrityError:
            raise Duplicate from None
    return Student(_new_id(cur), matric_number, name, department, level)


def list_students(db: Database, department: str) -> list[Student]:
    """The HOD's own Students; for General Studies, every Department's, to register."""
    with db.connect() as conn:
        if sees_every_department(department):
            rows = conn.execute("SELECT * FROM students ORDER BY matric_number").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM students WHERE department = ? ORDER BY matric_number",
                (department,),
            ).fetchall()
    return [_student(r) for r in rows]


def get_student(db: Database, student_id: int) -> Student:
    """Any Department's Student, for naming them; scoping is the caller's job."""
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
    if row is None:
        raise NotFound
    return _student(row)


def own_student(db: Database, department: str, student_id: int) -> Student:
    """One of the Department's own Students. General Studies has none."""
    student = get_student(db, student_id)
    if student.department != department:
        raise NotFound
    return student


def visible_student(db: Database, department: str, student_id: int) -> Student:
    """A Student the Department's HOD can see: their own, or anyone for General Studies."""
    student = get_student(db, student_id)
    if not sees_every_department(department) and student.department != department:
        raise NotFound
    return student


def record_departure(
    db: Database, department: str, student_id: int, reason: LeftReason, now: datetime
) -> Student:
    """One of the Department's Students has left NKFI. Their face data and Enrollment Photo
    are deleted; their record, Course Registrations and Attendance Marks stay, so reports
    still show them by Matric Number. Raise NotFound for any other Student, HasLeft if they
    have left already."""
    with db.connect() as conn:
        # Overwrite the deleted face data in the database file's pages rather than just
        # free them. The rollback journal of this one transaction is deleted, not wiped.
        conn.execute("PRAGMA secure_delete = ON")
        row = conn.execute(
            "SELECT * FROM students WHERE id = ? AND department = ?", (student_id, department)
        ).fetchone()
        if row is None:
            raise NotFound
        student = _student(row)
        check_still_here(student)
        conn.execute(
            "UPDATE students SET left_at = ?, left_reason = ? WHERE id = ?",
            (now.isoformat(), reason, student_id),
        )
        # Face Enrollment builds on the directory, so it is imported here, not at the top.
        from nkfi_attendance.enrollment import service as enrollment

        enrollment.delete_face_data(conn, student_id)
    return replace(student, left=Departure(reason, now))


class NotPromotable(Exception):
    """Some of the Students chosen for Promotion aren't in ND I."""

    def __init__(self, students: Iterable[Student]) -> None:
        self.students = tuple(students)


def promote(db: Database, department: str, student_ids: Iterable[int]) -> int:
    """Promotion: move these ND I Students of the Department to ND II, all or none. The
    Students left out, such as those repeating ND I, stay where they are. Face Enrollment is
    untouched. Raise NotFound if any isn't the Department's own, NotPromotable if any isn't
    in ND I, HasLeft if any has left NKFI. Returns how many were promoted."""
    wanted = sorted(set(student_ids))
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM students WHERE department = ?"
            " AND id IN (SELECT value FROM json_each(?)) ORDER BY matric_number",
            (department, json.dumps(wanted)),
        ).fetchall()
        if len(rows) != len(wanted):
            raise NotFound
        chosen = [_student(r) for r in rows]
        for student in chosen:
            check_still_here(student)
        stuck = [s for s in chosen if s.level != "ND I"]
        if stuck:
            raise NotPromotable(stuck)
        conn.execute(
            "UPDATE students SET level = 'ND II' WHERE id IN (SELECT value FROM json_each(?))",
            (json.dumps(wanted),),
        )
    return len(wanted)


def _check_registrable(conn: sqlite3.Connection, course_id: int, student_id: int) -> None:
    """A Student from one of the Departments the Course is taught to, still at NKFI."""
    row = conn.execute(
        """
        SELECT s.* FROM students s
          JOIN course_taught_to a ON a.department = s.department AND a.course_id = ?
         WHERE s.id = ?
        """,
        (course_id, student_id),
    ).fetchone()
    if row is None:
        raise NotFound
    if row["left_at"]:
        raise HasLeft(_student(row))


def registrable_students(
    db: Database, department: str, semester_id: int, course_id: int
) -> list[Student]:
    """Every Student the Course can register, from the Departments it is taught to, who
    hasn't left NKFI."""
    with db.connect() as conn:
        check_semester_course(conn, department, semester_id, course_id)
        rows = conn.execute(
            """
            SELECT s.* FROM students s
              JOIN course_taught_to a ON a.department = s.department AND a.course_id = ?
             WHERE s.left_at IS NULL
             ORDER BY s.matric_number
            """,
            (course_id,),
        ).fetchall()
    return [_student(r) for r in rows]


# --- Course Registrations ------------------------------------------------------------


@dataclass(frozen=True)
class CourseRegistration:
    student: Student
    registered_at: datetime


def list_course_registrations(
    db: Database, department: str, semester_id: int, course_id: int
) -> list[CourseRegistration]:
    with db.connect() as conn:
        check_semester_course(conn, department, semester_id, course_id)
        rows = conn.execute(
            """
            SELECT s.*, r.registered_at FROM course_registrations r
              JOIN students s ON s.id = r.student_id
             WHERE r.semester_id = ? AND r.course_id = ?
             ORDER BY s.matric_number
            """,
            (semester_id, course_id),
        ).fetchall()
    return [
        CourseRegistration(_student(r), datetime.fromisoformat(r["registered_at"])) for r in rows
    ]


@dataclass(frozen=True)
class RegisteredElsewhere:
    """A Course another Department runs in one of its Semesters, with the registrations of
    this Department's own Students on it: all this Department sees of it (ADR-0004)."""

    semester: Semester
    course: Course
    registrations: tuple[CourseRegistration, ...]


def registered_elsewhere(
    db: Database, department: str, semester_id: int
) -> list[RegisteredElsewhere]:
    """Other Departments' Courses, run in Semesters overlapping this Department's one, on
    which its own Students are registered."""
    with db.connect() as conn:
        check_semester(conn, department, semester_id)
        rows = conn.execute(
            """
            SELECT r.course_id, r.registered_at, s.*, sem.id AS semester_id,
                   sem.name AS semester_name, sem.starts_on, sem.ends_on
              FROM course_registrations r
              JOIN students s ON s.id = r.student_id
              JOIN semesters sem ON sem.id = r.semester_id
              JOIN semesters this ON this.id = ?
             WHERE s.department = ? AND sem.department <> this.department
               AND sem.starts_on <= this.ends_on AND this.starts_on <= sem.ends_on
             ORDER BY s.matric_number
            """,
            (semester_id, department),
        ).fetchall()
        runs = course_runs(conn, {(r["semester_id"], r["course_id"]) for r in rows})
    semesters = {
        r["semester_id"]: Semester(
            r["semester_id"],
            r["semester_name"],
            date.fromisoformat(r["starts_on"]),
            date.fromisoformat(r["ends_on"]),
        )
        for r in rows
    }
    found: dict[tuple[int, int], list[CourseRegistration]] = {}
    for r in rows:
        found.setdefault((r["semester_id"], r["course_id"]), []).append(
            CourseRegistration(_student(r), datetime.fromisoformat(r["registered_at"]))
        )
    return sorted(
        (
            RegisteredElsewhere(semesters[s], runs[(s, c)].course, tuple(registrations))
            for (s, c), registrations in found.items()
        ),
        key=lambda e: (e.course.code, e.semester.starts_on),
    )


def prefill_course_registrations(
    db: Database, department: str, semester_id: int, course_id: int, now: datetime
) -> int:
    """Register every Student at the Course's Level from the Departments it is taught to,
    except those who have left NKFI.
    Returns how many were added; Students already registered keep their registration date."""
    with db.connect() as conn:
        check_semester_course(conn, department, semester_id, course_id)
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO course_registrations
                   (semester_id, course_id, student_id, registered_at)
            SELECT :semester, c.id, s.id, :now
              FROM courses c
              JOIN course_taught_to a ON a.course_id = c.id
              JOIN students s ON s.level = c.level AND s.department = a.department
             WHERE c.id = :course AND s.left_at IS NULL
            """,
            {"semester": semester_id, "course": course_id, "now": now.isoformat()},
        )
    return cur.rowcount


def add_course_registration(
    db: Database,
    department: str,
    semester_id: int,
    course_id: int,
    student_id: int,
    now: datetime,
) -> None:
    """Register one Student, such as a Carryover Student. Registering twice changes nothing.
    Raise HasLeft for a Student who has left NKFI."""
    with db.connect() as conn:
        check_semester_course(conn, department, semester_id, course_id)
        _check_registrable(conn, course_id, student_id)
        conn.execute(
            "INSERT OR IGNORE INTO course_registrations VALUES (?, ?, ?, ?)",
            (semester_id, course_id, student_id, now.isoformat()),
        )


def remove_course_registration(
    db: Database, department: str, semester_id: int, course_id: int, student_id: int
) -> None:
    """Registering the Student again later starts a new registration date."""
    with db.connect() as conn:
        check_semester_course(conn, department, semester_id, course_id)
        conn.execute(
            "DELETE FROM course_registrations"
            " WHERE semester_id = ? AND course_id = ? AND student_id = ?",
            (semester_id, course_id, student_id),
        )


def _new_id(cur: sqlite3.Cursor) -> int:
    assert cur.lastrowid is not None  # noqa: S101 - set by every INSERT into a rowid table
    return cur.lastrowid
