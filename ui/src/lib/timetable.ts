/** Laying out a Department's Timetable as the week's grid: days across, half hours down. */

export const DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday"] as const;
export type Day = (typeof DAYS)[number];

type Slot = { day: Day | string; starts_at: string; ends_at: string };

export const dayName = (day: string) => day.charAt(0).toUpperCase() + day.slice(1);

export const slotText = (slot: Slot) =>
  `${dayName(slot.day)}, ${slot.starts_at} to ${slot.ends_at}`;

const LECTURE_DAY = new Intl.DateTimeFormat("en-GB", {
  weekday: "short",
  day: "numeric",
  month: "short",
  year: "numeric",
});
const CLOCK = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit" });

/** One week's lecture, on this computer's clock: "Mon, 11 Jan 2027, 08:00 to 10:00". */
export function lectureText(lecture: { starts_at: string; ends_at: string }): string {
  const starts = new Date(lecture.starts_at);
  return `${LECTURE_DAY.format(starts)}, ${CLOCK.format(starts)} to ${CLOCK.format(new Date(lecture.ends_at))}`;
}

/** Lectures grouped under their Lecturer's name, in the order they come. */
export function byLecturer<T extends { lecturer: { name: string } | null }>(
  lectures: readonly T[],
): { lecturer: string; lectures: T[] }[] {
  const groups = new Map<string, T[]>();
  for (const lecture of lectures) {
    const name = lecture.lecturer?.name ?? "No Lecturer yet";
    groups.set(name, [...(groups.get(name) ?? []), lecture]);
  }
  return [...groups].map(([lecturer, found]) => ({ lecturer, lectures: found }));
}

/** Monday to Friday, with Saturday only when a Lecture Slot falls on it. */
export function gridDays(slots: readonly Slot[]): Day[] {
  const weekdays = DAYS.slice(0, 5);
  return slots.some((s) => s.day === "saturday") ? [...weekdays, "saturday"] : weekdays;
}

const minutes = (time: string) => {
  const [hours, mins] = time.split(":").map(Number);
  return hours * 60 + mins;
};

/** The hours the grid shows: 8am to 5pm, stretched to fit any earlier or later Lecture Slot. */
export function gridHours(slots: readonly Slot[]): { first: number; last: number } {
  const starts = slots.map((s) => Math.floor(minutes(s.starts_at) / 60));
  const ends = slots.map((s) => Math.ceil(minutes(s.ends_at) / 60));
  return { first: Math.min(8, ...starts), last: Math.max(17, ...ends) };
}

/** CSS grid lines for a slot: column 1 holds the hours and row 1 the day names. */
export function placement(
  slot: Slot,
  days: readonly string[],
  firstHour: number,
): { column: number; rowStart: number; rowEnd: number } {
  const row = (time: string) => (minutes(time) - firstHour * 60) / 30 + 2;
  return {
    column: days.indexOf(slot.day) + 2,
    rowStart: Math.floor(row(slot.starts_at)),
    rowEnd: Math.ceil(row(slot.ends_at)),
  };
}
