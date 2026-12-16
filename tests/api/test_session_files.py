"""Session File handover (#12): a Class Session closed on a Capture Device, saved as a signed
Session File and imported on the Central PC, both in-process."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from tests.api.conftest import OKAFORS_PIN
from tests.api.test_class_sessions import opened, turn_and_scan
from tests.api.test_devices import install_key, register_device, run_course
from tests.conftest import hod_of, login


def close(device: TestClient, session: dict) -> dict:
    r = device.post(f"/api/class-sessions/{session['id']}/close")
    assert r.status_code == 200, r.text
    return r.json()


def session_file(device: TestClient, session: dict) -> bytes:
    r = device.get(f"/api/class-sessions/{session['id']}/session-file")
    assert r.status_code == 200, r.text
    return r.content


def import_file(central_pc: TestClient, hod: dict[str, str], content: bytes):
    return central_pc.post(
        "/api/session-files",
        content=content,
        headers={**hod, "Content-Type": "application/octet-stream"},
    )


def imported(central_pc: TestClient, hod: dict[str, str], content: bytes) -> dict:
    r = import_file(central_pc, hod, content)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
def lecture_held(capture_device, lecture, clock) -> dict:
    """COM 111 from 08:00 to 09:30: Ngozi scanned at 08:05, Kemi marked by hand at 08:10,
    Ibrahim Absent."""
    session = opened(capture_device, lecture)
    clock.advance(minutes=5)
    turn_and_scan(capture_device, session, "ngozi")
    clock.advance(minutes=5)
    r = capture_device.post(
        f"/api/class-sessions/{session['id']}/manual-marks",
        json={"student_id": lecture["kemi"], "reason": "Camera can't see her", "pin": OKAFORS_PIN},
    )
    assert r.status_code == 201, r.text
    clock.advance(minutes=80)
    return close(capture_device, session)


# --- Saving and importing -------------------------------------------------------------------


def test_a_closed_class_session_reaches_the_central_pc_with_its_marks_and_clock_readings(
    central_pc, hod, capture_device, lecture, lecture_held, clock
):
    content = session_file(capture_device, lecture_held)
    clock.advance(hours=2)

    result = imported(central_pc, hod, content)

    assert result["already_imported"] is False
    session = result["class_session"]
    assert session["course"] == {"id": lecture["com111"], "code": "COM 111", "title": "COM 111"}
    assert session["semester"] == {"id": lecture["semester"], "name": "2026/2027 First"}
    assert session["lecturer"] == {"id": lecture["okafor"], "name": "Dr Chinedu Okafor"}
    assert session["capture_device"] == {"id": lecture["laptop"], "name": "Dr Okafor's laptop"}
    assert session["opened_at"] == "2027-01-11T08:00:00+00:00"
    assert session["closed_at"] == "2027-01-11T09:30:00+00:00"
    assert session["imported_at"] == "2027-01-11T11:30:00+00:00"
    assert (session["present"], session["expected"]) == (2, 3)
    assert session["marks"] == [
        {
            "student": {
                "id": lecture["ngozi"],
                "matric_number": "ND/CS/24/001",
                "name": "Ngozi Eze",
            },
            "status": "present",
            "marked_at": "2027-01-11T08:05:00+00:00",
            "method": "matched",
            "reason": None,
            "on_paper": False,
        },
        {
            "student": {
                "id": lecture["ibrahim"],
                "matric_number": "ND/CS/24/002",
                "name": "Ibrahim Sani",
            },
            "status": "absent",
            "marked_at": "2027-01-11T09:30:00+00:00",
            "method": None,
            "reason": None,
            "on_paper": False,
        },
        {
            "student": {
                "id": lecture["kemi"],
                "matric_number": "ND/CS/24/003",
                "name": "Kemi Ajayi",
            },
            "status": "present",
            "marked_at": "2027-01-11T08:10:00+00:00",
            "method": "manual",
            "reason": "Camera can't see her",
            "on_paper": False,
        },
    ]
    assert session["clock_readings"] == [
        {"reading": "opened", "at": "2027-01-11T08:00:00+00:00"},
        {"reading": "marked", "at": "2027-01-11T08:05:00+00:00"},
        {"reading": "marked", "at": "2027-01-11T08:10:00+00:00"},
        {"reading": "closed", "at": "2027-01-11T09:30:00+00:00"},
        {"reading": "saved", "at": "2027-01-11T09:30:00+00:00"},
    ]
    assert session["timing_flags"] == []


# --- Refused ----------------------------------------------------------------------------------


def test_an_altered_session_file_is_refused(central_pc, hod, capture_device, lecture_held):
    content = session_file(capture_device, lecture_held)
    altered = content.replace(b'"status": "absent"', b'"status": "present"')
    assert altered != content

    r = import_file(central_pc, hod, altered)

    assert r.status_code == 422
    assert "changed after the laptop saved it" in r.json()["detail"]


def test_a_session_file_signed_with_another_key_is_refused(
    central_pc, hod, capture_device, lecture, lecture_held
):
    """A laptop registered again gets a new Device Key: a file still signed with the old key,
    but claiming the new device, doesn't check out."""
    content = json.loads(session_file(capture_device, lecture_held))
    content["capture_device_id"] = register_device(central_pc, hod, lecture["okafor"])["id"]

    r = import_file(central_pc, hod, json.dumps(content).encode())

    assert r.status_code == 422
    assert "changed after the laptop saved it" in r.json()["detail"]


