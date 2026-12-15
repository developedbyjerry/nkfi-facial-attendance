"""Request bodies for the Device Registry and the Capture Device's own endpoints."""

from __future__ import annotations

import base64
import binascii
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, StringConstraints

from nkfi_attendance.fields import Name

MAX_KEY_FILE = 64 * 1024


def _key_file(value: object) -> bytes:
    if not isinstance(value, str):
        raise ValueError("must be the Device Key File's contents, base64 encoded")
    try:
        data = base64.b64decode(value, validate=True)
    except binascii.Error:
        raise ValueError("must be base64 encoded") from None
    if len(data) > MAX_KEY_FILE:
        raise ValueError("is too large to be a Device Key File")
    return data


class RegistrationRequest(BaseModel):
    lecturer_id: int
    name: Name


class KeyInstallRequest(BaseModel):
    key_file: Annotated[bytes, BeforeValidator(_key_file)]
    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
