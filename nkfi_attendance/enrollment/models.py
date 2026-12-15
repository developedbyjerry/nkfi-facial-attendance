"""Face Enrollment's request bodies."""

from __future__ import annotations

import base64
import binascii
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field

MAX_SNAPSHOT_BYTES = 3_000_000


def _decode(value: object) -> bytes:
    if not isinstance(value, str):
        raise ValueError("A snapshot must be a base64 JPEG")
    try:
        data = base64.b64decode(value, validate=True)
    except binascii.Error:
        raise ValueError("A snapshot must be a base64 JPEG") from None
    if len(data) > MAX_SNAPSHOT_BYTES:
        raise ValueError("A snapshot must be under 3 MB. Lower the camera resolution")
    return data


Snapshot = Annotated[bytes, BeforeValidator(_decode)]
"""One camera frame, as the browser sends it: a base64 JPEG."""


class SnapshotCheckRequest(BaseModel):
    snapshot: Snapshot


class EnrollmentRequest(BaseModel):
    id_card_checked: bool
    consent_given: bool
    snapshots: list[Snapshot] = Field(max_length=12)
    # Enrolled Students the HOD has confirmed are a different person from this one.
    different_from: list[int] = Field(default_factory=list[int])


class SnapshotsRequest(BaseModel):
    snapshots: list[Snapshot] = Field(min_length=1, max_length=12)
    different_from: list[int] = Field(default_factory=list[int])
