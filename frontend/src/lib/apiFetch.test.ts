import { describe, expect, it, vi } from "vitest";
import { jsonResponse } from "@/test/fakeSupabase";
import { ApiError, apiFetch, errorMessage } from "./api";

const BASE = "https://api.test";

describe("apiFetch (T1.6: sends the login token)", () => {
  it("sends the login token and JSON body", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse({ id: 1 }));
    const out = await apiFetch<{ id: number }>("/me/tracks", "tok", {
      baseUrl: BASE,
      json: { preset_slug: "ai-pm" },
    });
    expect(out).toEqual({ id: 1 });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`${BASE}/me/tracks`);
    expect(init?.method).toBe("POST");
    const headers = init?.headers as Record<string, string>;
    expect(headers.Authorization).toBe("Bearer tok");
    expect(headers["Content-Type"]).toBe("application/json");
    expect(init?.body).toBe('{"preset_slug":"ai-pm"}');
  });

  it("uploads forms without forcing a content type", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse({}));
    const form = new FormData();
    form.append("file", new Blob(["x"]), "r.pdf");
    await apiFetch("/me/resume", "tok", { baseUrl: BASE, form });
    const headers = fetchMock.mock.calls[0][1]?.headers as Record<string, string>;
    expect(headers["Content-Type"]).toBeUndefined();
    expect(fetchMock.mock.calls[0][1]?.body).toBe(form);
  });

  it("returns undefined for 204", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
    await expect(
      apiFetch("/me/tracks/1", "t", { baseUrl: BASE, method: "DELETE" }),
    ).resolves.toBeUndefined();
  });

  it("raises the server's message", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      jsonResponse({ detail: "You can have up to 3 active tracks." }, 409),
    );
    const err = (await apiFetch("/me/tracks", "t", { baseUrl: BASE, json: {} }).catch(
      (e: unknown) => e,
    )) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(409);
    expect(err.message).toBe("You can have up to 3 active tracks.");
  });

  it("explains a network failure", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
    await expect(apiFetch("/me/profile", "t", { baseUrl: BASE })).rejects.toThrow(
      "Can't reach the server",
    );
  });
});

describe("errorMessage", () => {
  it("reads FastAPI validation errors", () => {
    const body = { detail: [{ loc: ["body", "min_years"], msg: "Value error, too big" }] };
    expect(errorMessage(422, body)).toBe("min years: too big");
  });
  it("has fallbacks", () => {
    expect(errorMessage(401, null)).toBe("Please sign in.");
    expect(errorMessage(502, "oops")).toMatch(/server had a problem/);
    expect(errorMessage(418, {})).toBe("Request failed (418).");
  });
});
