from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from nkfi_attendance.class_sessions import service as class_sessions
from nkfi_attendance.clock import Clock
from nkfi_attendance.db.database import Database
from nkfi_attendance.deps import (
    KEY_UNREADABLE,
    current_department,
    get_clock,
    get_db,
    get_key_store,
    require_capture_device,
)
from nkfi_attendance.devices import service as devices
from nkfi_attendance.devices.keystore import KeyStore
from nkfi_attendance.devices.service import CaptureDevice
from nkfi_attendance.session_files import service

router = APIRouter(prefix="/api", tags=["session files"])

Db = Annotated[Database, Depends(get_db)]
ClockDep = Annotated[Clock, Depends(get_clock)]
HodDepartment = Annotated[str, Depends(current_department)]

MAX_SESSION_FILE = 4 * 1024 * 1024


# --- On the Capture Device ----------------------------------------------------------------


@router.get(
    "/class-sessions/{session_id}/session-file", dependencies=[Depends(require_capture_device)]
)
def save_session_file(
    session_id: int,
    db: Db,
    store: Annotated[KeyStore, Depends(get_key_store)],
    clock: ClockDep,
):
    try:
        saved = service.save(db, store, session_id, clock.now())
    except class_sessions.NotFound:
        raise HTTPException(404, "There's no such Class Session on this laptop") from None
    except service.StillOpen:
        raise HTTPException(
            409, "This Class Session is still open. Close it, then save its Session File"
        ) from None
    except devices.NoDeviceKey:
        raise HTTPException(409, "Install this laptop's Device Key first") from None
    except devices.KeyUnreadable:
        raise HTTPException(409, KEY_UNREADABLE) from None
    return Response(
        saved.content,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{saved.name}"'},
    )


# --- On the Central PC --------------------------------------------------------------------


def device_json(device: CaptureDevice) -> dict[str, object]:
    return {"id": device.id, "name": device.name}


def imported_json(session: service.ImportedClassSession) -> dict[str, object]:
    return {
        "id": session.id,
        "semester": {"id": session.semester.id, "name": session.semester.name},
        "course": {
            "id": session.course.id,
            "code": session.course.code,
            "title": session.course.title,
        },
        "lecturer": {"id": session.lecturer.id, "name": session.lecturer.name},
        "capture_device": (
            None if session.capture_device is None else device_json(session.capture_device)
        ),
        "opened_at": session.opened_at.isoformat(),
        "closed_at": session.closed_at.isoformat(),
        "outside_timetable": session.outside_timetable,
        "imported_at": session.imported_at.isoformat(),
        "present": session.present,
        "expected": session.expected,
        "marks": [
            {
                "student": {
                    "id": m.student.id,
                    "matric_number": m.student.matric_number,
                    "name": m.student.name,
                },
                "status": m.status,
                "marked_at": m.marked_at.isoformat(),
                "method": m.method,
                "reason": m.manual_reason,
                "on_paper": m.on_paper,
            }
            for m in session.marks
        ],
        "clock_readings": service.readings_json(list(session.clock_readings)),
        "timing_flags": list(session.timing_flags),
        "paper": session.paper is not None,
        "paper_reason": None if session.paper is None else session.paper.reason,
        "void": void_json(session.void),
    }


def void_json(void: service.Void | None) -> dict[str, str] | None:
    if void is None:
        return None
    return {"reason": void.reason, "voided_at": void.voided_at.isoformat()}


@router.get("/session-files/handovers")
def handovers(department: HodDepartment, db: Db):
    """Each of the Department's Capture Devices not revoked: when a Session File from it was
    last imported, and its closed Class Sessions not imported yet, as far as the Session
    Files it has handed over say."""
    return [
        {
            "capture_device": device_json(h.capture_device),
            "lecturer": {
                "id": h.capture_device.lecturer.id,
                "name": h.capture_device.lecturer.name,
            },
            "last_imported_at": h.last_imported_at.isoformat() if h.last_imported_at else None,
            "class_sessions": [
                {
                    "course": {"code": c.course_code, "title": c.course_title},
                    "opened_at": c.opened_at.isoformat(),
                    "closed_at": c.closed_at.isoformat(),
                }
                for c in h.not_handed_over
            ],
        }
        for h in service.handovers(db, department)
    ]


@router.post("/session-files")
async def import_session_file(
    request: Request, response: Response, department: HodDepartment, db: Db, clock: ClockDep
):
    """A Session File's bytes, as saved on the Capture Device."""
    content = await request.body()
    if len(content) > MAX_SESSION_FILE:
        raise HTTPException(413, "That file is too large to be a Session File")
    try:
        result = service.import_file(db, department, content, clock.now())
    except service.NotASessionFile:
        raise HTTPException(
            422,
            "That file isn't a Session File. Choose the file the Lecturer's laptop saved for"
            " the Class Session",
        ) from None
    except service.UnknownDevice:
        raise HTTPException(
            422,
            "This Session File comes from a laptop that isn't one of your Department's"
            " Capture Devices, so it can't be imported. Register the laptop first, or ask"
            " the HOD of its Department to import it",
        ) from None
    except service.Altered:
        raise HTTPException(
            422,
            "This Session File was changed after the laptop saved it, so it can't be"
            " imported. Ask the Lecturer to save it again from their laptop",
        ) from None
    except service.Revoked as error:
        raise HTTPException(
            422,
            f"This Session File comes from {error.device.name}, revoked on"
            f" {error.revoked_at:%d %B %Y}, so it can't be imported. If the laptop is back in"
            " safe hands, register it again, then ask the Lecturer to save the file again",
        ) from None
    except service.NotInRecords:
        raise HTTPException(
            422,
            "This Session File names a Course, Semester, Lecturer or Student your"
            " Department's records don't have, so it can't be imported. Check the Semester's"
            " Courses, then ask the Lecturer to save it again",
        ) from None
    except service.ImportedElsewhere:
        raise HTTPException(
            409,
            "This Class Session was already imported by another Department, from before the"
            " laptop was registered to yours. Nothing has changed",
        ) from None
    response.status_code = 200 if result.already_imported else 201
    return {
        "class_session": imported_json(result.class_session),
        "already_imported": result.already_imported,
    }
