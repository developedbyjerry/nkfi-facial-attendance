import { fireEvent, render, screen, waitFor, within } from "@testing-library/svelte";
import { afterEach, describe, expect, it, vi } from "vitest";

import { notice } from "../lib/notice.svelte";
import Timetable from "./Timetable.svelte";

const SEMESTER = { id: 3, name: "2026/2027 First", starts_on: "2026-10-05", ends_on: "2027-02-26" };
const OKAFOR = { id: 1, name: "Dr Chinedu Okafor" };
const COM_111 = { id: 7, code: "COM 111", title: "Intro to Computing" };
const COM_112 = { id: 8, code: "COM 112", title: "Digital Electronics" };
const running = [COM_111, COM_112].map((c) => ({
  ...c,
  department: "CS",
  level: "ND I",
  taught_to: ["CS"],
  lecturer: OKAFOR,
  registered: 3,
}));
const MONDAY_COM_111 = {
  id: 21,
  course: COM_111,
  lecturer: OKAFOR,
  day: "monday",
  starts_at: "08:00",
  ends_at: "10:00",
};

function centralPcAnswers(...answers: [number, unknown][]) {
  const fetchMock = vi.fn(async () => {
    const [status, body] = answers.shift() ?? [500, null];
    return new Response(status === 204 ? null : JSON.stringify(body), { status });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("Timetable", () => {
  it("shows each Lecture Slot in its day's column of the week", async () => {
    centralPcAnswers([200, { lecture_slots: [MONDAY_COM_111] }], [200, running]);
    render(Timetable, { semester: SEMESTER, onBack: vi.fn() });

    const slot = await screen.findByRole("button", { name: /COM 111, Monday, 08:00 to 10:00/ });
    const week = screen.getByRole("group", { name: "Timetable for 2026/2027 First" });
    const monday = within(week).getByText("Monday");
    expect(monday).toBeTruthy();
    expect(within(slot).getByText("Dr Chinedu Okafor")).toBeTruthy();
  });

  it("adds a Lecture Slot for a Course the Semester runs", async () => {
    const added = { ...MONDAY_COM_111, id: 22, course: COM_112, day: "tuesday" };
    const fetchMock = centralPcAnswers(
      [200, { lecture_slots: [] }],
      [200, running],
      [201, added],
      [200, { lecture_slots: [added] }],
      [200, running],
    );
    render(Timetable, { semester: SEMESTER, onBack: vi.fn() });

    await fireEvent.change(await screen.findByLabelText("Course"), { target: { value: "8" } });
    await fireEvent.change(screen.getByLabelText("Day"), { target: { value: "tuesday" } });
    await fireEvent.input(screen.getByLabelText("Starts"), { target: { value: "08:00" } });
    await fireEvent.input(screen.getByLabelText("Ends"), { target: { value: "10:00" } });
    await fireEvent.click(screen.getByRole("button", { name: "Add to the Timetable" }));

    const [path, init] = fetchMock.mock.calls[2] as unknown as [string, RequestInit];
    expect(path).toBe("/api/semesters/3/courses/8/lecture-slots");
    expect(JSON.parse(init.body as string)).toEqual({
      day: "tuesday",
      starts_at: "08:00",
      ends_at: "10:00",
    });
    await waitFor(() =>
      expect(notice.text).toMatch(/COM 112 is timetabled on Tuesday, 08:00 to 10:00/),
    );
  });

  it("moves a Lecture Slot chosen in the grid", async () => {
    const moved = { ...MONDAY_COM_111, day: "wednesday" };
    const fetchMock = centralPcAnswers(
      [200, { lecture_slots: [MONDAY_COM_111] }],
      [200, running],
      [200, moved],
      [200, { lecture_slots: [moved] }],
      [200, running],
    );
    render(Timetable, { semester: SEMESTER, onBack: vi.fn() });

    await fireEvent.click(await screen.findByRole("button", { name: /COM 111, Monday/ }));
    await fireEvent.change(screen.getByLabelText("Day"), { target: { value: "wednesday" } });
    await fireEvent.click(screen.getByRole("button", { name: "Save changes" }));

    const [path, init] = fetchMock.mock.calls[2] as unknown as [string, RequestInit];
    expect([path, init.method]).toEqual(["/api/semesters/3/lecture-slots/21", "PUT"]);
  });

  it("removes a Lecture Slot chosen in the grid", async () => {
    const fetchMock = centralPcAnswers(
      [200, { lecture_slots: [MONDAY_COM_111] }],
      [200, running],
      [204, null],
      [200, { lecture_slots: [] }],
      [200, running],
    );
    render(Timetable, { semester: SEMESTER, onBack: vi.fn() });

    await fireEvent.click(await screen.findByRole("button", { name: /COM 111, Monday/ }));
    await fireEvent.click(screen.getByRole("button", { name: "Remove from the Timetable" }));

    const [path, init] = fetchMock.mock.calls[2] as unknown as [string, RequestInit];
    expect([path, init.method]).toEqual(["/api/semesters/3/lecture-slots/21", "DELETE"]);
  });

  it("says plainly when a Lecturer would be in two places at once", async () => {
    centralPcAnswers(
      [200, { lecture_slots: [MONDAY_COM_111] }],
      [200, running],
      [409, { detail: "Dr Chinedu Okafor already teaches COM 111 on Monday from 08:00 to 10:00." }],
    );
    render(Timetable, { semester: SEMESTER, onBack: vi.fn() });

    await fireEvent.change(await screen.findByLabelText("Course"), { target: { value: "8" } });
    await fireEvent.input(screen.getByLabelText("Starts"), { target: { value: "09:00" } });
    await fireEvent.input(screen.getByLabelText("Ends"), { target: { value: "10:00" } });
    await fireEvent.click(screen.getByRole("button", { name: "Add to the Timetable" }));

    await waitFor(() => expect(notice.text).toMatch(/already teaches COM 111 on Monday/));
    expect(notice.kind).toBe("error");
  });
});
