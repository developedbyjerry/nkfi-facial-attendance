"""Test doubles injected at the app's seams: the Face Engine and the clock."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from nkfi_attendance.face_engine import FaceObservation


class FakeClock:
    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2027, 1, 11, 8, 0, tzinfo=timezone.utc)

    def now(self) -> datetime:
        return self._now

    def advance(self, **kwargs: float) -> None:
        self._now += timedelta(**kwargs)


class FakeFaceEngine:
    """Maps named mock frames (the frame bytes are the name) to scripted observations."""

    model_version = "fake-1"

    def __init__(self) -> None:
        self._frames: dict[bytes, FaceObservation] = {}

    def script(self, name: str, observation: FaceObservation) -> None:
        self._frames[name.encode()] = observation

    def observe(self, frame: bytes) -> FaceObservation:
        return self._frames.get(frame, FaceObservation.no_face(self.model_version))
