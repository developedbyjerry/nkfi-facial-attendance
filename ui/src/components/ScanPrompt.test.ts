import { render, screen } from "@testing-library/svelte";
import { describe, expect, it } from "vitest";

import ScanPrompt from "./ScanPrompt.svelte";

describe("ScanPrompt", () => {
  it("prompts the Liveness Check's step and shows how far along it is", () => {
    render(ScanPrompt, {
      notice: { text: "Now turn your head to one side.", tone: "info", step: 2 },
      waiting: "Waiting for the first Student.",
    });

    expect(screen.getByRole("status").textContent).toMatch("Now turn your head to one side.");
    const progress = screen.getByRole("progressbar", { name: "Liveness Check" });
    expect(progress.getAttribute("aria-valuenow")).toBe("2");
    expect(progress.getAttribute("aria-valuemax")).toBe("3");
    expect(screen.getByText("Step 2 of 3")).toBeTruthy();
  });

  it("shows no progress for a result that isn't a Liveness Check step", () => {
    render(ScanPrompt, {
      notice: { text: "Ngozi Eze, ND/CS/24/001: marked Present", tone: "present" },
      waiting: "Waiting for the first Student.",
    });

    expect(screen.getByRole("status").textContent).toMatch("marked Present");
    expect(screen.queryByRole("progressbar")).toBeNull();
  });

  it("says who it's waiting for before anyone steps up", () => {
    render(ScanPrompt, { notice: null, waiting: "Waiting for the first Student." });

    expect(screen.getByRole("status").textContent).toMatch("Waiting for the first Student.");
  });
});
