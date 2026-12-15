import { describe, expect, it } from "vitest";

import { countText, scanNotice, students } from "./classSessions";

const NGOZI = { id: 1, matric_number: "ND/CS/24/001", name: "Ngozi Eze" };
const counts = { present: 1, expected: 3, liveness: null, candidates: [] };

describe("scanNotice", () => {
  it("names the Student marked Present", () => {
    expect(scanNotice({ result: "marked", student: NGOZI, ...counts })).toEqual({
      text: "Ngozi Eze, ND/CS/24/001: marked Present",
      tone: "present",
    });
  });

  it("tells a Student already marked that nothing changed", () => {
    expect(scanNotice({ result: "already_marked", student: NGOZI, ...counts })).toEqual({
      text: "Ngozi Eze is already marked Present",
      tone: "info",
    });
  });

  it("asks for one Student at a time when it sees several faces", () => {
    expect(scanNotice({ result: "several_faces", student: null, ...counts })?.tone).toBe("problem");
  });

  it("asks the Student to wait while the Lecturer checks an uncertain match", () => {
    expect(scanNotice({ result: "needs_confirmation", student: null, ...counts })).toEqual({
      text: "Please wait: the Lecturer is checking who you are.",
      tone: "info",
    });
  });

  it("reports a face it doesn't know as not recognised for this Course", () => {
    expect(scanNotice({ result: "not_recognised", student: null, ...counts })?.text).toMatch(
      /^Not recognised for this Course/,
    );
  });

  it.each([
    ["face_camera", "Look straight at the camera.", 1],
    ["turn_head", "Now turn your head to one side.", 2],
    ["face_back", "Now look back at the camera.", 3],
  ] as const)("prompts the Liveness Check's %s step with its progress", (step, text, done) => {
    const scan = {
      ...counts,
      result: "checking_liveness" as const,
      student: null,
      liveness: { step, failure: null },
    };
    expect(scanNotice(scan)).toEqual({ text, tone: "info", step: done });
  });

  it.each([
    ["timed_out", "Too slow. Look at the camera and turn your head again."],
    ["face_changed", "A different face appeared. One Student at a time: start again."],
  ] as const)("says why a Liveness Check failed (%s)", (failure, text) => {
    const scan = {
      ...counts,
      result: "liveness_failed" as const,
      student: null,
      liveness: { step: "face_camera" as const, failure },
    };
    expect(scanNotice(scan)).toEqual({ text, tone: "problem" });
  });

  it("keeps the last notice when nobody is at the camera", () => {
    expect(scanNotice({ result: "no_face", student: null, ...counts })).toBeNull();
  });
});

describe("countText", () => {
  it("counts Students marked Present against those expected", () => {
    expect(countText(12, 50)).toBe("12 of 50 Students marked Present");
    expect(countText(1, 1)).toBe("1 of 1 Student marked Present");
  });
});

describe("students", () => {
  it("counts Students in words", () => {
    expect(students(1)).toBe("1 Student");
    expect(students(3)).toBe("3 Students");
  });
});
