"""Fixtures shared by the API tests of a Lecturer's laptop: a loaded Capture Pack, ready to
open a Class Session."""

from __future__ import annotations

import base64

import pytest

from nkfi_attendance.face.engine import FaceObservation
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
