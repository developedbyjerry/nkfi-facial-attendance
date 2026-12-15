"""Matching a scanned face against the face vectors of the Students a Class Session expects.

Only vectors from the scanning model's version are compared: a vector from another model
means nothing to it (ADR-0002). #11 adds the borderline and ambiguous bands.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from nkfi_attendance.face.engine import FaceObservation
from nkfi_attendance.face.vectors import similarity
from nkfi_attendance.face.yunet_sface import SAME_PERSON_SIMILARITY


@dataclass(frozen=True)
class MatchRules:
    """When a match is confident enough to mark a Student Present without asking. A setting
    to tune on real enrollment data, injected through create_app."""

    confident_similarity: float = SAME_PERSON_SIMILARITY


@dataclass(frozen=True)
class Match:
    student_id: int
    similarity: float


Enrolled = Sequence[tuple[str, Sequence[float]]]
"""One Student's stored face vectors, each with the model version that made it."""


def confident_match(
    face: FaceObservation, candidates: Mapping[int, Enrolled], rules: MatchRules
) -> Match | None:
    """The candidate most like `face`, if confidently them; otherwise None."""
    best: Match | None = None
    for student_id, vectors in candidates.items():
        scores = [
            similarity(face.vector, vector)
            for version, vector in vectors
            if version == face.model_version
        ]
        if scores and (best is None or max(scores) > best.similarity):
            best = Match(student_id, max(scores))
    if best is None or best.similarity < rules.confident_similarity:
        return None
    return best
