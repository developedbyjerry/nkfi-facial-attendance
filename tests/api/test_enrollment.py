"""Face Enrollment (#7): the ID-card check, consent, snapshots, look-alikes and photos."""

from __future__ import annotations

import base64

import pytest
from fastapi.testclient import TestClient

from nkfi_attendance.face.engine import FaceObservation
from tests.conftest import hod_of, login
from tests.fakes import FakeFaceEngine


def face(
    *vector: float,
    width: float = 200,
    yaw: float = 0.0,
    faces: int = 1,
    sharpness: float = 500.0,
    version: str = "fake-1",
):
    return FaceObservation(
        found=True,
        model_version=version,
        box=(100.0, 80.0, width, width * 1.2),
        score=0.95,
        faces=faces,
        sharpness=sharpness,
        yaw=yaw,
        vector=vector,
    )


def frames(*names: str) -> list[str]:
    """Mock camera frames as the browser sends them: base64 of the frame bytes."""
    return [base64.b64encode(name.encode()).decode() for name in names]


@pytest.fixture
def ngozi_frames(face_engine: FakeFaceEngine) -> list[str]:
    """Three snapshots of one face, from slightly different angles."""
    face_engine.script("ngozi-1", face(1.0, 0.0, 0.0, 0.0))
    face_engine.script("ngozi-2", face(0.9, 0.1, 0.0, 0.0, yaw=8))
    face_engine.script("ngozi-3", face(0.9, 0.0, 0.1, 0.0, yaw=-8))
    return frames("ngozi-1", "ngozi-2", "ngozi-3")


def add_student(client: TestClient, hod, matric: str, name: str) -> int:
    body = {"matric_number": matric, "name": name, "level": "ND I"}
    r = client.post("/api/students", json=body, headers=hod)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def enroll(client, hod, student, snapshots, *, id_card=True, consent=True, different_from=()):
    body = {
        "id_card_checked": id_card,
        "consent_given": consent,
        "snapshots": snapshots,
        "different_from": list(different_from),
    }
    return client.put(f"/api/students/{student}/face-enrollment", json=body, headers=hod)


def enrollments(client, hod) -> dict[int, dict]:
    return {e["student_id"]: e for e in client.get("/api/face-enrollments", headers=hod).json()}


@pytest.fixture
def ngozi(central_pc, hod) -> int:
    return add_student(central_pc, hod, "ND/CS/24/001", "Ngozi Eze")


def test_hod_enrolls_a_student_with_three_snapshots(central_pc, hod, ngozi, ngozi_frames):
    r = enroll(central_pc, hod, ngozi, ngozi_frames)

    assert r.status_code == 201, r.text
    assert enrollments(central_pc, hod)[ngozi] == {
        "student_id": ngozi,
        "snapshots": 3,
        "model_versions": ["fake-1"],
        "enrolled_at": "2027-01-11T08:00:00+00:00",
        "enrolled_by": "CS",
        "confirmed_different_from": [],
    }


def test_the_first_snapshot_is_kept_as_the_enrollment_photo(central_pc, hod, ngozi, ngozi_frames):
    enroll(central_pc, hod, ngozi, ngozi_frames)

    r = central_pc.get(f"/api/students/{ngozi}/face-photo", headers=hod)
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.content == b"ngozi-1"


@pytest.mark.parametrize(
    ("id_card", "consent", "missing"),
    [(False, True, "school ID card"), (True, False, "consent"), (False, False, "school ID card")],
)
def test_enrollment_needs_the_id_card_check_and_consent(
    central_pc, hod, ngozi, ngozi_frames, id_card, consent, missing
):
    r = enroll(central_pc, hod, ngozi, ngozi_frames, id_card=id_card, consent=consent)

    assert r.status_code == 422
    assert missing in r.json()["detail"]
    assert ngozi not in enrollments(central_pc, hod)


def test_enrollment_needs_at_least_three_snapshots(central_pc, hod, ngozi, ngozi_frames):
    r = enroll(central_pc, hod, ngozi, ngozi_frames[:2])

    assert r.status_code == 422
    assert "three snapshots" in r.json()["detail"]
    assert ngozi not in enrollments(central_pc, hod)


