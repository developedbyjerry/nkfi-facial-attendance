-- #28: the weekly Lecture Slots of the Courses a Semester runs.

CREATE TABLE lecture_slots (
    id          INTEGER PRIMARY KEY,
    semester_id INTEGER NOT NULL,
    course_id   INTEGER NOT NULL,
    day         INTEGER NOT NULL CHECK (day BETWEEN 0 AND 5),  -- Monday = 0 to Saturday = 5
    starts_at   TEXT NOT NULL,  -- local wall-clock time, HH:MM
    ends_at     TEXT NOT NULL,
    CHECK (ends_at > starts_at),
    FOREIGN KEY (semester_id, course_id) REFERENCES semester_courses(semester_id, course_id)
);

CREATE INDEX lecture_slots_by_semester ON lecture_slots (semester_id, day, starts_at);

-- The Departments whose Students a Course is taught to. A Course is its own Department's
-- to run, but any Department can teach other Departments' Students, as General Studies does.
CREATE TABLE course_taught_to (
    course_id  INTEGER NOT NULL REFERENCES courses(id),
    department TEXT NOT NULL REFERENCES departments(code),
    PRIMARY KEY (course_id, department)
);

-- Until now: a Course was taught to its own Department, or to everyone for General Studies.
INSERT INTO course_taught_to (course_id, department)
SELECT c.id, d.code
  FROM courses c
  JOIN departments d ON d.code <> 'GNS' AND (c.department = 'GNS' OR d.code = c.department);

-- Each Course with the Departments it is taught to, comma-separated, for reading Courses in one query.
CREATE VIEW courses_with_taught_to AS
SELECT c.*,
       (SELECT group_concat(a.department) FROM course_taught_to a WHERE a.course_id = c.id)
           AS taught_to
  FROM courses c;

-- On a Capture Device: whether a Class Session was opened outside every Lecture Slot of
-- its Course, as a make-up or extra Class Session.
ALTER TABLE class_sessions ADD COLUMN outside_timetable INTEGER NOT NULL DEFAULT 0;
