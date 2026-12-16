import { fireEvent, render, screen, waitFor } from "@testing-library/svelte";
import { afterEach, describe, expect, it, vi } from "vitest";

import { getClassSessionSheet } from "../lib/api";
import { notice } from "../lib/notice.svelte";
import SheetDownloads from "./SheetDownloads.svelte";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("SheetDownloads", () => {
  it("saves the sheet and tells the HOD its Verification Code", async () => {
    const fetchMock = vi.fn(
      async () =>
        new Response("%PDF", {
          headers: {
            "Content-Disposition":
              "attachment; filename=\"COM 111 2027-01-11 0900 attendance.pdf\"; filename*=UTF-8''COM%20111%202027-01-11%200900%20attendance.pdf",
            "X-Verification-Code": "BH29P-ERWXS",
          },
        }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    vi.stubGlobal("URL", { createObjectURL: () => "blob:sheet", revokeObjectURL: vi.fn() });
    render(SheetDownloads, { download: (format) => getClassSessionSheet(5, format) });

    await fireEvent.click(screen.getByRole("button", { name: "Download PDF sheet" }));

    await waitFor(() => expect(notice.text).toMatch(/Its Verification Code is BH29P-ERWXS/));
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/held-class-sessions/5/sheet.pdf",
      expect.anything(),
    );
    const link = click.mock.contexts[0] as HTMLAnchorElement;
    expect(link.download).toBe("COM 111 2027-01-11 0900 attendance.pdf");
  });

  it("offers the sheet in Excel too", () => {
    render(SheetDownloads, { download: vi.fn() });

    expect(screen.getByRole("button", { name: "Download Excel sheet" })).toBeTruthy();
  });
});
