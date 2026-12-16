-- #12: Session File handover.

-- On a Capture Device: each Class Session's own identity, which travels in its Session File
-- and keeps an import from counting twice, even after the laptop is registered again.
ALTER TABLE class_sessions ADD COLUMN uid TEXT;
UPDATE class_sessions SET uid = lower(hex(randomblob(16)));
CREATE UNIQUE INDEX class_sessions_by_uid ON class_sessions (uid);

-- On the Central PC: the Class Sessions imported from Session Files, the master record
-- (ADR-0001). Kept as the Capture Device wrote them; Corrections (#14) come on top.
CREATE TABLE central_class_sessions (
    id                 INTEGER PRIMARY KEY,
    uid                TEXT NOT NULL UNIQUE,
    department         TEXT NOT NULL REFERENCES departments(code),
    capture_device_id  INTEGER NOT NULL REFERENCES capture_devices(id),
    semester_id        INTEGER NOT NULL REFERENCES semesters(id),
    course_id          INTEGER NOT NULL REFERENCES courses(id),
    lecturer_id        INTEGER NOT NULL REFERENCES lecturers(id),
    opened_at          TEXT NOT NULL,  -- on the Capture Device's clock
    closed_at          TEXT NOT NULL,  -- on the Capture Device's clock
    outside_timetable  INTEGER NOT NULL,
    clock_readings     TEXT NOT NULL,  -- JSON: the device's readings, in the order taken
    imported_at        TEXT NOT NULL,  -- on the Central PC's clock
    clock_went_back    INTEGER NOT NULL,
    dated_after_import INTEGER NOT NULL
);

CREATE TABLE central_attendance_marks (
    class_session_id INTEGER NOT NULL REFERENCES central_class_sessions(id),
    student_id       INTEGER NOT NULL REFERENCES students(id),
    status           TEXT NOT NULL CHECK (status IN ('present', 'absent')),
    marked_at        TEXT NOT NULL,
    method           TEXT CHECK (method IN ('matched', 'confirmed', 'manual')),
    manual_reason    TEXT,
    PRIMARY KEY (class_session_id, student_id)
);

-- On the Central PC: every Class Session a Capture Device says it has closed, as listed in
-- the Session Files it handed over, so the HOD can chase those not imported yet.
CREATE TABLE closed_on_devices (
    capture_device_id INTEGER NOT NULL REFERENCES capture_devices(id),
    uid               TEXT NOT NULL,
    course_code       TEXT NOT NULL,
    course_title      TEXT NOT NULL,
    opened_at         TEXT NOT NULL,
    closed_at         TEXT NOT NULL,
    PRIMARY KEY (capture_device_id, uid)
);
