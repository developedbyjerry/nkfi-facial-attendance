"""Running a Class Session (#9) on a Capture Device loaded from a Central PC, in-process."""

from __future__ import annotations

import base64

import pytest
from fastapi.testclient import TestClient

from nkfi_attendance.face.engine import FaceObservation
from tests.api.test_devices import (
    CURRENT_SEMESTER,
    NEXT_SEMESTER,
    add_lecturer,
    add_student,
    build_pack,
    install_key,
    load_pack,
    post,
    register_device,
    run_course,
)
from tests.conftest import machine

OKAFORS_PIN = "5170"  # every Lecturer add_lecturer makes has this PIN


def face(*vector: float, faces: int = 1) -> FaceObservation:
    return FaceObservation(
        found=True,
        model_version="fake-1",
        box=(0, 0, 200, 240),
        score=0.95,
        faces=faces,
        sharpness=500,
        vector=vector,
    )


NGOZI = (1.0, 0.0, 0.0, 0.0)
IBRAHIM = (0.0, 1.0, 0.0, 0.0)
STRANGER = (0.0, 0.0, 0.0, 1.0)


def enroll(central_pc, hod, face_engine, student: int, name: str, vector) -> None:
    for n in (1, 2, 3):
        face_engine.script(f"{name}-{n}", face(*vector))
    snapshots = [base64.b64encode(f"{name}-{n}".encode()).decode() for n in (1, 2, 3)]
    r = central_pc.put(
        f"/api/students/{student}/face-enrollment",
        json={"id_card_checked": True, "consent_given": True, "snapshots": snapshots},
        headers=hod,
    )
    assert r.status_code == 201, r.text


@pytest.fixture
def lecture(central_pc, hod, face_engine, capture_device) -> dict[str, int]:
    """Dr Okafor's laptop, loaded with COM 111 this Semester: Ngozi and Ibrahim enrolled,
    Kemi not yet."""
    okafor = add_lecturer(central_pc, hod, "Dr Chinedu Okafor")
    semester = post(central_pc, "/api/semesters", CURRENT_SEMESTER, hod)["id"]
    ngozi = add_student(central_pc, hod, "ND/CS/24/001", "Ngozi Eze")
    ibrahim = add_student(central_pc, hod, "ND/CS/24/002", "Ibrahim Sani")
    kemi = add_student(central_pc, hod, "ND/CS/24/003", "Kemi Ajayi")
    com111 = run_course(central_pc, hod, semester, "COM 111", okafor, [ngozi, ibrahim, kemi])
    enroll(central_pc, hod, face_engine, ngozi, "ngozi", NGOZI)
    enroll(central_pc, hod, face_engine, ibrahim, "ibrahim", IBRAHIM)
    laptop = register_device(central_pc, hod, okafor)
    assert install_key(capture_device, laptop).status_code == 201
    assert load_pack(capture_device, build_pack(central_pc, hod, laptop["id"])).status_code == 200
    face_engine.script("ngozi-at-camera", face(0.9, 0.1, 0.0, 0.0))
    face_engine.script("ibrahim-at-camera", face(0.1, 0.95, 0.0, 0.0))
    face_engine.script("stranger-at-camera", face(*STRANGER))
    face_engine.script("two-faces", face(*NGOZI, faces=2))
    return {
        "okafor": okafor,
        "laptop": laptop["id"],
        "semester": semester,
        "com111": com111,
        "ngozi": ngozi,
        "ibrahim": ibrahim,
        "kemi": kemi,
    }


@pytest.fixture
def other_courses(central_pc, hod, capture_device, lecture) -> dict[str, int]:
    """Mrs Bello teaches COM 112 this Semester, and Dr Okafor COM 121 next Semester, which his
    reloaded Capture Pack holds."""
    bello = add_lecturer(central_pc, hod, "Mrs Amina Bello")
    com112 = run_course(central_pc, hod, lecture["semester"], "COM 112", bello, [lecture["kemi"]])
    next_semester = post(central_pc, "/api/semesters", NEXT_SEMESTER, hod)["id"]
    com121 = run_course(central_pc, hod, next_semester, "COM 121", lecture["okafor"], [])
    load_pack(capture_device, build_pack(central_pc, hod, lecture["laptop"]))
    return lecture | {"next_semester": next_semester, "com112": com112, "com121": com121}


