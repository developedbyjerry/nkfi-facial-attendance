"""Running a Class Session (#9) on a Capture Device loaded from a Central PC, in-process."""

from __future__ import annotations

import base64

import pytest
from fastapi.testclient import TestClient

from nkfi_attendance.face.engine import FaceObservation
from nkfi_attendance.face.liveness import LivenessRules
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


def face(
    *vector: float, faces: int = 1, yaw: float = 0.0, model_version: str = "fake-1"
) -> FaceObservation:
    return FaceObservation(
        found=True,
        model_version=model_version,
        box=(0, 0, 200, 240),
        score=0.95,
        faces=faces,
        sharpness=500,
        yaw=yaw,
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
    for who, vector in (("ngozi", (0.9, 0.1, 0.0, 0.0)), ("ibrahim", (0.1, 0.95, 0.0, 0.0))):
        face_engine.script(f"{who}-at-camera", face(*vector))
        face_engine.script(f"{who}-turned", face(*vector, yaw=35))
    face_engine.script("ngozi-turned-left", face(0.9, 0.1, 0.0, 0.0, yaw=-35))
    face_engine.script("ngozi-half-turned", face(0.9, 0.1, 0.0, 0.0, yaw=20))
    face_engine.script("stranger-at-camera", face(*STRANGER))
    face_engine.script("stranger-turned", face(*STRANGER, yaw=35))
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


def turn_and_scan(device: TestClient, session: dict, who: str) -> dict:
    """The Student faces the camera, turns their head and faces it again: the Liveness Check
    passes on the last frame, which is then matched."""
    scan(device, session, f"{who}-at-camera")
    scan(device, session, f"{who}-turned")
    return scan(device, session, f"{who}-at-camera")


def test_a_confident_match_marks_the_student_present_with_their_name(
    capture_device, lecture, clock
):
    session = opened(capture_device, lecture)
    clock.advance(minutes=3)

    scanned = turn_and_scan(capture_device, session, "ngozi")

    assert scanned == {
        "result": "marked",
        "student": {"id": lecture["ngozi"], "matric_number": "ND/CS/24/001", "name": "Ngozi Eze"},
        "present": 1,
        "expected": 3,
        "liveness": None,
    }
    marks = capture_device.get(f"/api/class-sessions/{session['id']}").json()["marks"]
    assert [(m["student"]["name"], m["status"], m["marked_at"]) for m in marks] == [
        ("Ngozi Eze", "present", "2027-01-11T08:03:00+00:00"),
        ("Ibrahim Sani", None, None),
        ("Kemi Ajayi", None, None),
    ]


def test_a_student_already_marked_is_told_so_and_not_marked_twice(capture_device, lecture, clock):
    session = opened(capture_device, lecture)
    turn_and_scan(capture_device, session, "ngozi")
    clock.advance(minutes=1)

    scanned = turn_and_scan(capture_device, session, "ngozi")

    assert (scanned["result"], scanned["student"]["name"]) == ("already_marked", "Ngozi Eze")
    assert (scanned["present"], scanned["expected"]) == (1, 3)
    [ngozi, *_] = capture_device.get(f"/api/class-sessions/{session['id']}").json()["marks"]
    assert ngozi["marked_at"] == "2027-01-11T08:00:00+00:00"  # the first scan's time


def test_the_running_count_shows_marked_against_expected(capture_device, lecture):
    session = opened(capture_device, lecture)

    counts = [
        (s["present"], s["expected"])
        for s in (
            turn_and_scan(capture_device, session, "ngozi"),
            turn_and_scan(capture_device, session, "stranger"),
            turn_and_scan(capture_device, session, "ibrahim"),
        )
    ]

    assert counts == [(1, 3), (1, 3), (2, 3)]
    session = capture_device.get(f"/api/class-sessions/{session['id']}").json()
    assert (session["present"], session["expected"]) == (2, 3)


@pytest.mark.parametrize(
    ("frame", "result"),
    [
        ("empty-hall", "no_face"),
        ("two-faces", "several_faces"),
    ],
)
def test_frames_without_one_known_face_mark_nobody(capture_device, lecture, frame, result):
    session = opened(capture_device, lecture)

    scanned = scan(capture_device, session, frame)

    assert (scanned["result"], scanned["student"], scanned["present"]) == (result, None, 0)


def test_a_face_nobody_enrolled_is_not_recognised(capture_device, lecture):
    session = opened(capture_device, lecture)

    scanned = turn_and_scan(capture_device, session, "stranger")

    assert (scanned["result"], scanned["student"], scanned["present"]) == (
        "not_recognised",
        None,
        0,
    )


def test_a_face_from_another_face_model_is_not_recognised(capture_device, lecture, face_engine):
    session = opened(capture_device, lecture)
    face_engine.script("newer-at-camera", face(*NGOZI, model_version="fake-2"))
    face_engine.script("newer-turned", face(*NGOZI, yaw=30, model_version="fake-2"))

    assert turn_and_scan(capture_device, session, "newer")["result"] == "not_recognised"


# --- Liveness Check (#10) -------------------------------------------------------------------


def test_a_student_is_marked_only_after_turning_their_head_and_back(capture_device, lecture):
    session = opened(capture_device, lecture)

    steps = [
        (r["result"], r["liveness"], r["present"])
        for r in (
            scan(capture_device, session, "ngozi-at-camera"),
            scan(capture_device, session, "ngozi-half-turned"),
            scan(capture_device, session, "ngozi-turned"),
            scan(capture_device, session, "ngozi-at-camera"),
        )
    ]

    assert steps == [
        ("checking_liveness", {"step": "turn_head", "failure": None}, 0),
        ("checking_liveness", {"step": "turn_head", "failure": None}, 0),
        ("checking_liveness", {"step": "face_back", "failure": None}, 0),
        ("marked", None, 1),
    ]


def test_turning_to_either_side_passes(capture_device, lecture):
    session = opened(capture_device, lecture)
    scan(capture_device, session, "ngozi-at-camera")
    scan(capture_device, session, "ngozi-turned-left")

    assert scan(capture_device, session, "ngozi-at-camera")["result"] == "marked"


def test_a_check_starts_only_once_the_face_looks_at_the_camera(capture_device, lecture):
    """Otherwise a turned face could pass by just turning back."""
    session = opened(capture_device, lecture)

    first = scan(capture_device, session, "ngozi-turned")
    second = scan(capture_device, session, "ngozi-at-camera")

    assert (first["result"], first["liveness"]["step"]) == ("checking_liveness", "face_camera")
    assert (second["result"], second["liveness"]["step"]) == ("checking_liveness", "turn_head")


def test_a_face_that_stays_still_is_never_marked(capture_device, lecture, clock):
    """A photo or a screen held up to the camera doesn't turn its head."""
    session = opened(capture_device, lecture)

    results = []
    for _ in range(40):
        results.append(scan(capture_device, session, "ngozi-at-camera")["result"])
        clock.advance(seconds=0.5)

    assert "marked" not in results
    assert "liveness_failed" in results
    assert capture_device.get(f"/api/class-sessions/{session['id']}").json()["present"] == 0


def test_a_face_swapped_mid_turn_is_not_marked(capture_device, lecture):
    """One face turns away and another looks back: neither has passed the check."""
    session = opened(capture_device, lecture)
    scan(capture_device, session, "ngozi-at-camera")
    scan(capture_device, session, "ngozi-turned")

    swapped = scan(capture_device, session, "ibrahim-at-camera")

    assert (swapped["result"], swapped["liveness"]["failure"]) == (
        "liveness_failed",
        "face_changed",
    )
    assert swapped["present"] == 0
    # Ibrahim starts his own check from the beginning.
    assert scan(capture_device, session, "ibrahim-at-camera")["liveness"]["step"] == "turn_head"


def test_a_turned_face_need_not_look_like_the_front_of_it(capture_device, lecture, face_engine):
    """Face vectors drift as a head turns, so identity is compared only facing the camera."""
    session = opened(capture_device, lecture)
    face_engine.script("ngozi-in-profile", face(0.2, 0.5, 0.8, 0.0, yaw=50))  # 0.26 alike
    scan(capture_device, session, "ngozi-at-camera")

    assert scan(capture_device, session, "ngozi-in-profile")["liveness"]["step"] == "face_back"
    assert scan(capture_device, session, "ngozi-at-camera")["result"] == "marked"


def test_the_next_student_starts_afresh_when_the_last_one_walked_away_mid_check(
    capture_device, lecture, clock
):
    session = opened(capture_device, lecture)
    scan(capture_device, session, "ngozi-at-camera")
    scan(capture_device, session, "ngozi-turned")
    clock.advance(seconds=1)
    scan(capture_device, session, "empty-hall")
    clock.advance(seconds=2)

    next_student = scan(capture_device, session, "ibrahim-at-camera")

    assert (next_student["result"], next_student["liveness"]) == (
        "checking_liveness",
        {"step": "turn_head", "failure": None},
    )


def test_a_turn_that_takes_too_long_is_not_marked(capture_device, lecture, clock):
    session = opened(capture_device, lecture)
    scan(capture_device, session, "ngozi-at-camera")
    for _ in range(8):  # turning slowly, never far enough, for the whole 8 seconds
        clock.advance(seconds=1)
        scan(capture_device, session, "ngozi-half-turned")
    clock.advance(seconds=1)

    late = scan(capture_device, session, "ngozi-turned")

    assert (late["result"], late["liveness"]["failure"]) == ("liveness_failed", "timed_out")
    assert scan(capture_device, session, "ngozi-at-camera")["result"] == "checking_liveness"
    assert capture_device.get(f"/api/class-sessions/{session['id']}").json()["present"] == 0


def test_two_faces_start_the_check_again(capture_device, lecture):
    session = opened(capture_device, lecture)
    scan(capture_device, session, "ngozi-at-camera")
    scan(capture_device, session, "ngozi-turned")
    assert scan(capture_device, session, "two-faces")["result"] == "several_faces"

    assert scan(capture_device, session, "ngozi-at-camera")["liveness"]["step"] == "turn_head"


def test_a_capture_device_can_ask_for_a_wider_turn_and_allow_longer_for_it(
    tmp_path, clock, face_engine, capture_device, lecture
):
    """A Capture Device that wants a wider turn, and allows longer for it."""
    rules = LivenessRules(turned_degrees=40, time_limit_seconds=20)
    with machine(tmp_path / "capture-device", clock, face_engine, liveness_rules=rules) as strict:
        session = opened(strict, lecture)
        scan(strict, session, "ngozi-at-camera")
        for _ in range(12):
            clock.advance(seconds=1)
            scan(strict, session, "ngozi-half-turned")

        assert scan(strict, session, "ngozi-turned")["liveness"]["step"] == "turn_head"  # 35° < 40°

        face_engine.script("ngozi-turned-far", face(0.9, 0.1, 0.0, 0.0, yaw=45))
        assert scan(strict, session, "ngozi-turned-far")["liveness"]["step"] == "face_back"
        assert scan(strict, session, "ngozi-at-camera")["result"] == "marked"


def test_a_student_not_registered_on_the_course_is_not_marked(
    central_pc, hod, capture_device, lecture, face_engine
):
    """Only the Students the Class Session expects are matched, however well a face fits."""
    base = f"/api/semesters/{lecture['semester']}/courses/{lecture['com111']}"
    r = central_pc.delete(f"{base}/registrations/{lecture['ngozi']}", headers=hod)
    assert r.status_code == 204, r.text
    load_pack(capture_device, build_pack(central_pc, hod, lecture["laptop"]))
    session = opened(capture_device, lecture)

    scanned = turn_and_scan(capture_device, session, "ngozi")

    assert (scanned["result"], scanned["expected"]) == ("not_recognised", 2)


def test_two_class_sessions_of_one_course_on_one_day_are_separate(capture_device, lecture, clock):
    first = opened(capture_device, lecture)
    turn_and_scan(capture_device, first, "ngozi")
    capture_device.post(f"/api/class-sessions/{first['id']}/close")
    clock.advance(hours=2)

    second = opened(capture_device, lecture)
    scanned = turn_and_scan(capture_device, second, "ngozi")

    assert second["id"] != first["id"]
    assert second["opened_at"] == "2027-01-11T10:00:00+00:00"
    assert (scanned["result"], scanned["present"]) == ("marked", 1)
    first = capture_device.get(f"/api/class-sessions/{first['id']}").json()
    assert first["closed_at"] == "2027-01-11T08:00:00+00:00"
    assert first["present"] == 1


# --- Closing ------------------------------------------------------------------------------


def test_closing_marks_every_unmarked_registered_student_absent(capture_device, lecture, clock):
    session = opened(capture_device, lecture)
    turn_and_scan(capture_device, session, "ibrahim")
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
    turn_and_scan(capture_device, session, "ngozi")

    with machine(tmp_path / "capture-device", clock, face_engine) as restarted:
        carried_on = restarted.get("/api/class-sessions/open").json()
        assert carried_on["id"] == session["id"]
        assert [(m["student"]["name"], m["status"]) for m in carried_on["marks"]] == [
            ("Ngozi Eze", "present"),
            ("Ibrahim Sani", None),
            ("Kemi Ajayi", None),
        ]
        assert turn_and_scan(restarted, carried_on, "ibrahim")["present"] == 2
