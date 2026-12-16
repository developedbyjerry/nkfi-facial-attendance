import { fireEvent, render, screen } from "@testing-library/svelte";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ClassSession as Session } from "../lib/api";
import ClassSession from "./ClassSession.svelte";

const NGOZI = { id: 1, matric_number: "ND/CS/24/001", name: "Ngozi Eze" };
const KEMI = { id: 3, matric_number: "ND/CS/24/003", name: "Kemi Ajayi" };

const UNMARKED = {
  status: null,
  marked_at: null,
  method: null,
  reason: null,
} as const;

const OPEN: Session = {
  id: 4,
  semester: { id: 3, name: "2026/2027 First" },
  course: { id: 7, code: "COM 111", title: "Intro to Computing" },
  lecturer: { id: 1, name: "Dr Chinedu Okafor" },
  opened_at: "2027-01-11T08:00:00+00:00",
  closed_at: null,
  outside_timetable: false,
  uncertain_match: [],
  present: 1,
  expected: 2,
  marks: [
    { ...UNMARKED, student: NGOZI, status: "present", marked_at: "2027-01-11T08:03:00+00:00" },
    { ...UNMARKED, student: KEMI },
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
      marks: [
        OPEN.marks[0],
        { ...UNMARKED, student: KEMI, status: "absent", marked_at: OPEN.opened_at },
      ],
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

  it("says which Present marks a Lecturer confirmed or set by hand", () => {
    laptopAnswers();
    const session: Session = {
      ...OPEN,
      marks: [
        { ...OPEN.marks[0], method: "confirmed" },
        {
          ...UNMARKED,
          student: KEMI,
          status: "present",
          marked_at: "2027-01-11T08:05:00+00:00",
          method: "manual",
          reason: "Not enrolled yet",
        },
      ],
    };
    render(ClassSession, { session, onDone: vi.fn() });

    expect(screen.getByText("Ngozi Eze").closest("li")?.textContent).toMatch(/confirmed by you/);
    expect(screen.getByText("Kemi Ajayi").closest("li")?.textContent).toMatch(
      /Manual Mark: Not enrolled yet/,
    );
  });

  it("lets the Lecturer mark a Student Present by hand with a reason and their PIN", async () => {
    const marked: Session = {
      ...OPEN,
      present: 2,
      marks: [
        OPEN.marks[0],
        {
          ...UNMARKED,
          student: KEMI,
          status: "present",
          marked_at: "2027-01-11T08:05:00+00:00",
          method: "manual",
          reason: "Camera failed",
        },
      ],
    };
    const fetchMock = laptopAnswers([201, marked]);
    render(ClassSession, { session: OPEN, onDone: vi.fn() });

    await fireEvent.click(screen.getByRole("button", { name: "Mark Kemi Ajayi Present by hand" }));
    await fireEvent.input(screen.getByLabelText("Why Kemi Ajayi needs a Manual Mark"), {
      target: { value: "Camera failed" },
    });
    await fireEvent.input(screen.getByLabelText("Your Lecturer PIN"), {
      target: { value: "5170" },
    });
    await fireEvent.click(screen.getByRole("button", { name: "Mark Kemi Ajayi Present" }));

    const [path, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(path).toBe("/api/class-sessions/4/manual-marks");
    expect(JSON.parse(init.body as string)).toEqual({
      student_id: 3,
      reason: "Camera failed",
      pin: "5170",
    });
    expect(await screen.findByText("2 of 2 Students marked Present")).toBeTruthy();
    expect(screen.getByText("Kemi Ajayi").closest("li")?.textContent).toMatch(/Manual Mark/);
  });

  it("offers no Manual Mark once a Class Session is closed", () => {
    laptopAnswers();
    render(ClassSession, {
      session: { ...OPEN, closed_at: "2027-01-11T08:50:00+00:00" },
      onDone: vi.fn(),
    });

    expect(screen.queryByRole("button", { name: /by hand/ })).toBeNull();
  });

  it("asks again about a match still waiting for the Lecturer after a reload", () => {
    laptopAnswers();
    const photo = "/api/class-sessions/4/students/3/enrollment-photo";
    render(ClassSession, {
      session: { ...OPEN, uncertain_match: [{ ...KEMI, photo }] },
      onDone: vi.fn(),
    });

    expect(screen.getByRole("heading", { name: "Is this Kemi Ajayi?" })).toBeTruthy();
  });

  it("saves a closed Class Session's Session File, ready for the Central PC", async () => {
    const fetchMock = vi.fn(
      async () =>
        new Response("{}", {
          headers: {
            "Content-Disposition": 'attachment; filename="COM111-2027-01-11-0900.nkfisession"',
          },
        }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    vi.stubGlobal("URL", { createObjectURL: () => "blob:session", revokeObjectURL: vi.fn() });
    render(ClassSession, {
      session: { ...OPEN, closed_at: "2027-01-11T08:50:00+00:00" },
      onDone: vi.fn(),
    });

    await fireEvent.click(screen.getByRole("button", { name: "Save Session File" }));

    expect(
      await screen.findByText(/saved COM111-2027-01-11-0900.nkfisession. Copy it to a USB stick/),
    ).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledWith("/api/class-sessions/4/session-file", expect.anything());
    const link = click.mock.contexts[0] as HTMLAnchorElement;
    expect(link.download).toBe("COM111-2027-01-11-0900.nkfisession");
    click.mockRestore();
  });
});