def test_a_session_file_from_another_departments_device_is_refused(
    central_pc, capture_device, lecture_held
):
    content = session_file(capture_device, lecture_held)

    r = import_file(central_pc, hod_of(central_pc, "EE"), content)

    assert r.status_code == 422
    assert "isn't one of your Department's Capture Devices" in r.json()["detail"]


def test_a_session_file_from_a_device_never_registered_is_refused(
    central_pc, hod, capture_device, lecture_held
):
    content = json.loads(session_file(capture_device, lecture_held))
    content["capture_device_id"] = 999

    r = import_file(central_pc, hod, json.dumps(content).encode())

    assert r.status_code == 422
    assert "isn't one of your Department's Capture Devices" in r.json()["detail"]


def test_a_session_file_from_a_revoked_device_is_refused(
    central_pc, hod, capture_device, lecture, lecture_held
):
    content = session_file(capture_device, lecture_held)
    r = central_pc.post(f"/api/capture-devices/{lecture['laptop']}/revoke", headers=hod)
    assert r.status_code == 204

    r = import_file(central_pc, hod, content)

    assert r.status_code == 422
    assert "Dr Okafor's laptop, revoked on 11 January 2027" in r.json()["detail"]


@pytest.mark.parametrize(
    "content", [b"", b"not json", b"[]", b'{"format": "nkfi-capture-pack/1"}'], ids=repr
)
def test_a_file_that_is_not_a_session_file_is_refused(central_pc, hod, content):
    r = import_file(central_pc, hod, content)

    assert r.status_code == 422
    assert "isn't a Session File" in r.json()["detail"]


def test_the_laptop_lists_its_closed_class_sessions_newest_first_to_save(
    capture_device, lecture, lecture_held, clock
):
    clock.advance(hours=22, minutes=30)
    opened(capture_device, lecture)  # today's, still open

    r = capture_device.get("/api/class-sessions/closed")

    assert r.status_code == 200, r.text
    assert r.json() == [
        {
            "id": lecture_held["id"],
            "course": {"code": "COM 111", "title": "COM 111"},
            "opened_at": "2027-01-11T08:00:00+00:00",
            "closed_at": "2027-01-11T09:30:00+00:00",
            "present": 2,
            "expected": 3,
        }
    ]


def test_only_a_closed_class_session_has_a_session_file(capture_device, lecture):
    session = opened(capture_device, lecture)

    r = capture_device.get(f"/api/class-sessions/{session['id']}/session-file")

    assert r.status_code == 409
    assert "still open" in r.json()["detail"]


def test_the_session_file_is_named_after_the_course_and_when_it_opened(
    capture_device, lecture_held
):
    r = capture_device.get(f"/api/class-sessions/{lecture_held['id']}/session-file")

    disposition = r.headers["content-disposition"]
    assert disposition.startswith('attachment; filename="COM111-2027-01-11-')
    assert disposition.endswith('.nkfisession"')


