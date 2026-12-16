"""Face Enrollment: turning a Student's Snapshots into stored face vectors.

Every Snapshot goes through the Face Engine and must show one usable face. Each vector is
stored on its own with its model version, the first Snapshot is kept as the Enrollment
Photo, and a face too like an enrolled Student's (a Look-alike) stops until the HOD confirms
they are different people. Look-alikes are searched across every Department: the one place a
HOD sees another Department's Student, because one person under two Matric Numbers is
exactly the case Department scoping would hide.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from nkfi_attendance.db.database import Database
from nkfi_attendance.directory import service as directory
from nkfi_attendance.face.engine import FaceEngine, FaceObservation
from nkfi_attendance.face.vectors import from_bytes, similarity, to_bytes
from nkfi_attendance.face.yunet_sface import SAME_PERSON_SIMILARITY


@dataclass(frozen=True)
class EnrollmentRules:
    """What makes a Snapshot usable and a face a Look-alike. Settings to tune on real
    enrollment data, injected through create_app."""

    min_snapshots: int = 3
    min_face_width: float = 80.0  # pixels in the camera frame
    max_yaw: float = 20.0  # degrees either way from facing the camera
    # Below this the face is blurred; see yunet_sface._sharpness for measured values.
    min_sharpness: float = 50.0
    look_alike_similarity: float = SAME_PERSON_SIMILARITY


SnapshotProblem = Literal["no_face", "several_faces", "too_small", "turned_away", "blurred"]


class AlreadyEnrolled(Exception):
    pass


class NotEnrolled(Exception):
    pass


class MissingConfirmation(Exception):
    def __init__(self, *, id_card_checked: bool, consent_given: bool) -> None:
        self.id_card_checked = id_card_checked
        self.consent_given = consent_given


class TooFewSnapshots(Exception):
    def __init__(self, needed: int) -> None:
        self.needed = needed


class UnusableSnapshot(Exception):
    def __init__(self, position: int, problem: SnapshotProblem) -> None:
        self.position = position
        self.problem: SnapshotProblem = problem


class LookAlike(Exception):
    """A Snapshot matches another enrolled Student closely enough to be the same person."""

    def __init__(self, student: directory.Student, photo: bytes) -> None:
        self.student = student
        self.photo = photo


@dataclass(frozen=True)
class Enrollment:
    student_id: int
    snapshots: int
    model_versions: tuple[str, ...]
    enrolled_at: datetime
    enrolled_by: str
    confirmed_different_from: tuple[int, ...] = field(default=())


def snapshot_problem(
    observation: FaceObservation, rules: EnrollmentRules
) -> SnapshotProblem | None:
    """What stops this Snapshot becoming part of an enrollment, or None if it's usable."""
    if not observation.found:
        return "no_face"
    if observation.faces > 1:
        return "several_faces"
    if observation.width < rules.min_face_width:
        return "too_small"
    if abs(observation.yaw) > rules.max_yaw:
        return "turned_away"
    if observation.sharpness < rules.min_sharpness:
        return "blurred"
    return None


def check_snapshot(
    engine: FaceEngine, rules: EnrollmentRules, frame: bytes
) -> SnapshotProblem | None:
    return snapshot_problem(engine.observe(frame), rules)


@dataclass(frozen=True)
class Request:
    """Who is enrolling, and what they sent."""

    department: str
    student_id: int
    snapshots: Sequence[bytes]
    different_from: Sequence[int]
    now: datetime


