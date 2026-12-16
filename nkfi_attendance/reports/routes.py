from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from nkfi_attendance.db.database import Database
from nkfi_attendance.deps import current_department, get_db, not_found
from nkfi_attendance.directory import service as directory
from nkfi_attendance.reports import service

router = APIRouter(prefix="/api", tags=["reports"])

Db = Annotated[Database, Depends(get_db)]
HodDepartment = Annotated[str, Depends(current_department)]


def student_json(row: service.StudentAttendance) -> dict[str, object]:
    rate = row.attendance_rate
    return {
        "student": {
            "id": row.student.id,
            "matric_number": row.student.matric_number,
            "name": row.student.name,
            "department": row.student.department,
        },
        "registered_at": row.registered_at.isoformat(),
        "class_sessions": row.class_sessions,
        "present": row.present,
        "attendance_rate": None if rate is None else float(rate),
        "exam_eligible": row.exam_eligible,
        "manual_marks": [
            {"opened_at": m.opened_at.isoformat(), "reason": m.reason, "paper": m.paper}
            for m in row.manual_marks
        ],
        "corrections": [
            {
                "opened_at": c.opened_at.isoformat(),
                "status_before": c.status_before,
                "status": c.status,
                "reason": c.reason,
                "corrected_at": c.corrected_at.isoformat(),
                "void": c.void,
            }
            for c in row.corrections
        ],
    }


def course_json(c: service.CourseAttendance) -> dict[str, object]:
    return {
        "course": {"id": c.course.id, "code": c.course.code, "title": c.course.title},
        "class_sessions": c.class_sessions,
        "flagged_class_sessions": [
            {
                "id": f.id,
                "opened_at": f.opened_at.isoformat(),
                "timing_flags": list(f.timing_flags),
            }
            for f in c.flagged
        ],
        "void_class_sessions": [
            {
                "id": v.id,
                "opened_at": v.opened_at.isoformat(),
                "reason": v.reason,
                "voided_at": v.voided_at.isoformat(),
            }
            for v in c.void
        ],
        "paper_class_sessions": [
            {"id": p.id, "opened_at": p.opened_at.isoformat(), "reason": p.reason} for p in c.paper
        ],
        "students": [student_json(s) for s in c.students],
    }


@router.get("/semesters/{semester_id}/attendance-summary")
def attendance_summary(semester_id: int, department: HodDepartment, db: Db):
    """Each Course the Semester runs, with each registered Student's Attendance Rate; and the
    Department's own Students on Courses other Departments teach them (ADR-0004)."""
    try:
        found = service.semester_summary(db, department, semester_id)
    except directory.NotFound:
        raise not_found() from None
    return {
        "semester": {"id": found.semester.id, "name": found.semester.name},
        "courses": [course_json(c) for c in found.courses],
        "taught_by_others": [
            {
                "department": {"code": t.department.code, "name": t.department.name},
                "semester": {"id": t.semester.id, "name": t.semester.name},
                **course_json(t.attendance),
            }
            for t in found.taught_by_others
        ],
    }
