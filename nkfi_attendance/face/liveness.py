"""The Liveness Check: a Student proves they are a live face, not a photo or a screen, by
turning their head and back before they are matched.

The check runs over successive camera frames of one face. It starts when the face looks at
the camera, then waits for the head to turn past a threshold, to either side, and to face
the camera again, all within a time limit. Every frame must show the face the check started
with, so one face can't turn away and another look back. A flat picture can't pass: its yaw
comes from where the nose sits between the eyes, and tilting or turning a picture doesn't
move that.
"""

from __future__ import annotations

from dataclasses import dataclass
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
    # Below this, a frame shows a different face from the one the check started with.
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
        if check is None:
            if abs(face.yaw) > rules.facing_degrees:
                return Progress("face_camera")
            self._checks[session_id] = _Check(now, face.model_version, face.vector, "turn_head")
            return Progress("turn_head")
        if (now - check.started_at).total_seconds() > rules.time_limit_seconds:
            return self._fail(session_id, "timed_out")
        if not self._same_face(check, face):
            return self._fail(session_id, "face_changed")
        if check.step == "turn_head" and abs(face.yaw) >= rules.turned_degrees:
            self._checks[session_id] = _Check(
                check.started_at, check.model_version, check.vector, "face_back"
            )
            return Progress("face_back")
        if check.step == "face_back" and abs(face.yaw) <= rules.facing_degrees:
            del self._checks[session_id]
            return Progress("face_back", passed=True)
        return Progress(check.step)

    def forget(self, session_id: int) -> None:
        """Start again: the frame showed no single face to follow."""
        self._checks.pop(session_id, None)

    def _same_face(self, check: _Check, face: FaceObservation) -> bool:
        return (
            face.model_version == check.model_version
            and similarity(face.vector, check.vector) >= self.rules.same_face_similarity
        )

    def _fail(self, session_id: int, failure: Failure) -> Progress:
        del self._checks[session_id]
        return Progress("face_camera", failure=failure)