def enroll(
    db: Database,
    engine: FaceEngine,
    rules: EnrollmentRules,
    request: Request,
    *,
    id_card_checked: bool,
    consent_given: bool,
) -> Enrollment:
    _check_still_here(directory.own_student(db, request.department, request.student_id))
    if _is_enrolled(db, request.student_id):
        raise AlreadyEnrolled
    if not (id_card_checked and consent_given):
        raise MissingConfirmation(id_card_checked=id_card_checked, consent_given=consent_given)
    if len(request.snapshots) < rules.min_snapshots:
        raise TooFewSnapshots(rules.min_snapshots - len(request.snapshots))
    faces = _usable_faces(engine, rules, request.snapshots)
    confirmed = _check_look_alikes(db, rules, request, faces)
    stamp = request.now.isoformat()
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO face_enrollments VALUES (?, ?, ?, ?, ?, ?)",
            (request.student_id, request.department, stamp, stamp, stamp, request.snapshots[0]),
        )
        _store(conn, request, faces, confirmed)
    return _enrollment(db, request.student_id)


def add_snapshots(
    db: Database, engine: FaceEngine, rules: EnrollmentRules, request: Request
) -> Enrollment:
    """More Snapshots for an enrolled Student, such as after a change in appearance."""
    _check_still_here(directory.own_student(db, request.department, request.student_id))
    if not _is_enrolled(db, request.student_id):
        raise NotEnrolled
    if not request.snapshots:
        raise TooFewSnapshots(1)
    faces = _usable_faces(engine, rules, request.snapshots)
    confirmed = _check_look_alikes(db, rules, request, faces)
    with db.connect() as conn:
        _store(conn, request, faces, confirmed)
    return _enrollment(db, request.student_id)


