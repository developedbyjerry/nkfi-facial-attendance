-- #15, on the Central PC: the Attendance Sheets exported so far, one row per Verification
-- Code. A code is computed from everything its sheet says, so exporting the same sheet again
-- gives the same code and keeps the row. Checking a code looks it up here to learn which
-- sheet to read from the record again.
CREATE TABLE attendance_sheets (
    verification_code TEXT PRIMARY KEY,
    department        TEXT NOT NULL REFERENCES departments(code),
    kind              TEXT NOT NULL CHECK (kind IN ('class_session', 'semester_summary')),
    subject_id        INTEGER NOT NULL,  -- the Held Class Session's id, or the Semester's
    exported_at       TEXT NOT NULL      -- the first time this sheet was exported
);
