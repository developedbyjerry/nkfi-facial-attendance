-- Class Sessions and Attendance Marks (#9), on a Capture Device. Students are kept by id
-- only: their names stay inside the encrypted Capture Pack (ADR-0003). The Course and
-- Semester names, already in the clear in the pack's summary, are kept so a newer pack
-- loaded mid-lecture leaves the Class Session readable.

CREATE TABLE class_sessions (
    id            INTEGER PRIMARY KEY,
    semester_id   INTEGER NOT NULL,
    semester_name TEXT NOT NULL,
    course_id     INTEGER NOT NULL,
    course_code   TEXT NOT NULL,
    course_title  TEXT NOT NULL,
    lecturer_id   INTEGER NOT NULL,
    lecturer_name TEXT NOT NULL,
    opened_at     TEXT NOT NULL,
    closed_at     TEXT  -- set once, on close; a closed Class Session never changes here
);

-- At most one Class Session is open on a Capture Device at a time.
CREATE UNIQUE INDEX one_open_class_session ON class_sessions ((1)) WHERE closed_at IS NULL;

-- The Students registered on the Course when the Class Session opened: those it expects.
CREATE TABLE expected_students (
    class_session_id INTEGER NOT NULL REFERENCES class_sessions(id),
    student_id       INTEGER NOT NULL,
    PRIMARY KEY (class_session_id, student_id)
);

-- One per expected Student: Present when recognised, Absent for the rest on close.
CREATE TABLE attendance_marks (
    class_session_id INTEGER NOT NULL,
    student_id       INTEGER NOT NULL,
    status           TEXT NOT NULL CHECK (status IN ('present', 'absent')),
    marked_at        TEXT NOT NULL,
    PRIMARY KEY (class_session_id, student_id),
    FOREIGN KEY (class_session_id, student_id)
        REFERENCES expected_students (class_session_id, student_id)
);

-- Access, on a Capture Device: wrong Lecturer PINs typed here (one row), for the lockout.
-- The PIN's hash itself stays in the encrypted Capture Pack. Only access/service.py uses it.
CREATE TABLE lecturer_pin_attempts (
    one             INTEGER PRIMARY KEY CHECK (one = 1),
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until    TEXT
);