def open_session(device: TestClient, lecture: dict[str, int], pin: str = OKAFORS_PIN, **kw):
    body = {"semester_id": lecture["semester"], "course_id": lecture["com111"], "pin": pin} | kw
    return device.post("/api/class-sessions", json=body)


def opened(device: TestClient, lecture: dict[str, int]) -> dict:
    r = open_session(device, lecture)
    assert r.status_code == 201, r.text
    return r.json()


# --- Opening ------------------------------------------------------------------------------


def test_lecturer_opens_a_class_session_for_their_course_with_their_pin(capture_device, lecture):
    r = open_session(capture_device, lecture)

    assert r.status_code == 201, r.text
    session = r.json()
    assert session["course"] == {"id": lecture["com111"], "code": "COM 111", "title": "COM 111"}
    assert session["semester"] == {"id": lecture["semester"], "name": "2026/2027 First"}
    assert session["lecturer"]["name"] == "Dr Chinedu Okafor"
    assert session["opened_at"] == "2027-01-11T08:00:00+00:00"
    assert session["closed_at"] is None
    assert (session["present"], session["expected"]) == (0, 3)


def test_a_wrong_lecturer_pin_opens_nothing(capture_device, lecture):
    r = open_session(capture_device, lecture, pin="0000")

    assert r.status_code == 401
    assert "Lecturer PIN is wrong" in r.json()["detail"]
    assert capture_device.get("/api/class-sessions/open").json() is None


def test_a_pin_that_is_not_four_digits_is_refused_without_counting_as_wrong(
    capture_device, lecture
):
    for _ in range(5):
        assert open_session(capture_device, lecture, pin="51a").status_code == 422

    assert open_session(capture_device, lecture).status_code == 201


def test_repeated_wrong_lecturer_pins_lock_the_laptop_for_a_while(capture_device, lecture, clock):
    for _ in range(5):
        open_session(capture_device, lecture, pin="0000")

    assert open_session(capture_device, lecture).status_code == 429
    clock.advance(minutes=6)
    assert open_session(capture_device, lecture).status_code == 201


def test_a_lecturer_pin_changed_on_the_central_pc_works_once_the_next_pack_is_loaded(
    central_pc, hod, capture_device, lecture
):
    r = central_pc.post(
        f"/api/lecturers/{lecture['okafor']}/pin/change",
        json={"current_pin": OKAFORS_PIN, "new_pin": "2468"},
    )
    assert r.status_code == 204, r.text
    load_pack(capture_device, build_pack(central_pc, hod, lecture["laptop"]))

    assert open_session(capture_device, lecture).status_code == 401
    assert open_session(capture_device, lecture, pin="2468").status_code == 201


def test_only_the_lecturers_courses_running_today_are_offered(capture_device, other_courses):
    lecture = other_courses
    offered = capture_device.get("/api/device/courses").json()

    assert offered == [
        {
            "semester": {"id": lecture["semester"], "name": "2026/2027 First"},
            "course": {"id": lecture["com111"], "code": "COM 111", "title": "COM 111"},
            "students": 3,
        }
    ]


@pytest.mark.parametrize(
    ("semester", "course"),
    [("semester", "com112"), ("next_semester", "com121")],
    ids=["another lecturer's course", "next semester's course"],
)
def test_a_class_session_opens_only_for_a_course_offered_today(
    capture_device, other_courses, semester, course
):
    lecture = other_courses
    r = open_session(
        capture_device, lecture, semester_id=lecture[semester], course_id=lecture[course]
    )

    assert r.status_code == 404
    assert capture_device.get("/api/class-sessions/open").json() is None


def test_a_class_session_needs_a_capture_pack(central_pc, hod, capture_device):
    okafor = add_lecturer(central_pc, hod, "Dr Chinedu Okafor")
    install_key(capture_device, register_device(central_pc, hod, okafor))

    r = capture_device.post(
        "/api/class-sessions", json={"semester_id": 1, "course_id": 1, "pin": "5170"}
    )

    assert r.status_code == 409
    assert "Capture Pack" in r.json()["detail"]


