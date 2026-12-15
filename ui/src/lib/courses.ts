import type { Level } from "./api";

/**
 * The Level an NBTE course code points to. The first digit is the Year and the second the
 * Semester: COM 111 is Year I, Semester 1, so ND I; COM 211 is ND II.
 */
export function levelFromCode(code: string): Level | undefined {
  const year = code.match(/(\d)\d\d/)?.[1];
  if (year === "1") return "ND I";
  if (year === "2") return "ND II";
  return undefined;
}

/** The prefill button's words: whose Students at the Course's Level get registered. */
export function prefillText(
  course: { level: Level; taught_to: string[] },
  departments: { code: string; name: string }[],
): string {
  const withStudents = departments.filter((d) => d.code !== "GNS");
  if (withStudents.length > 0 && withStudents.every((d) => course.taught_to.includes(d.code))) {
    return `Register every ${course.level} Student`;
  }
  const names = course.taught_to.map(
    (code) => departments.find((d) => d.code === code)?.name ?? code,
  );
  const list = inWords(names);
  return `Register all ${list} ${course.level} Students`;
}

/** Names as a person would say them: "A", "A and B", "A, B and C". */
export function inWords(names: string[]): string {
  return names.length > 1
    ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`
    : (names[0] ?? "");
}
