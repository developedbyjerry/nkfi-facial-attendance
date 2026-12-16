"""The cryptography behind Device Keys and Capture Packs (ADR-0003).

- A Device Key is 32 random bytes. Each use gets its own subkey, derived with HKDF: this one
  encrypts Capture Packs, that one signs Session Files with HMAC-SHA256.
- The Device Key File carries the key sealed with AES-GCM under a key derived by scrypt from
  a one-time Key Code, shown once on the Central PC and typed on the laptop.
- A Capture Pack is AES-GCM ciphertext; its plain header (device, version, build time) is
  bound in as associated data, so it can't be altered either.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

# No 0/O, 1/I: the code is read off a screen and typed.
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8


class Unreadable(Exception):
    """The wrong key, or bytes that were changed after sealing."""


def new_device_key() -> bytes:
    return secrets.token_bytes(32)


def new_key_code() -> str:
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
    return f"{code[:4]}-{code[4:]}"


def normalise_key_code(typed: str) -> str:
    return "".join(c for c in typed.upper() if c.isalnum())


def _code_key(code: str, salt: bytes, cost: int) -> bytes:
    return hashlib.scrypt(normalise_key_code(code).encode(), salt=salt, n=cost, r=8, p=1, dklen=32)


def seal_with_code(secret: bytes, code: str, cost: int) -> tuple[bytes, bytes, bytes]:
    """(salt, nonce, ciphertext) for the Device Key File."""
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    return salt, nonce, AESGCM(_code_key(code, salt, cost)).encrypt(nonce, secret, None)


def open_with_code(salt: bytes, nonce: bytes, ciphertext: bytes, code: str, cost: int) -> bytes:
    try:
        return AESGCM(_code_key(code, salt, cost)).decrypt(nonce, ciphertext, None)
    except InvalidTag:
        raise Unreadable from None


def _subkey(device_key: bytes, purpose: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=purpose).derive(device_key)


def pack_key(device_key: bytes) -> bytes:
    return _subkey(device_key, b"nkfi capture pack")


def session_file_key(device_key: bytes) -> bytes:
    return _subkey(device_key, b"nkfi session file")


def sign(key: bytes, content: bytes) -> str:
    return hmac.new(key, content, hashlib.sha256).hexdigest()


def signed_by(key: bytes, content: bytes, signature: str) -> bool:
    return hmac.compare_digest(sign(key, content).encode(), signature.encode())


def seal(key: bytes, plaintext: bytes, header: bytes) -> tuple[bytes, bytes]:
    """(nonce, ciphertext); `header` must be given again, unchanged, to open it."""
    nonce = secrets.token_bytes(12)
    return nonce, AESGCM(key).encrypt(nonce, plaintext, header)


def unseal(key: bytes, nonce: bytes, ciphertext: bytes, header: bytes) -> bytes:
    try:
        return AESGCM(key).decrypt(nonce, ciphertext, header)
    except InvalidTag:
        raise Unreadable from None
