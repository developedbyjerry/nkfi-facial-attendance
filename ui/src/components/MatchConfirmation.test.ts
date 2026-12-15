import { fireEvent, render, screen } from "@testing-library/svelte";
import { describe, expect, it, vi } from "vitest";

import MatchConfirmation from "./MatchConfirmation.svelte";

const NGOZI = {
  id: 1,
  matric_number: "ND/CS/24/001",
  name: "Ngozi Eze",
  photo: "/api/class-sessions/4/students/1/enrollment-photo",
};
const IBRAHIM = {
  id: 2,
  matric_number: "ND/CS/24/002",
  name: "Ibrahim Sani",
  photo: "/api/class-sessions/4/students/2/enrollment-photo",
};

describe("MatchConfirmation", () => {
  it("shows the enrolled photo of a borderline match and asks the Lecturer", async () => {
    const onChoose = vi.fn();
    render(MatchConfirmation, { candidates: [NGOZI], busy: false, onChoose, onNone: vi.fn() });

    expect(screen.getByRole("heading", { name: "Is this Ngozi Eze?" })).toBeTruthy();
    const photo = screen.getByRole("img", { name: "Enrollment Photo of Ngozi Eze" });
    expect(photo.getAttribute("src")).toBe(NGOZI.photo);
    await fireEvent.click(screen.getByRole("button", { name: "Yes, this is Ngozi Eze" }));

    expect(onChoose).toHaveBeenCalledWith(NGOZI);
  });

  it("shows both Students of an ambiguous match for the Lecturer to choose", async () => {
    const onChoose = vi.fn();
    render(MatchConfirmation, {
      candidates: [NGOZI, IBRAHIM],
      busy: false,
      onChoose,
      onNone: vi.fn(),
    });

    expect(screen.getByRole("heading", { name: "Which Student is this?" })).toBeTruthy();
    expect(screen.getAllByRole("img")).toHaveLength(2);
    await fireEvent.click(screen.getByRole("button", { name: "Yes, this is Ibrahim Sani" }));

    expect(onChoose).toHaveBeenCalledWith(IBRAHIM);
  });

  it("lets the Lecturer say it is none of them", async () => {
    const onNone = vi.fn();
    render(MatchConfirmation, { candidates: [NGOZI], busy: false, onChoose: vi.fn(), onNone });

    await fireEvent.click(screen.getByRole("button", { name: "No, not Ngozi Eze" }));

    expect(onNone).toHaveBeenCalled();
  });

  it("disables every choice while one is being saved", () => {
    render(MatchConfirmation, {
      candidates: [NGOZI, IBRAHIM],
      busy: true,
      onChoose: vi.fn(),
      onNone: vi.fn(),
    });

    for (const button of screen.getAllByRole("button")) {
      expect((button as HTMLButtonElement).disabled).toBe(true);
    }
  });
});
