"""Attendance Rate and Exam Eligibility (#13): the Semester summary the HOD reads on the
Central PC, counted from the Class Sessions imported from Session Files."""

from __future__ import annotations

import io
import re
import unicodedata
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pypdf import PdfReader

from nkfi_attendance.reports.pdf import WINDOWS_FONTS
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
from tests.api.test_timetable import around_now, timetable_com111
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


def test_a_student_who_has_left_keeps_their_past_attendance_by_matric_number(
    central_pc, hod, capture_device, lecture, clock
):
    """Class Sessions after they left don't count, even on a laptop with an older pack."""
    hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))
    r = central_pc.put(
        f"/api/students/{lecture['ngozi']}/departure", json={"reason": "withdrawn"}, headers=hod
    )
    assert r.status_code == 200, r.text
    hod = next_day(central_pc, clock)
    hold(central_pc, hod, capture_device, lecture, clock, scanned=("ibrahim",))

    com111 = course_in(summary(central_pc, hod, lecture["semester"]), "COM 111")

    ngozi = row_of(com111, lecture["ngozi"])
    assert ngozi["student"]["matric_number"] == "ND/CS/24/001"
    assert (ngozi["present"], ngozi["class_sessions"], ngozi["attendance_rate"]) == (1, 1, 1.0)
    ibrahim = row_of(com111, lecture["ibrahim"])
    assert (ibrahim["present"], ibrahim["class_sessions"]) == (1, 2)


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


def test_a_class_session_imported_after_its_lecture_was_typed_in_on_paper_is_shown(
    central_pc, hod, capture_device, lecture, clock
):
    """Counted twice until the HOD voids one: the summary says which two."""
    session = opened(capture_device, lecture)
    clock.advance(minutes=90)
    close(capture_device, session)
    clock.advance(hours=2)
    r = central_pc.post(
        f"/api/semesters/{lecture['semester']}/paper-class-sessions",
        json={
            "course_id": lecture["com111"],
            "opened_at": "2027-01-11T09:00:00+01:00",
            "closed_at": "2027-01-11T10:30:00+01:00",
            "present_student_ids": [lecture["ngozi"]],
            "reason": "The laptop wouldn't start",
        },
        headers=hod,
    )
    assert r.status_code == 201, r.text
    paper = r.json()
    scanned = imported(central_pc, hod, session_file(capture_device, session))["class_session"]

    com111 = course_in(summary(central_pc, hod, lecture["semester"]), "COM 111")

    assert com111["class_sessions"] == 2
    assert com111["paper_duplicates"] == [
        {
            "id": scanned["id"],
            "opened_at": scanned["opened_at"],
            "paper_class_session": {"id": paper["id"], "opened_at": paper["opened_at"]},
        }
    ]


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


# --- Attendance Sheets and Verification Codes (#15) ---------------------------------------------


def sheet(central_pc: TestClient, hod: dict[str, str], path: str, extension: str):
    """Download an Attendance Sheet: the response, whose content is the file."""
    r = central_pc.get(f"{path}/sheet.{extension}", headers=hod)
    assert r.status_code == 200, r.text
    return r


def excel_text(content: bytes) -> list[list[str]]:
    """Every non-empty row of the workbook's only worksheet, as text."""
    workbook = load_workbook(io.BytesIO(content))
    [worksheet] = workbook.worksheets
    return [
        [str(cell) for cell in row if cell is not None]
        for row in worksheet.iter_rows(values_only=True)
        if any(cell is not None for cell in row)
    ]


def pdf_text(content: bytes) -> str:
    """All the text of every page, each run of spaces and line breaks made one space."""
    pages = PdfReader(io.BytesIO(content)).pages
    return " ".join(" ".join(page.extract_text() for page in pages).split())


def test_a_class_sessions_excel_sheet_shows_its_course_date_time_lecturer_and_marks(
    central_pc, hod, capture_device, lecture, clock
):
    held = hold(
        central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",), by_hand=("kemi",)
    )

    r = sheet(central_pc, hod, f"/api/held-class-sessions/{held['id']}", "xlsx")

    assert r.headers["content-type"] == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "COM 111" in r.headers["content-disposition"]
    rows = excel_text(r.content)
    details = {row[0]: row[1] for row in rows if len(row) == 2}
    assert details["Course"] == "COM 111: COM 111"
    assert details["Lecturer"] == "Dr Chinedu Okafor"
    assert details["Date"] == "Mon 11 Jan 2027"
    assert details["Present"] == "2 of 3"
    marks = {row[0]: row[1:] for row in rows if row[0].startswith("ND/CS/")}
    assert marks == {
        "ND/CS/24/001": ["Ngozi Eze", "Present", "Recognised"],
        "ND/CS/24/002": ["Ibrahim Sani", "Absent"],
        "ND/CS/24/003": ["Kemi Ajayi", "Present", "Manual Mark: Camera can't see them"],
    }