def list_enrollments(db: Database, department: str) -> list[Enrollment]:
    """The enrolled Students among those the HOD can see."""
    visible = {s.id for s in directory.list_students(db, department)}
    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT e.student_id, e.enrolled_at, e.enrolled_by, v.model_version,
                   COUNT(*) AS snapshots
              FROM face_enrollments e JOIN face_vectors v ON v.student_id = e.student_id
             GROUP BY e.student_id, v.model_version
             ORDER BY e.student_id, v.model_version
            """
        ).fetchall()
        confirmations = conn.execute(
            "SELECT student_id, look_alike_id FROM look_alike_confirmations ORDER BY look_alike_id"
        ).fetchall()
    confirmed: dict[int, list[int]] = {}
    for c in confirmations:
        confirmed.setdefault(c["student_id"], []).append(c["look_alike_id"])
    by_student: dict[int, list[sqlite3.Row]] = {}
    for row in rows:
        if row["student_id"] in visible:
            by_student.setdefault(row["student_id"], []).append(row)
    return [
        Enrollment(
            student_id,
            sum(r["snapshots"] for r in group),
            tuple(r["model_version"] for r in group),
            datetime.fromisoformat(group[0]["enrolled_at"]),
            group[0]["enrolled_by"],
            tuple(confirmed.get(student_id, ())),
        )
        for student_id, group in by_student.items()
    ]


@dataclass(frozen=True)
class StoredVector:
    model_version: str
    vector: bytes  # float32s, as stored


@dataclass(frozen=True)
class FaceData:
    """What a Capture Device needs to recognise one Student."""

    photo: bytes
    vectors: tuple[StoredVector, ...]


def face_data(db: Database, student_ids: Iterable[int]) -> dict[int, FaceData]:
    """Face data of the enrolled Students among `student_ids`. The caller has already
    scoped the Students (Capture Packs: the Lecturer's Course Registrations)."""
    wanted = sorted(set(student_ids))
    marks = ",".join("?" * len(wanted))
    with db.connect() as conn:
        photos = conn.execute(
            f"SELECT student_id, photo FROM face_enrollments WHERE student_id IN ({marks})",  # noqa: S608 - only ? marks
            wanted,
        ).fetchall()
        vectors = conn.execute(
            f"SELECT student_id, model_version, vector FROM face_vectors"  # noqa: S608 - only ? marks
            f" WHERE student_id IN ({marks}) ORDER BY id",
            wanted,
        ).fetchall()
    by_student: dict[int, list[StoredVector]] = {}
    for v in vectors:
        by_student.setdefault(v["student_id"], []).append(
            StoredVector(v["model_version"], v["vector"])
        )
    return {
        p["student_id"]: FaceData(p["photo"], tuple(by_student.get(p["student_id"], ())))
        for p in photos
    }


def delete_face_data(conn: sqlite3.Connection, student_id: int) -> None:
    """Forget a Student's face: their vectors, Enrollment Photo and the Look-alike
    confirmations naming them. For a Student who has left NKFI; the caller owns the
    transaction."""
    conn.execute(
        "DELETE FROM look_alike_confirmations WHERE student_id = ? OR look_alike_id = ?",
        (student_id, student_id),
    )
    conn.execute("DELETE FROM face_vectors WHERE student_id = ?", (student_id,))
    conn.execute("DELETE FROM face_enrollments WHERE student_id = ?", (student_id,))


def photo(db: Database, department: str, student_id: int) -> bytes:
    directory.visible_student(db, department, student_id)
    with db.connect() as conn:
        return _photo(conn, student_id)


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


def _check_look_alikes(
    db: Database, rules: EnrollmentRules, request: Request, faces: Sequence[FaceObservation]
) -> list[int]:
    """Raise LookAlike for the enrolled Student most like any of these faces, compared
    Snapshot by Snapshot with vectors from the same model. Look-alikes the HOD has already
    confirmed are different people don't count; they are returned, to be recorded."""
    similarity_to: dict[int, float] = {}
    with db.connect() as conn:
        for version in {f.model_version for f in faces}:
            stored = conn.execute(
                "SELECT student_id, vector FROM face_vectors"
                " WHERE model_version = ? AND student_id != ?",
                (version, request.student_id),
            ).fetchall()
            for row in stored:
                vector = from_bytes(row["vector"])
                for f in (f for f in faces if f.model_version == version):
                    score = similarity(f.vector, vector)
                    similarity_to[row["student_id"]] = max(
                        similarity_to.get(row["student_id"], -1.0), score
                    )
    look_alikes = [s for s, score in similarity_to.items() if score >= rules.look_alike_similarity]
    unconfirmed = [s for s in look_alikes if s not in request.different_from]
    if unconfirmed:
        closest = max(unconfirmed, key=lambda s: similarity_to[s])
        with db.connect() as conn:
            closest_photo = _photo(conn, closest)
        raise LookAlike(directory.get_student(db, closest), closest_photo)
    return sorted(look_alikes)


def _store(
    conn: sqlite3.Connection,
    request: Request,
    faces: Sequence[FaceObservation],
    confirmed_different_from: Sequence[int],
) -> None:
    stamp = request.now.isoformat()
    conn.executemany(
        "INSERT INTO face_vectors (student_id, model_version, vector, captured_at)"
        " VALUES (?, ?, ?, ?)",
        [(request.student_id, f.model_version, to_bytes(f.vector), stamp) for f in faces],
    )
    conn.executemany(
        "INSERT OR IGNORE INTO look_alike_confirmations VALUES (?, ?, ?, ?)",
        [
            (request.student_id, other, request.department, stamp)
            for other in confirmed_different_from
        ],
    )


def _photo(conn: sqlite3.Connection, student_id: int) -> bytes:
    row = conn.execute(
        "SELECT photo FROM face_enrollments WHERE student_id = ?", (student_id,)
    ).fetchone()
    if row is None:
        raise NotEnrolled
    return row["photo"]


def _check_still_here(student: directory.Student) -> None:
    if student.left:
        raise directory.HasLeft(student)


def _is_enrolled(db: Database, student_id: int) -> bool:
    with db.connect() as conn:
        found = conn.execute(
            "SELECT 1 FROM face_enrollments WHERE student_id = ?", (student_id,)
        ).fetchone()
    return found is not None


def _enrollment(db: Database, student_id: int) -> Enrollment:
    return next(
        e
        for e in list_enrollments(db, directory.get_student(db, student_id).department)
        if e.student_id == student_id
    )
