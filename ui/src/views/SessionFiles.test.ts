import { fireEvent, render, screen } from "@testing-library/svelte";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Handover, ImportedClassSession } from "../lib/api";
import SessionFiles from "./SessionFiles.svelte";

/** An instant at a wall-clock time in this computer's time zone, as the screens show it. */
const local = (day: number, hour: number, minute: number) =>
  new Date(2027, 0, day, hour, minute).toISOString();

const OKAFOR = { id: 1, name: "Dr Chinedu Okafor" };
const LAPTOP = { id: 2, name: "Dr Okafor's laptop" };

const IMPORTED: ImportedClassSession = {
  id: 9,
  semester: { id: 3, name: "2026/2027 First" },
  course: { id: 7, code: "COM 111", title: "Intro to Computing" },
  lecturer: OKAFOR,
  capture_device: LAPTOP,
  opened_at: local(11, 9, 0),
  closed_at: local(11, 10, 30),
  outside_timetable: false,
  imported_at: "2027-01-11T11:00:00+00:00",
  present: 1,
  expected: 2,
  marks: [
    {
      student: { id: 1, matric_number: "ND/CS/24/001", name: "Ngozi Eze" },
      status: "present",
      marked_at: local(11, 9, 5),
      method: "manual",
      reason: "Camera can't see her",
      on_paper: false,
    },
    {
      student: { id: 2, matric_number: "ND/CS/24/002", name: "Ibrahim Sani" },
      status: "absent",
      marked_at: "2027-01-11T09:30:00+00:00",
      method: null,
      reason: null,
      on_paper: false,
    },
  ],
  clock_readings: [],
  timing_flags: ["clock_went_back"],
  paper: false,
  paper_reason: null,
  void: null,
  paper_duplicate_of: null,
};

const BELLOS_LAPTOP: Handover = {
  capture_device: { id: 3, name: "Mrs Bello's laptop" },
  lecturer: { id: 4, name: "Mrs Amina Bello" },
  last_imported_at: null,
  class_sessions: [],
};

const AWAITED: Handover[] = [
  {
    capture_device: LAPTOP,
    lecturer: OKAFOR,
    last_imported_at: local(13, 11, 0),
    class_sessions: [
      {
        course: { code: "COM 112", title: "Programming" },
        opened_at: local(12, 9, 0),
        closed_at: local(12, 10, 30),
      },
    ],
  },
];

function centralPcAnswers(...answers: [number, unknown][]) {
  const fetchMock = vi.fn(async () => {
    const [status, body] = answers.shift() ?? [500, null];
    return new Response(JSON.stringify(body), { status });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("SessionFiles", () => {
  it("imports a Session File and shows its marks, with any timing flag", async () => {
    const fetchMock = centralPcAnswers(
      [200, [BELLOS_LAPTOP]],
      [201, { class_session: IMPORTED, already_imported: false }],
      [200, AWAITED],
    );
    render(SessionFiles, { onBack: vi.fn() });

    const file = new File(["{}"], "COM111-2027-01-11-0900.nkfisession");
    await fireEvent.change(screen.getByLabelText("Session File"), { target: { files: [file] } });
    await fireEvent.submit(screen.getByRole("button", { name: "Import Session File" }));

    expect(await screen.findByRole("heading", { name: "COM 111 Intro to Computing" })).toBeTruthy();
    expect(screen.getByRole("note").textContent).toMatch(/laptop's clock went back/);
    expect(screen.getByText("Ngozi Eze").closest("li")?.textContent).toMatch(
      /manual: Camera can't see her.*Present 09:05, manual/s,
    );
    expect(screen.getByText("Ibrahim Sani").closest("li")?.textContent).toMatch(/Absent/);
    const [path, init] = fetchMock.mock.calls[1] as unknown as [string, RequestInit];
    expect(path).toBe("/api/session-files");
    expect(init.body).toBe(file);
  });

  it("warns when the lecture's paper sheet was already typed in alone", async () => {
    const twice: ImportedClassSession = {
      ...IMPORTED,
      timing_flags: [],
      paper_duplicate_of: { id: 8, opened_at: local(11, 8, 50), closed_at: local(11, 10, 0) },
    };
    centralPcAnswers(
      [200, [BELLOS_LAPTOP]],
      [201, { class_session: twice, already_imported: false }],
      [200, [BELLOS_LAPTOP]],
    );
    render(SessionFiles, { onBack: vi.fn() });

    const file = new File(["{}"], "COM111-2027-01-11-0900.nkfisession");
    await fireEvent.change(screen.getByLabelText("Session File"), { target: { files: [file] } });
    await fireEvent.submit(screen.getByRole("button", { name: "Import Session File" }));

    await screen.findByRole("heading", { name: "COM 111 Intro to Computing" });
    expect(screen.getByRole("note").textContent?.replace(/\s+/g, " ")).toMatch(
      /^Paper Duplicate: its paper sheet was already typed in alone, as the Class Session of 11 Jan 2027, 08:50\. The lecture counts twice/,
    );
  });

  it("lists Class Sessions closed on laptops but not imported yet", async () => {
    centralPcAnswers([200, [...AWAITED, BELLOS_LAPTOP]]);
    render(SessionFiles, { onBack: vi.fn() });

    const line = (await screen.findByText(/COM 112/)).closest("li");
    expect(line?.textContent).toMatch(/Not handed over yet/);
    expect(line?.textContent).toMatch(/Closed 12 Jan 2027, 10:30/);
    expect(screen.getByText("Dr Okafor's laptop").closest("li")?.textContent).toMatch(
      /Last in 13 Jan 2027, 11:00/,
    );
    expect(screen.getByText("Mrs Bello's laptop").closest("li")?.textContent).toMatch(
      /Nothing handed over yet/,
    );
  });

  it("says when every Class Session heard of is imported", async () => {
    centralPcAnswers([200, [BELLOS_LAPTOP]]);
    render(SessionFiles, { onBack: vi.fn() });

    expect(
      await screen.findByText(/Every Class Session the laptops have told us about/),
    ).toBeTruthy();
  });
});