def test_a_class_sessions_pdf_sheet_shows_its_course_date_lecturer_and_marks(
    central_pc, hod, capture_device, lecture, clock
):
    held = hold(central_pc, hod, capture_device, lecture, clock, by_hand=("kemi",))

    r = sheet(central_pc, hod, f"/api/held-class-sessions/{held['id']}", "pdf")

    assert r.headers["content-type"] == "application/pdf"
    text = pdf_text(r.content)
    for shown in (
        "Class Session attendance",
        "COM 111",
        "Dr Chinedu Okafor",
        "Mon 11 Jan 2027",
        "1 of 3",
        "ND/CS/24/003",
        "Kemi Ajayi",
        "Manual Mark: Camera can't see them",
    ):
        assert shown in text


VERIFICATION_CODE = re.compile(r"\b[0-9A-HJKMNP-TV-Z]{5}-[0-9A-HJKMNP-TV-Z]{5}\b")


def test_every_sheet_shows_its_verification_code(central_pc, hod, capture_device, lecture, clock):
    held = hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))
    session_path = f"/api/held-class-sessions/{held['id']}"
    summary_path = f"/api/semesters/{lecture['semester']}/attendance-summary"

    for path in (session_path, summary_path):
        excel = sheet(central_pc, hod, path, "xlsx")
        printed = sheet(central_pc, hod, path, "pdf")

        code = excel.headers["x-verification-code"]
        assert VERIFICATION_CODE.fullmatch(code)
        assert ["Verification Code", code] in excel_text(excel.content)
        assert pdf_text(printed.content).count(code) >= 2  # in the details and every footer
        assert printed.headers["x-verification-code"] == code  # both say the same
    assert (
        sheet(central_pc, hod, session_path, "xlsx").headers["x-verification-code"]
        != (sheet(central_pc, hod, summary_path, "xlsx").headers["x-verification-code"])
    )


def test_the_semester_summary_sheets_show_each_students_rate_and_exam_eligibility(
    central_pc, hod, capture_device, lecture, clock
):
    for scanned in (("ngozi", "ibrahim"), ("ngozi",), ("ngozi",)):
        hold(central_pc, hod, capture_device, lecture, clock, scanned=scanned)
        clock.advance(minutes=10)
    path = f"/api/semesters/{lecture['semester']}/attendance-summary"

    rows = excel_text(sheet(central_pc, hod, path, "xlsx").content)
    text = pdf_text(sheet(central_pc, hod, path, "pdf").content)

    assert ["Semester", "2026/2027 First"] in rows
    assert ["COM 111: COM 111: 3 Class Sessions"] in rows
    students = [row for row in rows if row[0].startswith("ND/CS/")]
    assert students == [
        ["ND/CS/24/001", "Ngozi Eze", "CS", "3", "3", "100%", "Eligible"],
        ["ND/CS/24/002", "Ibrahim Sani", "CS", "1", "3", "33%", "Not eligible"],
        ["ND/CS/24/003", "Kemi Ajayi", "CS", "0", "3", "0%", "Not eligible"],
    ]
    for shown in (
        "Semester attendance summary",
        "2026/2027 First",
        "COM 111: COM 111: 3 Class Sessions",
        "ND/CS/24/002 Ibrahim Sani CS 1 3 33% Not eligible",
    ):
        assert shown in text


