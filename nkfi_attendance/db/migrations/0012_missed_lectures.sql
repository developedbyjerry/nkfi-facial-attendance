-- #28: when each Lecture Slot was entered at its day and time, in ISO-8601 UTC. Missed
-- lectures count only from then, so a Timetable entered mid-Semester doesn't report the
-- weeks before it. NULL for slots entered before this column: they count from the
-- Semester's start.
ALTER TABLE lecture_slots ADD COLUMN timetabled_since TEXT;
