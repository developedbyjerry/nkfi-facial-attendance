from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from nkfi_attendance.access.service import Access, LockedOut, WrongPin
from nkfi_attendance.class_sessions import service
from nkfi_attendance.clock import Clock
from nkfi_attendance.db.database import Database
from nkfi_attendance.deps import (
    get_access,
    get_clock,
    get_db,
    get_face_engine,
    get_liveness_checks,
    get_match_rules,
    loaded_pack,
    require_capture_device,
)
from nkfi_attendance.devices.service import PackContents
from nkfi_attendance.face.engine import FaceEngine
from nkfi_attendance.face.liveness import LivenessChecks
from nkfi_attendance.face.matcher import MatchRules
from nkfi_attendance.fields import Pin

router = APIRouter(
    prefix="/api", tags=["class sessions"], dependencies=[Depends(require_capture_device)]
)

Db = Annotated[Database, Depends(get_db)]
ClockDep = Annotated[Clock, Depends(get_clock)]

MAX_FRAME = 4 * 1024 * 1024
NOT_FOUND = "There's no such Class Session on this laptop"
CLOSED = "This Class Session is closed. A closed Class Session can't be changed on this laptop"


Pack = Annotated[PackContents, Depends(loaded_pack)]


class OpenRequest(BaseModel):
    semester_id: int
    course_id: int
    pin: Pin


def course_json(
    semester_id: int, semester_name: str, course_id: int, code: str, title: str
) -> dict[str, object]:
    """Which Course, in which Semester: the same shape wherever a Course is shown."""
    return {
        "semester": {"id": semester_id, "name": semester_name},
        "course": {"id": course_id, "code": code, "title": title},
    }


def session_json(session: service.ClassSession) -> dict[str, object]:
    return {
        "id": session.id,
        **course_json(
            session.semester_id,
            session.semester_name,
            session.course_id,
            session.course_code,
            session.course_title,
        ),
        "lecturer": {"id": session.lecturer_id, "name": session.lecturer_name},
        "opened_at": session.opened_at.isoformat(),
        "closed_at": session.closed_at.isoformat() if session.closed_at else None,
        "outside_timetable": session.outside_timetable,
        "present": session.present,
        "expected": session.expected,
        "marks": [mark_json(s) for s in session.students],
    }


def student_json(student: service.ExpectedStudent) -> dict[str, object]:
    return {"id": student.id, "matric_number": student.matric_number, "name": student.name}


def mark_json(student: service.ExpectedStudent) -> dict[str, object]:
    """An expected Student and their Attendance Mark, or null status until they have one."""
    return {
        "student": student_json(student),
        "status": student.status,
        "marked_at": student.marked_at.isoformat() if student.marked_at else None,
    }


@router.get("/device/courses")
def offered_courses(pack: Pack, clock: ClockDep):
    """The Courses this laptop's Lecturer can open a Class Session for today."""
    return [
        {
            **course_json(c.semester_id, c.semester_name, c.course_id, c.code, c.title),
            "students": len(c.student_ids),
            "lecture_slots": [
                {"day": s.day, "starts_at": s.starts_at, "ends_at": s.ends_at}
                for s in c.lecture_slots
            ],
            "timetabled_now": service.timetabled_now(c, clock.now()),
        }
        for c in service.offered_courses(pack, clock.now())
    ]


@router.post("/class-sessions", status_code=201)
def open_class_session(
    body: OpenRequest,
    db: Db,
    pack: Pack,
    clock: ClockDep,
    access: Annotated[Access, Depends(get_access)],
):
    try:
        session = service.open_class_session(
            db, access, pack, body.semester_id, body.course_id, body.pin, clock.now()
        )
    except LockedOut:
        raise HTTPException(429, "Too many wrong PINs. Try again in a few minutes") from None
    except WrongPin:
        raise HTTPException(
            401,
            "That Lecturer PIN is wrong. Type the PIN you use on the Central PC. A PIN changed"
            " there reaches this laptop with its next Capture Pack",
        ) from None
    except service.NotOffered:
        raise HTTPException(
            404,
            "That isn't one of your Courses running today. Choose a Course from the list",
        ) from None
    except service.AlreadyOpen as error:
        raise HTTPException(
            409,
            f"A Class Session of {error.course_code} is still open. Close it before opening"
            " another",
        ) from None
    return session_json(session)


@router.get("/class-sessions/open")
def open_now(db: Db, pack: Pack):
    """The Class Session open on this laptop, or null: after a restart, carry on with it."""
    session = service.open_class_session_now(db, pack)
    return session_json(session) if session else None


@router.get("/class-sessions/{session_id}")
def get_class_session(session_id: int, db: Db, pack: Pack):
    try:
        return session_json(service.get_class_session(db, pack, session_id))
    except service.NotFound:
        raise HTTPException(404, NOT_FOUND) from None


@router.post("/class-sessions/{session_id}/frames")
async def scan(
    session_id: int,
    request: Request,
    db: Db,
    pack: Pack,
    clock: ClockDep,
    engine: Annotated[FaceEngine, Depends(get_face_engine)],
    rules: Annotated[MatchRules, Depends(get_match_rules)],
    liveness: Annotated[LivenessChecks, Depends(get_liveness_checks)],
):
    """One camera frame, as image bytes. Sent continuously while the Class Session runs."""
    frame = await request.body()
    if len(frame) > MAX_FRAME:
        raise HTTPException(413, "That camera frame is too large. Choose a smaller camera size")
    try:
        result = service.scan(db, pack, engine, rules, liveness, session_id, frame, clock.now())
    except service.NotFound:
        raise HTTPException(404, NOT_FOUND) from None
    except service.Closed:
        raise HTTPException(409, CLOSED) from None
    return {
        "result": result.result,
        "student": student_json(result.student) if result.student else None,
        "present": result.session.present,
        "expected": result.session.expected,
        "liveness": (
            {"step": result.liveness.step, "failure": result.liveness.failure}
            if result.liveness
            else None
        ),
    }


@router.post("/class-sessions/{session_id}/close")
def close(
    session_id: int,
    db: Db,
    pack: Pack,
    clock: ClockDep,
    liveness: Annotated[LivenessChecks, Depends(get_liveness_checks)],
):
    liveness.forget(session_id)
    try:
        return session_json(service.close(db, pack, session_id, clock.now()))
    except service.NotFound:
        raise HTTPException(404, NOT_FOUND) from None
    except service.Closed:
        raise HTTPException(409, CLOSED) from None
