"""Ticket #6: Semesters, Courses, Lecturers, Students and Course Registrations; #16:
Promotion and Students leaving."""

from __future__ import annotations

import base64

from fastapi.testclient import TestClient

from tests.api.conftest import NGOZI, enroll
from tests.api.conftest import face as face_of
from tests.conftest import hod_of

FIRST_SEMESTER = {
    "name": "2026/2027 First Semester",
    "starts_on": "2026-10-05",
    "ends_on": "2027-02-26",
}


# --- Semesters ----------------------------------------------------------------


def test_hod_creates_a_semester_with_its_dates(central_pc, hod):
    r = central_pc.post("/api/semesters", json=FIRST_SEMESTER, headers=hod)
    assert r.status_code == 201
    assert central_pc.get("/api/semesters", headers=hod).json() == [
        {"id": r.json()["id"], **FIRST_SEMESTER}
    ]


def test_a_semester_must_end_after_it_starts(central_pc, hod):
    backwards = {**FIRST_SEMESTER, "ends_on": "2026-10-01"}
    r = central_pc.post("/api/semesters", json=backwards, headers=hod)
    assert r.status_code == 422
    assert central_pc.get("/api/semesters", headers=hod).json() == []


def test_a_semester_name_is_used_once_per_department(central_pc, hod):
    central_pc.post("/api/semesters", json=FIRST_SEMESTER, headers=hod)
    assert central_pc.post("/api/semesters", json=FIRST_SEMESTER, headers=hod).status_code == 409


def test_each_department_sees_only_its_own_semesters(central_pc, hod):
    central_pc.post("/api/semesters", json=FIRST_SEMESTER, headers=hod)
    assert central_pc.get("/api/semesters", headers=hod_of(central_pc, "EE")).json() == []


def test_semesters_need_an_hod_login(central_pc):
    assert central_pc.get("/api/semesters").status_code == 401


# --- Courses ------------------------------------------------------------------


COM_111 = {"code": "COM 111", "title": "Introduction to Computing", "level": "ND I"}


def test_hod_creates_a_course_for_their_department(central_pc, hod):
    r = central_pc.post("/api/courses", json=COM_111, headers=hod)
    assert r.status_code == 201
    assert central_pc.get("/api/courses", headers=hod).json() == [
        {"id": r.json()["id"], "department": "CS", **COM_111, "taught_to": ["CS"]}
    ]


def test_a_course_code_is_used_once_across_the_institute(central_pc, hod):
    central_pc.post("/api/courses", json=COM_111, headers=hod)
    same_code = {**COM_111, "code": "com 111", "title": "Something else"}
    r = central_pc.post("/api/courses", json=same_code, headers=hod_of(central_pc, "EE"))
    assert r.status_code == 409


def test_a_course_is_for_nd_i_or_nd_ii(central_pc, hod):
    r = central_pc.post("/api/courses", json={**COM_111, "level": "ND III"}, headers=hod)
    assert r.status_code == 422


def test_each_department_sees_only_its_own_courses(central_pc, hod):
    central_pc.post("/api/courses", json=COM_111, headers=hod)
    assert central_pc.get("/api/courses", headers=hod_of(central_pc, "WF")).json() == []


# --- Lecturers and Lecturer PINs ------------------------------------------------


def add_lecturer(client: TestClient, hod: dict[str, str], name: str = "Mrs Amina Bello") -> int:
    r = client.post("/api/lecturers", json={"name": name, "pin": "5170"}, headers=hod)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_hod_creates_a_lecturer_whose_pin_is_never_shown(central_pc, hod):
    lecturer = add_lecturer(central_pc, hod)
    assert central_pc.get("/api/lecturers", headers=hod).json() == [
        {"id": lecturer, "name": "Mrs Amina Bello"}
    ]


def test_a_lecturer_pin_is_four_digits(central_pc, hod):
    r = central_pc.post("/api/lecturers", json={"name": "Mr Musa", "pin": "51"}, headers=hod)
    assert r.status_code == 422


