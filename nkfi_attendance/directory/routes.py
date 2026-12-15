from __future__ import annotations

from dataclasses import asdict
from datetime import date
from typing import Annotated, Literal, Self

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, StringConstraints, model_validator

from nkfi_attendance.access.service import Access
from nkfi_attendance.clock import Clock
from nkfi_attendance.db.database import Database
from nkfi_attendance.deps import (
    current_department,
    get_access,
    get_clock,
    get_db,
    own_department,
    require_central_pc,
)
from nkfi_attendance.directory import service

router = APIRouter(prefix="/api", tags=["directory"])

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]

Level = Literal["ND I", "ND II"]
# A course code such as COM 111: letters, a space, digits. Stored as typed, matched ignoring case.
CourseCode = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z]{2,5} ?\d{3}[A-Za-z]?$"
    ),
]

MatricNumber = Annotated[
    str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=3, max_length=40)
]
Pin = Annotated[str, StringConstraints(pattern=r"^\d{4}$")]

HodDepartment = Annotated[str, Depends(current_department)]
Db = Annotated[Database, Depends(get_db)]
Now = Annotated[Clock, Depends(get_clock)]


# --- Departments -------------------------------------------------------------------


@router.get("/departments", dependencies=[Depends(require_central_pc)])
def list_departments(db: Db):
    return [
        {"code": d.code, "name": d.name, "has_pin": d.has_pin} for d in service.list_departments(db)
    ]


@router.get("/departments/{code}")
def get_department(db: Db, code: str = Depends(own_department)):
    try:
        d = service.get_department(db, code)
    except service.UnknownDepartment:
        raise HTTPException(404, "No such Department") from None
    return {"code": d.code, "name": d.name}


# --- Semesters ---------------------------------------------------------------------


class SemesterRequest(BaseModel):
    name: Name
    starts_on: date
    ends_on: date

    @model_validator(mode="after")
    def ends_after_it_starts(self) -> Self:
        if self.ends_on <= self.starts_on:
            raise ValueError("A Semester must end after it starts")
        return self


def semester_json(s: service.Semester) -> dict[str, object]:
    return {
        "id": s.id,
        "name": s.name,
        "starts_on": s.starts_on.isoformat(),
        "ends_on": s.ends_on.isoformat(),
    }


@router.get("/semesters")
def list_semesters(department: HodDepartment, db: Db):
    return [semester_json(s) for s in service.list_semesters(db, department)]


@router.post("/semesters", status_code=201)
def create_semester(body: SemesterRequest, department: HodDepartment, db: Db):
    try:
        s = service.create_semester(db, department, body.name, body.starts_on, body.ends_on)
    except service.Duplicate:
        raise HTTPException(
            409, f"Your Department already has a Semester called {body.name}"
        ) from None
    return semester_json(s)


# --- Courses -----------------------------------------------------------------------


class CourseRequest(BaseModel):
    code: CourseCode
    title: Name
    level: Level


@router.get("/courses")
def list_courses(department: HodDepartment, db: Db):
    return [asdict(c) for c in service.list_courses(db, department)]


@router.post("/courses", status_code=201)
def create_course(body: CourseRequest, department: HodDepartment, db: Db):
    try:
        c = service.create_course(db, department, body.code, body.title, body.level)
    except service.Duplicate:
        raise HTTPException(
            409, f"{body.code} already exists. Each course code is used once across NKFI"
        ) from None
    return asdict(c)


# --- Lecturers ---------------------------------------------------------------------


class LecturerRequest(BaseModel):
    name: Name
    pin: Pin


@router.get("/lecturers")
def list_lecturers(department: HodDepartment, db: Db):
    return [asdict(lecturer) for lecturer in service.list_lecturers(db, department)]


@router.post("/lecturers", status_code=201)
def create_lecturer(
    body: LecturerRequest,
    department: HodDepartment,
    db: Db,
    access: Annotated[Access, Depends(get_access)],
):
    try:
        lecturer = service.create_lecturer(db, department, body.name, access.hash_new_pin(body.pin))
    except service.Duplicate:
        raise HTTPException(
            409, f"Your Department already has a Lecturer called {body.name}"
        ) from None
    return asdict(lecturer)


