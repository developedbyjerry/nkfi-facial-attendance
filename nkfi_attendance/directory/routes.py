from __future__ import annotations

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from nkfi_attendance.access.service import Access
from nkfi_attendance.clock import Clock
from nkfi_attendance.db.database import Database
from nkfi_attendance.deps import (
    current_department,
    get_access,
    get_clock,
    get_db,
    not_found,
    own_department,
    require_central_pc,
)
from nkfi_attendance.directory import service
from nkfi_attendance.directory.models import (
    AssignmentRequest,
    CourseRequest,
    DepartureRequest,
    LecturerRequest,
    PromotionRequest,
    SemesterRequest,
    StudentRequest,
    TaughtToRequest,
)
from nkfi_attendance.timetable import service as timetable

router = APIRouter(prefix="/api", tags=["directory"])

HodDepartment = Annotated[str, Depends(current_department)]
Db = Annotated[Database, Depends(get_db)]
ClockDep = Annotated[Clock, Depends(get_clock)]


# --- Departments -------------------------------------------------------------------


@router.get("/departments", dependencies=[Depends(require_central_pc)])
def list_departments(db: Db):
    return [asdict(d) for d in service.list_departments(db)]


@router.get("/departments/{code}")
def get_department(db: Db, code: str = Depends(own_department)):
    try:
        d = service.get_department(db, code)
    except service.UnknownDepartment:
        raise HTTPException(404, "No such Department") from None
    return {"code": d.code, "name": d.name}


@router.get("/departments/{code}/lecturers", dependencies=[Depends(require_central_pc)])
def lecturers_of_department(code: str, db: Db):
    """Names only, with no login, so a Lecturer can find themselves to change their PIN."""
    return [asdict(lecturer) for lecturer in service.list_lecturers(db, code)]


# --- Semesters ---------------------------------------------------------------------


def semester_json(s: service.Semester) -> dict[str, object]:
    return {**asdict(s), "starts_on": s.starts_on.isoformat(), "ends_on": s.ends_on.isoformat()}


@router.get("/semesters")
def list_semesters(department: HodDepartment, db: Db):
    return [semester_json(s) for s in service.list_semesters(db, department)]


@router.post("/semesters", status_code=201)
def create_semester(body: SemesterRequest, department: HodDepartment, db: Db):
    try:
        s = service.create_semester(db, department, body.name, body.starts_on, body.ends_on)
    except service.Duplicate:
        raise HTTPException(
            409, f"Your Department already has a Semester called {body.name}. Choose another name"
        ) from None
    return semester_json(s)


# --- Courses -----------------------------------------------------------------------


@router.get("/courses")
def list_courses(department: HodDepartment, db: Db):
    return [asdict(c) for c in service.list_courses(db, department)]


@router.post("/courses", status_code=201)
def create_course(body: CourseRequest, department: HodDepartment, db: Db):
    try:
        c = service.create_course(db, department, body.code, body.title, body.level, body.taught_to)
    except service.UnknownDepartment:
        raise taught_to_unknown() from None
    except service.Duplicate:
        raise HTTPException(
            409,
            f"{body.code} already exists. Each course code is used once across NKFI:"
            " check the code, or ask the HOD who owns it",
        ) from None
    return asdict(c)


@router.put("/courses/{course_id}/taught-to")
def change_taught_to(course_id: int, body: TaughtToRequest, department: HodDepartment, db: Db):
    try:
        return asdict(service.change_taught_to(db, department, course_id, body.taught_to))
    except service.UnknownDepartment:
        raise taught_to_unknown() from None
    except service.NotFound:
        raise not_found() from None


def taught_to_unknown() -> HTTPException:
    return HTTPException(
        422,
        "Choose who the Course is taught to from Departments with Students:"
        f" {', '.join(service.STUDENT_DEPARTMENTS)}",
    )


# --- Lecturers ---------------------------------------------------------------------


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
            409,
            f"Your Department already has a Lecturer called {body.name}."
            " Add a title or middle name to tell them apart",
        ) from None
    return asdict(lecturer)


# --- The Courses a Semester runs -------------------------------------------------------

SEMESTER_COURSE = "/semesters/{semester_id}/courses/{course_id}"


@router.get("/semesters/{semester_id}/courses")
def semester_courses(semester_id: int, department: HodDepartment, db: Db):
    try:
        rows = service.semester_courses(db, department, semester_id)
    except service.NotFound:
        raise not_found() from None
    return [
        {
            **asdict(row.course),
            "lecturer": asdict(row.lecturer) if row.lecturer else None,
            "registered": row.registered,
        }
        for row in rows
    ]


@router.put(SEMESTER_COURSE, status_code=204)
def add_course_to_semester(semester_id: int, course_id: int, department: HodDepartment, db: Db):
    try:
        service.add_course_to_semester(db, department, semester_id, course_id)
    except service.NotFound:
        raise not_found() from None
    return Response(status_code=204)