def test_each_department_sees_only_its_own_lecturers(central_pc, hod):
    add_lecturer(central_pc, hod)
    assert central_pc.get("/api/lecturers", headers=hod_of(central_pc, "AUT")).json() == []


def test_lecturers_can_find_their_name_to_change_their_pin(central_pc, hod):
    lecturer = add_lecturer(central_pc, hod)
    r = central_pc.get("/api/departments/CS/lecturers")
    assert r.json() == [{"id": lecturer, "name": "Mrs Amina Bello"}]


# --- Assigning a Lecturer to a Course for a Semester ------------------------------


def add_to_semester(client, hod, semester, course):
    return client.put(f"/api/semesters/{semester}/courses/{course}", headers=hod)


def semester_and_course(client: TestClient, hod: dict[str, str]) -> tuple[int, int]:
    """A Semester with COM 111 added to it."""
    semester = client.post("/api/semesters", json=FIRST_SEMESTER, headers=hod).json()["id"]
    course = client.post("/api/courses", json=COM_111, headers=hod).json()["id"]
    assert add_to_semester(client, hod, semester, course).status_code == 204
    return semester, course


def test_a_semester_runs_only_the_courses_added_to_it(central_pc, hod):
    semester, _ = semester_and_course(central_pc, hod)
    com_112 = {"code": "COM 112", "title": "Introduction to Programming", "level": "ND I"}
    central_pc.post("/api/courses", json=com_112, headers=hod)

    rows = central_pc.get(f"/api/semesters/{semester}/courses", headers=hod).json()
    assert [row["code"] for row in rows] == ["COM 111"]


def test_adding_a_course_to_a_semester_twice_changes_nothing(central_pc, hod):
    semester, course = semester_and_course(central_pc, hod)
    assert add_to_semester(central_pc, hod, semester, course).status_code == 204
    assert len(central_pc.get(f"/api/semesters/{semester}/courses", headers=hod).json()) == 1


def test_a_course_outside_the_semester_takes_no_lecturer_or_registrations(central_pc, hod):
    semester = central_pc.post("/api/semesters", json=FIRST_SEMESTER, headers=hod).json()["id"]
    course = central_pc.post("/api/courses", json=COM_111, headers=hod).json()["id"]
    lecturer = add_lecturer(central_pc, hod)
    student = add_student(central_pc, hod, "ND/CS/24/001")
    path = f"/api/semesters/{semester}/courses/{course}/registrations"

    assert assign(central_pc, hod, semester, course, lecturer).status_code == 404
    assert central_pc.post(f"{path}/prefill", headers=hod).status_code == 404
    assert central_pc.put(f"{path}/{student}", headers=hod).status_code == 404


def assign(client, hod, semester, course, lecturer):
    return client.put(
        f"/api/semesters/{semester}/courses/{course}/lecturer",
        json={"lecturer_id": lecturer},
        headers=hod,
    )


def test_hod_assigns_one_lecturer_per_course_per_semester(central_pc, hod):
    semester, course = semester_and_course(central_pc, hod)
    first = add_lecturer(central_pc, hod)
    second = add_lecturer(central_pc, hod, "Dr Chinedu Okafor")

    assert assign(central_pc, hod, semester, course, first).status_code == 204
    assert assign(central_pc, hod, semester, course, second).status_code == 204

    [row] = central_pc.get(f"/api/semesters/{semester}/courses", headers=hod).json()
    assert row["code"] == "COM 111"
    assert row["lecturer"] == {"id": second, "name": "Dr Chinedu Okafor"}


def test_a_course_starts_with_no_lecturer(central_pc, hod):
    semester, _ = semester_and_course(central_pc, hod)
    [row] = central_pc.get(f"/api/semesters/{semester}/courses", headers=hod).json()
    assert row["lecturer"] is None


def test_hod_cannot_assign_another_departments_lecturer(central_pc, hod):
    semester, course = semester_and_course(central_pc, hod)
    outsider = add_lecturer(central_pc, hod_of(central_pc, "EE"), "Engr Tunde Ade")
    assert assign(central_pc, hod, semester, course, outsider).status_code == 404


