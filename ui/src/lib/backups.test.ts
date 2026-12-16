import { describe, expect, it } from "vitest";

import type { BackupStatus } from "./api";
import { backupWarnings, lastBackupText } from "./backups";

/** An instant at a wall-clock time in this computer's time zone, as the screens show it. */
const local = (day: number, hour: number, minute: number) =>
  new Date(2027, 0, day, hour, minute).toISOString();

const SET_UP: BackupStatus = {
  settings: { folder: "E:\\NKFI backups", interval: "weekly" },
  offsite: null,
  drive_present: true,
  last_backup: {
    made_at: local(4, 9, 0),
    file_name: "nkfi-backup-2027-01-04-090000.nkfibackup",
    offsite: null,
  },
  last_failure: null,
  next_due_on: "2027-01-11",
  warnings: [],
};

describe("backupWarnings", () => {
  it("says nothing while backups are on time", () => {
    expect(backupWarnings(SET_UP)).toEqual([]);
  });

  it("names the folder of a Backup Drive that isn't plugged in", () => {
    expect(backupWarnings({ ...SET_UP, warnings: ["drive_missing"] })).toEqual([
      "The Backup Drive isn't plugged in: there's no E:\\NKFI backups folder. Plug in the USB drive, and the backup is made within a few minutes.",
    ]);
  });

  it("says how old the last backup is when it is overdue", () => {
    expect(backupWarnings({ ...SET_UP, warnings: ["overdue"] })).toEqual([
      "The last backup was made on 4 Jan 2027, and the next was due on 11 Jan 2027. Back up now under Backups.",
    ]);
  });

  it("asks for backups to be set up", () => {
    const status: BackupStatus = {
      ...SET_UP,
      settings: null,
      last_backup: null,
      next_due_on: null,
      warnings: ["not_set_up"],
    };
    expect(backupWarnings(status)).toEqual([
      "Backups aren't set up, so a broken Central PC would lose every record. Choose the USB drive's folder under Backups.",
    ]);
  });
});

describe("lastBackupText", () => {
  it("says when the last backup was made", () => {
    expect(lastBackupText(SET_UP)).toBe("Last backup 4 Jan 2027, 09:00. Next due 11 Jan 2027.");
  });

  it("says when no backup has been made yet", () => {
    expect(lastBackupText({ ...SET_UP, last_backup: null })).toBe(
      "No backup made yet. Next due 11 Jan 2027.",
    );
  });
});
