"""The Timetable: the weekly Lecture Slots of the Courses a Department's Semester runs.

A Lecture Slot is a day and local wall-clock times, such as Monday 08:00 to 10:00. A Course
can have several a week. Two slots of one Course never overlap, and a Lecturer is never
timetabled in two places at once, in any of the Department's Semesters that overlap in
dates. Slots meeting end to start, 10:00 then 10:00, don't overlap.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Literal

from nkfi_attendance.db.database import Database
from nkfi_attendance.directory import service as directory
from nkfi_attendance.directory.service import Lecturer, NotFound

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday")
Day = Literal["monday", "tuesday", "wednesday", "thursday", "friday", "saturday"]


@dataclass  # not frozen: Python sets an exception's __traceback__
class CourseClash(Exception):
    """The Course already has a lecture at that time."""

    course_code: str
    day: Day
    starts_at: str
    ends_at: str


@dataclass
class LecturerClash(Exception):
    """The Course's Lecturer already teaches another Course at that time."""

    lecturer_name: str
    course_code: str
    day: Day
    starts_at: str
    ends_at: str


@dataclass(frozen=True)
class SlotCourse:
    id: int
    code: str
    title: str


@dataclass(frozen=True)
class LectureSlot:
    id: int
    course: SlotCourse
    lecturer: Lecturer | None
    day: Day
    starts_at: str  # HH:MM
    ends_at: str


_SELECT = """
    SELECT ls.id, ls.day, ls.starts_at, ls.ends_at, ls.semester_id,
           c.id AS course_id, c.code, c.title, l.id AS lecturer_id, l.name AS lecturer_name
      FROM lecture_slots ls
      JOIN courses c ON c.id = ls.course_id
      JOIN semester_courses sc ON sc.semester_id = ls.semester_id AND sc.course_id = ls.course_id
      LEFT JOIN lecturers l ON l.id = sc.lecturer_id
"""


def _slot(row: sqlite3.Row) -> LectureSlot:
    lecturer = Lecturer(row["lecturer_id"], row["lecturer_name"]) if row["lecturer_id"] else None
    return LectureSlot(
        row["id"],
        SlotCourse(row["course_id"], row["code"], row["title"]),
        lecturer,
        DAYS[row["day"]],
        row["starts_at"],
        row["ends_at"],
    )


def timetable(db: Database, department: str, semester_id: int) -> list[LectureSlot]:
    """The Semester's week, in order of day and start time."""
    with db.connect() as conn:
        directory.check_semester(conn, department, semester_id)
        rows = conn.execute(
            _SELECT + " WHERE ls.semester_id = ? ORDER BY ls.day, ls.starts_at, c.code",
            (semester_id,),
        ).fetchall()
    return [_slot(r) for r in rows]


def course_slots(db: Database, semester_id: int, course_id: int) -> list[LectureSlot]:
    """One Course's Lecture Slots in a Semester, for its Lecturer's Capture Pack."""
    with db.connect() as conn:
        rows = conn.execute(
            _SELECT
            + " WHERE ls.semester_id = ? AND ls.course_id = ? ORDER BY ls.day, ls.starts_at",
            (semester_id, course_id),
        ).fetchall()
    return [_slot(r) for r in rows]


def add_lecture_slot(
    db: Database,
    department: str,
    semester_id: int,
    course_id: int,
    day: Day,
    starts_at: str,
    ends_at: str,
) -> LectureSlot:
    with db.connect() as conn:
        directory.check_semester_course(conn, department, semester_id, course_id)
        _check_clashes(conn, semester_id, course_id, None, DAYS.index(day), starts_at, ends_at)
        cur = conn.execute(
            "INSERT INTO lecture_slots (semester_id, course_id, day, starts_at, ends_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (semester_id, course_id, DAYS.index(day), starts_at, ends_at),
        )
        return _get(conn, cur.lastrowid or 0)


def move_lecture_slot(
    db: Database,
    department: str,
    semester_id: int,
    slot_id: int,
    day: Day,
    starts_at: str,
    ends_at: str,
) -> LectureSlot:
    with db.connect() as conn:
        course_id = _own_slot(conn, department, semester_id, slot_id)
        _check_clashes(conn, semester_id, course_id, slot_id, DAYS.index(day), starts_at, ends_at)
        conn.execute(
            "UPDATE lecture_slots SET day = ?, starts_at = ?, ends_at = ? WHERE id = ?",
            (DAYS.index(day), starts_at, ends_at, slot_id),
        )
        return _get(conn, slot_id)


def remove_lecture_slot(db: Database, department: str, semester_id: int, slot_id: int) -> None:
    with db.connect() as conn:
        _own_slot(conn, department, semester_id, slot_id)
        conn.execute("DELETE FROM lecture_slots WHERE id = ?", (slot_id,))


def _own_slot(conn: sqlite3.Connection, department: str, semester_id: int, slot_id: int) -> int:
    """The slot's Course, if the slot is in the HOD's Semester; otherwise NotFound."""
    directory.check_semester(conn, department, semester_id)
    row = conn.execute(
        "SELECT course_id FROM lecture_slots WHERE id = ? AND semester_id = ?",
        (slot_id, semester_id),
    ).fetchone()
    if row is None:
        raise NotFound
    return row["course_id"]


def _get(conn: sqlite3.Connection, slot_id: int) -> LectureSlot:
    return _slot(conn.execute(_SELECT + " WHERE ls.id = ?", (slot_id,)).fetchone())


def _check_clashes(
    conn: sqlite3.Connection,
    semester_id: int,
    course_id: int,
    moving: int | None,
    day: int,
    starts_at: str,
    ends_at: str,
) -> None:
    overlapping = "ls.day = :day AND ls.starts_at < :ends AND :starts < ls.ends_at"
    params = {
        "semester": semester_id,
        "course": course_id,
        "moving": moving,
        "day": day,
        "starts": starts_at,
        "ends": ends_at,
    }
    same_course = conn.execute(
        _SELECT + f" WHERE ls.semester_id = :semester AND ls.course_id = :course"
        f" AND ls.id IS NOT :moving AND {overlapping}",
        params,
    ).fetchone()
    if same_course:
        slot = _slot(same_course)
        raise CourseClash(slot.course.code, slot.day, slot.starts_at, slot.ends_at)
    # The same Lecturer, in any Semester whose dates overlap this one's.
    same_lecturer = conn.execute(
        _SELECT
        + f"""
          JOIN semesters s ON s.id = ls.semester_id
          JOIN semesters this ON this.id = :semester
          JOIN semester_courses mine ON mine.semester_id = :semester AND mine.course_id = :course
         WHERE sc.lecturer_id = mine.lecturer_id
           AND s.starts_on <= this.ends_on AND this.starts_on <= s.ends_on
           AND ls.id IS NOT :moving AND {overlapping}
        """,
        params,
    ).fetchone()
    if same_lecturer:
        slot = _slot(same_lecturer)
        assert slot.lecturer is not None  # noqa: S101 - matched on the Lecturer
        raise LecturerClash(
            slot.lecturer.name, slot.course.code, slot.day, slot.starts_at, slot.ends_at
        )
