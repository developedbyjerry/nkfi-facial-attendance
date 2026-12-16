import { fireEvent, render, screen } from "@testing-library/svelte";
import { afterEach, describe, expect, it, vi } from "vitest";

import CaptureDevice from "./CaptureDevice.svelte";

/** An instant at a wall-clock time in this computer's time zone, as the screens show it. */
const local = (day: number, hour: number, minute: number) =>
  new Date(2027, 0, day, hour, minute).toISOString();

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

const PACK = {
  version: 1,
  built_at: "2027-01-11T08:00:00+00:00",
  loaded_at: "2027-01-11T09:00:00+00:00",
  courses: [
    { code: "COM 111", title: "Intro to Computing", semester: "2026/2027 First", students: 3 },
  ],
  students: 3,
  enrolled: 2,
};

afterEach(() => vi.unstubAllGlobals());

describe("CaptureDevice", () => {
  it("installs the Device Key from its file and Key Code, then shows the laptop", async () => {
    const fetchMock = centralPcAnswers(
      [200, null],
      [201, { device_name: "Dr Okafor's laptop" }],
      [200, OKAFORS_LAPTOP],
    );
    render(CaptureDevice, { onOpen: vi.fn() });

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
    render(CaptureDevice, { onOpen: vi.fn() });

    expect(await screen.findByText(/Pack 2, saved on the Central PC/)).toBeTruthy();
    expect(screen.getByText(/2 of 3 Students have enrolled faces/)).toBeTruthy();
    expect(screen.getByText("3 Students")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Load a newer Capture Pack" })).toBeTruthy();
  });

  it("opens a Class Session for one of the Lecturer's Courses with their Lecturer PIN", async () => {
    const com111 = { id: 7, code: "COM 111", title: "Intro to Computing" };
    const session = {
      id: 1,
      semester: { id: 3, name: "2026/2027 First" },
      course: com111,
      lecturer: { id: 1, name: "Dr Chinedu Okafor" },
      opened_at: "2027-01-11T08:00:00+00:00",
      closed_at: null,
      outside_timetable: false,
      present: 0,
      expected: 3,
      marks: [],
    };
    const fetchMock = centralPcAnswers(
      [200, { ...OKAFORS_LAPTOP, capture_pack: PACK }],
      [200, [offeredCourse(com111)]],
      [200, []], // no closed Class Sessions yet
      [201, session],
    );
    const onOpen = vi.fn();
    render(CaptureDevice, { onOpen });

    await fireEvent.change(await screen.findByLabelText("Course"), { target: { value: "0" } });
    await fireEvent.input(screen.getByLabelText("Your Lecturer PIN"), {
      target: { value: "5170" },
    });
    await fireEvent.submit(screen.getByRole("button", { name: "Open Class Session" }));

    await vi.waitFor(() => expect(onOpen).toHaveBeenCalledWith(session));
    const [path, init] = fetchMock.mock.calls[3] as unknown as [string, RequestInit];
    expect(path).toBe("/api/class-sessions");
    expect(JSON.parse(init.body as string)).toEqual({ semester_id: 3, course_id: 7, pin: "5170" });
  });

  it("says when no Course of the Lecturer's runs today", async () => {
    centralPcAnswers([200, { ...OKAFORS_LAPTOP, capture_pack: PACK }], [200, []]);
    render(CaptureDevice, { onOpen: vi.fn() });

    expect(await screen.findByText(/None of Dr Chinedu Okafor's Courses runs today/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Open Class Session" })).toBeNull();
  });

  it("says plainly when the loaded Capture Pack holds no Courses, and what to do", async () => {
    centralPcAnswers(
      [
        200,
        { ...OKAFORS_LAPTOP, capture_pack: { ...PACK, courses: [], students: 0, enrolled: 0 } },
      ],
      [200, []],
    );
    render(CaptureDevice, { onOpen: vi.fn() });

    expect(
      await screen.findByText(/This Capture Pack holds no Courses for Dr Chinedu Okafor/),
    ).toBeTruthy();
    expect(screen.getByText(/saves a new Capture Pack/)).toBeTruthy();
    expect(screen.queryByText(/runs today/)).toBeNull();
  });

  it("chooses the Course timetabled now, and marks it so", async () => {
    centralPcAnswers(
      [200, { ...OKAFORS_LAPTOP, capture_pack: PACK }],
      [200, [offeredCourse(COM_111), offeredCourse(COM_112, { timetabled_now: true })]],
    );
    render(CaptureDevice, { onOpen: vi.fn() });

    const course = (await screen.findByLabelText("Course")) as HTMLSelectElement;
    expect(course.selectedOptions[0].textContent).toMatch(/^COM 112 .*timetabled now/);
    expect(screen.queryByText(/make-up Class Session/)).toBeNull();
  });

  it("warns that a Course chosen outside its Lecture Slots opens as a make-up lecture", async () => {
    centralPcAnswers(
      [200, { ...OKAFORS_LAPTOP, capture_pack: PACK }],
      [200, [offeredCourse(COM_111, { timetabled_now: false, slots: true })]],
    );
    render(CaptureDevice, { onOpen: vi.fn() });

    expect(await screen.findByText(/make-up Class Session, outside the Timetable/)).toBeTruthy();
  });
});

const COM_111 = { id: 7, code: "COM 111", title: "Intro to Computing" };
const COM_112 = { id: 8, code: "COM 112", title: "Digital Electronics" };

function offeredCourse(
  course: { id: number; code: string; title: string },
  {
    timetabled_now = false,
    slots = timetabled_now,
  }: { timetabled_now?: boolean; slots?: boolean } = {},
) {
  return {
    semester: { id: 3, name: "2026/2027 First" },
    course,
    students: 3,
    lecture_slots: slots ? [{ day: "monday", starts_at: "08:00", ends_at: "10:00" }] : [],
    timetabled_now,
  };
}

describe("CaptureDevice's closed Class Sessions", () => {
  it("lists them and saves one as a Session File", async () => {
    const closed = {
      id: 4,
      course: { code: "COM 111", title: "Intro to Computing" },
      opened_at: local(11, 9, 0),
      closed_at: local(11, 10, 30),
      present: 2,
      expected: 3,
    };
    const fetchMock = centralPcAnswers([200, OKAFORS_LAPTOP], [200, [closed]], [200, {}]);
    vi.stubGlobal("URL", { createObjectURL: () => "blob:session", revokeObjectURL: vi.fn() });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    render(CaptureDevice, { onOpen: vi.fn() });

    const save = await screen.findByRole("button", {
      name: "Save the Session File of COM 111, 11 Jan 2027, 09:00",
    });
    expect(save.closest("li")?.textContent).toMatch(/2 of 3 Present/);
    await fireEvent.click(save);

    expect(await screen.findByText(/to a USB stick, or send it by WhatsApp Desktop/)).toBeTruthy();
    expect((fetchMock.mock.calls as unknown as [string][])[2][0]).toBe(
      "/api/class-sessions/4/session-file",
    );
    expect(click).toHaveBeenCalledOnce();
    click.mockRestore();
  });
});
