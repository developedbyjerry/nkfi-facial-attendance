import { describe, expect, it } from "vitest";

import { correctionText, heldLineNote, sheetTimes } from "./corrections";

describe("correctionText", () => {
  it("says what the mark was, what it is now and why", () => {
    expect(
      correctionText({ status_before: "absent", status: "present", reason: "Signed in late" }),
    ).toBe("Absent to Present: Signed in late");
  });
});

describe("sheetTimes", () => {
  it("reads the sheet's date and times on this computer's clock", () => {
    const { opened_at, closed_at } = sheetTimes("2027-01-11", "08:00", "10:00");
    expect(opened_at).toBe(new Date(2027, 0, 11, 8, 0).toISOString());
    expect(closed_at).toBe(new Date(2027, 0, 11, 10, 0).toISOString());
  });
});

describe("heldLineNote", () => {
  const line = {
    present: 2,
    expected: 3,
    outside_timetable: false,
    paper: false,
    void: null,
    corrections: 0,
    paper_duplicate_of: null,
  };

  it("counts those Present", () => {
    expect(heldLineNote(line)).toBe("2 of 3 Present");
  });

  it("names paper sheets and Corrections", () => {
    expect(heldLineNote({ ...line, paper: true, corrections: 1 })).toBe(
      "2 of 3 Present, on paper, 1 Correction",
    );
    expect(heldLineNote({ ...line, corrections: 2 })).toBe("2 of 3 Present, 2 Corrections");
  });

  it("names a make-up Class Session outside the Timetable", () => {
    expect(heldLineNote({ ...line, outside_timetable: true })).toBe(
      "2 of 3 Present, outside the Timetable",
    );
  });

  it("names the paper sheet of the same lecture, typed in alone", () => {
    const paper = {
      id: 7,
      opened_at: new Date(2027, 0, 11, 8, 50).toISOString(),
      closed_at: new Date(2027, 0, 11, 10, 0).toISOString(),
    };
    expect(heldLineNote({ ...line, paper_duplicate_of: paper })).toBe(
      "2 of 3 Present, counted twice: also typed in on paper for 11 Jan 2027, 08:50",
    );
  });

  it("says a Void Class Session counts for no one", () => {
    expect(heldLineNote({ ...line, void: { reason: "x", voided_at: "y" } })).toBe(
      "Void: counts for no one",
    );
  });
});
