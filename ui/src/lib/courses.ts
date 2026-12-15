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
