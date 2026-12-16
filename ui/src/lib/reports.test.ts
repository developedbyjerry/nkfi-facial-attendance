import { describe, expect, it } from "vitest";

import { eligibilityText, rateText } from "./reports";

const row = (present: number, sessions: number, rate: number | null) => ({
  present,
  class_sessions: sessions,
  attendance_rate: rate,
});

describe("rateText", () => {
  it("shows the Present marks out of the Class Sessions counted, with the percentage", () => {
    expect(rateText(row(3, 4, 0.75))).toBe("3 of 4, 75%");
  });

  it("never rounds a rate up to 75% when it falls short of it", () => {
    expect(rateText(row(149, 200, 0.745))).toBe("149 of 200, 74%");
    expect(rateText(row(2, 3, 2 / 3))).toBe("2 of 3, 66%");
  });

  it("says when no Class Session counts yet", () => {
    expect(rateText(row(0, 0, null))).toBe("No Class Sessions yet");
  });
});

describe("eligibilityText", () => {
  it("names each Exam Eligibility outcome", () => {
    expect(eligibilityText(true)).toBe("Eligible");
    expect(eligibilityText(false)).toBe("Not eligible");
    expect(eligibilityText(null)).toBe("Not decided yet");
  });
});