def test_the_central_pc_runs_no_class_sessions(central_pc):
    r = central_pc.post(
        "/api/class-sessions", json={"semester_id": 1, "course_id": 1, "pin": "5170"}
    )
    assert r.status_code == 409
    assert "Capture Device" in r.json()["detail"]


def test_only_one_class_session_is_open_at_a_time(capture_device, lecture):
    opened(capture_device, lecture)

    r = open_session(capture_device, lecture)

    assert r.status_code == 409
    assert "COM 111 is still open" in r.json()["detail"]


# --- Scanning -----------------------------------------------------------------------------


def scan(device: TestClient, session: dict, frame: str) -> dict:
    r = device.post(
        f"/api/class-sessions/{session['id']}/frames",
        content=frame.encode(),
        headers={"Content-Type": "application/octet-stream"},
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_a_confident_match_marks_the_student_present_with_their_name(
    capture_device, lecture, clock
):
    session = opened(capture_device, lecture)
    clock.advance(minutes=3)

    scanned = scan(capture_device, session, "ngozi-at-camera")

    assert scanned == {
        "result": "marked",
        "student": {"id": lecture["ngozi"], "matric_number": "ND/CS/24/001", "name": "Ngozi Eze"},
        "present": 1,
        "expected": 3,
    }
    marks = capture_device.get(f"/api/class-sessions/{session['id']}").json()["marks"]
    assert [(m["student"]["name"], m["status"], m["marked_at"]) for m in marks] == [
        ("Ngozi Eze", "present", "2027-01-11T08:03:00+00:00"),
        ("Ibrahim Sani", None, None),
        ("Kemi Ajayi", None, None),
    ]


def test_a_student_already_marked_is_told_so_and_not_marked_twice(capture_device, lecture, clock):
    session = opened(capture_device, lecture)
    scan(capture_device, session, "ngozi-at-camera")
    clock.advance(minutes=1)

    scanned = scan(capture_device, session, "ngozi-at-camera")

    assert (scanned["result"], scanned["student"]["name"]) == ("already_marked", "Ngozi Eze")
    assert (scanned["present"], scanned["expected"]) == (1, 3)
    [ngozi, *_] = capture_device.get(f"/api/class-sessions/{session['id']}").json()["marks"]
    assert ngozi["marked_at"] == "2027-01-11T08:00:00+00:00"  # the first scan's time


def test_the_running_count_shows_marked_against_expected(capture_device, lecture):
    session = opened(capture_device, lecture)

    counts = [
        (s["present"], s["expected"])
        for s in (
            scan(capture_device, session, "ngozi-at-camera"),
            scan(capture_device, session, "stranger-at-camera"),
            scan(capture_device, session, "ibrahim-at-camera"),
        )
    ]

    assert counts == [(1, 3), (1, 3), (2, 3)]
    session = capture_device.get(f"/api/class-sessions/{session['id']}").json()
    assert (session["present"], session["expected"]) == (2, 3)


@pytest.mark.parametrize(
    ("frame", "result"),
    [
        ("stranger-at-camera", "not_recognised"),
        ("empty-hall", "no_face"),
        ("two-faces", "several_faces"),
    ],
)
def test_frames_without_one_known_face_mark_nobody(capture_device, lecture, frame, result):
    session = opened(capture_device, lecture)

    scanned = scan(capture_device, session, frame)

    assert (scanned["result"], scanned["student"], scanned["present"]) == (result, None, 0)


def test_a_face_from_another_face_model_is_not_recognised(capture_device, lecture, face_engine):
    session = opened(capture_device, lecture)
    face_engine.script(
        "ngozi-on-a-newer-model",
        FaceObservation(found=True, model_version="fake-2", faces=1, vector=NGOZI),
    )

    assert scan(capture_device, session, "ngozi-on-a-newer-model")["result"] == "not_recognised"


def test_a_student_not_registered_on_the_course_is_not_marked(
    central_pc, hod, capture_device, lecture, face_engine
):
    """Only the Students the Class Session expects are matched, however well a face fits."""
    base = f"/api/semesters/{lecture['semester']}/courses/{lecture['com111']}"
    r = central_pc.delete(f"{base}/registrations/{lecture['ngozi']}", headers=hod)
    assert r.status_code == 204, r.text
    load_pack(capture_device, build_pack(central_pc, hod, lecture["laptop"]))
    session = opened(capture_device, lecture)

    scanned = scan(capture_device, session, "ngozi-at-camera")

    assert (scanned["result"], scanned["expected"]) == ("not_recognised", 2)


def test_two_class_sessions_of_one_course_on_one_day_are_separate(capture_device, lecture, clock):
    first = opened(capture_device, lecture)
    scan(capture_device, first, "ngozi-at-camera")
    capture_device.post(f"/api/class-sessions/{first['id']}/close")
    clock.advance(hours=2)

    second = opened(capture_device, lecture)
    scanned = scan(capture_device, second, "ngozi-at-camera")

    assert second["id"] != first["id"]
    assert second["opened_at"] == "2027-01-11T10:00:00+00:00"
    assert (scanned["result"], scanned["present"]) == ("marked", 1)
    first = capture_device.get(f"/api/class-sessions/{first['id']}").json()
    assert first["closed_at"] == "2027-01-11T08:00:00+00:00"
    assert first["present"] == 1


# --- Closing ------------------------------------------------------------------------------


def test_closing_marks_every_unmarked_registered_student_absent(capture_device, lecture, clock):
    session = opened(capture_device, lecture)
    scan(capture_device, session, "ibrahim-at-camera")
    clock.advance(minutes=50)

    r = capture_device.post(f"/api/class-sessions/{session['id']}/close")

    assert r.status_code == 200, r.text
    closed = r.json()
    assert closed["closed_at"] == "2027-01-11T08:50:00+00:00"
    assert [(m["student"]["name"], m["status"], m["marked_at"]) for m in closed["marks"]] == [
        ("Ngozi Eze", "absent", "2027-01-11T08:50:00+00:00"),
        ("Ibrahim Sani", "present", "2027-01-11T08:00:00+00:00"),
        ("Kemi Ajayi", "absent", "2027-01-11T08:50:00+00:00"),
    ]
    assert capture_device.get("/api/class-sessions/open").json() is None


def test_a_closed_class_session_cannot_be_changed_or_reopened(capture_device, lecture):
    session = opened(capture_device, lecture)
    capture_device.post(f"/api/class-sessions/{session['id']}/close")

    frame = capture_device.post(
        f"/api/class-sessions/{session['id']}/frames",
        content=b"ngozi-at-camera",
        headers={"Content-Type": "application/octet-stream"},
    )
    again = capture_device.post(f"/api/class-sessions/{session['id']}/close")

    for r in (frame, again):
        assert r.status_code == 409
        assert "closed" in r.json()["detail"]
    closed = capture_device.get(f"/api/class-sessions/{session['id']}").json()
    assert closed["present"] == 0
    assert {m["status"] for m in closed["marks"]} == {"absent"}


def test_an_unknown_class_session_is_not_found(capture_device, lecture):
    assert capture_device.get("/api/class-sessions/99").status_code == 404
    assert capture_device.post("/api/class-sessions/99/close").status_code == 404


# --- Restarts -----------------------------------------------------------------------------


def test_an_open_class_session_survives_an_app_restart_with_its_marks(
    tmp_path, clock, face_engine, capture_device, lecture
):
    session = opened(capture_device, lecture)
    scan(capture_device, session, "ngozi-at-camera")

    with machine(tmp_path / "capture-device", clock, face_engine) as restarted:
        carried_on = restarted.get("/api/class-sessions/open").json()
        assert carried_on["id"] == session["id"]
        assert [(m["student"]["name"], m["status"]) for m in carried_on["marks"]] == [
            ("Ngozi Eze", "present"),
            ("Ibrahim Sani", None),
            ("Kemi Ajayi", None),
        ]
        assert scan(restarted, carried_on, "ibrahim-at-camera")["present"] == 2