def test_a_snapshot_with_no_usable_face_is_rejected_with_a_clear_message(
    central_pc, hod, ngozi, ngozi_frames
):
    snapshots = [ngozi_frames[0], *frames("an empty chair"), ngozi_frames[2]]
    r = enroll(central_pc, hod, ngozi, snapshots)

    assert r.status_code == 422
    assert r.json()["detail"].startswith("Snapshot 2: No face found")
    assert ngozi not in enrollments(central_pc, hod)


@pytest.mark.parametrize(
    ("observation", "problem"),
    [
        (None, "No face found"),
        (face(1.0, 0.0, width=40), "too small"),
        (face(1.0, 0.0, yaw=35), "look straight at the camera"),
        (face(1.0, 0.0, faces=2), "Only the Student"),
        (face(1.0, 0.0, sharpness=12), "blurred"),
    ],
)
def test_checking_a_snapshot_says_what_to_fix(central_pc, hod, face_engine, observation, problem):
    if observation:
        face_engine.script("snapshot", observation)
    r = central_pc.post(
        "/api/snapshot-checks", json={"snapshot": frames("snapshot")[0]}, headers=hod
    )

    assert r.status_code == 200
    assert r.json()["usable"] is False
    assert problem in r.json()["problem"]


def test_a_good_snapshot_passes_the_check(central_pc, hod, ngozi_frames):
    r = central_pc.post("/api/snapshot-checks", json={"snapshot": ngozi_frames[0]}, headers=hod)
    assert r.json() == {"usable": True, "problem": None}


def test_a_snapshot_that_is_not_base64_is_refused(central_pc, hod, ngozi):
    r = enroll(central_pc, hod, ngozi, ["not base64!", "x", "y"])
    assert r.status_code == 422


def test_a_new_enrollment_like_an_enrolled_student_stops_with_a_warning(
    central_pc, hod, face_engine, ngozi, ngozi_frames
):
    enroll(central_pc, hod, ngozi, ngozi_frames)
    twin = add_student(central_pc, hod, "ND/CS/24/002", "Nkechi Eze")
    face_engine.script("nkechi-1", face(0.0, 0.0, 1.0, 0.0))
    face_engine.script("nkechi-2", face(0.0, 0.0, 0.9, 0.1))
    face_engine.script("nkechi-3", face(0.85, 0.0, 0.1, 0.0))  # this one looks like Ngozi

    r = enroll(central_pc, hod, twin, frames("nkechi-1", "nkechi-2", "nkechi-3"))

    assert r.status_code == 409
    detail = r.json()["detail"]
    assert "Ngozi Eze" in detail["message"]
    assert detail["look_alike"]["id"] == ngozi
    assert detail["look_alike"]["matric_number"] == "ND/CS/24/001"
    assert base64.b64decode(detail["look_alike"]["photo"]) == b"ngozi-1"
    assert twin not in enrollments(central_pc, hod)

    r = enroll(
        central_pc, hod, twin, frames("nkechi-1", "nkechi-2", "nkechi-3"), different_from=[ngozi]
    )
    assert r.status_code == 201, r.text
    assert enrollments(central_pc, hod)[twin]["confirmed_different_from"] == [ngozi]


def test_naming_a_student_who_is_not_a_look_alike_records_nothing(
    central_pc, hod, face_engine, ngozi, ngozi_frames
):
    enroll(central_pc, hod, ngozi, ngozi_frames)
    other = add_student(central_pc, hod, "ND/CS/24/006", "Tunde Ade")
    for n in (1, 2, 3):
        face_engine.script(f"tunde-{n}", face(0.0, 0.0, 0.0, 1.0))

    tunde = frames("tunde-1", "tunde-2", "tunde-3")
    r = enroll(central_pc, hod, other, tunde, different_from=[ngozi])

    assert r.status_code == 201, r.text
    assert enrollments(central_pc, hod)[other]["confirmed_different_from"] == []


