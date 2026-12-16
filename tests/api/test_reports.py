"""Attendance Rate and Exam Eligibility (#13): the Semester summary the HOD reads on the
Central PC, counted from the Class Sessions imported from Session Files."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.api.conftest import OKAFORS_PIN
from tests.api.test_class_sessions import opened, turn_and_scan
from tests.api.test_devices import (
    CURRENT_SEMESTER,
    add_lecturer,
    add_student,
    build_pack,
    install_key,
    load_pack,
    post,
    register_device,
    run_course,
)
from tests.api.test_session_files import close, imported, session_file
from tests.conftest import hod_of, login, machine


def hold(
    central_pc: TestClient,
    hod: dict[str, str],
    device: TestClient,
    lecture: dict[str, int],
    clock,
    scanned: tuple[str, ...] = (),
    by_hand: tuple[str, ...] = (),
) -> dict:
    """A Class Session of COM 111 on the laptop, from now for 90 minutes: `scanned` Students
    recognised, `by_hand` given Manual Marks, the rest Absent. Its Session File is imported."""
    session = opened(device, lecture)
    for who in scanned:
        clock.advance(minutes=1)
        turn_and_scan(device, session, who)
    for who in by_hand:
        clock.advance(minutes=1)
        r = device.post(
            f"/api/class-sessions/{session['id']}/manual-marks",
            json={
                "student_id": lecture[who],
                "reason": "Camera can't see them",
                "pin": OKAFORS_PIN,
            },
        )
        assert r.status_code == 201, r.text
    clock.advance(minutes=90 - len(scanned) - len(by_hand))
    close(device, session)
    return imported(central_pc, hod, session_file(device, session))["class_session"]


def next_day(central_pc: TestClient, clock) -> dict[str, str]:
    """08:00 the next day. The HOD's login has ended overnight: their headers anew."""
    clock.advance(days=1, minutes=-90)
    return login(central_pc, "CS", "4821")


def summary(central_pc: TestClient, hod: dict[str, str], semester: int) -> dict:
    r = central_pc.get(f"/api/semesters/{semester}/attendance-summary", headers=hod)
    assert r.status_code == 200, r.text
    return r.json()


def course_in(found: dict, code: str) -> dict:
    return next(c for c in found["courses"] if c["course"]["code"] == code)


def row_of(course: dict, student: int) -> dict:
    return next(s for s in course["students"] if s["student"]["id"] == student)


def test_the_summary_shows_each_registered_students_attendance_rate_per_course(
    central_pc, hod, capture_device, lecture, clock
):
    hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi", "ibrahim"))
    hod = next_day(central_pc, clock)
    hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))

    found = summary(central_pc, hod, lecture["semester"])

    assert found["semester"] == {"id": lecture["semester"], "name": "2026/2027 First"}
    com111 = course_in(found, "COM 111")
    assert com111["class_sessions"] == 2
    rates = {
        s["student"]["name"]: (s["present"], s["class_sessions"], s["attendance_rate"])
        for s in com111["students"]
    }
    assert rates == {
        "Ngozi Eze": (2, 2, 1.0),
        "Ibrahim Sani": (1, 2, 0.5),
        "Kemi Ajayi": (0, 2, 0.0),
    }


def test_students_below_75_percent_are_flagged_as_not_having_exam_eligibility(
    central_pc, hod, capture_device, lecture, clock
):
    for scanned in (("ngozi", "ibrahim"), ("ngozi", "ibrahim"), ("ngozi", "ibrahim"), ("ngozi",)):
        hold(central_pc, hod, capture_device, lecture, clock, scanned=scanned)
        clock.advance(minutes=10)
    hold(central_pc, hod, capture_device, lecture, clock, by_hand=("kemi",))

    com111 = course_in(summary(central_pc, hod, lecture["semester"]), "COM 111")

    eligible = {
        s["student"]["name"]: (s["present"], s["class_sessions"], s["exam_eligible"])
        for s in com111["students"]
    }
    assert eligible == {
        "Ngozi Eze": (4, 5, True),  # 80%
        "Ibrahim Sani": (3, 5, False),  # 60%
        "Kemi Ajayi": (1, 5, False),
    }


def test_exactly_75_percent_is_enough_for_exam_eligibility(
    central_pc, hod, capture_device, lecture, clock
):
    for scanned in (("ngozi",), ("ngozi",), ("ngozi",), ()):
        hold(central_pc, hod, capture_device, lecture, clock, scanned=scanned)
        clock.advance(minutes=10)

    ngozi = row_of(
        course_in(summary(central_pc, hod, lecture["semester"]), "COM 111"), lecture["ngozi"]
    )

    assert (ngozi["attendance_rate"], ngozi["exam_eligible"]) == (0.75, True)


