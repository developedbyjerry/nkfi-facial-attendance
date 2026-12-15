-- Face Enrollment (#7). A Student is enrolled once, with the ID-card check and consent
-- recorded; snapshots can be added later. Each snapshot's vector is kept on its own, with
-- the model version that produced it (ADR-0002).
CREATE TABLE face_enrollments (
    student_id          INTEGER PRIMARY KEY REFERENCES students(id),
    id_card_checked_at  TEXT NOT NULL,
    consent_given_at    TEXT NOT NULL,
    enrolled_at         TEXT NOT NULL,
    photo               BLOB NOT NULL  -- the first snapshot, for Lecturers to compare faces
);

CREATE TABLE face_vectors (
    id            INTEGER PRIMARY KEY,
    student_id    INTEGER NOT NULL REFERENCES face_enrollments(student_id),
    model_version TEXT NOT NULL,
    vector        BLOB NOT NULL,  -- float32s
    captured_at   TEXT NOT NULL
);

CREATE INDEX face_vectors_by_model ON face_vectors (model_version);
