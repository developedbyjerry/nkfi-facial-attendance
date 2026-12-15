/** What the Lecturer and the Student at the camera read while a Class Session runs. */

import type { Scan } from "./api";

export type ScanNotice = { text: string; tone: "present" | "info" | "problem" };

/** The line to show for one scanned frame, or null to keep showing the last one. */
export function scanNotice(scan: Scan): ScanNotice | null {
  const student = scan.student;
  switch (scan.result) {
    case "marked":
      return student
        ? { text: `${student.name}, ${student.matric_number}: marked Present`, tone: "present" }
        : null;
    case "already_marked":
      return student ? { text: `${student.name} is already marked Present`, tone: "info" } : null;
    case "several_faces":
      return {
        text: "One Student at a time: only one face in front of the camera.",
        tone: "problem",
      };
    case "not_recognised":
      return {
        text: "Not recognised for this Course. Look straight at the camera, or see the Lecturer.",
        tone: "problem",
      };
    case "no_face":
      return null;
  }
}

/** "1 Student", "3 Students". */
export function students(count: number): string {
  return `${count} Student${count === 1 ? "" : "s"}`;
}

export function countText(present: number, expected: number): string {
  return `${present} of ${students(expected)} marked Present`;
}