def test_a_course_without_class_sessions_yet_decides_no_exam_eligibility(
    central_pc, hod, capture_device, lecture
):
    com111 = course_in(summary(central_pc, hod, lecture["semester"]), "COM 111")

    assert com111["class_sessions"] == 0
    ngozi = row_of(com111, lecture["ngozi"])
    assert (ngozi["attendance_rate"], ngozi["exam_eligible"]) == (None, None)


def register_late(central_pc, hod, lecture: dict[str, int], matric: str, name: str) -> int:
    """A Student added and registered on COM 111 now, after the Semester began."""
    student = add_student(central_pc, hod, matric, name)
    path = f"/api/semesters/{lecture['semester']}/courses/{lecture['com111']}/registrations"
    assert central_pc.put(f"{path}/{student}", headers=hod).status_code == 204
    return student


def test_class_sessions_before_a_students_course_registration_dont_count_for_them(
    central_pc, hod, capture_device, lecture, clock
):
    hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))
    hod = next_day(central_pc, clock)
    clock.advance(hours=-1)  # 07:00, before the day's Class Session
    tunde = register_late(central_pc, hod, lecture, "ND/CS/24/009", "Tunde Bello")
    load_pack(capture_device, build_pack(central_pc, hod, lecture["laptop"]))
    clock.advance(hours=1)
    hold(central_pc, hod, capture_device, {**lecture, "tunde": tunde}, clock, by_hand=("tunde",))

    com111 = course_in(summary(central_pc, hod, lecture["semester"]), "COM 111")

    assert com111["class_sessions"] == 2
    late = row_of(com111, tunde)
    assert (late["present"], late["class_sessions"], late["exam_eligible"]) == (1, 1, True)
    assert row_of(com111, lecture["ngozi"])["class_sessions"] == 2


def test_a_class_session_held_earlier_on_the_day_of_registration_counts(
    central_pc, hod, capture_device, lecture, clock
):
    hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))  # to 09:30
    clock.advance(hours=1)
    tunde = register_late(central_pc, hod, lecture, "ND/CS/24/009", "Tunde Bello")

    late = row_of(course_in(summary(central_pc, hod, lecture["semester"]), "COM 111"), tunde)

    assert (late["present"], late["class_sessions"], late["attendance_rate"]) == (0, 1, 0.0)


# --- Whose summary --------------------------------------------------------------------------


def test_another_departments_semester_is_not_found(central_pc, hod, lecture):
    r = central_pc.get(
        f"/api/semesters/{lecture['semester']}/attendance-summary", headers=hod_of(central_pc, "EE")
    )

    assert r.status_code == 404


def test_general_studies_courses_appear_for_the_general_studies_hod_only(central_pc, hod, lecture):
    gns = hod_of(central_pc, "GNS")
    semester = post(central_pc, "/api/semesters", CURRENT_SEMESTER, gns)["id"]
    lecturer = add_lecturer(central_pc, gns, "Mrs Funke Adeyemi")
    run_course(central_pc, gns, semester, "GNS 101", lecturer, [lecture["ngozi"]])

    theirs = summary(central_pc, gns, semester)
    ours = summary(central_pc, hod, lecture["semester"])

    gns101 = course_in(theirs, "GNS 101")
    assert [s["student"]["matric_number"] for s in gns101["students"]] == ["ND/CS/24/001"]
    assert gns101["students"][0]["student"]["department"] == "CS"
    assert [c["course"]["code"] for c in theirs["courses"]] == ["GNS 101"]
    assert [c["course"]["code"] for c in ours["courses"]] == ["COM 111"]


# --- What the HOD should look at --------------------------------------------------------------


def test_manual_marks_are_shown_with_their_reasons(central_pc, hod, capture_device, lecture, clock):
    held = hold(
        central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",), by_hand=("kemi",)
    )

    com111 = course_in(summary(central_pc, hod, lecture["semester"]), "COM 111")

    assert row_of(com111, lecture["kemi"])["manual_marks"] == [
        {"opened_at": held["opened_at"], "reason": "Camera can't see them", "paper": False}
    ]
    assert row_of(com111, lecture["ngozi"])["manual_marks"] == []


