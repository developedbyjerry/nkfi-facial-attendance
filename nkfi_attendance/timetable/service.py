"""The Timetable: the weekly Lecture Slots of the Courses a Department's Semester runs.

A Lecture Slot is a day and local wall-clock times, such as Monday 08:00 to 10:00. A Course
can have several a week. Two slots of one Course never overlap, and a Lecturer is never
timetabled in two places at once, in any of the Semesters that overlap in dates. Slots
meeting end to start, 10:00 then 10:00, don't overlap.

This module keeps only the slots. Which Course a slot is for, and who teaches it, it asks
the directory.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal, Protocol

from nkfi_attendance.db.database import Database
from nkfi_attendance.directory import service as directory
from nkfi_attendance.directory.service import Lecturer, NotFound

__all__ = ["NotFound"]

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday")
Day = Literal["monday", "tuesday", "wednesday", "thursday", "friday", "saturday"]


@dataclass(frozen=True)
class SlotTimes:
    """When a Lecture Slot falls each week: a day, and HH:MM times on the local clock."""

    day: Day
    starts_at: str
    ends_at: str


class Timed(Protocol):
    """Anything that falls weekly like a Lecture Slot, such as one carried in a Capture Pack."""

    @property
    def day(self) -> str: ...
    @property
    def starts_at(self) -> str: ...
    @property
    def ends_at(self) -> str: ...


# A Class Session opened this soon before a Lecture Slot is opening that lecture.
EARLY_MINUTES = 15


def timetabled_at(slots: Iterable[Timed], at: datetime) -> bool:
    """Whether one of the slots is under way at `at` on the local clock, or starts within
    EARLY_MINUTES. A Class Session opened at no such time is Outside the Timetable, unless
    its Course has no slots at all."""
    local = at.astimezone()
    minute = local.hour * 60 + local.minute
    return any(
        local.weekday() < len(DAYS)  # nothing is timetabled on a Sunday
        and slot.day == DAYS[local.weekday()]
        and _minutes(slot.starts_at) - EARLY_MINUTES <= minute < _minutes(slot.ends_at)
        for slot in slots
    )


def _minutes(clock_time: str) -> int:
    hours, minutes = clock_time.split(":")
    return int(hours) * 60 + int(minutes)


@dataclass  # not frozen: Python sets an exception's __traceback__
class CourseClash(Exception):
    """The Course already has a Lecture Slot at that time."""

    course_code: str
    times: SlotTimes


@dataclass
class LecturerClash(Exception):
    """The Lecturer already teaches another Course at that time."""

    lecturer_name: str
    course_code: str
    times: SlotTimes


@dataclass
class LecturerBusy(Exception):
    """Assigning the Lecturer would put them in two places at once: they teach `course_code`
    at `times`, when `assigning_code` has a Lecture Slot."""

    lecturer_name: str
    course_code: str
    times: SlotTimes
    assigning_code: str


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
    times: SlotTimes
    # When the slot took its day and times; None for slots entered before this was kept.
    timetabled_since: datetime | None = None


def timetable(db: Database, department: str, semester_id: int) -> list[LectureSlot]:
    """The Semester's week, in order of day and start time."""
    with db.connect() as conn:
        directory.check_semester(conn, department, semester_id)
        slots = _slots(conn, "semester_id = ?", (semester_id,))
    return sorted(slots, key=lambda s: (DAYS.index(s.times.day), s.times.starts_at, s.course.code))


def course_slots(db: Database, semester_id: int, course_id: int) -> list[LectureSlot]:
    """One Course's Lecture Slots in a Semester, for its Lecturer's Capture Pack."""
    with db.connect() as conn:
        return _slots(conn, "semester_id = ? AND course_id = ?", (semester_id, course_id))


def add_lecture_slot(
    db: Database,
    department: str,
    semester_id: int,
    course_id: int,
    times: SlotTimes,
    now: datetime,
) -> LectureSlot:
    with db.connect() as conn:
        directory.check_semester_course(conn, department, semester_id, course_id)
        _check_clashes(conn, semester_id, course_id, times, ignoring_slot_id=None)
        cur = conn.execute(
            "INSERT INTO lecture_slots"
            " (semester_id, course_id, day, starts_at, ends_at, timetabled_since)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                semester_id,
                course_id,
                DAYS.index(times.day),
                times.starts_at,
                times.ends_at,
                now.isoformat(),
            ),
        )
        return _slots(conn, "id = ?", (cur.lastrowid,))[0]


def move_lecture_slot(
    db: Database,
    department: str,
    semester_id: int,
    slot_id: int,
    times: SlotTimes,
    now: datetime,
) -> LectureSlot:
    """A slot moved to another day or time counts missed lectures afresh, from now: the
    weeks before were at another time. Saved unchanged, it keeps its count."""
    with db.connect() as conn:
        course_id = _own_slot(conn, department, semester_id, slot_id)
        _check_clashes(conn, semester_id, course_id, times, ignoring_slot_id=slot_id)
        if _slots(conn, "id = ?", (slot_id,))[0].times != times:
            conn.execute(
                "UPDATE lecture_slots SET day = ?, starts_at = ?, ends_at = ?,"
                " timetabled_since = ? WHERE id = ?",
                (DAYS.index(times.day), times.starts_at, times.ends_at, now.isoformat(), slot_id),
            )
        return _slots(conn, "id = ?", (slot_id,))[0]


def remove_lecture_slot(db: Database, department: str, semester_id: int, slot_id: int) -> None:
    with db.connect() as conn:
        _own_slot(conn, department, semester_id, slot_id)
        conn.execute("DELETE FROM lecture_slots WHERE id = ?", (slot_id,))


