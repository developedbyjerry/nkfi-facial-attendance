/** Face Enrollment needs at least this many snapshots; adding to one needs at least one. */
export const MIN_SNAPSHOTS = 3;

type NewEnrollment = { adding?: false; idCardChecked: boolean; consentGiven: boolean };
type AddingSnapshots = { adding: true };

/** What the HOD still has to do before the Enroll button works, in order. */
export function stillNeeded(state: (NewEnrollment | AddingSnapshots) & { snapshots: number }) {
  const steps: string[] = [];
  if (!state.adding) {
    if (!state.idCardChecked) steps.push("Check the school ID card");
    if (!state.consentGiven) steps.push("Record consent");
  }
  const missing = (state.adding ? 1 : MIN_SNAPSHOTS) - state.snapshots;
  if (missing > 0) steps.push(`Take ${missing} more snapshot${missing === 1 ? "" : "s"}`);
  return steps;
}
