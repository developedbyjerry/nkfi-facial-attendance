from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from nkfi_attendance.clock import Clock
from nkfi_attendance.db.database import Database
from nkfi_attendance.deps import current_department, get_clock, get_db, get_sheet_fonts, not_found
from nkfi_attendance.directory import service as directory
from nkfi_attendance.reports import excel, pdf, service, sheets

router = APIRouter(prefix="/api", tags=["reports"])

Db = Annotated[Database, Depends(get_db)]
HodDepartment = Annotated[str, Depends(current_department)]
ClockDep = Annotated[Clock, Depends(get_clock)]
SheetFonts = Annotated[Path | None, Depends(get_sheet_fonts)]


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


# --- Attendance Sheets and Verification Codes (#15) ---------------------------------------------

Format = Literal["xlsx", "pdf"]


def _download(
    db: Database,
    department: str,
    sheet: sheets.Sheet,
    extension: Format,
    now: datetime,
    fonts: Path | None,
) -> Response:
    """The sheet as a file, its Verification Code recorded as issued."""
    issued = service.issue(db, department, sheet.kind, sheet.subject_id, sheet.content(), now)
    code = issued.verification_code
    if extension == "xlsx":
        content, media_type = excel.workbook(sheet, code, now), excel.MEDIA_TYPE
    else:
        content, media_type = pdf.document(sheet, code, now, fonts), pdf.MEDIA_TYPE
    name = re.sub(r'[\\/:*?"<>|]', "-", f"{sheet.file_name}.{extension}")  # none Windows refuses
    plain = re.sub(r"[^A-Za-z0-9 ._()-]", "-", name)
    return Response(
        content,
        media_type=media_type,
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(name, safe='')}"
            ),
            "X-Verification-Code": code,
        },
    )


@router.get("/held-class-sessions/{session_id}/sheet.{extension}")
def class_session_sheet(
    session_id: int,
    extension: Format,
    department: HodDepartment,
    db: Db,
    clock: ClockDep,
    fonts: SheetFonts,
):
    """A Held Class Session's Attendance Sheet, in Excel or PDF, with its Verification Code."""
    try:
        sheet = sheets.class_session_sheet(db, department, session_id)
    except directory.NotFound:
        raise not_found() from None
    return _download(db, department, sheet, extension, clock.now(), fonts)


@router.get("/semesters/{semester_id}/attendance-summary/sheet.{extension}")
def semester_summary_sheet(
    semester_id: int,
    extension: Format,
    department: HodDepartment,
    db: Db,
    clock: ClockDep,
    fonts: SheetFonts,
):
    """The Semester summary's Attendance Sheet, in Excel or PDF, with its Verification Code."""
    try:
        sheet = sheets.semester_sheet(db, department, semester_id)
    except directory.NotFound:
        raise not_found() from None
    return _download(db, department, sheet, extension, clock.now(), fonts)


UNKNOWN_CODE = (
    "No Attendance Sheet of your Department was exported with that Verification Code."
    " Check the code as printed on the sheet, and type it again"
)


@router.get("/attendance-sheets/{code}")
def check_verification_code(code: str, department: HodDepartment, db: Db):
    """The Attendance Sheet exported with this Verification Code, read from the record now,
    and whether it still says what the exported sheet said."""
    try:
        checked = sheets.check(db, department, code)
    except service.UnknownCode:
        raise HTTPException(404, UNKNOWN_CODE) from None
    except directory.NotFound:  # its Class Session or Semester has since left the Department
        raise HTTPException(404, UNKNOWN_CODE) from None
    sheet = checked.sheet
    return {
        "verification_code": checked.issued.verification_code,
        "kind": checked.issued.kind,
        "exported_at": checked.issued.exported_at.isoformat(),
        "matches": checked.matches,
        "sheet": {
            "title": sheet.title,
            "details": [list(d) for d in sheet.details],
            "tables": [
                {
                    "heading": t.heading,
                    "columns": list(t.columns),
                    "rows": [list(r) for r in t.rows],
                }
                for t in sheet.tables
            ],
        },
    }
