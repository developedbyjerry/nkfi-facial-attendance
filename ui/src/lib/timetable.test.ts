import { describe, expect, it } from "vitest";

import {
  byLecturer,
  gridDays,
  gridHours,
  missedLectureText,
  placement,
  slotText,
} from "./timetable";

const slot = (day: string, starts_at: string, ends_at: string) =>
  ({ day, starts_at, ends_at }) as const;

describe("slotText", () => {
  it("says a Lecture Slot's day and times in words", () => {
    expect(slotText(slot("monday", "08:00", "10:00"))).toBe("Monday, 08:00 to 10:00");
  });
});

describe("gridDays", () => {
  it("shows Monday to Friday, and Saturday only when something is timetabled on it", () => {
    expect(gridDays([slot("monday", "08:00", "10:00")])).toEqual([
      "monday",
      "tuesday",
      "wednesday",
      "thursday",
      "friday",
    ]);
    expect(gridDays([slot("saturday", "08:00", "10:00")]).at(-1)).toBe("saturday");
  });
});

describe("gridHours", () => {
  it("covers the working day, 8am to 5pm, and stretches to fit earlier or later Lecture Slots", () => {
    expect(gridHours([])).toEqual({ first: 8, last: 17 });
    expect(gridHours([slot("monday", "07:30", "09:00"), slot("friday", "16:00", "18:15")])).toEqual(
      {
        first: 7,
        last: 19,
      },
    );
  });
});

describe("placement", () => {
  it("puts a slot in its day's column, from its start to its end in half hours", () => {
    // Row 1 holds the day names; each half hour from 08:00 is one row after it.
    expect(placement(slot("tuesday", "10:00", "12:00"), gridDays([]), 8)).toEqual({
      column: 3,
      rowStart: 6,
      rowEnd: 10,
    });
    expect(placement(slot("monday", "13:30", "14:00"), gridDays([]), 8)).toEqual({
      column: 2,
      rowStart: 13,
      rowEnd: 14,
    });
  });
});

describe("missedLectureText", () => {
  it("names the day, date and times on this computer's clock", () => {
    const lecture = {
      starts_at: new Date(2027, 0, 11, 8, 0).toISOString(),
      ends_at: new Date(2027, 0, 11, 10, 0).toISOString(),
    };
    expect(missedLectureText(lecture)).toBe("Mon, 11 Jan 2027, 08:00 to 10:00");
  });
});

describe("byLecturer", () => {
  it("groups lectures under each Lecturer, and those with none under No Lecturer yet", () => {
    const okafor = { lecturer: { id: 1, name: "Dr Okafor" }, n: 1 };
    const ade = { lecturer: { id: 2, name: "Engr Ade" }, n: 2 };
    const nobody = { lecturer: null, n: 3 };
    expect(byLecturer([okafor, { ...okafor, n: 4 }, ade, nobody])).toEqual([
      { lecturer: "Dr Okafor", lectures: [okafor, { ...okafor, n: 4 }] },
      { lecturer: "Engr Ade", lectures: [ade] },
      { lecturer: "No Lecturer yet", lectures: [nobody] },
    ]);
  });

  it("keeps two Lecturers of the same name apart", () => {
    const first = { lecturer: { id: 1, name: "Dr Okafor" } };
    const second = { lecturer: { id: 2, name: "Dr Okafor" } };
    expect(byLecturer([first, second])).toHaveLength(2);
  });
});
