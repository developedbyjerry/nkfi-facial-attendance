"""The Directory's request bodies: what the HTTP API accepts."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

from nkfi_attendance.directory.service import LeftReason, Level
from nkfi_attendance.fields import Name, Pin

CourseCode = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z]{2,5} ?\d{3}[A-Za-z]?$"
    ),
]
"""A course code such as COM 111: letters, an optional space, three digits. Stored in capitals."""

MatricNumber = Annotated[
    str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=3, max_length=40)
]
"""A Matric Number such as NKFI/ND/2025/Auto/001. Stored in capitals."""


class SemesterRequest(BaseModel):
    name: Name
    starts_on: date
    ends_on: date

    @model_validator(mode="after")
    def ends_after_it_starts(self) -> Self:
        if self.ends_on <= self.starts_on:
            raise ValueError("A Semester must end after it starts. Check the two dates")
        return self


class CourseRequest(BaseModel):
    code: CourseCode
    title: Name
    level: Level
    # Departments whose Students it is taught to; left out, its own (everyone's for GNS).
    taught_to: list[str] | None = None


class TaughtToRequest(BaseModel):
    taught_to: list[str]


class LecturerRequest(BaseModel):
    name: Name
    pin: Pin


class AssignmentRequest(BaseModel):
    lecturer_id: int


class PromotionRequest(BaseModel):
    # The ND I Students to promote; those left out stay in ND I.
    student_ids: Annotated[list[int], Field(min_length=1)]


class DepartureRequest(BaseModel):
    reason: LeftReason


class StudentRequest(BaseModel):
    matric_number: MatricNumber
    name: Name
    level: Level