def test_session_files_are_imported_only_on_the_central_pc(capture_device, lecture_held):
    content = session_file(capture_device, lecture_held)

    r = capture_device.post("/api/session-files", content=content)

    assert r.status_code == 409
    assert "Central PC" in r.json()["detail"]


# --- Importing twice ----------------------------------------------------------------------


def test_importing_the_same_session_file_again_changes_nothing(
    central_pc, hod, capture_device, lecture_held, clock
):
    content = session_file(capture_device, lecture_held)
    first = imported(central_pc, hod, content)
    clock.advance(minutes=30)

    again = import_file(central_pc, hod, content)

    assert again.status_code == 200, again.text
    assert again.json() == {"class_session": first["class_session"], "already_imported": True}


def test_a_class_session_saved_twice_is_imported_once(
    central_pc, hod, capture_device, lecture_held, clock
):
    first = imported(central_pc, hod, session_file(capture_device, lecture_held))
    clock.advance(minutes=30)

    again = import_file(central_pc, hod, session_file(capture_device, lecture_held))

    assert again.status_code == 200, again.text
    assert again.json()["already_imported"] is True
    assert again.json()["class_session"]["id"] == first["class_session"]["id"]


# --- Timing ---------------------------------------------------------------------------------


def test_a_device_clock_that_went_back_mid_lecture_is_imported_but_flagged(
    central_pc, hod, capture_device, lecture, clock
):
    session = opened(capture_device, lecture)
    clock.advance(minutes=10)
    turn_and_scan(capture_device, session, "ngozi")
    clock.advance(minutes=-30)  # the laptop's clock reset after a power cut
    turn_and_scan(capture_device, session, "ibrahim")
    close(capture_device, session)
    clock.advance(hours=1)

    result = imported(central_pc, hod, session_file(capture_device, session))

    assert result["class_session"]["timing_flags"] == ["clock_went_back"]
    assert result["class_session"]["present"] == 2


def test_a_class_session_opened_before_the_previous_one_closed_is_flagged(
    central_pc, hod, capture_device, lecture, clock
):
    first = opened(capture_device, lecture)
    clock.advance(minutes=90)
    close(capture_device, first)
    clock.advance(hours=-2)  # the clock went back between lectures
    second = opened(capture_device, lecture)
    clock.advance(minutes=60)
    close(capture_device, second)
    clock.advance(hours=3)

    earlier = imported(central_pc, hod, session_file(capture_device, first))
    later = imported(central_pc, hod, session_file(capture_device, second))

    assert earlier["class_session"]["timing_flags"] == []
    assert later["class_session"]["timing_flags"] == ["clock_went_back"]


def test_a_class_session_dated_after_its_import_is_imported_but_flagged(
    central_pc, hod, capture_device, lecture_held, clock
):
    content = session_file(capture_device, lecture_held)
    clock.advance(hours=-3)  # the Central PC's clock is now before the lecture

    result = imported(central_pc, hod, content)

    assert result["class_session"]["timing_flags"] == ["dated_after_import"]


# --- Not handed over yet -------------------------------------------------------------------


# --- Paper Duplicates ---------------------------------------------------------------------


