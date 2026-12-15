import { fireEvent, render, screen, waitFor } from "@testing-library/svelte";
import { afterEach, describe, expect, it, vi } from "vitest";

import { notice } from "../lib/notice.svelte";
import Courses from "./Courses.svelte";

const CS = { code: "CS", name: "Computer Science" };
const DEPARTMENTS = [
  { ...CS, has_pin: true },
  { code: "EE", name: "Electrical/Electronic", has_pin: true },
  { code: "WF", name: "Welding/Fabrication", has_pin: true },
  { code: "AUT", name: "Automobile", has_pin: true },
  { code: "GNS", name: "General Studies", has_pin: true },
];
const ICT_101 = {
  id: 4,
  department: "CS",
  code: "ICT 101",
  title: "Introduction to Computing",
  level: "ND I",
  taught_to: ["CS"],
};

function centralPcAnswers(...answers: [number, unknown][]) {
  const fetchMock = vi.fn(async () => {
    const [status, body] = answers.shift() ?? [500, null];
    return new Response(JSON.stringify(body), { status });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("Courses", () => {
  it("adds a Course taught to another Department's Students", async () => {
    const fetchMock = centralPcAnswers(
      [200, []],
      [200, DEPARTMENTS],
      [201, { ...ICT_101, taught_to: ["WF"] }],
      [200, [{ ...ICT_101, taught_to: ["WF"] }]],
      [200, DEPARTMENTS],
    );
    render(Courses, { department: CS, onBack: vi.fn() });

    await fireEvent.input(screen.getByLabelText("Course code"), { target: { value: "ICT 101" } });
    await fireEvent.input(screen.getByLabelText("Title"), { target: { value: "Intro" } });
    await fireEvent.click(await screen.findByLabelText("Computer Science"));
    await fireEvent.click(screen.getByLabelText("Welding/Fabrication"));
    await fireEvent.click(screen.getByRole("button", { name: "Add Course" }));

    const [, init] = fetchMock.mock.calls[2] as unknown as [string, RequestInit];
    expect(JSON.parse(init.body as string).taught_to).toEqual(["WF"]);
    expect(await screen.findByText(/for Welding\/Fabrication/)).toBeTruthy();
  });

  it("changes who a Course is taught to", async () => {
    const fetchMock = centralPcAnswers(
      [200, [ICT_101]],
      [200, DEPARTMENTS],
      [200, { ...ICT_101, taught_to: ["CS", "WF"] }],
      [200, [{ ...ICT_101, taught_to: ["CS", "WF"] }]],
      [200, DEPARTMENTS],
    );
    render(Courses, { department: CS, onBack: vi.fn() });

    await fireEvent.click(
      await screen.findByRole("button", { name: "Change who ICT 101 is taught to" }),
    );
    await fireEvent.click(
      screen.getByLabelText("Welding/Fabrication", { selector: "#taught-4-WF" }),
    );
    await fireEvent.click(screen.getByRole("button", { name: "Save who ICT 101 is taught to" }));

    const [path, init] = fetchMock.mock.calls[2] as unknown as [string, RequestInit];
    expect([path, init.method]).toEqual(["/api/courses/4/taught-to", "PUT"]);
    expect(JSON.parse(init.body as string)).toEqual({ taught_to: ["CS", "WF"] });
    await waitFor(() =>
      expect(notice.text).toBe(
        "ICT 101 is now taught to Computer Science and Welding/Fabrication Students.",
      ),
    );
  });
});