@router.put(SEMESTER_COURSE + "/lecturer", status_code=204)
def assign_lecturer(
    semester_id: int, course_id: int, body: AssignmentRequest, department: HodDepartment, db: Db
):
    try:
        service.assign_lecturer(db, department, semester_id, course_id, body.lecturer_id)
    except service.NotFound:
        raise not_found() from None
    except timetable.LecturerBusy as busy:
        times = busy.times
        raise HTTPException(
            409,
            f"{busy.lecturer_name} already teaches {busy.course_code} on"
            f" {times.day.capitalize()} from {times.starts_at} to {times.ends_at}, when"
            f" {busy.assigning_code} has a Lecture Slot. Move one of the two Lecture Slots first.",
        ) from None
    return Response(status_code=204)


# --- Students ----------------------------------------------------------------------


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
            "General Studies has no Students of its own."
            " Ask the Student's own Department to add them",
        ) from None
    except service.Duplicate:
        raise HTTPException(
            409,
            f"A Student with Matric Number {body.matric_number} already exists."
            " Check the number on their school ID card",
        ) from None
    return asdict(student)


@router.put("/students/{student_id}/departure")
def record_departure(
    student_id: int, body: DepartureRequest, department: HodDepartment, db: Db, clock: ClockDep
):
    try:
        student = service.record_departure(db, department, student_id, body.reason, clock.now())
    except service.NotFound:
        raise not_found() from None
    except service.HasLeft as error:
        raise has_left(error, "Their record stays as it is") from None
    return asdict(student)


def has_left(error: service.HasLeft, what_now: str) -> HTTPException:
    """409 for something that can't be done for a Student who has left NKFI."""
    s = error.student
    assert s.left is not None  # noqa: S101 - HasLeft is raised only for them
    return HTTPException(
        409, f"{s.name} ({s.matric_number}) has left NKFI ({s.left.reason}). {what_now}"
    )


@router.post("/promotions")
def promote(body: PromotionRequest, department: HodDepartment, db: Db):
    try:
        promoted = service.promote(db, department, body.student_ids)
    except service.NotFound:
        raise not_found() from None
    except service.HasLeft as error:
        raise has_left(error, "Untick them and promote the rest. Nobody was promoted") from None
    except service.NotPromotable as error:
        names = ", ".join(f"{s.name} ({s.matric_number})" for s in error.students)
        verb = "isn't" if len(error.students) == 1 else "aren't"
        raise HTTPException(
            409,
            f"Only ND I Students can be promoted, and {names} {verb} in ND I."
            " Untick them and promote the rest. Nobody was promoted",
        ) from None
    return {"promoted": promoted}


# --- Course Registrations --------------------------------------------------------------

COURSE_REGISTRATIONS = SEMESTER_COURSE + "/registrations"


@router.get(COURSE_REGISTRATIONS)
def list_course_registrations(semester_id: int, course_id: int, department: HodDepartment, db: Db):
    try:
        rows = service.list_course_registrations(db, department, semester_id, course_id)
    except service.NotFound:
        raise not_found() from None
    return [{**asdict(r.student), "registered_at": r.registered_at.isoformat()} for r in rows]


@router.get(SEMESTER_COURSE + "/students")
def registrable_students(semester_id: int, course_id: int, department: HodDepartment, db: Db):
    """The Students the Course can register: those of the Departments it is taught to."""
    try:
        students = service.registrable_students(db, department, semester_id, course_id)
    except service.NotFound:
        raise not_found() from None
    return [asdict(s) for s in students]


@router.post(COURSE_REGISTRATIONS + "/prefill")
def prefill_course_registrations(
    semester_id: int, course_id: int, department: HodDepartment, db: Db, clock: ClockDep
):
    try:
        added = service.prefill_course_registrations(
            db, department, semester_id, course_id, clock.now()
        )
    except service.NotFound:
        raise not_found() from None
    return {"added": added}


@router.put(COURSE_REGISTRATIONS + "/{student_id}", status_code=204)
def add_course_registration(
    semester_id: int,
    course_id: int,
    student_id: int,
    department: HodDepartment,
    db: Db,
    clock: ClockDep,
):
    try:
        service.add_course_registration(
            db, department, semester_id, course_id, student_id, clock.now()
        )
    except service.NotFound:
        raise not_found() from None
    except service.HasLeft as error:
        raise has_left(error, "Only Students still at NKFI can be registered") from None
    return Response(status_code=204)


@router.delete(COURSE_REGISTRATIONS + "/{student_id}", status_code=204)
def remove_course_registration(
    semester_id: int, course_id: int, student_id: int, department: HodDepartment, db: Db
):
    try:
        service.remove_course_registration(db, department, semester_id, course_id, student_id)
    except service.NotFound:
        raise not_found() from None
    return Response(status_code=204)
