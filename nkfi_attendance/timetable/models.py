"""The Timetable's request bodies: what the HTTP API accepts."""

from __future__ import annotations

from typing import Annotated, Self

from pydantic import BaseModel, StringConstraints, model_validator

from nkfi_attendance.timetable.service import Day, SlotTimes

ClockTime = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
"""A local wall-clock time, HH:MM on a 24-hour clock: 08:00, 13:30."""


class LectureSlotRequest(BaseModel):
    day: Day
    starts_at: ClockTime
    ends_at: ClockTime

    @model_validator(mode="after")
    def ends_after_it_starts(self) -> Self:
        if self.ends_at <= self.starts_at:
            raise ValueError("A Lecture Slot ends after it starts")
        return self

    def times(self) -> SlotTimes:
        return SlotTimes(self.day, self.starts_at, self.ends_at)
