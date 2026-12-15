/** What the Lecturer and the Student at the camera read while a Class Session runs. */

import type { LivenessFailure, LivenessStep, Scan } from "./api";

/** `step` is the Liveness Check's step under way, 1 to LIVENESS_STEPS. */
export type ScanNotice = { text: string; tone: "present" | "info" | "problem"; step?: number };

export const LIVENESS_STEPS = 3;

const LIVENESS_PROMPTS: Record<LivenessStep, [string, number]> = {
  face_camera: ["Look straight at the camera.", 1],
  turn_head: ["Now turn your head to one side.", 2],
  face_back: ["Now look back at the camera.", 3],
};

const LIVENESS_FAILURES: Record<LivenessFailure, string> = {
  timed_out: "Too slow. Look at the camera and turn your head again.",
  face_changed: "A different face appeared. One Student at a time: start again.",
};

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
    case "checking_liveness": {
      if (!scan.liveness) return null;
      const [text, step] = LIVENESS_PROMPTS[scan.liveness.step];
      return { text, tone: "info", step };
    }
    case "liveness_failed":
      return scan.liveness?.failure
        ? { text: LIVENESS_FAILURES[scan.liveness.failure], tone: "problem" }
        : null;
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
    case "needs_confirmation":
      return { text: "Please wait: the Lecturer is checking who you are.", tone: "info" };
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
