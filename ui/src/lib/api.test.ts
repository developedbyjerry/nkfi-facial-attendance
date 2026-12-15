import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, hodToken, logIn, logOut, setInitialPin } from "./api";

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
});
