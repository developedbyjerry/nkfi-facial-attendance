-- The walking skeleton's schema (#5). IF NOT EXISTS lets a Central PC that ran
-- before migrations existed take this step without losing data.

CREATE TABLE IF NOT EXISTS machine (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS departments (
    code            TEXT PRIMARY KEY,
    name            TEXT NOT NULL UNIQUE,
    pin_hash        TEXT,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until    TEXT
);

CREATE TABLE IF NOT EXISTS hod_logins (
    token_hash TEXT PRIMARY KEY,
    department TEXT NOT NULL REFERENCES departments(code),
    expires_at TEXT NOT NULL
);
