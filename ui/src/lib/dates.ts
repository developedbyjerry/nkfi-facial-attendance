const DAY = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });

/** "2026-10-05" → "5 Oct 2026". Read as a calendar date, never shifted by time zone. */
export function formatDate(isoDate: string): string {
  const [year, month, day] = isoDate.split("-").map(Number);
  return DAY.format(new Date(year, month - 1, day));
}

const MOMENT = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

/** An ISO-8601 instant in this computer's local time: "11 Jan 2027, 09:00". */
export function formatDateTime(isoInstant: string): string {
  return MOMENT.format(new Date(isoInstant));
}
