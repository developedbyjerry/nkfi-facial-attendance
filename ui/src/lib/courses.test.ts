import { describe, expect, it } from "vitest";
import { levelFromCode } from "./courses";

describe("levelFromCode", () => {
  it("reads the Year from an NBTE course code", () => {
    expect(levelFromCode("COM 111")).toBe("ND I");
    expect(levelFromCode("GNS 128")).toBe("ND I");
    expect(levelFromCode("COM 211")).toBe("ND II");
    expect(levelFromCode("eed216")).toBe("ND II");
  });

  it("says nothing until the code shows a Year it knows", () => {
    expect(levelFromCode("COM")).toBeUndefined();
    expect(levelFromCode("COM 311")).toBeUndefined();
  });
});
