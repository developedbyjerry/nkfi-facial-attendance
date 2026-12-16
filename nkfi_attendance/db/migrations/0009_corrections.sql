-- #14, on the Central PC: Corrections, Void Class Sessions and Paper Class Sessions.

-- A Paper Class Session typed in alone came from no Capture Device, so the Class Sessions
-- table is rebuilt to let capture_device_id be NULL (SQLite can't drop a NOT NULL in place).
-- Foreign keys are off while migrations run, so the marks that refer to it stay put.
CREATE TABLE central_class_sessions_new (
    id                 INTEGER PRIMARY KEY,
    uid                TEXT NOT NULL UNIQUE,
    department         TEXT NOT NULL REFERENCES departments(code),
    capture_device_id  INTEGER REFERENCES capture_devices(id),  -- NULL: wholly on paper
    semester_id        INTEGER NOT NULL REFERENCES semesters(id),
    course_id          INTEGER NOT NULL REFERENCES courses(id),
    lecturer_id        INTEGER NOT NULL REFERENCES lecturers(id),
    opened_at          TEXT NOT NULL,  -- on the Capture Device's clock, or as typed in
    closed_at          TEXT NOT NULL,
    outside_timetable  INTEGER NOT NULL,
    clock_readings     TEXT NOT NULL,  -- JSON: the device's readings, in the order taken
    imported_at        TEXT NOT NULL,  -- on the Central PC's clock: imported, or typed in
    clock_went_back    INTEGER NOT NULL,
    dated_after_import INTEGER NOT NULL,
    -- Set for a Paper Class Session: why the Capture Device failed, and when the HOD typed
    -- the sheet in. Its Present marks from the sheet are Manual Marks with that reason.
    paper_reason       TEXT,
    paper_entered_at   TEXT,
    -- Set for a Void Class Session, which counts toward no one's Attendance Rate.
    void_reason        TEXT,
    voided_at          TEXT
);

INSERT INTO central_class_sessions_new (id, uid, department, capture_device_id, semester_id,
    course_id, lecturer_id, opened_at, closed_at, outside_timetable, clock_readings,
    imported_at, clock_went_back, dated_after_import)
SELECT id, uid, department, capture_device_id, semester_id, course_id, lecturer_id, opened_at,
    closed_at, outside_timetable, clock_readings, imported_at, clock_went_back,
    dated_after_import
FROM central_class_sessions;

DROP TABLE central_class_sessions;
ALTER TABLE central_class_sessions_new RENAME TO central_class_sessions;

-- A Present mark typed in from a paper sheet: a Manual Mark the Lecturer didn't make on the
-- laptop.
ALTER TABLE central_attendance_marks ADD COLUMN on_paper INTEGER NOT NULL DEFAULT 0;

-- Every Correction an HOD makes to an Attendance Mark, oldest first. The mark itself holds
-- the status now; this is its history, and nothing ever changes or removes a row of it.
CREATE TABLE corrections (
    id               INTEGER PRIMARY KEY,
    class_session_id INTEGER NOT NULL,
    student_id       INTEGER NOT NULL,
    status_before    TEXT NOT NULL CHECK (status_before IN ('present', 'absent')),
    status           TEXT NOT NULL CHECK (status IN ('present', 'absent')),
    reason           TEXT NOT NULL CHECK (trim(reason) <> ''),
    corrected_at     TEXT NOT NULL,
    FOREIGN KEY (class_session_id, student_id)
        REFERENCES central_attendance_marks (class_session_id, student_id)
);

CREATE INDEX corrections_by_class_session ON corrections (class_session_id);

CREATE TRIGGER corrections_are_never_changed BEFORE UPDATE ON corrections
BEGIN
    SELECT RAISE(ABORT, 'Corrections are kept as made');
END;

CREATE TRIGGER corrections_are_never_removed BEFORE DELETE ON corrections
BEGIN
    SELECT RAISE(ABORT, 'Corrections are kept as made');
END;
