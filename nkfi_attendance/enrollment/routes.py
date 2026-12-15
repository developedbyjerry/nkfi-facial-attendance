from __future__ import annotations

import base64
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from nkfi_attendance.clock import Clock
from nkfi_attendance.db.database import Database
from nkfi_attendance.deps import current_department, get_clock, get_db, get_face_engine
from nkfi_attendance.directory import service as directory
from nkfi_attendance.enrollment import service
from nkfi_attendance.enrollment.models import (
    EnrollmentRequest,
    SnapshotCheckRequest,
    SnapshotsRequest,
)
from nkfi_attendance.face.engine import FaceEngine

router = APIRouter(prefix="/api", tags=["enrollment"])

HodDepartment = Annotated[str, Depends(current_department)]
Db = Annotated[Database, Depends(get_db)]
Engine = Annotated[FaceEngine, Depends(get_face_engine)]
ClockDep = Annotated[Clock, Depends(get_clock)]


def get_rules(request: Request) -> service.EnrollmentRules:
    return request.app.state.enrollment_rules


Rules = Annotated[service.EnrollmentRules, Depends(get_rules)]

NOT_YOUR_STUDENT = "That Student isn't in your Department. Go back and choose again"


def enrollment_json(e: service.Enrollment) -> dict[str, object]:
    return {
        "student_id": e.student_id,
        "snapshots": e.snapshots,
        "model_versions": list(e.model_versions),
        "enrolled_at": e.enrolled_at.isoformat(),
    }


def refusal(error: Exception) -> HTTPException:
    """The HTTP answer for each way Face Enrollment can be refused."""
    match error:
        case directory.NotFound():
            return HTTPException(404, NOT_YOUR_STUDENT)
        case service.AlreadyEnrolled():
            return HTTPException(
                409, "This Student is already enrolled. Add snapshots to their enrollment instead"
            )
        case service.NotEnrolled():
            return HTTPException(409, "This Student is not enrolled yet. Enroll them first")
        case service.MissingConfirmation():
            return HTTPException(422, str(error))
        case service.TooFewSnapshots(needed=needed):
            return HTTPException(
                422, f"Face Enrollment needs at least three snapshots. Take {needed} more"
            )
        case service.UnusableSnapshot(position=position, problem=problem):
            return HTTPException(422, f"Snapshot {position}: {problem}")
        case service.LookAlike(student=student, photo=photo):
            return HTTPException(
                409,
                {
                    "message": f"This face looks like {student.name} ({student.matric_number}),"
                    " who is already enrolled. Compare the photos: if they are different"
                    " people, confirm it and enroll again",
                    "look_alike": {
                        "id": student.id,
                        "name": student.name,
                        "matric_number": student.matric_number,
                        "department": student.department,
                        "photo": base64.b64encode(photo).decode(),
                    },
                },
            )
        case _:
            raise error


@router.post("/snapshot-checks")
def check_snapshot(body: SnapshotCheckRequest, _: HodDepartment, engine: Engine, rules: Rules):
    problem = service.check_snapshot(engine, rules, body.snapshot)
    return {"usable": problem is None, "problem": problem}


@router.get("/face-enrollments")
def list_enrollments(department: HodDepartment, db: Db):
    return [enrollment_json(e) for e in service.list_enrollments(db, department)]


@router.put("/students/{student_id}/face-enrollment", status_code=201)
def enroll(
    student_id: int,
    body: EnrollmentRequest,
    department: HodDepartment,
    db: Db,
    engine: Engine,
    rules: Rules,
    clock: ClockDep,
):
    try:
        enrollment = service.enroll(
            db,
            engine,
            rules,
            department,
            student_id,
            id_card_checked=body.id_card_checked,
            consent_given=body.consent_given,
            snapshots=body.snapshots,
            different_from=body.different_from,
            now=clock.now(),
        )
    except Exception as error:  # noqa: BLE001 - refusal() re-raises anything unexpected
        raise refusal(error) from None
    return enrollment_json(enrollment)


@router.post("/students/{student_id}/face-snapshots", status_code=201)
def add_snapshots(
    student_id: int,
    body: SnapshotsRequest,
    department: HodDepartment,
    db: Db,
    engine: Engine,
    rules: Rules,
    clock: ClockDep,
):
    try:
        enrollment = service.add_snapshots(
            db,
            engine,
            rules,
            department,
            student_id,
            snapshots=body.snapshots,
            different_from=body.different_from,
            now=clock.now(),
        )
    except Exception as error:  # noqa: BLE001 - refusal() re-raises anything unexpected
        raise refusal(error) from None
    return enrollment_json(enrollment)


@router.get("/students/{student_id}/face-photo")
def face_photo(student_id: int, department: HodDepartment, db: Db):
    try:
        data = service.photo(db, department, student_id)
    except directory.NotFound:
        raise HTTPException(404, NOT_YOUR_STUDENT) from None
    except service.NotEnrolled:
        raise HTTPException(404, "This Student has no enrollment photo yet") from None
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
