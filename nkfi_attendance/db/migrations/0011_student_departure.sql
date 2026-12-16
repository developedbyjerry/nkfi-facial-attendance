-- #16: a Student who has left NKFI (graduated, withdrawn or expelled). Their face data is
-- deleted when they leave; the row stays, so their attendance history keeps its Matric Number.
ALTER TABLE students ADD COLUMN left_at TEXT;  -- ISO-8601 UTC; NULL while they study here
ALTER TABLE students ADD COLUMN left_reason TEXT
    CHECK (left_reason IN ('graduated', 'withdrawn', 'expelled'));
