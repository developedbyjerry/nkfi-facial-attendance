"""Face Enrollment: turning a Student's snapshots into stored face vectors.

Every snapshot goes through the Face Engine and must show one usable face. Each vector is
stored on its own with its model version, the first snapshot is kept as the enrollment
photo, and a new face too like an enrolled Student's stops until the HOD confirms they are
different people.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from nkfi_attendance.db.database import Database
from nkfi_attendance.directory import service as directory
from nkfi_attendance.face.engine import FaceEngine, FaceObservation
from nkfi_attendance.face.vectors import from_bytes, similarity, to_bytes


@dataclass(frozen=True)
class EnrollmentRules:
    """What makes a snapshot usable and a face a look-alike. Settings to tune on real
    enrollment data, injected through create_app."""

    min_snapshots: int = 3
    min_face_width: float = 80.0  # pixels in the camera frame
    max_yaw: float = 20.0  # degrees either way from facing the camera
    # SFace's published same-person threshold for cosine similarity (OpenCV Zoo).
    look_alike_similarity: float = 0.363


NO_FACE = "No face found. Make sure the Student's whole face is in the picture, in good light"
TOO_SMALL = "The face is too small. Ask the Student to come closer to the camera"
TURNED = "The Student is turned away. Ask them to look straight at the camera"


class AlreadyEnrolled(Exception):
    pass


class NotEnrolled(Exception):
    pass


class MissingConfirmation(Exception):
    """The ID-card check or the Student's consent hasn't been confirmed."""


class TooFewSnapshots(Exception):
    def __init__(self, needed: int) -> None:
        self.needed = needed


class UnusableSnapshot(Exception):
    def __init__(self, position: int, problem: str) -> None:
        self.position = position
        self.problem = problem


class LookAlike(Exception):
    """A snapshot matches another enrolled Student closely enough to be the same person."""

    def __init__(self, student: directory.Student, photo: bytes) -> None:
        self.student = student
        self.photo = photo


@dataclass(frozen=True)
class Enrollment:
    student_id: int
    snapshots: int
    model_versions: tuple[str, ...]
    enrolled_at: datetime


def snapshot_problem(observation: FaceObservation, rules: EnrollmentRules) -> str | None:
    """What stops this snapshot becoming part of an enrollment, or None if it's usable."""
    if not observation.found:
        return NO_FACE
    if observation.box[2] < rules.min_face_width:
        return TOO_SMALL
    if abs(observation.yaw) > rules.max_yaw:
        return TURNED
    return None


def check_snapshot(engine: FaceEngine, rules: EnrollmentRules, frame: bytes) -> str | None:
    return snapshot_problem(engine.observe(frame), rules)


def enroll(
    db: Database,
    engine: FaceEngine,
    rules: EnrollmentRules,
    department: str,
    student_id: int,
    *,
    id_card_checked: bool,
    consent_given: bool,
    snapshots: Sequence[bytes],
    different_from: Sequence[int],
    now: datetime,
) -> Enrollment:
    directory.own_student(db, department, student_id)
    if _is_enrolled(db, student_id):
        raise AlreadyEnrolled
    if not (id_card_checked and consent_given):
        raise MissingConfirmation(_missing(id_card_checked, consent_given))
    if len(snapshots) < rules.min_snapshots:
        raise TooFewSnapshots(rules.min_snapshots - len(snapshots))
    faces = _usable_faces(engine, rules, snapshots)
    _refuse_look_alikes(db, rules, student_id, faces, different_from)
    stamp = now.isoformat()
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO face_enrollments VALUES (?, ?, ?, ?, ?)",
            (student_id, stamp, stamp, stamp, snapshots[0]),
        )
        _store_vectors(conn, student_id, faces, stamp)
    return _enrollment(db, student_id)


def add_snapshots(
    db: Database,
    engine: FaceEngine,
    rules: EnrollmentRules,
    department: str,
    student_id: int,
    *,
    snapshots: Sequence[bytes],
    different_from: Sequence[int],
    now: datetime,
) -> Enrollment:
    """More snapshots for an enrolled Student, such as after a change in appearance."""
    directory.own_student(db, department, student_id)
    if not _is_enrolled(db, student_id):
        raise NotEnrolled
    if not snapshots:
        raise TooFewSnapshots(1)
    faces = _usable_faces(engine, rules, snapshots)
    _refuse_look_alikes(db, rules, student_id, faces, different_from)
    with db.connect() as conn:
        _store_vectors(conn, student_id, faces, now.isoformat())
    return _enrollment(db, student_id)


