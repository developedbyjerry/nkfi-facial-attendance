import { describe, expect, it } from "vitest";

import { importedMessage, timingFlagText } from "./sessionFiles";

const IMPORTED = {
  course: { code: "COM 111" },
  opened_at: "2027-01-11T08:00:00+00:00",
  present: 2,
  expected: 3,
  timing_flags: [],
};

describe("importedMessage", () => {
  it("says what was imported and the count", () => {
    expect(importedMessage({ class_session: IMPORTED, already_imported: false })).toEqual({
      text: "COM 111 of 11 Jan 2027, 09:00 imported: 2 of 3 Students Present.",
      kind: "ok",
    });
  });

  it("says a Session File already imported changed nothing", () => {
    expect(importedMessage({ class_session: IMPORTED, already_imported: true })).toEqual({
      text: "COM 111 of 11 Jan 2027, 09:00 was already imported. Nothing has changed.",
      kind: "ok",
    });
  });

  it("warns when the timing is suspicious, but says it was imported", () => {
    const flagged = { ...IMPORTED, timing_flags: ["clock_went_back" as const] };
    const message = importedMessage({ class_session: flagged, already_imported: false });

    expect(message.kind).toBe("error");
    expect(message.text).toMatch(
      /^COM 111 of 11 Jan 2027, 09:00 imported with 2 of 3 Students Present, but flagged: the laptop's/,
    );
  });
});

describe("timingFlagText", () => {
  it("explains each flag in words an HOD can act on", () => {
    expect(timingFlagText("clock_went_back")).toMatch(/laptop's clock went back/);
    expect(timingFlagText("dated_after_import")).toMatch(/later than this Central PC's clock/);
  });
});