def test_the_semester_summary_sheets_show_manual_marks_corrections_paper_void_and_timing_flags(
    central_pc, hod, capture_device, lecture, clock
):
    held = hold(central_pc, hod, capture_device, lecture, clock, by_hand=("kemi",))
    clock.advance(minutes=10)
    opened_twice = hold(central_pc, hod, capture_device, lecture, clock)
    session = opened(capture_device, lecture)
    clock.advance(minutes=-30)  # the laptop's clock reset after a power cut
    close(capture_device, session)
    content = session_file(capture_device, session)
    clock.advance(hours=1)  # brought to the Central PC later
    imported(central_pc, hod, content)
    clock.advance(hours=1)
    r = central_pc.post(
        f"/api/held-class-sessions/{held['id']}/corrections",
        json={"student_id": lecture["ibrahim"], "status": "present", "reason": "Signed in late"},
        headers=hod,
    )
    assert r.status_code == 201, r.text
    r = central_pc.post(
        f"/api/held-class-sessions/{opened_twice['id']}/void",
        json={"reason": "Opened twice"},
        headers=hod,
    )
    assert r.status_code == 200, r.text
    r = central_pc.post(
        f"/api/semesters/{lecture['semester']}/paper-class-sessions",
        json={
            "course_id": lecture["com111"],
            "opened_at": "2027-01-11T11:00:00+00:00",
            "closed_at": "2027-01-11T12:00:00+00:00",
            "present_student_ids": [lecture["ngozi"]],
            "reason": "The laptop wouldn't start",
        },
        headers=hod,
    )
    assert r.status_code == 201, r.text
    path = f"/api/semesters/{lecture['semester']}/attendance-summary"

    notes = [
        row[-1]
        for row in excel_text(sheet(central_pc, hod, path, "xlsx").content)
        if row[0].startswith("Mon 11 Jan 2027")
    ]
    text = pdf_text(sheet(central_pc, hod, path, "pdf").content)

    expected = [
        "Manual Mark: Camera can't see them",
        "Corrected Absent to Present on Mon 11 Jan 2027: Signed in late",
        "Void Class Session: Opened twice",
        "Timing Flags: Clock went back",
        "Paper Class Session: The laptop wouldn't start",
        "Manual Mark from the paper sheet: The laptop wouldn't start",
    ]
    assert sorted(notes) == sorted(expected)
    for note in expected:
        assert note in text


def check_code(central_pc: TestClient, hod: dict[str, str], code: str):
    return central_pc.get(f"/api/attendance-sheets/{code}", headers=hod)


def test_a_verification_code_confirms_a_sheet_that_matches_the_record(
    central_pc, hod, capture_device, lecture, clock
):
    held = hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))
    exported_at = clock.now()
    code = sheet(central_pc, hod, f"/api/held-class-sessions/{held['id']}", "pdf").headers[
        "x-verification-code"
    ]
    hod = next_day(central_pc, clock)

    r = check_code(central_pc, hod, code.lower().replace("-", ""))  # as an HOD might type it

    assert r.status_code == 200, r.text
    found = r.json()
    assert found["verification_code"] == code
    assert found["matches"] is True
    assert found["exported_at"] == exported_at.isoformat()
    assert found["sheet"]["title"] == "Class Session attendance"
    assert ["Lecturer", "Dr Chinedu Okafor"] in found["sheet"]["details"]
    [marks] = found["sheet"]["tables"]
    assert marks["columns"][:3] == ["Matric Number", "Name", "Status"]
    assert [row[:3] for row in marks["rows"]] == [
        ["ND/CS/24/001", "Ngozi Eze", "Present"],
        ["ND/CS/24/002", "Ibrahim Sani", "Absent"],
        ["ND/CS/24/003", "Kemi Ajayi", "Absent"],
    ]


def test_a_verification_code_reports_a_mismatch_once_the_record_has_changed(
    central_pc, hod, capture_device, lecture, clock
):
    held = hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))
    summary_path = f"/api/semesters/{lecture['semester']}/attendance-summary"
    session_code = sheet(central_pc, hod, f"/api/held-class-sessions/{held['id']}", "xlsx")
    summary_code = sheet(central_pc, hod, summary_path, "xlsx")
    r = central_pc.post(
        f"/api/held-class-sessions/{held['id']}/corrections",
        json={"student_id": lecture["ibrahim"], "status": "present", "reason": "Signed in late"},
        headers=hod,
    )
    assert r.status_code == 201, r.text

    for exported in (session_code, summary_code):
        r = check_code(central_pc, hod, exported.headers["x-verification-code"])

        assert r.status_code == 200, r.text
        assert r.json()["matches"] is False
    now = check_code(central_pc, hod, session_code.headers["x-verification-code"]).json()
    [marks] = now["sheet"]["tables"]
    assert ["ND/CS/24/002", "Ibrahim Sani", "Present"] in [row[:3] for row in marks["rows"]]


def test_a_code_no_sheet_was_exported_with_is_not_found(central_pc, hod, lecture):
    r = check_code(central_pc, hod, "ABCDE-12345")

    assert r.status_code == 404
    assert "Verification Code" in r.json()["detail"]