def list_enrollments(db: Database, department: str) -> list[Enrollment]:
    """The enrolled Students among those the HOD can see."""
    visible = {s.id for s in directory.list_students(db, department)}
    with db.connect() as conn:
        ids = [r[0] for r in conn.execute("SELECT student_id FROM face_enrollments")]
    return [_enrollment(db, i) for i in sorted(ids) if i in visible]


def photo(db: Database, department: str, student_id: int) -> bytes:
    directory.visible_student(db, department, student_id)
    with db.connect() as conn:
        row = conn.execute(
            "SELECT photo FROM face_enrollments WHERE student_id = ?", (student_id,)
        ).fetchone()
    if row is None:
        raise NotEnrolled
    return row["photo"]


def _missing(id_card_checked: bool, consent_given: bool) -> str:
    steps = []
    if not id_card_checked:
        steps.append("Check the Student's school ID card against their Matric Number")
    if not consent_given:
        steps.append("record the Student's consent" if steps else "Record the Student's consent")
    return " and ".join(steps) + ", then tick the box for each"


def _usable_faces(
    engine: FaceEngine, rules: EnrollmentRules, snapshots: Sequence[bytes]
) -> list[FaceObservation]:
    faces = []
    for position, frame in enumerate(snapshots, start=1):
        observation = engine.observe(frame)
        problem = snapshot_problem(observation, rules)
        if problem:
            raise UnusableSnapshot(position, problem)
        faces.append(observation)
    return faces


def _refuse_look_alikes(
    db: Database,
    rules: EnrollmentRules,
    student_id: int,
    faces: Sequence[FaceObservation],
    different_from: Sequence[int],
) -> None:
    """Raise LookAlike for the enrolled Student most like any of these faces, compared
    snapshot by snapshot with vectors from the same model, unless the HOD has already
    confirmed they are a different person."""
    skip = {student_id, *different_from}
    closest: dict[int, float] = {}
    with db.connect() as conn:
        for version in {f.model_version for f in faces}:
            rows = conn.execute(
                "SELECT student_id, vector FROM face_vectors WHERE model_version = ?",
                (version,),
            ).fetchall()
            for row in rows:
                if row["student_id"] in skip:
                    continue
                stored = from_bytes(row["vector"])
                for f in faces:
                    if f.model_version == version:
                        score = similarity(f.vector, stored)
                        closest[row["student_id"]] = max(closest.get(row["student_id"], -1), score)
    if not closest:
        return
    best = max(closest, key=lambda s: closest[s])
    if closest[best] >= rules.look_alike_similarity:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT photo FROM face_enrollments WHERE student_id = ?", (best,)
            ).fetchone()
        raise LookAlike(directory.get_student(db, best), row["photo"])


def _store_vectors(
    conn: sqlite3.Connection, student_id: int, faces: Sequence[FaceObservation], stamp: str
) -> None:
    conn.executemany(
        "INSERT INTO face_vectors (student_id, model_version, vector, captured_at)"
        " VALUES (?, ?, ?, ?)",
        [(student_id, f.model_version, to_bytes(f.vector), stamp) for f in faces],
    )


def _is_enrolled(db: Database, student_id: int) -> bool:
    with db.connect() as conn:
        return (
            conn.execute(
                "SELECT 1 FROM face_enrollments WHERE student_id = ?", (student_id,)
            ).fetchone()
            is not None
        )


def _enrollment(db: Database, student_id: int) -> Enrollment:
    with db.connect() as conn:
        enrolled_at = conn.execute(
            "SELECT enrolled_at FROM face_enrollments WHERE student_id = ?", (student_id,)
        ).fetchone()["enrolled_at"]
        rows = conn.execute(
            "SELECT model_version, COUNT(*) AS n FROM face_vectors WHERE student_id = ?"
            " GROUP BY model_version ORDER BY model_version",
            (student_id,),
        ).fetchall()
    return Enrollment(
        student_id,
        sum(r["n"] for r in rows),
        tuple(r["model_version"] for r in rows),
        datetime.fromisoformat(enrolled_at),
    )
