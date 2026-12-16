from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, StringConstraints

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
LOCKED = "Too many wrong PINs. Try again in a few minutes"
WRONG_PIN = (
    "That Lecturer PIN is wrong. Type the PIN you use on the Central PC. A PIN changed there"
    " reaches this laptop with its next Capture Pack"
)
CLOSED = "This Class Session is closed. A closed Class Session can't be changed on this laptop"


Pack = Annotated[PackContents, Depends(loaded_pack)]


Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
"""Why a Manual Mark was needed, in the Lecturer's words."""


class ConfirmationRequest(BaseModel):
    student_id: int


class ManualMarkRequest(BaseModel):
    student_id: int
    reason: Reason
    pin: Pin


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
        "uncertain_match": [candidate_json(session.id, s) for s in session.uncertain_match],
    }


def student_json(student: service.ExpectedStudent) -> dict[str, object]:
    return {"id": student.id, "matric_number": student.matric_number, "name": student.name}


def mark_json(student: service.ExpectedStudent) -> dict[str, object]:
    """An expected Student and their Attendance Mark, or null status until they have one."""
    return {
        "student": student_json(student),
        "status": student.status,
        "marked_at": student.marked_at.isoformat() if student.marked_at else None,
        "method": student.method,
        "reason": student.manual_reason,
    }


def candidate_json(session_id: int, student: service.ExpectedStudent) -> dict[str, object]:
    """A Student an uncertain match might be, with where to fetch their enrollment photo."""
    return {
        **student_json(student),
        "photo": f"/api/class-sessions/{session_id}/students/{student.id}/enrollment-photo",
    }


def scan_json(session_id: int, result: service.Scan) -> dict[str, object]:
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
        "candidates": [candidate_json(session_id, c) for c in result.candidates],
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
        raise HTTPException(429, LOCKED) from None
    except WrongPin:
        raise HTTPException(401, WRONG_PIN) from None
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


@router.get("/class-sessions/closed")
def closed(db: Db):
    """The Class Sessions closed on this laptop, newest first, to save as Session Files."""
    return [
        {
            "id": c.id,
            "course": {"code": c.course_code, "title": c.course_title},
            "opened_at": c.opened_at.isoformat(),
            "closed_at": c.closed_at.isoformat(),
            "present": c.present,
            "expected": c.expected,
        }
        for c in reversed(service.closed_class_sessions(db))
    ]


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
    return scan_json(session_id, result)


@router.post("/class-sessions/{session_id}/confirmation")
def confirm(session_id: int, body: ConfirmationRequest, db: Db, pack: Pack, clock: ClockDep):
    """The Lecturer says which of the Students shown an uncertain match is."""
    try:
        result = service.confirm(db, pack, session_id, body.student_id, clock.now())
    except service.NotFound:
        raise HTTPException(404, NOT_FOUND) from None
    except service.Closed:
        raise HTTPException(409, CLOSED) from None
    except service.NothingToConfirm:
        raise HTTPException(
            409, "No match is waiting to be confirmed. Ask the Student to look at the camera again"
        ) from None
    except service.NotShown as error:
        raise HTTPException(
            409,
            f"{error.name} wasn't one of the Students shown for that face. Choose one shown, or"
            " say none of them",
        ) from None
    return scan_json(session_id, result)


@router.delete("/class-sessions/{session_id}/confirmation", status_code=204)
def reject(session_id: int, db: Db, pack: Pack):
    """The Lecturer says an uncertain match is none of the Students shown."""
    try:
        service.reject(db, pack, session_id)
    except service.NotFound:
        raise HTTPException(404, NOT_FOUND) from None
    except service.Closed:
        raise HTTPException(409, CLOSED) from None
    return Response(status_code=204)


@router.post("/class-sessions/{session_id}/manual-marks", status_code=201)
def manual_mark(
    session_id: int,
    body: ManualMarkRequest,
    db: Db,
    pack: Pack,
    clock: ClockDep,
    access: Annotated[Access, Depends(get_access)],
):
    try:
        session = service.manual_mark(
            db, access, pack, session_id, body.student_id, body.reason, body.pin, clock.now()
        )
    except service.NotFound:
        raise HTTPException(404, NOT_FOUND) from None
    except service.Closed:
        raise HTTPException(409, CLOSED) from None
    except LockedOut:
        raise HTTPException(429, LOCKED) from None
    except WrongPin:
        raise HTTPException(401, WRONG_PIN) from None
    except service.NotExpected:
        raise HTTPException(
            404, "This Class Session doesn't expect that Student. Choose one from its register"
        ) from None
    except service.AlreadyPresent as error:
        raise HTTPException(409, f"{error.name} is already marked Present") from None
    return session_json(session)


@router.get("/class-sessions/{session_id}/students/{student_id}/enrollment-photo")
def enrollment_photo(session_id: int, student_id: int, db: Db, pack: Pack):
    try:
        photo = service.enrollment_photo(db, pack, session_id, student_id)
    except (service.NotFound, service.NotExpected):
        raise HTTPException(404, "This Class Session doesn't expect that Student") from None
    except service.NoEnrollmentPhoto:
        raise HTTPException(
            404,
            "This Student has no Enrollment Photo yet. Check their school ID card instead, and"
            " ask the HOD to enroll their face",
        ) from None
    return Response(photo, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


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
