import { render, screen, within } from "@testing-library/svelte";
import { afterEach, describe, expect, it, vi } from "vitest";

import AttendanceSummary from "./AttendanceSummary.svelte";

const SEMESTER = { id: 1, name: "2026/2027 First", starts_on: "2026-10-05", ends_on: "2027-02-26" };

/** An instant at a wall-clock time in this computer's time zone, as the screens show it. */
const local = (day: number, hour: number, minute: number) =>
  new Date(2027, 0, day, hour, minute).toISOString();

const student = (id: number, matric: string, name: string, department = "CS") => ({
  id,
  matric_number: matric,
  name,
  department,
});

const SUMMARY = {
  semester: { id: 1, name: "2026/2027 First" },
  taught_by_others: [] as unknown[],
  courses: [
    {
      course: { id: 3, code: "COM 111", title: "Introduction to Computing" },
      class_sessions: 4,
      flagged_class_sessions: [
        { id: 9, opened_at: local(12, 8, 0), timing_flags: ["clock_went_back"] },
      ],
      students: [
        {
          student: student(1, "ND/CS/24/001", "Ngozi Eze"),
          registered_at: local(5, 9, 0),
          class_sessions: 4,
          present: 3,
          attendance_rate: 0.75,
          exam_eligible: true,
          manual_marks: [{ opened_at: local(11, 8, 0), reason: "Camera can't see her" }],
        },
        {
          student: student(2, "ND/EE/24/010", "Ibrahim Sani", "EE"),
          registered_at: local(5, 9, 0),
          class_sessions: 4,
          present: 1,
          attendance_rate: 0.25,
          exam_eligible: false,
          manual_marks: [],
        },
      ],
    },
    {
      course: { id: 4, code: "COM 112", title: "Logic" },
      class_sessions: 0,
      flagged_class_sessions: [],
      students: [],
    },
  ],
};

function centralPcAnswers(...answers: [number, unknown][]) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      const [status, body] = answers.shift() ?? [500, null];
      return new Response(JSON.stringify(body), { status });
    }),
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("AttendanceSummary", () => {
  it("shows each Student's Attendance Rate and flags those without Exam Eligibility", async () => {
    centralPcAnswers([200, SUMMARY]);
    render(AttendanceSummary, { semester: SEMESTER, onFix: vi.fn(), onBack: vi.fn() });

    const ngozi = (await screen.findByText("Ngozi Eze")).closest("li") as HTMLElement;
    expect(within(ngozi).getByText("3 of 4, 75%")).toBeTruthy();
    expect(within(ngozi).getByText("Eligible")).toBeTruthy();

    const ibrahim = screen.getByText("Ibrahim Sani").closest("li") as HTMLElement;
    expect(within(ibrahim).getByText("1 of 4, 25%")).toBeTruthy();
    expect(within(ibrahim).getByText("Not eligible")).toBeTruthy();
    expect(screen.getByText("1 of 2 Students not eligible.", { exact: false })).toBeTruthy();
  });

  it("shows Manual Marks with their reasons, and Class Sessions with Timing Flags", async () => {
    centralPcAnswers([200, SUMMARY]);
    render(AttendanceSummary, { semester: SEMESTER, onFix: vi.fn(), onBack: vi.fn() });

    const ngozi = (await screen.findByText("Ngozi Eze")).closest("li") as HTMLElement;
    expect(
      within(ngozi).getByText(/Manual Mark 11 Jan 2027, 08:00: Camera can't see her/),
    ).toBeTruthy();
    const flag = screen.getByRole("note");
    expect(flag.textContent).toContain("12 Jan 2027, 08:00");
    expect(flag.textContent).toContain("the laptop's clock went back");
  });

  it("shows a Class Session counted twice because its paper sheet was typed in alone", async () => {
    const [com111, com112] = SUMMARY.courses;
    centralPcAnswers([
      200,
      {
        ...SUMMARY,
        courses: [
          {
            ...com111,
            flagged_class_sessions: [],
            paper_duplicates: [
              {
                id: 12,
                opened_at: local(13, 9, 0),
                paper_class_session: { id: 11, opened_at: local(13, 8, 50) },
              },
            ],
          },
          com112,
        ],
      },
    ]);
    render(AttendanceSummary, { semester: SEMESTER, onFix: vi.fn(), onBack: vi.fn() });

    const note = await screen.findByRole("note");
    expect(note.textContent?.replace(/\s+/g, " ")).toMatch(
      /Paper Duplicate, the Class Session of 13 Jan 2027, 09:00: its paper sheet was also typed in alone, as the Class Session of 13 Jan 2027, 08:50\. The lecture counts twice until you void one of them\./,
    );
  });

  it("says when a Course has no Students registered", async () => {
    centralPcAnswers([200, SUMMARY]);
    render(AttendanceSummary, { semester: SEMESTER, onFix: vi.fn(), onBack: vi.fn() });

    expect(await screen.findByText("No Students registered on COM 112.")).toBeTruthy();
    expect(screen.getByText("0 Class Sessions on record.")).toBeTruthy();
  });

  it("shows the Department's own Students on Courses other Departments teach them", async () => {
    centralPcAnswers([
      200,
      {
        ...SUMMARY,
        taught_by_others: [
          {
            department: { code: "GNS", name: "General Studies" },
            semester: { id: 7, name: "GNS First" },
            course: { id: 8, code: "GNS 101", title: "Use of English I" },
            class_sessions: 2,
            flagged_class_sessions: [],
            students: [
              {
                student: student(1, "ND/CS/24/001", "Ngozi Eze"),
                registered_at: local(5, 9, 0),
                class_sessions: 2,
                present: 1,
                attendance_rate: 0.5,
                exam_eligible: false,
                manual_marks: [],
              },
            ],
          },
        ],
      },
    ]);
    render(AttendanceSummary, { semester: SEMESTER, onFix: vi.fn(), onBack: vi.fn() });

    const other = await screen.findByRole("region", { name: "GNS 101 Use of English I" });
    expect(within(other).getByText(/Taught by General Studies in GNS First/)).toBeTruthy();
    const ngozi = within(other).getByText("Ngozi Eze").closest("li") as HTMLElement;
    expect(within(ngozi).getByText("1 of 2, 50%")).toBeTruthy();
    expect(within(ngozi).getByText("Not eligible")).toBeTruthy();
  });
});
