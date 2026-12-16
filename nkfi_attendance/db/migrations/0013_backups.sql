-- #17, on the Central PC: where backups go and how often (one row for the whole machine),
-- the optional Off-site Copy to Supabase, and every backup attempted (ADR-0008).
CREATE TABLE backup_settings (
    id         INTEGER PRIMARY KEY CHECK (id = 1),
    folder     TEXT NOT NULL,  -- on the Backup Drive, such as E:\NKFI backups
    interval   TEXT NOT NULL CHECK (interval IN ('daily', 'weekly', 'fortnightly', 'monthly')),
    changed_by TEXT NOT NULL REFERENCES departments(code),
    changed_at TEXT NOT NULL
);

CREATE TABLE offsite_settings (
    id     INTEGER PRIMARY KEY CHECK (id = 1),
    url    TEXT NOT NULL,
    bucket TEXT NOT NULL,
    key    TEXT NOT NULL  -- never sent back to the screens
);

CREATE TABLE backups (
    id           INTEGER PRIMARY KEY,
    attempted_at TEXT NOT NULL,
    file_name    TEXT,  -- the file written to the Backup Drive; NULL when it failed
    problem      TEXT CHECK (problem IN ('drive_missing', 'write_failed')),
    offsite      TEXT CHECK (offsite IN ('copied', 'failed')),  -- NULL: no Off-site Copy set up
    CHECK ((file_name IS NULL) <> (problem IS NULL))
);
