import { fireEvent, render, screen } from "@testing-library/svelte";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ClassSession as Session } from "../lib/api";
import ClassSession from "./ClassSession.svelte";

const NGOZI = { id: 1, matric_number: "ND/CS/24/001", name: "Ngozi Eze" };
const KEMI = { id: 3, matric_number: "ND/CS/24/003", name: "Kemi Ajayi" };

const OPEN: Session = {
  id: 4,
  semester: { id: 3, name: "2026/2027 First" },
  course: { id: 7, code: "COM 111", title: "Intro to Computing" },
  lecturer: { id: 1, name: "Dr Chinedu Okafor" },
  opened_at: "2027-01-11T08:00:00+00:00",
  closed_at: null,
  outside_timetable: false,
  present: 1,
  expected: 2,
  marks: [
    { student: NGOZI, status: "present", marked_at: "2027-01-11T08:03:00+00:00" },
    { student: KEMI, status: null, marked_at: null },
  ],
};

function laptopAnswers(...answers: [number, unknown][]) {
  const fetchMock = vi.fn(async () => {
    const [status, body] = answers.shift() ?? [500, null];
    return new Response(JSON.stringify(body), { status });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("ClassSession", () => {
  it("shows the running count and who is marked so far", () => {
    laptopAnswers();
    render(ClassSession, { session: OPEN, onDone: vi.fn() });

    expect(screen.getByRole("heading", { name: /COM 111/ })).toBeTruthy();
    expect(screen.getByText("1 of 2 Students marked Present")).toBeTruthy();
    expect(screen.getByText("Ngozi Eze").closest("li")?.textContent).toMatch(/Present/);
    expect(screen.getByText("Kemi Ajayi").closest("li")?.textContent).toMatch(/Not yet/);
  });

  it("says when a Class Session is a make-up outside the Timetable", () => {
    laptopAnswers();
    render(ClassSession, { session: { ...OPEN, outside_timetable: true }, onDone: vi.fn() });

    expect(screen.getByText(/outside the Timetable/)).toBeTruthy();
  });

  it("says nothing about the Timetable for a Class Session in its Lecture Slot", () => {
    laptopAnswers();
    render(ClassSession, { session: OPEN, onDone: vi.fn() });

    expect(screen.queryByText(/outside the Timetable/)).toBeNull();
  });

  it("closes only after the Lecturer confirms, then shows the rest Absent", async () => {
    const closed: Session = {
      ...OPEN,
      closed_at: "2027-01-11T08:50:00+00:00",
      marks: [OPEN.marks[0], { student: KEMI, status: "absent", marked_at: OPEN.opened_at }],
    };
    const fetchMock = laptopAnswers([200, closed]);
    render(ClassSession, { session: OPEN, onDone: vi.fn() });

    await fireEvent.click(screen.getByRole("button", { name: "Close Class Session" }));
    expect(fetchMock).not.toHaveBeenCalled();
    await fireEvent.click(screen.getByRole("button", { name: "Close and mark 1 Student Absent" }));

    expect(await screen.findByText(/Closed/)).toBeTruthy();
    expect(screen.getByText("Kemi Ajayi").closest("li")?.textContent).toMatch(/Absent/);
    const [path] = fetchMock.mock.calls[0] as unknown as [string];
    expect(path).toBe("/api/class-sessions/4/close");
  });
});
