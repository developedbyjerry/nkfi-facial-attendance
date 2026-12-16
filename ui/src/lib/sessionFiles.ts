/** Session Files: saved on a Capture Device, imported on the Central PC. */

import { getSessionFile, type TimingFlag } from "./api";
import { formatDateTime } from "./dates";
import { saveFile } from "./devices";

/** On the Capture Device: save a closed Class Session's Session File; its file name. */
export async function saveSessionFile(sessionId: number): Promise<string> {
  const { name, file } = await getSessionFile(sessionId);
  saveFile(name, file);
  return name;
}

/** Where a saved Session File goes next. */
export const handoverText = (name: string) =>
  `Your browser saved ${name}. Copy it to a USB stick, or send it by WhatsApp Desktop, for the HOD to import on the Central PC.`;

const FLAGS: Record<TimingFlag, string> = {
  clock_went_back:
    "the laptop's clock went back during or before this Class Session. A clock reset after a power cut does this, and so does back-dating. Ask the Lecturer what happened.",
  dated_after_import:
    "the Class Session is dated later than this Central PC's clock. Check the date on the laptop and on this PC.",
};

export function timingFlagText(flag: TimingFlag): string {
  return FLAGS[flag];
}

/** Every Timing Flag of one Class Session, in one sentence run. */
export function timingFlagsText(flags: TimingFlag[]): string {
  return flags.map(timingFlagText).join(" Also, ");
}

type Imported = {
  class_session: {
    course: { code: string };
    opened_at: string;
    present: number;
    expected: number;
    timing_flags: TimingFlag[];
  };
  already_imported: boolean;
};

export function importedMessage({ class_session: session, already_imported }: Imported): {
  text: string;
  kind: "ok" | "error";
} {
  const which = `${session.course.code} of ${formatDateTime(session.opened_at)}`;
  if (already_imported) {
    return { text: `${which} was already imported. Nothing has changed.`, kind: "ok" };
  }
  const count = `${session.present} of ${session.expected} Students Present`;
  if (session.timing_flags.length > 0) {
    const reasons = timingFlagsText(session.timing_flags);
    return { text: `${which} imported with ${count}, but flagged: ${reasons}`, kind: "error" };
  }
  return { text: `${which} imported: ${count}.`, kind: "ok" };
}
