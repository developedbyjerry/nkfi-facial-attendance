/** Corrections, Void Class Sessions and Paper Class Sessions, as the screens word them. */

import type { MarkStatus, PaperDuplicate, Void } from "./api";
import { formatDateTime } from "./dates";

const STATUS: Record<MarkStatus, string> = { present: "Present", absent: "Absent" };

export const statusText = (status: MarkStatus) => STATUS[status];

/** "Absent to Present: Signed in late". */
export function correctionText(c: {
  status_before: MarkStatus;
  status: MarkStatus;
  reason: string;
}): string {
  return `${STATUS[c.status_before]} to ${STATUS[c.status]}: ${c.reason}`;
}

/** A paper sheet's date ("2027-01-11") and times ("08:00"), on this computer's clock. */
export function sheetTimes(
  date: string,
  startsAt: string,
  endsAt: string,
): { opened_at: string; closed_at: string } {
  const at = (time: string) => new Date(`${date}T${time}`).toISOString();
  return { opened_at: at(startsAt), closed_at: at(endsAt) };
}

/** A Semester's Class Session in a line: "2 of 3 Present, on paper, 1 Correction". */
export function heldLineNote(line: {
  present: number;
  expected: number;
  outside_timetable: boolean;
  paper: boolean;
  void: Void | null;
  corrections: number;
  paper_duplicate_of: PaperDuplicate | null;
}): string {
  if (line.void) return "Void: counts for no one";
  const parts = [`${line.present} of ${line.expected} Present`];
  if (line.outside_timetable) parts.push("outside the Timetable");
  if (line.paper_duplicate_of) {
    const paper = formatDateTime(line.paper_duplicate_of.opened_at);
    parts.push(`counted twice: also typed in on paper for ${paper}`);
  }
  if (line.paper) parts.push("on paper");
  if (line.corrections > 0) {
    parts.push(line.corrections === 1 ? "1 Correction" : `${line.corrections} Corrections`);
  }
  return parts.join(", ");
}
