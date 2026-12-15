import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  createCourse,
  createSemester,
  enrollFace,
  hodToken,
  loadCapturePack,
  logIn,
  logOut,
  lookAlikeOf,
  setInitialPin,
} from "./api";

function respond(status: number, body?: unknown) {
  return vi.fn(
    async () => new Response(body === undefined ? null : JSON.stringify(body), { status }),
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

describe("api", () => {
  it("shows the Central PC's own explanation when it refuses", async () => {
    vi.stubGlobal("fetch", respond(409, { detail: "This Department already has an HOD PIN." }));

    await expect(setInitialPin("CS", "4821")).rejects.toThrow("already has an HOD PIN");
  });

  it("turns a validation error into a plain PIN message", async () => {
    vi.stubGlobal("fetch", respond(422, { detail: [{ loc: ["body", "pin"] }] }));

    const error = await setInitialPin("CS", "48").catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).message).toBe("A PIN is exactly 4 digits. Check it and try again.");
  });

  it("shows the Central PC's own reason for a refused form", async () => {
    vi.stubGlobal(
      "fetch",
      respond(422, {
        detail: [{ loc: ["body"], msg: "Value error, A Semester must end after it starts" }],
      }),
    );

    await expect(
      createSemester({ name: "First", starts_on: "2026-10-05", ends_on: "2026-10-01" }),
    ).rejects.toThrow(/^A Semester must end after it starts$/);
  });

  it("explains how a course code should look", async () => {
    vi.stubGlobal(
      "fetch",
      respond(422, { detail: [{ loc: ["body", "code"], msg: "String should match pattern" }] }),
    );

    await expect(createCourse({ code: "111", title: "Intro", level: "ND I" })).rejects.toThrow(
      "A course code looks like COM 111",
    );
  });

  it("keeps the login token for this tab and sends it with later requests", async () => {
    vi.stubGlobal("fetch", respond(200, { token: "t-123", department: "CS" }));
    await logIn("CS", "4821");
    expect(hodToken.get()).toBe("t-123");

    const fetchMock = respond(204);
    vi.stubGlobal("fetch", fetchMock);
    await logOut();

    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer t-123");
    expect(hodToken.get()).toBeNull();
  });

  it("keeps the look-alike Student when Face Enrollment stops on one", async () => {
    const lookAlike = {
      id: 7,
      name: "Ngozi Eze",
      matric_number: "ND/CS/24/001",
      department: "CS",
      photo: "bmdvemk=",
    };
    vi.stubGlobal(
      "fetch",
      respond(409, {
        detail: { message: "This face looks like Ngozi Eze.", look_alike: lookAlike },
      }),
    );

    const error = await enrollFace(8, {
      id_card_checked: true,
      consent_given: true,
      snapshots: ["a", "b", "c"],
      different_from: [],
    }).catch((e: unknown) => e);

    expect((error as ApiError).message).toBe("This face looks like Ngozi Eze.");
    expect(lookAlikeOf(error)).toEqual(lookAlike);
    expect(lookAlikeOf(new Error("other"))).toBeNull();
  });

  it("sends a Capture Pack file as it is, not as JSON", async () => {
    const fetchMock = respond(200, { version: 2 });
    vi.stubGlobal("fetch", fetchMock);
    const pack = new Blob([new Uint8Array([1, 2, 3])]);

    await loadCapturePack(pack);

    const [path, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(path).toBe("/api/capture-pack");
    expect(init.method).toBe("PUT");
    expect((init.headers as Record<string, string>)["Content-Type"]).toBe(
      "application/octet-stream",
    );
    expect(init.body).toBe(pack);
  });
});
