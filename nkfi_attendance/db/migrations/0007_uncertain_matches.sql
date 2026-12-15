-- #11, on a Capture Device: how a Present mark was made, and the match waiting for the
-- Lecturer.

-- matched: a confident match; confirmed: an uncertain match the Lecturer confirmed;
-- manual: a Manual Mark, with the Lecturer's reason. Absent marks, made by closing, have none.
ALTER TABLE attendance_marks ADD COLUMN method TEXT
    CHECK (method IN ('matched', 'confirmed', 'manual'));
ALTER TABLE attendance_marks ADD COLUMN manual_reason TEXT;
UPDATE attendance_marks SET method = 'matched' WHERE status = 'present';

-- The Students shown for the last uncertain match, closest first, until the Lecturer
-- confirms one or none. One at a time per Class Session: Students scan one by one.
CREATE TABLE uncertain_matches (
    class_session_id INTEGER PRIMARY KEY REFERENCES class_sessions (id),
    student_ids      TEXT NOT NULL,   -- a JSON array
    seen_at          TEXT NOT NULL
);
