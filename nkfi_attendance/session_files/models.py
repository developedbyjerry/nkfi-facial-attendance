"""The JSON shape of the Central PC's Class Sessions, shared by every route that answers
with one: this module's, and corrections' (#14)."""

from __future__ import annotations

from nkfi_attendance.devices.service import CaptureDevice
from nkfi_attendance.session_files import service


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
        "paper_duplicate_of": paper_duplicate_json(session.paper_duplicate_of),
    }


def void_json(void: service.Void | None) -> dict[str, str] | None:
    if void is None:
        return None
    return {"reason": void.reason, "voided_at": void.voided_at.isoformat()}


def paper_duplicate_json(paper: service.PaperDuplicate | None) -> dict[str, object] | None:
    """The Paper Class Session typed in alone for the same lecture, if neither is void."""
    if paper is None:
        return None
    return {
        "id": paper.id,
        "opened_at": paper.opened_at.isoformat(),
        "closed_at": paper.closed_at.isoformat(),
    }
