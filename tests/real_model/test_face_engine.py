"""The real YuNet + SFace Face Engine on local photos (never committed, never run in CI).

test_images/<person>/<n>.jpg holds photos of consenting or public-domain people, one folder
per person. These tests skip when the photos or the downloaded models are missing.
"""

from __future__ import annotations

import io
import time
from pathlib import Path

import pytest
from PIL import Image, ImageFilter

from nkfi_attendance.enrollment.service import EnrollmentRules
from nkfi_attendance.face.vectors import similarity
from nkfi_attendance.face.yunet_sface import SAME_PERSON_SIMILARITY, YuNetSFace, models_present

pytestmark = pytest.mark.real_model

TEST_IMAGES = Path(__file__).resolve().parents[2] / "test_images"


def photos() -> dict[str, list[bytes]]:
    return {
        person.name: [p.read_bytes() for p in sorted(person.glob("*.jpg"))]
        for person in sorted(TEST_IMAGES.iterdir())
        if person.is_dir()
    }


@pytest.fixture(scope="module")
def engine() -> YuNetSFace:
    if not models_present():
        pytest.skip("Face models missing: run python scripts/fetch_models.py")
    if not TEST_IMAGES.is_dir():
        pytest.skip("No test_images/ folder")
    return YuNetSFace()


@pytest.fixture(scope="module")
def people() -> dict[str, list[bytes]]:
    found = {name: shots for name, shots in photos().items() if shots}
    if len(found) < 2 or max(len(s) for s in found.values()) < 2:
        pytest.skip("test_images/ needs two people, one of them with two photos")
    return found


def jpeg(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, "JPEG")
    return out.getvalue()


def test_a_portrait_gives_one_face_with_landmarks_and_a_vector(engine, people):
    frame = next(iter(people.values()))[0]
    face = engine.observe(frame)

    assert face.found
    assert face.model_version == engine.model_version
    x, y, w, h = face.box
    assert w > 40 and h > 40
    assert len(face.landmarks) == 5
    assert all(x <= lx <= x + w and y <= ly <= y + h for lx, ly in face.landmarks)
    assert len(face.vector) == 128
    assert abs(face.yaw) < 20  # an official portrait faces the camera


def test_an_empty_frame_has_no_face(engine):
    assert not engine.observe(jpeg(Image.new("RGB", (640, 480), (120, 120, 120)))).found


def test_bytes_that_are_not_an_image_have_no_face(engine):
    assert not engine.observe(b"not a picture").found


def test_the_same_person_matches_across_photos(engine, people):
    for name, shots in people.items():
        vectors = [engine.observe(shot).vector for shot in shots]
        for later in vectors[1:]:
            assert similarity(vectors[0], later) >= SAME_PERSON_SIMILARITY, name


def test_different_people_do_not_match(engine, people):
    firsts = {name: engine.observe(shots[0]).vector for name, shots in people.items()}
    names = list(firsts)
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            assert similarity(firsts[a], firsts[b]) < SAME_PERSON_SIMILARITY, (a, b)


def test_a_mirrored_photo_turns_the_yaw_the_other_way(engine, people):
    shot = next(iter(people.values()))[0]
    image = Image.open(io.BytesIO(shot)).convert("RGB")
    w, h = image.size
    turned = image.crop((0, 0, int(w * 0.85), h))  # off-centre crop keeps the face frontal
    yaw = engine.observe(jpeg(turned)).yaw
    mirrored = engine.observe(jpeg(turned.transpose(Image.Transpose.FLIP_LEFT_RIGHT))).yaw
    assert yaw == pytest.approx(-mirrored, abs=3)


def test_one_frame_takes_well_under_a_second(engine, people):
    frame = next(iter(people.values()))[0]
    engine.observe(frame)  # warm up
    started = time.perf_counter()
    engine.observe(frame)
    assert time.perf_counter() - started < 1.0


def test_two_people_in_one_frame_are_counted(engine, people):
    a, b = (Image.open(io.BytesIO(shots[0])).convert("RGB") for shots in people.values())
    b = b.resize((round(b.width * a.height / b.height), a.height))
    pair = Image.new("RGB", (a.width + b.width, a.height))
    pair.paste(a, (0, 0))
    pair.paste(b, (a.width, 0))

    assert engine.observe(jpeg(pair)).faces == 2
    assert engine.observe(jpeg(a)).faces == 1


def test_a_blurred_photo_fails_the_sharpness_rule_and_a_sharp_one_passes(engine, people):
    rules = EnrollmentRules()
    for shots in people.values():
        image = Image.open(io.BytesIO(shots[0])).convert("RGB").resize((640, 800))
        sharp = engine.observe(jpeg(image))
        blurred = engine.observe(jpeg(image.filter(ImageFilter.GaussianBlur(8))))
        assert blurred.found  # the detector still finds a blurred face...
        assert sharp.sharpness >= rules.min_sharpness
        assert blurred.sharpness < rules.min_sharpness  # ...so sharpness must catch it


def test_three_snapshots_take_well_under_the_ten_second_enrollment_budget(engine, people):
    shots = max(people.values(), key=len)[:3]
    engine.observe(shots[0])  # warm up
    started = time.perf_counter()
    for shot in shots:
        engine.observe(shot)
    assert time.perf_counter() - started < 3.0
