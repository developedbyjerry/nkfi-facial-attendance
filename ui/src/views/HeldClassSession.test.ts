import { fireEvent, render, screen, within } from "@testing-library/svelte";
import { afterEach, describe, expect, it, vi } from "vitest";

import HeldClassSession from "./HeldClassSession.svelte";

const local = (hour: number, minute: number) => new Date(2027, 0, 11, hour, minute).toISOString();

const mark = (id: number, name: string, status: "present" | "absent", method: string | null) => ({
  student: { id, matric_number: `ND/CS/24/00${id}`, name },
  status,
  marked_at: local(8, id),
  method,
  reason: null,
  on_paper: false,
});

const SESSION = {
  id: 5,
  semester: { id: 1, name: "2026/2027 First" },
  course: { id: 3, code: "COM 111", title: "Introduction to Computing" },
  lecturer: { id: 2, name: "Dr Chinedu Okafor" },
  capture_device: { id: 1, name: "Dr Okafor's laptop" },
  opened_at: local(8, 0),
  closed_at: local(9, 30),
  outside_timetable: false,
  imported_at: local(11, 0),
  present: 1,
  expected: 2,
  marks: [mark(1, "Ngozi Eze", "present", "matched"), mark(2, "Ibrahim Sani", "absent", null)],
  clock_readings: [],
  timing_flags: [],
  paper: false,
  paper_reason: null,
  void: null,
  corrections: [] as unknown[],
};

/** Each fetch answered in turn; the requests made, for checking. */
function centralPcAnswers(...answers: [number, unknown][]) {
  const requests: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit) => {
      requests.push({
        url,
        method: init.method ?? "GET",
        body: init.body ? JSON.parse(init.body as string) : null,
      });
      const [status, body] = answers.shift() ?? [500, null];
      return new Response(JSON.stringify(body), { status });
    }),
  );
  return requests;
}

afterEach(() => vi.unstubAllGlobals());

describe("HeldClassSession", () => {
  it("says when a Class Session was a make-up outside the Timetable", async () => {
    centralPcAnswers([200, { ...SESSION, outside_timetable: true }]);
    render(HeldClassSession, { sessionId: 5, onBack: vi.fn() });

    expect(await screen.findByText(/A make-up Class Session, outside the Timetable/)).toBeTruthy();
  });

  it("corrects a mark with the HOD's reason and shows it in the history", async () => {
    const correction = {
      id: 1,
      student: SESSION.marks[1].student,
      status_before: "absent",
      status: "present",
      reason: "Signed in late",
      corrected_at: local(12, 0),
    };
    const corrected = {
      ...SESSION,
      present: 2,
      marks: [SESSION.marks[0], { ...SESSION.marks[1], status: "present" }],
      corrections: [correction],
    };
    const requests = centralPcAnswers([200, SESSION], [201, correction], [200, corrected]);
    render(HeldClassSession, { sessionId: 5, onBack: vi.fn() });

    const [line] = await screen.findAllByText("Ibrahim Sani");
    const ibrahim = line.closest("li") as HTMLElement;
    await fireEvent.click(within(ibrahim).getByRole("button", { name: "Correct" }));
    await fireEvent.input(screen.getByLabelText("Reason for the Correction"), {
      target: { value: "Signed in late" },
    });
    await fireEvent.click(screen.getByRole("button", { name: "Mark Present" }));

    const history = await screen.findByRole("region", { name: "Corrections" });
    expect(await within(history).findByText(/Absent to Present: Signed in late/)).toBeTruthy();
    expect(requests[1]).toMatchObject({
      url: "/api/held-class-sessions/5/corrections",
      method: "POST",
      body: { student_id: 2, status: "present", reason: "Signed in late" },
    });
  });

  it("offers only the Absent Students when the rest of the lecture was taken on paper", async () => {
    centralPcAnswers([200, SESSION]);
    render(HeldClassSession, { sessionId: 5, onBack: vi.fn() });

    const paper = await screen.findByRole("form", { name: "Finish on paper" });
    expect(within(paper).getByLabelText(/Ibrahim Sani/)).toBeTruthy();
    expect(within(paper).queryByLabelText(/Ngozi Eze/)).toBeNull();
  });

  it("shows a Void Class Session as counting for no one, with nothing left to change", async () => {
    centralPcAnswers([
      200,
      { ...SESSION, void: { reason: "Opened twice", voided_at: local(12, 0) } },
    ]);
    render(HeldClassSession, { sessionId: 5, onBack: vi.fn() });

    expect((await screen.findByRole("note")).textContent).toContain("Opened twice");
    expect(screen.queryByRole("button", { name: "Correct" })).toBeNull();
    expect(screen.queryByRole("form", { name: "Void this Class Session" })).toBeNull();
  });
});
