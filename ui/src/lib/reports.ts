/** Attendance Rate and Exam Eligibility, as the summary shows them. */

type Rate = { present: number; class_sessions: number; attendance_rate: number | null };

/** "3 of 4, 75%". The percentage rounds down, so it never shows 75% for a rate below it. */
export function rateText({ present, class_sessions, attendance_rate }: Rate): string {
  if (attendance_rate === null) return "No Class Sessions yet";
  const percent = Math.floor(attendance_rate * 100 + 1e-9); // 0.29 * 100 is 28.999…
  return `${present} of ${class_sessions}, ${percent}%`;
}

export function eligibilityText(eligible: boolean | null): string {
  if (eligible === null) return "Not decided yet";
  return eligible ? "Eligible" : "Not eligible";
}
