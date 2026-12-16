from __future__ import annotations

import base64
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from nkfi_attendance.clock import Clock
from nkfi_attendance.db.database import Database
from nkfi_attendance.deps import (
    current_department,
    get_clock,
    get_db,
    get_enrollment_rules,
    get_face_engine,
)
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
Rules = Annotated[service.EnrollmentRules, Depends(get_enrollment_rules)]
ClockDep = Annotated[Clock, Depends(get_clock)]

NOT_YOUR_STUDENT = "That Student isn't in your Department. Go back and choose again"

SNAPSHOT_PROBLEMS: dict[service.SnapshotProblem, str] = {
    "no_face": "No face found. Make sure the Student's whole face is in the picture, in good light",
    "several_faces": "More than one face found. Only the Student should be in the picture",
    "too_small": "The face is too small. Ask the Student to come closer to the camera",
    "turned_away": "The Student is turned away. Ask them to look straight at the camera",
    "blurred": "The picture is blurred. Ask the Student to keep still, and check the light",
}


def enrollment_json(enrollment: service.Enrollment) -> dict[str, object]:
    return {
        "student_id": enrollment.student_id,
        "snapshots": enrollment.snapshots,
        "model_versions": list(enrollment.model_versions),
        "enrolled_at": enrollment.enrolled_at.isoformat(),
        "enrolled_by": enrollment.enrolled_by,
        "confirmed_different_from": list(enrollment.confirmed_different_from),
    }


def missing_confirmation(error: service.MissingConfirmation) -> str:
    steps = []
    if not error.id_card_checked:
        steps.append("Check the Student's school ID card against their Matric Number")
    if not error.consent_given:
        steps.append("record the Student's consent" if steps else "Record the Student's consent")
    return " and ".join(steps) + ", then tick the box for each"


def refusal(error: Exception) -> HTTPException:
    """The HTTP answer for each way Face Enrollment can be refused."""
    match error:
        case directory.NotFound():
            return HTTPException(404, NOT_YOUR_STUDENT)
        case directory.HasLeft(student=student) if student.left:
            return HTTPException(
                409,
                f"{student.name} ({student.matric_number}) has left NKFI"
                f" ({student.left.reason}), so their face isn't enrolled",
            )
        case service.AlreadyEnrolled():
            return HTTPException(
                409, "This Student is already enrolled. Add snapshots to their enrollment instead"
            )
        case service.NotEnrolled():
            return HTTPException(409, "This Student is not enrolled yet. Enroll them first")
        case service.MissingConfirmation():
            return HTTPException(422, missing_confirmation(error))
        case service.TooFewSnapshots(needed=needed):
            return HTTPException(
                422, f"Face Enrollment needs at least three snapshots. Take {needed} more"
            )
        case service.UnusableSnapshot():
            problem = SNAPSHOT_PROBLEMS[error.problem]
            return HTTPException(422, f"Snapshot {error.position}: {problem}")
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
    return {"usable": problem is None, "problem": SNAPSHOT_PROBLEMS[problem] if problem else None}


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
    request = service.Request(
        department, student_id, body.snapshots, body.different_from, clock.now()
    )
    try:
        enrollment = service.enroll(
            db,
            engine,
            rules,
            request,
            id_card_checked=body.id_card_checked,
            consent_given=body.consent_given,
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
    request = service.Request(
        department, student_id, body.snapshots, body.different_from, clock.now()
    )
    try:
        enrollment = service.add_snapshots(db, engine, rules, request)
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