@router.get("/departments/{code}/lecturers", dependencies=[Depends(require_central_pc)])
def lecturers_of_department(code: str, db: Db):
    """Names only, so a Lecturer can find themselves to change their PIN."""
    return [asdict(lecturer) for lecturer in service.list_lecturers(db, code)]


# --- A Semester's Courses and their Lecturers ------------------------------------------


class AssignmentRequest(BaseModel):
    lecturer_id: int


NOT_YOURS = "Not found in your Department"


@router.get("/semesters/{semester_id}/courses")
def semester_courses(semester_id: int, department: HodDepartment, db: Db):
    try:
        rows = service.semester_courses(db, department, semester_id)
    except service.NotFound:
        raise HTTPException(404, NOT_YOURS) from None
    return [
        {
            **asdict(row.course),
            "lecturer": asdict(row.lecturer) if row.lecturer else None,
            "registered": row.registered,
        }
        for row in rows
    ]


@router.put("/semesters/{semester_id}/courses/{course_id}/lecturer", status_code=204)
def assign_lecturer(
    semester_id: int, course_id: int, body: AssignmentRequest, department: HodDepartment, db: Db
):
    try:
        service.assign_lecturer(db, department, semester_id, course_id, body.lecturer_id)
    except service.NotFound:
        raise HTTPException(404, NOT_YOURS) from None
    return Response(status_code=204)


# --- Students ----------------------------------------------------------------------


class StudentRequest(BaseModel):
    matric_number: MatricNumber
    name: Name
    level: Level


@router.get("/students")
def list_students(department: HodDepartment, db: Db):
    return [asdict(student) for student in service.list_students(db, department)]


@router.post("/students", status_code=201)
def create_student(body: StudentRequest, department: HodDepartment, db: Db):
    try:
        student = service.create_student(db, department, body.matric_number, body.name, body.level)
    except service.NoOwnStudents:
        raise HTTPException(
            409,
            "General Studies has no Students of its own. Each Student's own Department adds them",
        ) from None
    except service.Duplicate:
        raise HTTPException(
            409, f"A Student with Matric Number {body.matric_number} already exists"
        ) from None
    return asdict(student)


# --- Course Registrations --------------------------------------------------------------

REGISTRATIONS = "/semesters/{semester_id}/courses/{course_id}/registrations"


@router.get(REGISTRATIONS)
def list_registrations(semester_id: int, course_id: int, department: HodDepartment, db: Db):
    try:
        rows = service.list_registrations(db, department, semester_id, course_id)
    except service.NotFound:
        raise HTTPException(404, NOT_YOURS) from None
    return [{**asdict(r.student), "registered_at": r.registered_at.isoformat()} for r in rows]


@router.post(REGISTRATIONS + "/prefill")
def prefill_registrations(
    semester_id: int, course_id: int, department: HodDepartment, db: Db, clock: Now
):
    try:
        added = service.prefill_registrations(db, department, semester_id, course_id, clock.now())
    except service.NotFound:
        raise HTTPException(404, NOT_YOURS) from None
    return {"added": added}


@router.put(REGISTRATIONS + "/{student_id}", status_code=204)
def register(
    semester_id: int,
    course_id: int,
    student_id: int,
    department: HodDepartment,
    db: Db,
    clock: Now,
):
    try:
        service.register(db, department, semester_id, course_id, student_id, clock.now())
    except service.NotFound:
        raise HTTPException(404, NOT_YOURS) from None
    return Response(status_code=204)


@router.delete(REGISTRATIONS + "/{student_id}", status_code=204)
def unregister(
    semester_id: int, course_id: int, student_id: int, department: HodDepartment, db: Db
):
    try:
        service.unregister(db, department, semester_id, course_id, student_id)
    except service.NotFound:
        raise HTTPException(404, NOT_YOURS) from None
    return Response(status_code=204)
