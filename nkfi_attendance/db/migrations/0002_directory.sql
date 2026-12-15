-- #6: Semesters, Courses, Lecturers, Students and Course Registrations.

CREATE TABLE semesters (
    id         INTEGER PRIMARY KEY,
    department TEXT NOT NULL REFERENCES departments(code),
    name       TEXT NOT NULL,
    starts_on  TEXT NOT NULL,  -- ISO date
    ends_on    TEXT NOT NULL,
    UNIQUE (department, name),
    CHECK (ends_on > starts_on)
);

CREATE TABLE courses (
    id         INTEGER PRIMARY KEY,
    department TEXT NOT NULL REFERENCES departments(code),
    code       TEXT NOT NULL UNIQUE COLLATE NOCASE,  -- e.g. COM 111
    title      TEXT NOT NULL,
    level      TEXT NOT NULL CHECK (level IN ('ND I', 'ND II'))
);

CREATE TABLE lecturers (
    id              INTEGER PRIMARY KEY,
    department      TEXT NOT NULL REFERENCES departments(code),
    name            TEXT NOT NULL,
    pin_hash        TEXT NOT NULL,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until    TEXT,
    UNIQUE (department, name)
);

-- One Lecturer per Course per Semester.
CREATE TABLE course_lecturers (
    semester_id INTEGER NOT NULL REFERENCES semesters(id),
    course_id   INTEGER NOT NULL REFERENCES courses(id),
    lecturer_id INTEGER NOT NULL REFERENCES lecturers(id),
    PRIMARY KEY (semester_id, course_id)
);

-- The Student record only. Face Enrollment arrives with #7.
CREATE TABLE students (
    id            INTEGER PRIMARY KEY,
    matric_number TEXT NOT NULL UNIQUE COLLATE NOCASE,  -- e.g. ND/CS/24/004
    name          TEXT NOT NULL,
    department    TEXT NOT NULL REFERENCES departments(code),
    level         TEXT NOT NULL CHECK (level IN ('ND I', 'ND II'))
);

CREATE TABLE course_registrations (
    semester_id   INTEGER NOT NULL REFERENCES semesters(id),
    course_id     INTEGER NOT NULL REFERENCES courses(id),
    student_id    INTEGER NOT NULL REFERENCES students(id),
    registered_at TEXT NOT NULL,  -- ISO-8601 UTC; Attendance Rate counts from here
    PRIMARY KEY (semester_id, course_id, student_id)
);
