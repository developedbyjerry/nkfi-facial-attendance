-- #11, on a Capture Device: how a Present mark was made, and the match waiting for the
-- Lecturer.

-- A Lecturer confirmed an uncertain match, or set a Manual Mark with its reason. A mark
-- with neither came from a confident match, or from closing (Absent).
ALTER TABLE attendance_marks ADD COLUMN confirmed INTEGER NOT NULL DEFAULT 0;
ALTER TABLE attendance_marks ADD COLUMN manual_reason TEXT;

-- The Students shown for the last uncertain match, closest first, until the Lecturer
-- confirms one or none. One at a time per Class Session: Students scan one by one.
CREATE TABLE uncertain_matches (
    class_session_id INTEGER PRIMARY KEY REFERENCES class_sessions (id),
    student_ids      TEXT NOT NULL,   -- a JSON array
    seen_at          TEXT NOT NULL
);
