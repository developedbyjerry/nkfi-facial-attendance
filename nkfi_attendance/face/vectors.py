"""Comparing face vectors, and storing them as bytes."""

from __future__ import annotations

import math
from array import array
from collections.abc import Sequence


def similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine similarity: 1 for the same direction, around 0 for unrelated faces."""
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norms = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norms if norms else 0.0


def to_bytes(vector: Sequence[float]) -> bytes:
    return array("f", vector).tobytes()


def from_bytes(data: bytes) -> tuple[float, ...]:
    return tuple(array("f", data))
