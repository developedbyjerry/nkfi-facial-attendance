from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AwareDatetime, BaseModel, StringConstraints

from nkfi_attendance.class_sessions.service import Status
from nkfi_attendance.clock import Clock
from nkfi_attendance.corrections import service
from nkfi_attendance.db.database import Database
from nkfi_attendance.deps import current_department, get_clock, get_db, not_found
from nkfi_attendance.session_files.models import imported_json, paper_duplicate_json, void_json

router = APIRouter(prefix="/api", tags=["corrections"])

Db = Annotated[Database, Depends(get_db)]
ClockDep = Annotated[Clock, Depends(get_clock)]
HodDepartment = Annotated[str, Depends(current_department)]

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
"""Why the HOD changed the record, as they typed it. Never blank."""


class CorrectionRequest(BaseModel):
    student_id: int
    status: Status
    reason: Reason


class VoidRequest(BaseModel):
    reason: Reason


class PaperSheetRequest(BaseModel):
    """The Students the paper sheet shows Present, and why the Capture Device failed."""

    present_student_ids: list[int]
    reason: Reason


class PaperClassSessionRequest(PaperSheetRequest):
    course_id: int
    opened_at: AwareDatetime
    closed_at: AwareDatetime


STATUS_NAMES = {"present": "Present", "absent": "Absent"}

VOID_TAKES_NOTHING = (
    "This Class Session is void, so it takes no changes. It counts toward no one's Attendance Rate"
)


def correction_json(c: service.Correction) -> dict[str, object]:
    return {
        "id": c.id,
        "student": {
            "id": c.student.id,
            "matric_number": c.student.matric_number,
            "name": c.student.name,
        },
        "status_before": c.status_before,
        "status": c.status,
        "reason": c.reason,
        "corrected_at": c.corrected_at.isoformat(),
    }


def held_json(found: service.HeldWithCorrections) -> dict[str, object]:
    return {
        **imported_json(found.class_session),
        "corrections": [correction_json(c) for c in found.corrections],
    }


def not_registered(error: service.NotRegistered) -> HTTPException:
    count = len(error.student_ids)
    who = "a Student" if count == 1 else f"{count} Students"
    return HTTPException(
        422,
        f"The paper sheet names {who} not registered on this Course. Mark only the Students"
        " the Class Session expected",
    )


@router.get("/semesters/{semester_id}/held-class-sessions")
def list_held(semester_id: int, department: HodDepartment, db: Db):
    """The Semester's Class Sessions in the master record, newest first, void ones too."""
    try:
        found = service.list_held(db, department, semester_id)
    except service.NotFound:
        raise not_found() from None
    return [
        {
            "id": s.held.id,
            "course": {"id": s.course.id, "code": s.course.code, "title": s.course.title},
            "opened_at": s.held.opened_at.isoformat(),
            "outside_timetable": s.held.outside_timetable,
            "present": s.present,
            "expected": s.expected,
            "timing_flags": list(s.held.timing_flags),
            "paper": s.held.paper is not None,
            "void": void_json(s.held.void),
            "paper_duplicate_of": paper_duplicate_json(s.held.paper_duplicate_of),
            "corrections": s.corrections,
        }
        for s in found
    ]


@router.get("/held-class-sessions/{session_id}")
def get_held(session_id: int, department: HodDepartment, db: Db):
    try:
        return held_json(service.get_held(db, department, session_id))
    except service.NotFound:
        raise not_found() from None


@router.post("/held-class-sessions/{session_id}/corrections", status_code=201)
def correct(
    session_id: int, body: CorrectionRequest, department: HodDepartment, db: Db, clock: ClockDep
):
    """Change one Attendance Mark, with a reason. Corrections are kept, never changed."""
    try:
        made = service.correct(
            db, department, session_id, body.student_id, body.status, body.reason, clock.now()
        )
    except service.NotFound:
        raise not_found() from None
    except service.IsVoid:
        raise HTTPException(409, VOID_TAKES_NOTHING) from None
    except service.AlreadyHeld as error:
        raise HTTPException(
            409, f"This Student is already {STATUS_NAMES[error.status]}. Nothing has changed"
        ) from None
    return correction_json(made)


@router.post("/held-class-sessions/{session_id}/void")
def void(session_id: int, body: VoidRequest, department: HodDepartment, db: Db, clock: ClockDep):
    """Cancel a Class Session opened by mistake: it counts toward no one's Attendance Rate."""
    try:
        service.void(db, department, session_id, body.reason, clock.now())
    except service.NotFound:
        raise not_found() from None
    except service.AlreadyVoid:
        raise HTTPException(
            409, "This Class Session is already void. Nothing has changed"
        ) from None
    return held_json(service.get_held(db, department, session_id))


@router.post("/held-class-sessions/{session_id}/paper")
def finish_on_paper(
    session_id: int, body: PaperSheetRequest, department: HodDepartment, db: Db, clock: ClockDep
):
    """The paper sheet of a lecture whose laptop failed part-way, typed in on top of the
    Class Session it handed over: the marks already scanned stay."""
    try:
        service.finish_on_paper(
            db,
            department,
            session_id,
            frozenset(body.present_student_ids),
            body.reason,
            clock.now(),
        )
    except service.NotFound:
        raise not_found() from None
    except service.IsVoid:
        raise HTTPException(409, VOID_TAKES_NOTHING) from None
    except service.AlreadyOnPaper:
        raise HTTPException(
            409,
            "This Class Session's paper sheet is already typed in. Fix any mark on it with a"
            " Correction",
        ) from None
    except service.NotRegistered as error:
        raise not_registered(error) from None
    return held_json(service.get_held(db, department, session_id))


@router.post("/semesters/{semester_id}/paper-class-sessions", status_code=201)
def enter_paper(
    semester_id: int,
    body: PaperClassSessionRequest,
    department: HodDepartment,
    db: Db,
    clock: ClockDep,
):
    """A Paper Class Session typed in alone, when the laptop's marks are lost."""
    try:
        session_id = service.enter_paper(
            db,
            department,
            semester_id,
            body.course_id,
            body.opened_at,
            body.closed_at,
            frozenset(body.present_student_ids),
            body.reason,
            clock.now(),
        )
    except service.NotFound:
        raise not_found() from None
    except service.TimesOutOfOrder:
        raise HTTPException(
            422, "A Class Session is closed after it opened. Check the times on the sheet"
        ) from None
    except service.NotHappenedYet:
        raise HTTPException(
            422,
            "That Class Session hasn't happened yet by this computer's clock. Check the date"
            " and times on the sheet",
        ) from None
    except service.NotRegistered as error:
        raise not_registered(error) from None
    except service.NoLecturer:
        raise HTTPException(
            409,
            "This Course has no Lecturer in the Semester. Choose its Lecturer under Semesters,"
            " then type the sheet in",
        ) from None
    return held_json(service.get_held(db, department, session_id))