def test_each_snapshot_is_compared_on_its_own_not_averaged(
    central_pc, hod, face_engine, ngozi, ngozi_frames
):
    # Ngozi's second snapshot points along a direction her average barely does.
    face_engine.script("ngozi-1", face(3.0, 0.0, 0.0, 0.0))
    face_engine.script("ngozi-2", face(0.0, 1.0, 0.0, 0.0))
    face_engine.script("ngozi-3", face(3.0, 0.0, 0.3, 0.0))
    enroll(central_pc, hod, ngozi, ngozi_frames)
    other = add_student(central_pc, hod, "ND/CS/24/003", "Musa Bello")
    face_engine.script("musa-1", face(0.0, 0.0, 0.0, 1.0))
    face_engine.script("musa-2", face(0.0, 0.0, 0.1, 1.0))
    face_engine.script("musa-3", face(0.0, 1.0, 0.0, 0.05))

    r = enroll(central_pc, hod, other, frames("musa-1", "musa-2", "musa-3"))

    assert r.status_code == 409
    assert r.json()["detail"]["look_alike"]["id"] == ngozi


def test_vectors_from_another_model_version_are_kept_apart(
    central_pc, hod, face_engine, ngozi, ngozi_frames
):
    enroll(central_pc, hod, ngozi, ngozi_frames)
    face_engine.model_version = "fake-2"
    other = add_student(central_pc, hod, "ND/CS/24/004", "Grace Udo")
    for n in (1, 2, 3):  # identical numbers, but from a different model
        face_engine.script(f"grace-{n}", face(1.0, 0.0, 0.0, 0.0, version="fake-2"))

    r = enroll(central_pc, hod, other, frames("grace-1", "grace-2", "grace-3"))

    assert r.status_code == 201, r.text
    assert enrollments(central_pc, hod)[other]["model_versions"] == ["fake-2"]


def test_hod_adds_more_snapshots_to_an_enrolled_student_later(
    central_pc, hod, face_engine, clock, ngozi, ngozi_frames
):
    enroll(central_pc, hod, ngozi, ngozi_frames)
    face_engine.script("ngozi-glasses", face(0.95, 0.0, 0.0, 0.1))
    clock.advance(days=90)
    hod = login(central_pc, "CS", "4821")  # the earlier login has long ended

    r = central_pc.post(
        f"/api/students/{ngozi}/face-snapshots",
        json={"snapshots": frames("ngozi-glasses")},
        headers=hod,
    )

    assert r.status_code == 201, r.text
    assert enrollments(central_pc, hod)[ngozi]["snapshots"] == 4
    photo = central_pc.get(f"/api/students/{ngozi}/face-photo", headers=hod).content
    assert photo == b"ngozi-1"


def test_adding_snapshots_needs_an_enrollment_first(central_pc, hod, ngozi, ngozi_frames):
    r = central_pc.post(
        f"/api/students/{ngozi}/face-snapshots", json={"snapshots": ngozi_frames}, headers=hod
    )
    assert r.status_code == 409
    assert "not enrolled" in r.json()["detail"]


def test_enrolling_a_student_twice_is_refused(central_pc, hod, ngozi, ngozi_frames):
    enroll(central_pc, hod, ngozi, ngozi_frames)

    r = enroll(central_pc, hod, ngozi, ngozi_frames)

    assert r.status_code == 409
    assert "Add snapshots" in r.json()["detail"]


def test_an_unenrolled_student_has_no_photo(central_pc, hod, ngozi):
    assert central_pc.get(f"/api/students/{ngozi}/face-photo", headers=hod).status_code == 404


def test_hods_enroll_only_their_own_departments_students(central_pc, hod, ngozi, ngozi_frames):
    for other in ("EE", "GNS"):
        r = enroll(central_pc, hod_of(central_pc, other), ngozi, ngozi_frames)
        assert r.status_code == 404
    assert ngozi not in enrollments(central_pc, hod)


def test_face_enrollment_happens_only_on_the_central_pc(client, ngozi_frames):
    r = enroll(client, {}, 1, ngozi_frames)
    assert r.status_code == 409
    assert "Central PC" in r.json()["detail"]
