import { fireEvent, render, screen, within } from "@testing-library/svelte";
import { afterEach, describe, expect, it, vi } from "vitest";

import ClassSessions from "./ClassSessions.svelte";

const SEMESTER = { id: 1, name: "2026/2027 First", starts_on: "2026-10-05", ends_on: "2027-02-26" };
const COURSE = { id: 3, code: "COM 111", title: "Introduction to Computing", level: "ND I" };

const LINES = [
  {
    id: 6,
    course: COURSE,
    opened_at: new Date(2027, 0, 12, 8, 0).toISOString(),
    present: 0,
    expected: 2,
    outside_timetable: false,
    timing_flags: [],
    paper: false,
    void: { reason: "Opened twice", voided_at: "2027-01-12T10:00:00Z" },
    corrections: 0,
  },
  {
    id: 5,
    course: COURSE,
    opened_at: new Date(2027, 0, 11, 8, 0).toISOString(),
    present: 1,
    expected: 2,
    outside_timetable: false,
    timing_flags: [],
    paper: true,
    void: null,
    corrections: 1,
  },
];

function centralPcAnswers(...answers: [number, unknown][]) {
  const requests: { url: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit) => {
      requests.push({ url, body: init.body ? JSON.parse(init.body as string) : null });
      const [status, body] = answers.shift() ?? [500, null];
      return new Response(JSON.stringify(body), { status });
    }),
  );
  return requests;
}

afterEach(() => vi.unstubAllGlobals());

describe("ClassSessions", () => {
  it("lists the Semester's Class Sessions with what was done to them", async () => {
    centralPcAnswers([200, LINES], [200, []], [200, []]);
    render(ClassSessions, { semester: SEMESTER, onOpen: vi.fn(), onBack: vi.fn() });

    expect(await screen.findByText("Void: counts for no one")).toBeTruthy();
    expect(screen.getByText("1 of 2 Present, on paper, 1 Correction")).toBeTruthy();
  });

  it("lists missed lectures by Lecturer, with when each was timetabled", async () => {
    const lecture = (lecturer: string, day: number) => ({
      lecturer: { id: lecturer.length, name: lecturer },
      course: COURSE,
      starts_at: new Date(2027, 0, day, 8, 0).toISOString(),
      ends_at: new Date(2027, 0, day, 10, 0).toISOString(),
    });
    centralPcAnswers(
      [200, []],
      [200, [lecture("Dr Chinedu Okafor", 11), lecture("Dr Chinedu Okafor", 18)]],
      [200, []],
    );
    render(ClassSessions, { semester: SEMESTER, onOpen: vi.fn(), onBack: vi.fn() });

    const missed = await screen.findByRole("region", { name: "Missed lectures" });
    const okafor = await within(missed).findByRole("list", { name: "Dr Chinedu Okafor" });
    expect(within(okafor).getAllByText("COM 111")).toHaveLength(2);
    expect(within(okafor).getByText(/Mon, 11 Jan 2027, 08:00 to 10:00/)).toBeTruthy();
  });

  it("says when no lecture has been missed", async () => {
    centralPcAnswers([200, []], [200, []], [200, []]);
    render(ClassSessions, { semester: SEMESTER, onOpen: vi.fn(), onBack: vi.fn() });

    expect(await screen.findByText(/Every Lecture Slot so far has a Class Session/)).toBeTruthy();
  });

  it("types in a Paper Class Session, marking the ticked Students Present", async () => {
    const students = [
      { id: 1, matric_number: "ND/CS/24/001", name: "Ngozi Eze", registered_at: "x" },
      { id: 2, matric_number: "ND/CS/24/002", name: "Ibrahim Sani", registered_at: "x" },
    ];
    const course = { ...COURSE, lecturer: { id: 2, name: "Dr Okafor" }, registered: 2 };
    const requests = centralPcAnswers(
      [200, []],
      [200, []],
      [200, [course]],
      [200, students],
      [201, { id: 7, course: COURSE, opened_at: "2027-01-11T07:00:00Z", present: 1, expected: 2 }],
      [200, []],
      [200, []],
    );
    const onOpen = vi.fn();
    render(ClassSessions, { semester: SEMESTER, onOpen, onBack: vi.fn() });

    const form = await screen.findByRole("form", { name: "Type in a Paper Class Session" });
    await within(form).findByRole("option", { name: "COM 111 Introduction to Computing" });
    await fireEvent.change(within(form).getByLabelText("Course"), {
      target: { value: "3" },
    });
    await fireEvent.click(await within(form).findByLabelText(/Ngozi Eze/));
    await fireEvent.input(within(form).getByLabelText("Date"), {
      target: { value: "2027-01-11" },
    });
    await fireEvent.input(within(form).getByLabelText("Opened at"), {
      target: { value: "08:00" },
    });
    await fireEvent.input(within(form).getByLabelText("Closed at"), {
      target: { value: "10:00" },
    });
    await fireEvent.input(within(form).getByLabelText("Why the laptop wasn't used"), {
      target: { value: "The laptop wouldn't start" },
    });
    await fireEvent.submit(form);

    await vi.waitFor(() => expect(onOpen).toHaveBeenCalledWith(7));
    expect(requests[4]).toEqual({
      url: "/api/semesters/1/paper-class-sessions",
      body: {
        course_id: 3,
        opened_at: new Date(2027, 0, 11, 8, 0).toISOString(),
        closed_at: new Date(2027, 0, 11, 10, 0).toISOString(),
        present_student_ids: [1],
        reason: "The laptop wouldn't start",
      },
    });
  });
});