def test_attendance_sheets_and_their_codes_are_limited_to_the_hods_department(
    central_pc, hod, capture_device, lecture, clock
):
    held = hold(central_pc, hod, capture_device, lecture, clock, scanned=("ngozi",))
    session_path = f"/api/held-class-sessions/{held['id']}"
    summary_path = f"/api/semesters/{lecture['semester']}/attendance-summary"
    code = sheet(central_pc, hod, session_path, "pdf").headers["x-verification-code"]
    ee = hod_of(central_pc, "EE")

    for path in (session_path, summary_path):
        for extension in ("xlsx", "pdf"):
            assert central_pc.get(f"{path}/sheet.{extension}", headers=ee).status_code == 404
    assert check_code(central_pc, ee, code).status_code == 404
    assert central_pc.get(f"{session_path}/sheet.pdf").status_code == 401


@pytest.mark.skipif(
    not (WINDOWS_FONTS / "segoeui.ttf").is_file() and not (WINDOWS_FONTS / "arial.ttf").is_file(),
    reason="needs Windows' fonts",
)
def test_pdf_sheets_print_every_name_as_typed_in_windows_own_font(tmp_path, clock, face_engine):
    with machine(tmp_path / "with-fonts", clock, face_engine, sheet_fonts=WINDOWS_FONTS) as pc:
        assert pc.post("/api/setup", json={"role": "central_pc"}).status_code == 201
        hod = hod_of(pc, "CS")
        semester = post(pc, "/api/semesters", CURRENT_SEMESTER, hod)["id"]
        lecturer = add_lecturer(pc, hod, "Dr Adébáyọ̀ Ògúnlẹ̀kẹ́")
        student = add_student(pc, hod, "ND/CS/24/004", "Ọlájídé Àjàyí")
        run_course(pc, hod, semester, "COM 111", lecturer, [student])
        path = f"/api/semesters/{semester}/attendance-summary"

        text = pdf_text(sheet(pc, hod, path, "pdf").content)

    assert unicodedata.normalize("NFC", "Ọlájídé Àjàyí") in unicodedata.normalize("NFC", text)


# --- Missed lectures (#28) ---------------------------------------------------------------


def missed_lectures(central_pc, hod, semester: int) -> list[dict]:
    r = central_pc.get(f"/api/semesters/{semester}/missed-lectures", headers=hod)
    assert r.status_code == 200, r.text
    return r.json()


def iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat()


def test_a_past_lecture_slot_with_no_class_session_is_a_missed_lecture(
    central_pc, hod, capture_device, lecture, clock
):
    """COM 111 is timetabled from an hour from now, for an hour, and nobody opens it."""
    start = clock.now() + timedelta(hours=1)
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock, -60, 120))
    assert missed_lectures(central_pc, hod, lecture["semester"]) == []  # not over yet

    clock.advance(hours=3)

    assert missed_lectures(central_pc, hod, lecture["semester"]) == [
        {
            "lecturer": {"id": lecture["okafor"], "name": "Dr Chinedu Okafor"},
            "course": {"id": lecture["com111"], "code": "COM 111", "title": "COM 111"},
            "starts_at": iso(start),
            "ends_at": iso(start + timedelta(hours=1)),
        }
    ]


def test_a_lecture_is_missed_until_its_session_file_is_imported(
    central_pc, hod, capture_device, lecture, clock
):
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock, -60, 120))
    clock.advance(minutes=50)  # ten minutes early: still this lecture
    session = opened(capture_device, lecture)
    clock.advance(minutes=70)
    close(capture_device, session)
    assert len(missed_lectures(central_pc, hod, lecture["semester"])) == 1

    imported(central_pc, hod, session_file(capture_device, session))

    assert missed_lectures(central_pc, hod, lecture["semester"]) == []


def test_a_lecture_slot_counts_only_from_when_it_was_timetabled(
    central_pc, hod, capture_device, lecture, clock
):
    """Entered mid-lecture: this week's lecture had already begun, and the weeks before
    weren't on the Timetable, so neither is missed. Next week's is."""
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock, 30, 60))
    clock.advance(hours=2)
    assert missed_lectures(central_pc, hod, lecture["semester"]) == []

    clock.advance(days=7)
    hod = login(central_pc, "CS", "4821")

    [missed] = missed_lectures(central_pc, hod, lecture["semester"])
    assert missed["starts_at"] == iso(clock.now() - timedelta(hours=2, minutes=30))


