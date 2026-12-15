"""Protecting a Capture Device's Device Key at rest (ADR-0003).

On Windows the key is sealed with DPAPI, which ties it to the Lecturer's Windows account: a
thief who copies the laptop's disk needs that Windows password to read Capture Packs.
"""

from __future__ import annotations

import ctypes
import sys
from typing import Protocol


class KeyStore(Protocol):
    def protect(self, secret: bytes) -> bytes: ...

    def unprotect(self, sealed: bytes) -> bytes: ...


class PlainKeyStore:
    """No protection beyond the disk's own. For tests and machines without DPAPI."""

    def protect(self, secret: bytes) -> bytes:
        return secret

    def unprotect(self, sealed: bytes) -> bytes:
        return sealed


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> _Blob:
    buffer = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))


class WindowsKeyStore:
    """Windows DPAPI for the current user (CryptProtectData), with no prompts."""

    _UI_FORBIDDEN = 0x1

    def _call(self, protecting: bool, data: bytes) -> bytes:
        crypt32 = ctypes.windll.crypt32  # type: ignore[attr-defined]
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        source, result = _blob(data), _Blob()
        function = crypt32.CryptProtectData if protecting else crypt32.CryptUnprotectData
        ok = function(
            ctypes.byref(source), None, None, None, None, self._UI_FORBIDDEN, ctypes.byref(result)
        )
        if not ok:
            raise OSError("Windows could not unlock the Device Key for this Windows account")
        try:
            return ctypes.string_at(result.data, result.size)
        finally:
            kernel32.LocalFree(result.data)

    def protect(self, secret: bytes) -> bytes:
        return self._call(True, secret)

    def unprotect(self, sealed: bytes) -> bytes:
        return self._call(False, sealed)


def default_key_store() -> KeyStore:
    return WindowsKeyStore() if sys.platform == "win32" else PlainKeyStore()