def typed_in_alone(
    central_pc: TestClient,
    hod: dict[str, str],
    lecture: dict[str, int],
    opened_at: str = "2027-01-11T08:00:00+01:00",
    closed_at: str = "2027-01-11T10:00:00+01:00",
    course: str = "com111",
) -> dict:
    """The paper sheet of a lecture typed in alone, as if the laptop's marks were lost."""
    r = central_pc.post(
        f"/api/semesters/{lecture['semester']}/paper-class-sessions",
        json={
            "course_id": lecture[course],
            "opened_at": opened_at,
            "closed_at": closed_at,
            "present_student_ids": [lecture["ngozi"]],
            "reason": "The laptop wouldn't start",
        },
        headers=hod,
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_a_session_file_for_a_lecture_already_typed_in_on_paper_is_imported_with_a_warning(
    central_pc, hod, capture_device, lecture, lecture_held
):
    """The laptop was revived after the HOD typed its lecture's paper sheet in alone."""
    paper = typed_in_alone(central_pc, hod, lecture)

    result = imported(central_pc, hod, session_file(capture_device, lecture_held))

    assert result["class_session"]["paper_duplicate_of"] == {
        "id": paper["id"],
        "opened_at": "2027-01-11T07:00:00+00:00",
        "closed_at": "2027-01-11T09:00:00+00:00",
    }
    r = central_pc.get(f"/api/semesters/{lecture['semester']}/held-class-sessions", headers=hod)
    assert len(r.json()) == 2  # still imported: the HOD decides which one to void


def test_importing_the_file_again_still_warns_of_the_paper_duplicate(
    central_pc, hod, capture_device, lecture, lecture_held
):
    paper = typed_in_alone(central_pc, hod, lecture)
    content = session_file(capture_device, lecture_held)
    imported(central_pc, hod, content)

    again = import_file(central_pc, hod, content)

    assert again.json()["class_session"]["paper_duplicate_of"]["id"] == paper["id"]


@pytest.mark.parametrize(
    ("opened_at", "closed_at"),
    [
        ("2027-01-11T06:00:00+01:00", "2027-01-11T07:00:00+01:00"),  # over before it opened
        ("2027-01-11T06:00:00+01:00", "2027-01-11T09:00:00+01:00"),  # closed as it opened
    ],
)
def test_a_paper_class_session_at_another_time_is_no_duplicate(
    central_pc, hod, capture_device, lecture, lecture_held, opened_at, closed_at
):
    typed_in_alone(central_pc, hod, lecture, opened_at, closed_at)

    result = imported(central_pc, hod, session_file(capture_device, lecture_held))

    assert result["class_session"]["paper_duplicate_of"] is None


def test_a_paper_class_session_of_another_course_is_no_duplicate(
    central_pc, hod, capture_device, lecture, lecture_held
):
    lecture["com112"] = run_course(
        central_pc, hod, lecture["semester"], "COM 112", lecture["okafor"], [lecture["ngozi"]]
    )
    typed_in_alone(central_pc, hod, lecture, course="com112")

    result = imported(central_pc, hod, session_file(capture_device, lecture_held))

    assert result["class_session"]["paper_duplicate_of"] is None


def test_a_void_paper_class_session_is_no_duplicate(
    central_pc, hod, capture_device, lecture, lecture_held
):
    paper = typed_in_alone(central_pc, hod, lecture)
    r = central_pc.post(
        f"/api/held-class-sessions/{paper['id']}/void",
        json={"reason": "Typed in twice"},
        headers=hod,
    )
    assert r.status_code == 200, r.text

    result = imported(central_pc, hod, session_file(capture_device, lecture_held))

    assert result["class_session"]["paper_duplicate_of"] is None


def test_voiding_the_paper_class_session_clears_the_warning(
    central_pc, hod, capture_device, lecture, lecture_held
):
    paper = typed_in_alone(central_pc, hod, lecture)
    scanned = imported(central_pc, hod, session_file(capture_device, lecture_held))

    r = central_pc.post(
        f"/api/held-class-sessions/{paper['id']}/void",
        json={"reason": "The laptop's Session File came in after all"},
        headers=hod,
    )
    assert r.status_code == 200, r.text

    held = central_pc.get(f"/api/held-class-sessions/{scanned['class_session']['id']}", headers=hod)
    assert held.json()["paper_duplicate_of"] is None


def handovers(central_pc: TestClient, hod: dict[str, str]) -> list[dict]:
    r = central_pc.get("/api/session-files/handovers", headers=hod)
    assert r.status_code == 200, r.text
    return r.json()


def awaiting(central_pc: TestClient, hod: dict[str, str]) -> list[dict]:
    """The devices with closed Class Sessions known but not imported, and those sessions."""
    return [
        {k: v for k, v in h.items() if k != "last_imported_at"}
        for h in handovers(central_pc, hod)
        if h["class_sessions"]
    ]


def test_the_central_pc_lists_class_sessions_closed_on_a_device_but_not_imported(
    central_pc, hod, capture_device, lecture, clock
):
    sessions = []
    for _ in range(3):
        session = opened(capture_device, lecture)
        clock.advance(minutes=90)
        sessions.append(close(capture_device, session))
        clock.advance(hours=22, minutes=30)
    hod = login(central_pc, "CS", "4821")  # the next morning: the last login has ended
    assert awaiting(central_pc, hod) == []

    imported(central_pc, hod, session_file(capture_device, sessions[2]))

    assert awaiting(central_pc, hod) == [
        {
            "capture_device": {"id": lecture["laptop"], "name": "Dr Okafor's laptop"},
            "lecturer": {"id": lecture["okafor"], "name": "Dr Chinedu Okafor"},
            "class_sessions": [
                {
                    "course": {"code": "COM 111", "title": "COM 111"},
                    "opened_at": "2027-01-11T08:00:00+00:00",
                    "closed_at": "2027-01-11T09:30:00+00:00",
                },
                {
                    "course": {"code": "COM 111", "title": "COM 111"},
                    "opened_at": "2027-01-12T08:00:00+00:00",
                    "closed_at": "2027-01-12T09:30:00+00:00",
                },
            ],
        }
    ]
    imported(central_pc, hod, session_file(capture_device, sessions[0]))
    imported(central_pc, hod, session_file(capture_device, sessions[1]))
    assert awaiting(central_pc, hod) == []


def test_each_hod_sees_only_their_own_departments_devices_awaited(
    central_pc, hod, capture_device, lecture, clock
):
    first = opened(capture_device, lecture)
    clock.advance(minutes=90)
    close(capture_device, first)
    second = opened(capture_device, lecture)
    clock.advance(minutes=90)
    imported(central_pc, hod, session_file(capture_device, close(capture_device, second)))

    assert len(awaiting(central_pc, hod)) == 1
    assert awaiting(central_pc, hod_of(central_pc, "EE")) == []


# --- Review follow-ups ------------------------------------------------------------------------


def test_a_signature_that_is_not_hex_is_refused_as_altered(
    central_pc, hod, capture_device, lecture_held
):
    content = json.loads(session_file(capture_device, lecture_held))
    content["signature"] = "é" * 64

    r = import_file(central_pc, hod, json.dumps(content).encode())

    assert r.status_code == 422
    assert "changed after the laptop saved it" in r.json()["detail"]


def test_a_laptop_clock_a_few_minutes_fast_is_not_flagged(
    central_pc, hod, capture_device, lecture_held, clock
):
    content = session_file(capture_device, lecture_held)
    clock.advance(minutes=-3)  # the Central PC's clock is 3 minutes behind the laptop's

    assert imported(central_pc, hod, content)["class_session"]["timing_flags"] == []


def test_a_class_session_imported_by_another_department_is_not_imported_again(
    central_pc, hod, capture_device, lecture_held
):
    """The laptop, registered again to Electrical/Electronic, saves an old CS Class Session."""
    imported(central_pc, hod, session_file(capture_device, lecture_held))
    ee = hod_of(central_pc, "EE")
    adeyemi = central_pc.post(
        "/api/lecturers", json={"name": "Engr Tunde Adeyemi", "pin": "5170"}, headers=ee
    ).json()["id"]
    install_key(capture_device, register_device(central_pc, ee, adeyemi, "Engr Adeyemi's laptop"))

    r = import_file(central_pc, ee, session_file(capture_device, lecture_held))

    assert r.status_code == 409
    assert "already imported by another Department" in r.json()["detail"]


def test_the_central_pc_shows_when_each_device_last_handed_over(
    central_pc, hod, capture_device, lecture, lecture_held, clock
):
    assert handovers(central_pc, hod) == [
        {
            "capture_device": {"id": lecture["laptop"], "name": "Dr Okafor's laptop"},
            "lecturer": {"id": lecture["okafor"], "name": "Dr Chinedu Okafor"},
            "last_imported_at": None,
            "class_sessions": [],
        }
    ]
    clock.advance(hours=1)
    imported(central_pc, hod, session_file(capture_device, lecture_held))

    assert handovers(central_pc, hod)[0]["last_imported_at"] == "2027-01-11T10:30:00+00:00"


def test_revoked_devices_are_not_chased_for_handovers(central_pc, hod, capture_device, lecture):
    central_pc.post(f"/api/capture-devices/{lecture['laptop']}/revoke", headers=hod)

    assert handovers(central_pc, hod) == []
