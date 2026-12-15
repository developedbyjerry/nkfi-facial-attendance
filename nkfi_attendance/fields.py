"""Request field types shared by every module's HTTP API."""

from __future__ import annotations

from typing import Annotated

from pydantic import StringConstraints

Pin = Annotated[str, StringConstraints(pattern=r"^\d{4}$")]
"""An HOD PIN or Lecturer PIN: exactly four digits."""

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
"""A person's or thing's name as typed, without surrounding spaces."""
