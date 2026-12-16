"""The optional Off-site Copy: the newest backup, already encrypted with the Recovery Key,
uploaded to a Supabase Storage bucket when the Central PC has internet (ADR-0008).

This is the one place the app talks to the internet, and only once an HOD has set it up.
"""

from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

UPLOAD_TIMEOUT_SECONDS = 120


class OffsiteUnreachable(Exception):
    """No internet, Supabase refused the upload, or it took too long."""


@dataclass(frozen=True)
class OffsiteSettings:
    url: str  # the Supabase project's address, https://<project>.supabase.co
    bucket: str
    key: str  # a key allowed to write to the bucket; never shown again once saved


class OffsiteStore(Protocol):
    def upload(self, name: str, content: bytes) -> None:
        """Store `content` as `name`, replacing any earlier copy of that name."""
        ...


OffsiteFactory = Callable[[OffsiteSettings], OffsiteStore]


class SupabaseStorage:
    def __init__(self, settings: OffsiteSettings) -> None:
        self._settings = settings

    def upload(self, name: str, content: bytes) -> None:
        s = self._settings
        path = f"{urllib.parse.quote(s.bucket)}/{urllib.parse.quote(name)}"
        request = urllib.request.Request(  # noqa: S310 - the URL must be https, checked on save
            f"{s.url.rstrip('/')}/storage/v1/object/{path}",
            data=content,
            method="POST",
            headers={
                "Authorization": f"Bearer {s.key}",
                "apikey": s.key,
                "Content-Type": "application/octet-stream",
                "x-upsert": "true",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=UPLOAD_TIMEOUT_SECONDS):  # noqa: S310
                pass
        except (urllib.error.URLError, TimeoutError, OSError):
            raise OffsiteUnreachable from None
