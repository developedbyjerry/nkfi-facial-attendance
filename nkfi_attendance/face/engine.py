"""The Face Engine boundary: the only place the app touches face models (ADR-0002).

Everything else in the app sees faces only as FaceObservations. The real
adapter is face/yunet_sface.py; tests inject a fake.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class FaceObservation:
    found: bool
    model_version: str
    # The face's box in frame pixels: x, y, width, height.
    box: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    # The detector's confidence, 0 to 1.
    score: float = 0.0
    # How many faces the frame holds; the observation describes the largest.
    faces: int = 1
    # Edge contrast of the aligned face (variance of its Laplacian): low means blurred.
    sharpness: float = 0.0
    # YuNet's 5 landmarks as (x, y): right eye, left eye, nose tip, right and left mouth corners.
    landmarks: tuple[tuple[float, float], ...] = ()
    # Head yaw in degrees, negative = turned to the Student's right. Drives the Liveness Check.
    yaw: float = 0.0
    vector: tuple[float, ...] = field(default=(), repr=False)

    @property
    def width(self) -> float:
        return self.box[2]

    @classmethod
    def no_face(cls, model_version: str) -> FaceObservation:
        return cls(found=False, model_version=model_version, faces=0)


class FaceEngine(Protocol):
    model_version: str

    def observe(self, frame: bytes) -> FaceObservation:
        """Find the most prominent face in one camera frame."""
        ...


class NoFaceEngine:
    """Stands in when the face models haven't been downloaded: never finds a face."""

    model_version = "none"

    def observe(self, frame: bytes) -> FaceObservation:
        return FaceObservation.no_face(self.model_version)
