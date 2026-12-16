"""Test doubles injected at the app's seams: the Face Engine, the clock and Supabase."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from nkfi_attendance.backup.offsite import OffsiteSettings, OffsiteUnreachable
from nkfi_attendance.face.engine import FaceObservation


class FakeClock:
    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2027, 1, 11, 8, 0, tzinfo=UTC)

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


class FakeOffsite:
    """Stands in for Supabase Storage: keeps what each backup's Off-site Copy uploaded, or
    fails like a PC with no internet once `offline` is set."""

    def __init__(self) -> None:
        self.uploads: dict[str, bytes] = {}
        self.settings: list[OffsiteSettings] = []
        self.offline = False
        self.broken = False

    def __call__(self, settings: OffsiteSettings) -> FakeOffsite:
        self.settings.append(settings)
        return self

    def upload(self, name: str, content: bytes) -> None:
        if self.offline:
            raise OffsiteUnreachable
        if self.broken:
            raise ValueError("nonnumeric port")
        self.uploads[name] = content
