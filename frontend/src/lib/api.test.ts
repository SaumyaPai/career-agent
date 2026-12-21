import { afterEach, describe, expect, it, vi } from "vitest";
import { apiBaseUrl, fetchHealth } from "./api";

const ok = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("apiBaseUrl", () => {
  afterEach(() => vi.unstubAllEnvs());

  it("strips trailing slashes", () => {
    vi.stubEnv("NEXT_PUBLIC_API_URL", "https://api.example.com//");
    expect(apiBaseUrl()).toBe("https://api.example.com");
  });

  it("falls back to localhost", () => {
    vi.stubEnv("NEXT_PUBLIC_API_URL", undefined as unknown as string);
    expect(apiBaseUrl()).toBe("http://localhost:8000");
  });
});

describe("fetchHealth", () => {
  it("returns the health body on success", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(ok({ status: "ok", version: "0.1.0", env: "test" }));
    await expect(fetchHealth("https://api.example.com")).resolves.toEqual({
      status: "ok",
      version: "0.1.0",
      env: "test",
    });
    expect(spy).toHaveBeenCalledWith("https://api.example.com/health", expect.anything());
  });

  it("throws on a non-200 status", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(ok({}, 503));
    await expect(fetchHealth("x")).rejects.toThrow("Backend returned 503");
  });

  it("throws on an unexpected body", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(ok({ status: "down" }));
    await expect(fetchHealth("x")).rejects.toThrow("Unexpected response");
  });
});
