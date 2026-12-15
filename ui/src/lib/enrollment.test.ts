import { describe, expect, it } from "vitest";
import { stillNeeded } from "./enrollment";

describe("stillNeeded", () => {
  it("lists what must happen before a new Face Enrollment", () => {
    expect(stillNeeded({ idCardChecked: false, consentGiven: false, snapshots: 1 })).toEqual([
      "Check the school ID card",
      "Record consent",
      "Take 2 more snapshots",
    ]);
    expect(stillNeeded({ idCardChecked: true, consentGiven: true, snapshots: 2 })).toEqual([
      "Take 1 more snapshot",
    ]);
  });

  it("needs nothing once the checks are ticked and three snapshots are taken", () => {
    expect(stillNeeded({ idCardChecked: true, consentGiven: true, snapshots: 3 })).toEqual([]);
  });

  it("needs only one snapshot when adding to an enrollment", () => {
    expect(stillNeeded({ adding: true, snapshots: 0 })).toEqual(["Take 1 more snapshot"]);
    expect(stillNeeded({ adding: true, snapshots: 1 })).toEqual([]);
  });
});
