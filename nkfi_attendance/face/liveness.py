"""The Liveness Check: a Student proves they are a live face, not a photo or a screen, by
turning their head and back before they are matched.

The check runs over successive camera frames of one face. It starts when the face looks at
the camera, then waits for the head to turn past a threshold, to either side, and to face
the camera again, all within a time limit. The face that looks back must be the face that
started, so one face can't turn away and another look back. Identity is compared only while
the face looks at the camera, because a face vector drifts as the head turns.

A single flat picture can't pass: its yaw comes from where the nose sits between the eyes,
and tilting or turning a picture doesn't move that. What it can't stop is a video of the
Student turning their head, or photos of them at three angles shown in turn: the Lecturer
watching the queue is the guard against those.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal

from nkfi_attendance.face.engine import FaceObservation
from nkfi_attendance.face.vectors import similarity
from nkfi_attendance.face.yunet_sface import SAME_PERSON_SIMILARITY


@dataclass(frozen=True)
class LivenessRules:
    """Settings for the Liveness Check, injected through create_app. Tune them on real
    frames from a Capture Device's camera (#4)."""

    # Within this many degrees of 0 the face counts as looking at the camera. YuNet's
    # landmarks wobble by up to about 10 degrees on a still, frontal face.
    facing_degrees: float = 15.0
    # Past this many degrees, to either side, the head counts as turned. A printed photo,
    # tilted or turned, reads under 20 (tests/real_model).
    turned_degrees: float = 30.0
    # From looking at the camera to looking back at it.
    time_limit_seconds: float = 8.0
    # With no face in front of the camera for this long, the Student has gone: the next
    # face starts a check of its own.
    gone_after_seconds: float = 2.0
    # Below this, the face looking back isn't the face that started.
    same_face_similarity: float = SAME_PERSON_SIMILARITY


Step = Literal["face_camera", "turn_head", "face_back"]
Failure = Literal["timed_out", "face_changed"]


@dataclass(frozen=True)
class Progress:
    """Where a check stands after one frame: `passed` on the frame that completes it, or a
    `failure`, after which the check starts again."""

    step: Step
    passed: bool = False
    failure: Failure | None = None


@dataclass(frozen=True)
class _Check:
    started_at: datetime
    last_seen: datetime
    model_version: str
    vector: tuple[float, ...]
    step: Step


class LivenessChecks:
    """The check under way in each Class Session. Kept in memory: a check lasts seconds, and
    after a restart the Student simply turns their head again."""

    def __init__(self, rules: LivenessRules) -> None:
        self.rules = rules
        self._checks: dict[int, _Check] = {}

    def observe(self, session_id: int, face: FaceObservation, now: datetime) -> Progress:
        """Take one frame showing exactly one face."""
        rules = self.rules
        check = self._checks.get(session_id)
        if check and (now - check.last_seen).total_seconds() > rules.gone_after_seconds:
            check = None
        if check is None:
            return self._start(session_id, face, now)
        if (now - check.started_at).total_seconds() > rules.time_limit_seconds:
            return self._fail(session_id, "timed_out")
        if self._facing(face) and not self._same_face(check, face):
            return self._fail(session_id, "face_changed")
        if check.step == "turn_head" and self._turned(face):
            check = replace(check, step="face_back")
        elif check.step == "face_back" and self._facing(face):
            del self._checks[session_id]
            return Progress("face_back", passed=True)
        self._checks[session_id] = replace(check, last_seen=now)
        return Progress(check.step)

    def forget(self, session_id: int) -> None:
        """Start again: the frame showed no single face to follow, or the Class Session
        closed."""
        self._checks.pop(session_id, None)

    def _start(self, session_id: int, face: FaceObservation, now: datetime) -> Progress:
        if not self._facing(face):
            self._checks.pop(session_id, None)
            return Progress("face_camera")
        self._checks[session_id] = _Check(now, now, face.model_version, face.vector, "turn_head")
        return Progress("turn_head")

    def _facing(self, face: FaceObservation) -> bool:
        return abs(face.yaw) <= self.rules.facing_degrees

    def _turned(self, face: FaceObservation) -> bool:
        return abs(face.yaw) >= self.rules.turned_degrees

    def _same_face(self, check: _Check, face: FaceObservation) -> bool:
        return (
            face.model_version == check.model_version
            and similarity(face.vector, check.vector) >= self.rules.same_face_similarity
        )

    def _fail(self, session_id: int, failure: Failure) -> Progress:
        del self._checks[session_id]
        return Progress("face_camera", failure=failure)
