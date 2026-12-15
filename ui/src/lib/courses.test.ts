import { describe, expect, it } from "vitest";
import { levelFromCode, prefillText } from "./courses";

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

describe("prefillText", () => {
  const departments = [
    { code: "CS", name: "Computer Science" },
    { code: "EE", name: "Electrical/Electronic" },
    { code: "WF", name: "Welding/Fabrication" },
    { code: "AUT", name: "Automobile" },
    { code: "GNS", name: "General Studies" },
  ];

  it("names the one Department a Course is taught to", () => {
    expect(prefillText({ level: "ND I", taught_to: ["WF"] }, departments)).toBe(
      "Register all Welding/Fabrication ND I Students",
    );
  });

  it("names several Departments", () => {
    expect(prefillText({ level: "ND II", taught_to: ["CS", "EE"] }, departments)).toBe(
      "Register all Computer Science and Electrical/Electronic ND II Students",
    );
  });

  it("says every Student when a Course is taught to every Department", () => {
    expect(prefillText({ level: "ND I", taught_to: ["CS", "EE", "WF", "AUT"] }, departments)).toBe(
      "Register every ND I Student",
    );
  });
});