@dataclass(frozen=True)
class SlotOccurrence:
    """One week's sitting of a Lecture Slot: its date's start and end on the local clock."""

    slot: LectureSlot
    starts_at: datetime
    ends_at: datetime

    def held_by(self, opened_at: datetime) -> bool:
        """Whether a Class Session of the slot's Course opened at `opened_at` could be this
        occurrence: on its date, under way or starting within EARLY_MINUTES."""
        local = opened_at.astimezone()
        return local.date() == self.starts_at.date() and timetabled_at([self.slot.times], local)


def occurrences_due(
    db: Database, department: str, semester_id: int, now: datetime
) -> list[SlotOccurrence]:
    """Every occurrence of the Semester's Lecture Slots that has ended by `now`, oldest
    first: one per slot per week, from the later of the Semester's start and when the slot
    was timetabled at its day and times, to the Semester's end. Raise NotFound for a
    Semester outside the Department."""
    semester = directory.get_semester(db, department, semester_id)
    with db.connect() as conn:
        slots = _slots(conn, "semester_id = ?", (semester_id,))
    last_day = min(semester.ends_on, now.astimezone().date())
    found: list[SlotOccurrence] = []
    for slot in slots:
        day = semester.starts_on
        while day <= last_day:
            if day.weekday() == DAYS.index(slot.times.day):
                occurrence = SlotOccurrence(
                    slot, _local(day, slot.times.starts_at), _local(day, slot.times.ends_at)
                )
                since = slot.timetabled_since
                if (since is None or since <= occurrence.starts_at) and occurrence.ends_at <= now:
                    found.append(occurrence)
            day += timedelta(days=1)
    return sorted(found, key=lambda o: o.starts_at)


def _local(day: date, clock_time: str) -> datetime:
    """A date and HH:MM on this computer's clock, as an aware moment."""
    return datetime.combine(day, time.fromisoformat(clock_time)).astimezone()


def check_lecturer_free(
    conn: sqlite3.Connection, semester_id: int, course_id: int, lecturer_id: int
) -> None:
    """Before the directory makes `lecturer_id` the Course's Lecturer: LecturerBusy if they
    already teach another Course at one of its Lecture Slots."""
    for slot in _slots(conn, "semester_id = ? AND course_id = ?", (semester_id, course_id)):
        busy = _lecturer_teaching(conn, semester_id, lecturer_id, slot.times, slot.id)
        if busy and busy.course.id != course_id:
            raise LecturerBusy(
                busy.lecturer.name if busy.lecturer else "",
                busy.course.code,
                busy.times,
                slot.course.code,
            )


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


# One fixed query per use, so no SQL is ever built from strings.
_QUERIES = {
    "semester_id = ?": "SELECT * FROM lecture_slots WHERE semester_id = ?",
    "semester_id = ? AND course_id = ?": (
        "SELECT * FROM lecture_slots WHERE semester_id = ? AND course_id = ?"
    ),
    "id = ?": "SELECT * FROM lecture_slots WHERE id = ?",
    "overlapping": (
        "SELECT * FROM lecture_slots"
        " WHERE semester_id IN (SELECT value FROM json_each(?))"
        " AND day = ? AND starts_at < ? AND ? < ends_at AND id IS NOT ?"
    ),
}


def _slots(conn: sqlite3.Connection, where: str, params: tuple[object, ...]) -> list[LectureSlot]:
    rows = conn.execute(_QUERIES[where], params).fetchall()
    runs = directory.course_runs(conn, {(r["semester_id"], r["course_id"]) for r in rows})
    return [_slot(r, runs[(r["semester_id"], r["course_id"])]) for r in rows]


def _slot(row: sqlite3.Row, run: directory.CourseRun) -> LectureSlot:
    return LectureSlot(
        row["id"],
        SlotCourse(run.course.id, run.course.code, run.course.title),
        run.lecturer,
        SlotTimes(DAYS[row["day"]], row["starts_at"], row["ends_at"]),
        _moment(row["timetabled_since"]),
    )


def _moment(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


def _overlapping(
    conn: sqlite3.Connection,
    semester_ids: Iterable[int],
    times: SlotTimes,
    ignoring_slot_id: int | None,
) -> list[LectureSlot]:
    return _slots(
        conn,
        "overlapping",
        (
            json.dumps(list(semester_ids)),
            DAYS.index(times.day),
            times.ends_at,
            times.starts_at,
            ignoring_slot_id,
        ),
    )


def _lecturer_teaching(
    conn: sqlite3.Connection,
    semester_id: int,
    lecturer_id: int,
    times: SlotTimes,
    ignoring_slot_id: int | None,
) -> LectureSlot | None:
    """A slot the Lecturer teaches at `times`, in any Semester overlapping this one."""
    semesters = directory.overlapping_semesters(conn, semester_id)
    return next(
        (
            slot
            for slot in _overlapping(conn, semesters, times, ignoring_slot_id)
            if slot.lecturer and slot.lecturer.id == lecturer_id
        ),
        None,
    )


def _check_clashes(
    conn: sqlite3.Connection,
    semester_id: int,
    course_id: int,
    times: SlotTimes,
    ignoring_slot_id: int | None,
) -> None:
    for slot in _overlapping(conn, [semester_id], times, ignoring_slot_id):
        if slot.course.id == course_id:
            raise CourseClash(slot.course.code, slot.times)
    lecturer = directory.course_runs(conn, {(semester_id, course_id)})[
        (semester_id, course_id)
    ].lecturer
    if lecturer is None:
        return
    busy = _lecturer_teaching(conn, semester_id, lecturer.id, times, ignoring_slot_id)
    if busy:
        raise LecturerClash(lecturer.name, busy.course.code, busy.times)
