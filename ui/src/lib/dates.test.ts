import { describe, expect, it } from "vitest";

import { formatDate, formatDayOf, formatTime } from "./dates";

describe("formatDate", () => {
  it("writes a calendar date the way NKFI reads it", () => {
    expect(formatDate("2026-10-05")).toBe("5 Oct 2026");
    expect(formatDate("2027-02-28")).toBe("28 Feb 2027");
  });
});

describe("formatTime", () => {
  it("writes the time of day on a 24-hour clock, in this computer's time zone", () => {
    const local = new Date(2027, 0, 11, 9, 3).toISOString();
    expect(formatTime(local)).toBe("09:03");
  });
});

describe("formatDayOf", () => {
  it("writes the day an instant falls on in this computer's time zone", () => {
    const lateEvening = new Date(2027, 0, 11, 23, 30).toISOString();
    expect(formatDayOf(lateEvening)).toBe("11 Jan 2027");
  });
});
