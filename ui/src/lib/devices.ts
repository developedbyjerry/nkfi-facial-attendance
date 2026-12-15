/** Files a Capture Device's setup moves by USB: the Device Key File and Capture Packs. */

const KINDS = {
  key: { label: "Device Key", extension: "nkfikey" },
  pack: { label: "Capture Pack", extension: "nkfipack" },
};

/** A file name for the laptop's key or pack, safe to save on Windows. */
export function fileFor(deviceName: string, kind: keyof typeof KINDS): string {
  const safe = deviceName
    .replace(/[\\/:*?"<>|]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  return `${safe} - ${KINDS[kind].label}.${KINDS[kind].extension}`;
}

export function toBase64(bytes: Uint8Array): string {
  let text = "";
  for (const byte of bytes) text += String.fromCharCode(byte);
  return btoa(text);
}

export function fromBase64(text: string): Uint8Array {
  return Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
}

/** Offer `data` to the user as a download, as the browser saves files. */
export function saveFile(name: string, data: Blob): void {
  const url = URL.createObjectURL(data);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const count = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** What the HOD reads after saving a Capture Pack: a warning if it holds no Courses. */
export function packSavedMessage(pack: {
  name: string;
  lecturer: string;
  version: number;
  courses: number;
  students: number;
}): { text: string; kind: "ok" | "error" } {
  const which = `Capture Pack ${pack.version} for ${pack.name}`;
  if (pack.courses === 0) {
    return {
      text:
        `${which} holds no Courses, so it can't open a Class Session.` +
        ` Under Semesters, give ${pack.lecturer} a Course in a Semester that hasn't ended,` +
        " register its Students, then save a new Capture Pack.",
      kind: "error",
    };
  }
  return {
    text: `${which} saved, with ${count(pack.courses, "Course")} and ${count(pack.students, "Student")}. Copy it to USB and load it on the laptop.`,
    kind: "ok",
  };
}
