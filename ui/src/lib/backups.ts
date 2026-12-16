/** Backups (#17): what the HOD is told about them. */

import type { BackupInterval, BackupStatus, BackupWarning } from "./api";
import { formatDate, formatDateTime, formatDayOf } from "./dates";

export const INTERVALS: { value: BackupInterval; label: string }[] = [
  { value: "daily", label: "Every day" },
  { value: "weekly", label: "Every week" },
  { value: "fortnightly", label: "Every two weeks" },
  { value: "monthly", label: "Every 30 days" },
];

function warningText(warning: BackupWarning, status: BackupStatus): string {
  switch (warning) {
    case "not_set_up":
      return "Backups aren't set up, so a broken Central PC would lose every record. Choose the USB drive's folder under Backups.";
    case "drive_missing":
      return `The Backup Drive isn't plugged in: there's no ${status.settings?.folder ?? ""} folder. Plug in the USB drive, and the backup is made within a few minutes.`;
    case "never_backed_up":
      return "No backup has been made yet. Back up now under Backups.";
    case "overdue": {
      const last = status.last_backup ? formatDayOf(status.last_backup.made_at) : "";
      const due = status.next_due_on ? formatDate(status.next_due_on) : "";
      return `The last backup was made on ${last}, and the next was due on ${due}. Back up now under Backups.`;
    }
    case "offsite_failed":
      return "The last Off-site Copy to Supabase didn't go through: this PC may have had no internet. The USB backup was made, and the next backup tries again.";
  }
}

/** One sentence for each thing the HOD should do about backups; none while all is well. */
export function backupWarnings(status: BackupStatus): string[] {
  return status.warnings.map((w) => warningText(w, status));
}

export function lastBackupText(status: BackupStatus): string {
  const last = status.last_backup
    ? `Last backup ${formatDateTime(status.last_backup.made_at)}.`
    : "No backup made yet.";
  return status.next_due_on ? `${last} Next due ${formatDate(status.next_due_on)}.` : last;
}