def test_a_void_class_session_does_not_hold_the_lecture(
    central_pc, hod, capture_device, lecture, clock
):
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock, -60, 120))
    clock.advance(minutes=60)
    session = opened(capture_device, lecture)
    clock.advance(minutes=60)
    close(capture_device, session)
    held = imported(central_pc, hod, session_file(capture_device, session))["class_session"]

    r = central_pc.post(
        f"/api/held-class-sessions/{held['id']}/void",
        json={"reason": "Opened by mistake"},
        headers=hod,
    )

    assert r.status_code == 200, r.text
    assert len(missed_lectures(central_pc, hod, lecture["semester"])) == 1


def test_missed_lectures_never_change_an_attendance_rate(
    central_pc, hod, capture_device, lecture, clock
):
    """One make-up lecture with Ngozi Present, then a Lecture Slot nobody holds."""
    session = opened(capture_device, lecture)
    turn_and_scan(capture_device, session, "ngozi")
    clock.advance(minutes=30)
    close(capture_device, session)
    imported(central_pc, hod, session_file(capture_device, session))
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock, -60, 120))
    clock.advance(hours=3)
    assert len(missed_lectures(central_pc, hod, lecture["semester"])) == 1

    r = central_pc.get(f"/api/semesters/{lecture['semester']}/attendance-summary", headers=hod)

    [com111] = r.json()["courses"]
    assert com111["class_sessions"] == 1
    ngozi = next(s for s in com111["students"] if s["student"]["id"] == lecture["ngozi"])
    assert (ngozi["class_sessions"], ngozi["attendance_rate"]) == (1, 1.0)


def test_another_departments_missed_lectures_are_not_found(central_pc, hod, lecture):
    r = central_pc.get(
        f"/api/semesters/{lecture['semester']}/missed-lectures", headers=hod_of(central_pc, "WF")
    )

    assert r.status_code == 404


def test_one_class_session_holds_only_one_of_two_back_to_back_lectures(
    central_pc, hod, capture_device, lecture, clock
):
    """COM 111 from an hour from now, then again straight after. Opened ten minutes before
    the second, the Class Session is the first lecture, under way; the second is missed."""
    second = clock.now() + timedelta(hours=2)
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock, -60, 120))
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock, -120, 180))
    clock.advance(minutes=110)
    session = opened(capture_device, lecture)
    clock.advance(minutes=20)
    close(capture_device, session)
    imported(central_pc, hod, session_file(capture_device, session))
    clock.advance(hours=2)

    [missed] = missed_lectures(central_pc, hod, lecture["semester"])
    assert missed["starts_at"] == iso(second)


def test_a_paper_class_session_in_the_slot_clears_its_missed_lecture(
    central_pc, hod, capture_device, lecture, clock
):
    start = clock.now() + timedelta(hours=1)
    timetable_com111(central_pc, hod, capture_device, lecture, *around_now(clock, -60, 120))
    clock.advance(hours=3)
    assert len(missed_lectures(central_pc, hod, lecture["semester"])) == 1

    r = central_pc.post(
        f"/api/semesters/{lecture['semester']}/paper-class-sessions",
        json={
            "course_id": lecture["com111"],
            "opened_at": iso(start),
            "closed_at": iso(start + timedelta(hours=1)),
            "present_student_ids": [lecture["ngozi"]],
            "reason": "The laptop wouldn't start",
        },
        headers=hod,
    )

    assert r.status_code == 201, r.text
    assert missed_lectures(central_pc, hod, lecture["semester"]) == []


def test_saving_a_lecture_slot_unchanged_keeps_its_missed_lectures(
    central_pc, hod, capture_device, lecture, clock
):
    day, starts_at, ends_at = around_now(clock, -60, 120)
    timetable_com111(central_pc, hod, capture_device, lecture, day, starts_at, ends_at)
    clock.advance(hours=3)
    [slot] = central_pc.get(f"/api/semesters/{lecture['semester']}/timetable", headers=hod).json()[
        "lecture_slots"
    ]

    r = central_pc.put(
        f"/api/semesters/{lecture['semester']}/lecture-slots/{slot['id']}",
        json={"day": day, "starts_at": starts_at, "ends_at": ends_at},
        headers=hod,
    )

    assert r.status_code == 200, r.text
    assert len(missed_lectures(central_pc, hod, lecture["semester"])) == 1
