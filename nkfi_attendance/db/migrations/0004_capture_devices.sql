-- Capture Devices and Capture Packs (#8). The first table lives on the Central PC; the other
-- two on a Capture Device. Every machine has all three; its role decides which it fills.

-- Central PC: the Device Registry. The Device Key is kept as is, like the rest of the master
-- record, so a backup restores on another machine (ADR-0003).
CREATE TABLE capture_devices (
    id            INTEGER PRIMARY KEY,
    department    TEXT NOT NULL REFERENCES departments(code),
    lecturer_id   INTEGER NOT NULL REFERENCES lecturers(id),
    name          TEXT NOT NULL,
    device_key    BLOB NOT NULL,
    registered_at TEXT NOT NULL,
    revoked_at    TEXT,
    packs_built   INTEGER NOT NULL DEFAULT 0  -- the last Capture Pack's version
);

-- Capture Device: who this laptop is. `one` keeps the table to a single row. The key is
-- sealed by the KeyStore (DPAPI).
CREATE TABLE this_device (
    one           INTEGER PRIMARY KEY CHECK (one = 1),
    device_id     INTEGER NOT NULL,
    name          TEXT NOT NULL,
    lecturer_id   INTEGER NOT NULL,
    lecturer_name TEXT NOT NULL,
    department    TEXT NOT NULL,
    sealed_key    BLOB NOT NULL,
    installed_at  TEXT NOT NULL
);

-- Capture Device: the loaded Capture Pack (one row), still encrypted, plus a summary
-- without face data.
CREATE TABLE loaded_capture_pack (
    one       INTEGER PRIMARY KEY CHECK (one = 1),
    version   INTEGER NOT NULL,
    built_at  TEXT NOT NULL,
    pack      BLOB NOT NULL,
    summary   TEXT NOT NULL,  -- JSON: Courses and counts
    loaded_at TEXT NOT NULL
);
