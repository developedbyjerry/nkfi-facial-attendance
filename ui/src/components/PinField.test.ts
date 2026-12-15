import { fireEvent, render, screen } from "@testing-library/svelte";
import { describe, expect, it } from "vitest";

import PinField from "./PinField.svelte";

describe("PinField", () => {
  it("keeps only the first four digits typed", async () => {
    render(PinField, { id: "pin", label: "HOD PIN" });
    const input = screen.getByLabelText<HTMLInputElement>("HOD PIN");

    await fireEvent.input(input, { target: { value: "4a8-219" } });

    expect(input.value).toBe("4821");
  });

  it("fills one box per digit and never shows the digits", async () => {
    const { container } = render(PinField, { id: "pin", label: "HOD PIN" });
    const input = screen.getByLabelText<HTMLInputElement>("HOD PIN");

    await fireEvent.input(input, { target: { value: "48" } });

    const filled = container.querySelectorAll(".pin-box.filled");
    expect(filled).toHaveLength(2);
    expect(container.textContent).not.toContain("4");
  });
});