def test_hod_cannot_touch_another_departments_semester(central_pc, hod):
    semester, course = semester_and_course(central_pc, hod)
    ee = hod_of(central_pc, "EE")
    lecturer = add_lecturer(central_pc, ee, "Engr Tunde Ade")
    assert assign(central_pc, ee, semester, course, lecturer).status_code == 404
    assert central_pc.get(f"/api/semesters/{semester}/courses", headers=ee).status_code == 404


# --- Students (the record only; Face Enrollment is #7) ------------------------------


def add_student(client, hod, matric, level="ND I", name=None):
    r = client.post(
        "/api/students",
        json={"matric_number": matric, "name": name or f"Student {matric}", "level": level},
        headers=hod,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_hod_adds_a_student_to_their_department(central_pc, hod):
    student = add_student(central_pc, hod, "ND/CS/24/004", name="Ngozi Eze")
    assert central_pc.get("/api/students", headers=hod).json() == [
        {
            "id": student,
            "matric_number": "ND/CS/24/004",
            "name": "Ngozi Eze",
            "department": "CS",
            "level": "ND I",
            "left": None,
        }
    ]


def test_a_matric_number_belongs_to_one_student_only(central_pc, hod):
    add_student(central_pc, hod, "ND/CS/24/004")
    again = {"matric_number": "nd/cs/24/004", "name": "Someone Else", "level": "ND I"}
    assert central_pc.post("/api/students", json=again, headers=hod).status_code == 409
    ee = hod_of(central_pc, "EE")
    assert central_pc.post("/api/students", json=again, headers=ee).status_code == 409


def test_general_studies_has_no_students_of_its_own(central_pc):
    gns = hod_of(central_pc, "GNS")
    r = central_pc.post(
        "/api/students",
        json={"matric_number": "ND/GNS/24/001", "name": "Nobody", "level": "ND I"},
        headers=gns,
    )
    assert r.status_code == 409


def test_hods_see_their_own_students_and_general_studies_sees_everyone(central_pc, hod):
    add_student(central_pc, hod, "ND/CS/24/004")
    add_student(central_pc, hod_of(central_pc, "EE"), "ND/EE/24/010")

    assert [s["matric_number"] for s in central_pc.get("/api/students", headers=hod).json()] == [
        "ND/CS/24/004"
    ]
    gns = hod_of(central_pc, "GNS")
    everyone = central_pc.get("/api/students", headers=gns).json()
    assert sorted(s["matric_number"] for s in everyone) == ["ND/CS/24/004", "ND/EE/24/010"]


# --- Course Registrations ------------------------------------------------------------


def registrations(client, hod, semester, course):
    r = client.get(f"/api/semesters/{semester}/courses/{course}/registrations", headers=hod)
    assert r.status_code == 200, r.text
    return sorted(s["matric_number"] for s in r.json())


def prefill(client, hod, semester, course):
    return client.post(
        f"/api/semesters/{semester}/courses/{course}/registrations/prefill", headers=hod
    )


def test_registrations_prefill_from_the_courses_department_and_level(central_pc, hod):
    semester, course = semester_and_course(central_pc, hod)  # COM 111 is CS, ND I
    add_student(central_pc, hod, "ND/CS/24/001")
    add_student(central_pc, hod, "ND/CS/24/002")
    add_student(central_pc, hod, "ND/CS/23/050", level="ND II")
    add_student(central_pc, hod_of(central_pc, "EE"), "ND/EE/24/010")

    r = prefill(central_pc, hod, semester, course)

    assert r.json() == {"added": 2}
    assert registrations(central_pc, hod, semester, course) == ["ND/CS/24/001", "ND/CS/24/002"]


def test_prefilling_again_adds_only_new_students(central_pc, hod):
    semester, course = semester_and_course(central_pc, hod)
    add_student(central_pc, hod, "ND/CS/24/001")
    prefill(central_pc, hod, semester, course)
    add_student(central_pc, hod, "ND/CS/24/002")

    assert prefill(central_pc, hod, semester, course).json() == {"added": 1}


def test_a_registration_records_when_it_was_made(central_pc, hod, clock):
    semester, course = semester_and_course(central_pc, hod)
    add_student(central_pc, hod, "ND/CS/24/001")
    prefill(central_pc, hod, semester, course)

    [row] = central_pc.get(
        f"/api/semesters/{semester}/courses/{course}/registrations", headers=hod
    ).json()
    assert row["registered_at"] == clock.now().isoformat()


def test_hod_registers_a_carryover_student_and_removes_one(central_pc, hod):
    semester, course = semester_and_course(central_pc, hod)
    staying = add_student(central_pc, hod, "ND/CS/24/001")
    carryover = add_student(central_pc, hod, "ND/CS/23/050", level="ND II")
    prefill(central_pc, hod, semester, course)
    path = f"/api/semesters/{semester}/courses/{course}/registrations"

    assert central_pc.put(f"{path}/{carryover}", headers=hod).status_code == 204
    assert central_pc.delete(f"{path}/{staying}", headers=hod).status_code == 204

    assert registrations(central_pc, hod, semester, course) == ["ND/CS/23/050"]


def test_registering_a_student_twice_keeps_one_registration(central_pc, hod):
    semester, course = semester_and_course(central_pc, hod)
    student = add_student(central_pc, hod, "ND/CS/24/001")
    path = f"/api/semesters/{semester}/courses/{course}/registrations/{student}"
    central_pc.put(path, headers=hod)
    assert central_pc.put(path, headers=hod).status_code == 204
    assert registrations(central_pc, hod, semester, course) == ["ND/CS/24/001"]


def test_hod_cannot_register_another_departments_student(central_pc, hod):
    semester, course = semester_and_course(central_pc, hod)
    outsider = add_student(central_pc, hod_of(central_pc, "EE"), "ND/EE/24/010")
    path = f"/api/semesters/{semester}/courses/{course}/registrations/{outsider}"
    assert central_pc.put(path, headers=hod).status_code == 404


def test_general_studies_registers_students_from_every_department(central_pc, hod):
    add_student(central_pc, hod, "ND/CS/24/001")
    add_student(central_pc, hod, "ND/CS/23/050", level="ND II")
    ee_student = add_student(central_pc, hod_of(central_pc, "EE"), "ND/EE/24/010")
    late_starter = add_student(central_pc, hod_of(central_pc, "WF"), "ND/WF/23/007", level="ND II")

    gns = hod_of(central_pc, "GNS")
    semester = central_pc.post("/api/semesters", json=FIRST_SEMESTER, headers=gns).json()["id"]
    gns_101 = {"code": "GNS 101", "title": "Use of English I", "level": "ND I"}
    course = central_pc.post("/api/courses", json=gns_101, headers=gns).json()["id"]
    add_to_semester(central_pc, gns, semester, course)

    assert prefill(central_pc, gns, semester, course).json() == {"added": 2}
    path = f"/api/semesters/{semester}/courses/{course}/registrations"
    assert central_pc.put(f"{path}/{late_starter}", headers=gns).status_code == 204
    assert central_pc.delete(f"{path}/{ee_student}", headers=gns).status_code == 204

    assert registrations(central_pc, gns, semester, course) == ["ND/CS/24/001", "ND/WF/23/007"]


def test_other_hods_cannot_see_general_studies_registrations(central_pc, hod):
    gns = hod_of(central_pc, "GNS")
    semester = central_pc.post("/api/semesters", json=FIRST_SEMESTER, headers=gns).json()["id"]
    gns_101 = {"code": "GNS 101", "title": "Use of English I", "level": "ND I"}
    course = central_pc.post("/api/courses", json=gns_101, headers=gns).json()["id"]
    add_to_semester(central_pc, gns, semester, course)

    r = central_pc.get(f"/api/semesters/{semester}/courses/{course}/registrations", headers=hod)
    assert r.status_code == 404


# --- Courses taught to other Departments' Students (#28) ------------------------------


def ict_101_for_welding(client, hod) -> tuple[int, int]:
    """Computer Science runs ICT 101 for Welding/Fabrication's ND I Students."""
    semester = client.post("/api/semesters", json=FIRST_SEMESTER, headers=hod).json()["id"]
    ict_101 = {"code": "ICT 101", "title": "Introduction to Computing", "level": "ND I"}
    r = client.post("/api/courses", json={**ict_101, "taught_to": ["WF"]}, headers=hod)
    assert r.status_code == 201, r.text
    assert r.json()["taught_to"] == ["WF"]
    assert add_to_semester(client, hod, semester, r.json()["id"]).status_code == 204
    return semester, r.json()["id"]


def test_a_course_is_taught_to_its_own_departments_students_unless_told_otherwise(central_pc, hod):
    r = central_pc.post("/api/courses", json=COM_111, headers=hod)
    gns = hod_of(central_pc, "GNS")
    gns_101 = {"code": "GNS 101", "title": "Use of English I", "level": "ND I"}

    assert r.json()["taught_to"] == ["CS"]
    assert central_pc.post("/api/courses", json=gns_101, headers=gns).json()["taught_to"] == [
        "CS",
        "EE",
        "WF",
        "AUT",
    ]


def test_a_department_prefills_a_course_with_the_students_it_is_taught_to(central_pc, hod):
    welding = hod_of(central_pc, "WF")
    add_student(central_pc, welding, "ND/WF/24/001")
    add_student(central_pc, welding, "ND/WF/23/050", level="ND II")
    add_student(central_pc, hod, "ND/CS/24/001")
    semester, course = ict_101_for_welding(central_pc, hod)

    assert prefill(central_pc, hod, semester, course).json() == {"added": 1}
    assert registrations(central_pc, hod, semester, course) == ["ND/WF/24/001"]


def test_a_department_registers_one_student_from_a_department_its_course_is_taught_to(
    central_pc, hod
):
    welder = add_student(central_pc, hod_of(central_pc, "WF"), "ND/WF/23/050", level="ND II")
    electrician = add_student(central_pc, hod_of(central_pc, "EE"), "ND/EE/24/010")
    semester, course = ict_101_for_welding(central_pc, hod)
    path = f"/api/semesters/{semester}/courses/{course}/registrations"

    assert central_pc.put(f"{path}/{welder}", headers=hod).status_code == 204
    assert central_pc.put(f"{path}/{electrician}", headers=hod).status_code == 404
    assert registrations(central_pc, hod, semester, course) == ["ND/WF/23/050"]


def test_a_course_lists_the_students_it_can_register(central_pc, hod):
    add_student(central_pc, hod_of(central_pc, "WF"), "ND/WF/24/001")
    add_student(central_pc, hod_of(central_pc, "EE"), "ND/EE/24/010")
    add_student(central_pc, hod, "ND/CS/24/001")
    semester, course = ict_101_for_welding(central_pc, hod)

    r = central_pc.get(f"/api/semesters/{semester}/courses/{course}/students", headers=hod)

    assert r.status_code == 200, r.text
    assert [s["matric_number"] for s in r.json()] == ["ND/WF/24/001"]
    # Welding's HOD still owns the Student: Computer Science's own list is unchanged.
    own = central_pc.get("/api/students", headers=hod).json()
    assert [s["matric_number"] for s in own] == ["ND/CS/24/001"]


def test_hod_changes_who_a_course_is_taught_to(central_pc, hod):
    course = central_pc.post("/api/courses", json=COM_111, headers=hod).json()["id"]

    r = central_pc.put(
        f"/api/courses/{course}/taught-to", json={"taught_to": ["CS", "WF"]}, headers=hod
    )

    assert r.status_code == 200, r.text
    assert r.json()["taught_to"] == ["CS", "WF"]
    assert central_pc.get("/api/courses", headers=hod).json()[0]["taught_to"] == ["CS", "WF"]


def test_only_the_owning_department_changes_who_a_course_is_taught_to(central_pc, hod):
    course = central_pc.post("/api/courses", json=COM_111, headers=hod).json()["id"]
    welding = hod_of(central_pc, "WF")

    r = central_pc.put(
        f"/api/courses/{course}/taught-to", json={"taught_to": ["WF"]}, headers=welding
    )

    assert r.status_code == 404
    r = central_pc.put(f"/api/courses/{course}/taught-to", json={"taught_to": []}, headers=hod)
    assert r.status_code == 422


def test_a_department_a_course_is_taught_to_does_not_see_the_course(central_pc, hod):
    welding = hod_of(central_pc, "WF")
    add_student(central_pc, welding, "ND/WF/24/001")
    semester, course = ict_101_for_welding(central_pc, hod)
    base = f"/api/semesters/{semester}/courses/{course}"

    for path in (
        f"{base}/students",
        f"{base}/registrations",
        f"/api/semesters/{semester}/timetable",
    ):
        assert central_pc.get(path, headers=welding).status_code == 404, path
    assert central_pc.post(f"{base}/registrations/prefill", headers=welding).status_code == 404


def test_a_course_is_taught_only_to_departments_with_students(central_pc, hod):
    ict_101 = {"code": "ICT 101", "title": "Introduction to Computing", "level": "ND I"}
    for taught_to in (["GNS"], ["XYZ"], []):
        r = central_pc.post("/api/courses", json={**ict_101, "taught_to": taught_to}, headers=hod)
        assert r.status_code == 422, taught_to


# --- Promotion (#16) -------------------------------------------------------------------


def levels(client, hod) -> dict[str, str]:
    return {s["matric_number"]: s["level"] for s in client.get("/api/students", headers=hod).json()}


def promote(client, hod, students: list[int]):
    return client.post("/api/promotions", json={"student_ids": students}, headers=hod)


def test_promotion_moves_the_chosen_nd_i_students_to_nd_ii_and_leaves_the_rest(central_pc, hod):
    ngozi = add_student(central_pc, hod, "ND/CS/24/001")
    ibrahim = add_student(central_pc, hod, "ND/CS/24/002")
    add_student(central_pc, hod, "ND/CS/24/003")  # repeating ND I: the HOD leaves them out

    r = promote(central_pc, hod, [ngozi, ibrahim])

    assert r.status_code == 200, r.text
    assert r.json() == {"promoted": 2}
    assert levels(central_pc, hod) == {
        "ND/CS/24/001": "ND II",
        "ND/CS/24/002": "ND II",
        "ND/CS/24/003": "ND I",
    }


def test_only_nd_i_students_can_be_promoted(central_pc, hod):
    ngozi = add_student(central_pc, hod, "ND/CS/24/001")
    finalist = add_student(central_pc, hod, "ND/CS/23/050", level="ND II", name="Tolu Adeyemi")

    r = promote(central_pc, hod, [ngozi, finalist])

    assert r.status_code == 409
    assert "Tolu Adeyemi (ND/CS/23/050)" in r.json()["detail"]
    assert levels(central_pc, hod)["ND/CS/24/001"] == "ND I"  # nobody promoted


def test_hods_promote_only_their_own_students(central_pc, hod):
    ngozi = add_student(central_pc, hod, "ND/CS/24/001")
    welder = add_student(central_pc, hod_of(central_pc, "WF"), "ND/WF/24/001")

    assert promote(central_pc, hod, [ngozi, welder]).status_code == 404
    assert promote(central_pc, hod_of(central_pc, "GNS"), [ngozi]).status_code == 404
    assert levels(central_pc, hod)["ND/CS/24/001"] == "ND I"


def test_promoted_students_keep_their_face_enrollment(central_pc, hod, face_engine):
    ngozi = add_student(central_pc, hod, "ND/CS/24/001")
    enroll(central_pc, hod, face_engine, ngozi, "ngozi", NGOZI)

    promote(central_pc, hod, [ngozi])

    [enrollment] = central_pc.get("/api/face-enrollments", headers=hod).json()
    assert (enrollment["student_id"], enrollment["snapshots"]) == (ngozi, 3)
    assert central_pc.get(f"/api/students/{ngozi}/face-photo", headers=hod).content == b"ngozi-1"


# --- Students leaving (#16) ------------------------------------------------------------


def leave(client, hod, student: int, reason: str = "graduated"):
    return client.put(f"/api/students/{student}/departure", json={"reason": reason}, headers=hod)


def test_marking_a_student_as_left_deletes_their_face_data(central_pc, hod, face_engine, clock):
    ngozi = add_student(central_pc, hod, "ND/CS/24/001", name="Ngozi Eze")
    enroll(central_pc, hod, face_engine, ngozi, "ngozi", NGOZI)

    r = leave(central_pc, hod, ngozi, "withdrawn")

    assert r.status_code == 200, r.text
    assert r.json()["left"] == {"reason": "withdrawn", "left_at": clock.now().isoformat()}
    assert central_pc.get("/api/face-enrollments", headers=hod).json() == []
    assert central_pc.get(f"/api/students/{ngozi}/face-photo", headers=hod).status_code == 404
    [listed] = central_pc.get("/api/students", headers=hod).json()
    assert (listed["matric_number"], listed["left"]["reason"]) == ("ND/CS/24/001", "withdrawn")


def test_a_departed_students_face_vectors_are_gone(central_pc, hod, face_engine):
    """A new Student with the very same face is no longer a Look-alike of theirs."""
    ngozi = add_student(central_pc, hod, "ND/CS/24/001")
    enroll(central_pc, hod, face_engine, ngozi, "ngozi", NGOZI)
    leave(central_pc, hod, ngozi)
    newcomer = add_student(central_pc, hod, "ND/CS/25/001")

    enroll(central_pc, hod, face_engine, newcomer, "newcomer", NGOZI)  # asserts 201

    [enrollment] = central_pc.get("/api/face-enrollments", headers=hod).json()
    assert enrollment["student_id"] == newcomer


def test_a_student_leaves_by_graduating_withdrawing_or_being_expelled(central_pc, hod):
    for n, reason in enumerate(("graduated", "withdrawn", "expelled"), start=1):
        student = add_student(central_pc, hod, f"ND/CS/24/00{n}")
        assert leave(central_pc, hod, student, reason).status_code == 200, reason
    student = add_student(central_pc, hod, "ND/CS/24/009")
    assert leave(central_pc, hod, student, "suspended").status_code == 422


def test_a_student_who_has_left_cannot_leave_again(central_pc, hod):
    ngozi = add_student(central_pc, hod, "ND/CS/24/001")
    leave(central_pc, hod, ngozi)

    r = leave(central_pc, hod, ngozi, "expelled")

    assert r.status_code == 409
    assert central_pc.get("/api/students", headers=hod).json()[0]["left"]["reason"] == "graduated"


def test_hods_mark_only_their_own_students_as_left(central_pc, hod):
    welder = add_student(central_pc, hod_of(central_pc, "WF"), "ND/WF/24/001")

    assert leave(central_pc, hod, welder).status_code == 404
    assert leave(central_pc, hod_of(central_pc, "GNS"), welder).status_code == 404
    assert leave(central_pc, hod, 999).status_code == 404


def test_a_student_who_has_left_is_not_promoted_enrolled_or_registered(
    central_pc, hod, face_engine
):
    semester, course = semester_and_course(central_pc, hod)  # COM 111, ND I
    gone = add_student(central_pc, hod, "ND/CS/24/001", name="Ngozi Eze")
    add_student(central_pc, hod, "ND/CS/24/002")
    leave(central_pc, hod, gone)
    base = f"/api/semesters/{semester}/courses/{course}"

    assert promote(central_pc, hod, [gone]).status_code == 409
    assert central_pc.put(f"{base}/registrations/{gone}", headers=hod).status_code == 409
    assert prefill(central_pc, hod, semester, course).json() == {"added": 1}
    registrable = central_pc.get(f"{base}/students", headers=hod).json()
    assert [s["matric_number"] for s in registrable] == ["ND/CS/24/002"]
    for n in (1, 2, 3):
        face_engine.script(f"gone-{n}", face_of(*NGOZI))
    r = central_pc.put(
        f"/api/students/{gone}/face-enrollment",
        json={
            "id_card_checked": True,
            "consent_given": True,
            "snapshots": [base64.b64encode(f"gone-{n}".encode()).decode() for n in (1, 2, 3)],
        },
        headers=hod,
    )
    assert r.status_code == 409
    assert "Ngozi Eze" in r.json()["detail"]
