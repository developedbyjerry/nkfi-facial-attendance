"""The Timetable's HTTP API: an HOD's Lecture Slots, per Semester."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from nkfi_attendance.clock import Clock
from nkfi_attendance.db.database import Database
from nkfi_attendance.deps import current_department, get_clock, get_db, not_found
from nkfi_attendance.timetable import service
from nkfi_attendance.timetable.models import LectureSlotRequest

router = APIRouter(prefix="/api", tags=["timetable"])

HodDepartment = Annotated[str, Depends(current_department)]
Db = Annotated[Database, Depends(get_db)]
ClockDep = Annotated[Clock, Depends(get_clock)]


def slot_json(slot: service.LectureSlot) -> dict[str, object]:
    return {
        "id": slot.id,
        "course": {"id": slot.course.id, "code": slot.course.code, "title": slot.course.title},
        "lecturer": (
            {"id": slot.lecturer.id, "name": slot.lecturer.name} if slot.lecturer else None
        ),
        **times_json(slot.times),
    }


def times_json(times: service.SlotTimes) -> dict[str, str]:
    return {"day": times.day, "starts_at": times.starts_at, "ends_at": times.ends_at}


def when(times: service.SlotTimes) -> str:
    return f"on {times.day.capitalize()} from {times.starts_at} to {times.ends_at}"


def clash(error: service.CourseClash | service.LecturerClash) -> HTTPException:
    at = when(error.times)
    if isinstance(error, service.CourseClash):
        return HTTPException(409, f"{error.course_code} already has a Lecture Slot {at}.")
    return HTTPException(409, f"{error.lecturer_name} already teaches {error.course_code} {at}.")


@router.get("/semesters/{semester_id}/timetable")
def timetable(semester_id: int, department: HodDepartment, db: Db):
    try:
        slots = service.timetable(db, department, semester_id)
    except service.NotFound:
        raise not_found() from None
    return {"lecture_slots": [slot_json(s) for s in slots]}


@router.post("/semesters/{semester_id}/courses/{course_id}/lecture-slots", status_code=201)
def add_lecture_slot(
    semester_id: int,
    course_id: int,
    body: LectureSlotRequest,
    department: HodDepartment,
    db: Db,
    clock: ClockDep,
):
    try:
        slot = service.add_lecture_slot(
            db, department, semester_id, course_id, body.times(), clock.now()
        )
    except service.NotFound:
        raise not_found() from None
    except (service.CourseClash, service.LecturerClash) as error:
        raise clash(error) from None
    return slot_json(slot)


@router.put("/semesters/{semester_id}/lecture-slots/{slot_id}")
def move_lecture_slot(
    semester_id: int,
    slot_id: int,
    body: LectureSlotRequest,
    department: HodDepartment,
    db: Db,
    clock: ClockDep,
):
    try:
        slot = service.move_lecture_slot(
            db, department, semester_id, slot_id, body.times(), clock.now()
        )
    except service.NotFound:
        raise not_found() from None
    except (service.CourseClash, service.LecturerClash) as error:
        raise clash(error) from None
    return slot_json(slot)


@router.delete("/semesters/{semester_id}/lecture-slots/{slot_id}", status_code=204)
def remove_lecture_slot(semester_id: int, slot_id: int, department: HodDepartment, db: Db):
    try:
        service.remove_lecture_slot(db, department, semester_id, slot_id)
    except service.NotFound:
        raise not_found() from None
    return Response(status_code=204)
