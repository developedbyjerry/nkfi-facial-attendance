import { fireEvent, render, screen, waitFor } from "@testing-library/svelte";
import { afterEach, describe, expect, it, vi } from "vitest";

import { notice } from "../lib/notice.svelte";
import VerificationCodes from "./VerificationCodes.svelte";

const CHECKED = {
  verification_code: "BH29P-ERWXS",
  kind: "class_session",
  exported_at: new Date(2027, 0, 11, 11, 0).toISOString(),
  matches: true,
  sheet: {
    title: "Class Session attendance",
    details: [
      ["Course", "COM 111: Introduction to Computing"],
      ["Lecturer", "Dr Chinedu Okafor"],
    ],
    tables: [
      {
        heading: "Attendance Marks",
        columns: ["Matric Number", "Name", "Status", "How marked", "Corrections"],
        rows: [
          ["ND/CS/24/001", "Ngozi Eze", "Present", "Recognised", ""],
          ["ND/CS/24/002", "Ibrahim Sani", "Absent", "", ""],
        ],
      },
    ],
  },
};

function centralPcAnswers(status: number, body: unknown) {
  const fetchMock = vi.fn(async () => new Response(JSON.stringify(body), { status }));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

async function check(code: string): Promise<void> {
  await fireEvent.input(screen.getByLabelText("Verification Code"), { target: { value: code } });
  await fireEvent.click(screen.getByRole("button", { name: "Check code" }));
}

afterEach(() => vi.unstubAllGlobals());

describe("VerificationCodes", () => {
  it("confirms a sheet that matches the record and shows what the record says", async () => {
    const fetchMock = centralPcAnswers(200, CHECKED);
    render(VerificationCodes, { onBack: vi.fn() });

    await check(" bh29p-erwxs ");

    expect(await screen.findByText(/BH29P-ERWXS matches the record/)).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledWith("/api/attendance-sheets/bh29p-erwxs", expect.anything());
    expect(screen.getByText("Dr Chinedu Okafor")).toBeTruthy();
    expect(screen.getByRole("cell", { name: "Ibrahim Sani" })).toBeTruthy();
    expect(screen.getByText(/Compare it line by line/)).toBeTruthy();
  });

  it("reports a mismatch once the record has changed since the sheet was exported", async () => {
    centralPcAnswers(200, { ...CHECKED, matches: false });
    render(VerificationCodes, { onBack: vi.fn() });

    await check("BH29P-ERWXS");

    expect(await screen.findByText(/doesn't match the record/)).toBeTruthy();
    expect(screen.queryByText(/BH29P-ERWXS matches the record/)).toBeNull();
  });

  it("says a Semester summary stops matching once more Class Sessions are held", async () => {
    centralPcAnswers(200, { ...CHECKED, kind: "semester_summary", matches: false });
    render(VerificationCodes, { onBack: vi.fn() });

    await check("BH29P-ERWXS");

    expect(await screen.findByText(/more Class Sessions held since/)).toBeTruthy();
  });

  it("says when no sheet was exported with the code", async () => {
    centralPcAnswers(404, {
      detail: "No Attendance Sheet of your Department was exported with that Verification Code.",
    });
    render(VerificationCodes, { onBack: vi.fn() });

    await check("ABCDE-12345");

    await waitFor(() => expect(notice.text).toMatch(/No Attendance Sheet of your Department/));
    expect(notice.kind).toBe("error");
  });
});
