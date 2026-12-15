"""Matching a scanned face against the face vectors of the Students a Class Session expects.

Only vectors from the scanning model's version are compared: a vector from another model
means nothing to it (ADR-0002). A match falls in one of four bands:

- confident: one Student, close enough to mark Present without asking;
- borderline: one Student, close enough to ask the Lecturer but not to mark alone;
- ambiguous: two Students both close enough to ask about, too near each other to choose;
- not_recognised: nobody close enough, so nobody is marked.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from nkfi_attendance.face.engine import FaceObservation
from nkfi_attendance.face.vectors import similarity
from nkfi_attendance.face.yunet_sface import SAME_PERSON_SIMILARITY


@dataclass(frozen=True)
class MatchRules:
    """Where the bands start. Settings to tune on real enrollment data (#4), injected
    through create_app."""

    confident_similarity: float = SAME_PERSON_SIMILARITY
    borderline_similarity: float = 0.30
    # Two Students closer together than this are too close to call.
    ambiguous_margin: float = 0.05


@dataclass(frozen=True)
class Candidate:
    student_id: int
    similarity: float


Band = Literal["confident", "borderline", "ambiguous", "not_recognised"]


@dataclass(frozen=True)
class Match:
    """The band, and the Students in it, closest first: one, two for ambiguous, or none."""

    band: Band
    candidates: tuple[Candidate, ...]


Enrolled = Sequence[tuple[str, Sequence[float]]]
"""One Student's stored face vectors, each with the model version that made it."""


def match(face: FaceObservation, enrolled: Mapping[int, Enrolled], rules: MatchRules) -> Match:
    ranked = sorted(
        (
            Candidate(student_id, max(scores))
            for student_id, vectors in enrolled.items()
            if (
                scores := [
                    similarity(face.vector, vector)
                    for version, vector in vectors
                    if version == face.model_version
                ]
            )
        ),
        key=lambda c: c.similarity,
        reverse=True,
    )
    if not ranked or ranked[0].similarity < rules.borderline_similarity:
        return Match("not_recognised", ())
    best, runner_up = ranked[0], ranked[1] if len(ranked) > 1 else None
    if (
        runner_up
        and runner_up.similarity >= rules.borderline_similarity
        and best.similarity - runner_up.similarity < rules.ambiguous_margin
    ):
        return Match("ambiguous", (best, runner_up))
    if best.similarity >= rules.confident_similarity:
        return Match("confident", (best,))
    return Match("borderline", (best,))
