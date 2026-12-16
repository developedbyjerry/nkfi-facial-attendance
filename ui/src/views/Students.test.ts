import { fireEvent, render, screen, waitFor, within } from "@testing-library/svelte";
import { afterEach, describe, expect, it, vi } from "vitest";

import { notice } from "../lib/notice.svelte";
import Students from "./Students.svelte";

const CS = { code: "CS", name: "Computer Science" };
const student = (id: number, name: string, level = "ND I", left: unknown = null) => ({
  id,
  matric_number: `ND/CS/24/00${id}`,
  name,
  department: "CS",
  level,
  left,
});
const NGOZI = student(1, "Ngozi Eze");
const IBRAHIM = student(2, "Ibrahim Sani");
const TOLU = student(3, "Tolu Adeyemi", "ND II");

function centralPcAnswers(...answers: [number, unknown][]) {
  const fetchMock = vi.fn(async () => {
    const [status, body] = answers.shift() ?? [500, null];
    return new Response(JSON.stringify(body), { status });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

const sent = (fetchMock: ReturnType<typeof centralPcAnswers>, call: number) => {
  const [path, init] = fetchMock.mock.calls[call] as unknown as [string, RequestInit];
  return { path, method: init.method, body: JSON.parse((init.body as string) ?? "null") };
};

const show = () => render(Students, { department: CS, onEnroll: vi.fn(), onBack: vi.fn() });

afterEach(() => vi.unstubAllGlobals());

describe("Students", () => {
  it("promotes the ticked ND I Students and leaves the unticked ones in ND I", async () => {
    const fetchMock = centralPcAnswers(
      [200, [NGOZI, IBRAHIM, TOLU]],
      [200, []],
      [200, { promoted: 1 }],
      [200, [{ ...NGOZI, level: "ND II" }, IBRAHIM, TOLU]],
      [200, []],
    );
    show();

    const checklist = await screen.findByRole("group", { name: "ND I Students to promote" });
    expect(within(checklist).queryByLabelText(/Tolu Adeyemi/)).toBeNull();
    await fireEvent.click(within(checklist).getByLabelText(/Ibrahim Sani/));
    await fireEvent.click(screen.getByRole("button", { name: "Promote 1 Student to ND II" }));

    expect(sent(fetchMock, 2)).toEqual({
      path: "/api/promotions",
      method: "POST",
      body: { student_ids: [1] },
    });
    await waitFor(() => expect(notice.text).toBe("1 Student promoted to ND II."));
  });

  it("marks a Student as left once the HOD says why", async () => {
    const left = { reason: "graduated", left_at: "2027-01-11T08:00:00+00:00" };
    const fetchMock = centralPcAnswers(
      [200, [NGOZI, TOLU]],
      [200, []],
      [200, { ...TOLU, left }],
      [200, [NGOZI, { ...TOLU, left }]],
      [200, []],
    );
    show();

    await fireEvent.click(await screen.findByRole("button", { name: "Mark Tolu Adeyemi as left" }));
    await fireEvent.change(screen.getByLabelText("Why they left"), {
      target: { value: "graduated" },
    });
    await fireEvent.click(
      screen.getByRole("button", { name: "Mark as left and delete face data" }),
    );

    expect(sent(fetchMock, 2)).toEqual({
      path: "/api/students/3/departure",
      method: "PUT",
      body: { reason: "graduated" },
    });
    const gone = await screen.findByRole("list", { name: "Students who have left NKFI" });
    expect(within(gone).getByText(/Graduated on 11 Jan 2027/)).toBeTruthy();
  });
});
