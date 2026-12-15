import { describe, expect, it } from "vitest";

import { fileFor, fromBase64, toBase64, packSavedMessage } from "./devices";

describe("Capture Device files", () => {
  it("names each file after the laptop, without characters Windows refuses", () => {
    expect(fileFor("Dr Okafor's laptop", "key")).toBe("Dr Okafor's laptop - Device Key.nkfikey");
    expect(fileFor('HP 14"/ENG: 2', "pack")).toBe("HP 14 ENG 2 - Capture Pack.nkfipack");
  });

  it("carries file bytes through base64 unchanged", () => {
    const bytes = new Uint8Array([0, 1, 127, 128, 255, 10]);
    expect(fromBase64(toBase64(bytes))).toEqual(bytes);
    expect(toBase64(new TextEncoder().encode("NKFI"))).toBe("TktGSQ==");
  });
});

describe("packSavedMessage", () => {
  const laptop = { name: "Dr Okafor's laptop", lecturer: "Dr Chinedu Okafor", version: 2 };

  it("says what the pack holds and where it goes next", () => {
    expect(packSavedMessage({ ...laptop, courses: 2, students: 48 })).toEqual({
      text: "Capture Pack 2 for Dr Okafor's laptop saved, with 2 Courses and 48 Students. Copy it to USB and load it on the laptop.",
      kind: "ok",
    });
  });

  it("warns plainly that a pack without Courses can't open a Class Session", () => {
    expect(packSavedMessage({ ...laptop, courses: 0, students: 0 })).toEqual({
      text:
        "Capture Pack 2 for Dr Okafor's laptop holds no Courses, so it can't open a Class Session." +
        " Under Semesters, give Dr Chinedu Okafor a Course in a Semester that hasn't ended," +
        " register its Students, then save a new Capture Pack.",
      kind: "error",
    });
  });
});
