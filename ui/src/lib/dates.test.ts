import { describe, expect, it } from "vitest";

import { formatDate } from "./dates";

describe("formatDate", () => {
  it("writes a calendar date the way NKFI reads it", () => {
    expect(formatDate("2026-10-05")).toBe("5 Oct 2026");
    expect(formatDate("2027-02-28")).toBe("28 Feb 2027");
  });
});
