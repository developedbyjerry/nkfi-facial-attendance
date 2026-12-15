import { describe, expect, it } from "vitest";

import { fileFor, fromBase64, toBase64 } from "./devices";

describe("Capture Device files", () => {
  it("names each file after the laptop, without characters Windows refuses", () => {
    expect(fileFor("Dr Okafor's laptop", "key")).toBe("Dr Okafor's laptop - Device Key.nkfikey");
    expect(fileFor('HP 14"/ENG: 2', "pack")).toBe("HP 14 ENG 2 - Capture Pack.nkfipack");
  });

  it("carries file bytes through base64 unchanged", () => {
    const bytes = new Uint8Array([0, 1, 127, 128, 255, 10]);
    expect(fromBase64(toBase64(bytes))).toEqual(bytes);
    expect(toBase64(new TextEncoder().encode("NKFI"))).toBe("TktGSQ==");
  });
});
