import { fireEvent, render, screen } from "@testing-library/svelte";
import { afterEach, describe, expect, it, vi } from "vitest";

import CaptureDevice from "./CaptureDevice.svelte";

const OKAFORS_LAPTOP = {
  device_name: "Dr Okafor's laptop",
  lecturer: { id: 1, name: "Dr Chinedu Okafor" },
  department: "CS",
  capture_pack: null,
};

/** Answers each request in turn, recording what the screen sent. */
function centralPcAnswers(...answers: [number, unknown][]) {
  const fetchMock = vi.fn(async () => {
    const [status, body] = answers.shift() ?? [500, null];
    return new Response(JSON.stringify(body), { status });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("CaptureDevice", () => {
  it("installs the Device Key from its file and Key Code, then shows the laptop", async () => {
    const fetchMock = centralPcAnswers(
      [200, null],
      [201, { device_name: "Dr Okafor's laptop" }],
      [200, OKAFORS_LAPTOP],
    );
    render(CaptureDevice);

    const keyFile = new File(["NKFI"], "Dr Okafor's laptop - Device Key.nkfikey");
    await fireEvent.change(await screen.findByLabelText("Device Key File"), {
      target: { files: [keyFile] },
    });
    await fireEvent.input(screen.getByLabelText("Key Code"), { target: { value: "abcd-2345" } });
    await fireEvent.submit(screen.getByRole("button", { name: "Install Device Key" }));

    expect(await screen.findByRole("heading", { name: "Dr Okafor's laptop" })).toBeTruthy();
    expect(screen.getByText(/No Capture Pack yet/)).toBeTruthy();
    const [, init] = fetchMock.mock.calls[1] as unknown as [string, RequestInit];
    expect(JSON.parse(init.body as string)).toEqual({ key_file: "TktGSQ==", code: "abcd-2345" });
  });

  it("lists the loaded Capture Pack's Courses", async () => {
    centralPcAnswers([
      200,
      {
        ...OKAFORS_LAPTOP,
        capture_pack: {
          version: 2,
          built_at: "2027-01-11T08:00:00+00:00",
          loaded_at: "2027-01-11T09:00:00+00:00",
          courses: [
            {
              code: "COM 111",
              title: "Intro to Computing",
              semester: "2026/2027 First",
              students: 3,
            },
          ],
          students: 3,
          enrolled: 2,
        },
      },
    ]);
    render(CaptureDevice);

    expect(await screen.findByText(/Pack 2, saved on the Central PC/)).toBeTruthy();
    expect(screen.getByText(/2 of 3 Students have enrolled faces/)).toBeTruthy();
    expect(screen.getByText("3 Students")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Load a newer Capture Pack" })).toBeTruthy();
  });
});