def test_class_sessions_with_timing_flags_are_shown(
    central_pc, hod, capture_device, lecture, clock
):
    fine = hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))
    session = opened(capture_device, lecture)
    clock.advance(minutes=-30)  # the laptop's clock reset after a power cut
    close(capture_device, session)
    content = session_file(capture_device, session)
    clock.advance(hours=1)  # brought to the Central PC later
    flagged = imported(central_pc, hod, content)["class_session"]

    com111 = course_in(summary(central_pc, hod, lecture["semester"]), "COM 111")

    assert com111["class_sessions"] == 2
    assert com111["flagged_class_sessions"] == [
        {
            "id": flagged["id"],
            "opened_at": flagged["opened_at"],
            "timing_flags": ["clock_went_back"],
        }
    ]
    assert fine["id"] != flagged["id"]


def test_a_class_session_dated_after_its_import_is_shown_flagged(
    central_pc, hod, capture_device, lecture, clock
):
    session = opened(capture_device, lecture)
    clock.advance(minutes=90)
    close(capture_device, session)
    content = session_file(capture_device, session)
    clock.advance(hours=-3)  # the Central PC's clock is now before the lecture
    imported(central_pc, hod, content)

    com111 = course_in(summary(central_pc, hod, lecture["semester"]), "COM 111")

    assert [f["timing_flags"] for f in com111["flagged_class_sessions"]] == [["dated_after_import"]]


# --- Their Students on other Departments' Courses (ADR-0004) -----------------------------------


@pytest.fixture
def gns101(tmp_path, central_pc, hod, lecture, clock, face_engine) -> dict:
    """General Studies runs GNS 101 this Semester for Ngozi and Kemi of Computer Science and an
    Electrical/Electronic Student. Mrs Adeyemi's laptop held one Class Session of it, at which
    only Ngozi was marked, by hand."""
    gns = hod_of(central_pc, "GNS")
    ee_student = add_student(central_pc, hod_of(central_pc, "EE"), "ND/EE/24/010", "Musa Bala")
    semester = post(central_pc, "/api/semesters", {**CURRENT_SEMESTER, "name": "GNS First"}, gns)[
        "id"
    ]
    adeyemi = add_lecturer(central_pc, gns, "Mrs Funke Adeyemi")
    students = [lecture["ngozi"], lecture["kemi"], ee_student]
    course = run_course(central_pc, gns, semester, "GNS 101", adeyemi, students)
    laptop = register_device(central_pc, gns, adeyemi, "Mrs Adeyemi's laptop")
    with machine(tmp_path / "gns-laptop", clock, face_engine) as device:
        assert device.post("/api/setup", json={"role": "capture_device"}).status_code == 201
        assert install_key(device, laptop).status_code == 201
        assert load_pack(device, build_pack(central_pc, gns, laptop["id"])).status_code == 200
        gns_lecture = {"semester": semester, "com111": course, "ngozi": lecture["ngozi"]}
        hold(central_pc, gns, device, gns_lecture, clock, by_hand=("ngozi",))
    return {"semester": semester, "course": course, "ee_student": ee_student}


def test_hods_see_their_own_students_rates_on_courses_other_departments_teach_them(
    central_pc, hod, lecture, gns101
):
    found = summary(central_pc, hod, lecture["semester"])

    assert [c["course"]["code"] for c in found["courses"]] == ["COM 111"]
    [theirs] = found["taught_by_others"]
    assert theirs["department"] == {"code": "GNS", "name": "General Studies"}
    assert theirs["semester"] == {"id": gns101["semester"], "name": "GNS First"}
    assert theirs["course"]["code"] == "GNS 101"
    assert theirs["class_sessions"] == 1
    rates = {s["student"]["name"]: (s["present"], s["exam_eligible"]) for s in theirs["students"]}
    assert rates == {"Ngozi Eze": (1, True), "Kemi Ajayi": (0, False)}


def test_other_departments_courses_show_only_in_semesters_overlapping_theirs(
    central_pc, lecture, gns101
):
    ee = hod_of(central_pc, "EE")
    other = post(central_pc, "/api/semesters", {**CURRENT_SEMESTER, "name": "EE First"}, ee)["id"]
    [gns] = summary(central_pc, ee, other)["taught_by_others"]
    assert [s["student"]["name"] for s in gns["students"]] == ["Musa Bala"]

    later = {"name": "EE Second", "starts_on": "2027-03-15", "ends_on": "2027-07-30"}
    after = post(central_pc, "/api/semesters", later, ee)["id"]
    assert summary(central_pc, ee, after)["taught_by_others"] == []
