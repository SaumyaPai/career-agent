import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { BackendStatus, GIVE_UP_AFTER_MS, WAKING_AFTER_MS } from "./BackendStatus";

const healthy = () =>
  new Response(JSON.stringify({ status: "ok", version: "0.1.0", env: "test" }), {
    headers: { "Content-Type": "application/json" },
  });

/** A fetch that never answers until aborted, like a sleeping server. */
const hanging = (_url: RequestInfo | URL, init?: RequestInit) =>
  new Promise<Response>((_resolve, reject) => {
    init?.signal?.addEventListener("abort", () =>
      reject(new DOMException("aborted", "AbortError")),
    );
  });

describe("BackendStatus (T0.4)", () => {
  it("shows Online with the version when the backend answers", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(healthy());
    render(<BackendStatus baseUrl="https://api.test" />);
    expect(screen.getByText("Checking…")).toBeInTheDocument();
    expect(await screen.findByText("Online")).toBeInTheDocument();
    expect(screen.getByText(/Version 0\.1\.0/)).toBeInTheDocument();
  });

  it("shows the waking-up state while a sleeping server starts", async () => {
    vi.useFakeTimers();
    vi.spyOn(globalThis, "fetch").mockImplementation(hanging);
    render(<BackendStatus baseUrl="https://api.test" />);
    await act(async () => {
      vi.advanceTimersByTime(WAKING_AFTER_MS + 10);
    });
    expect(screen.getByText("Waking up the server")).toBeInTheDocument();
  });

  it("gives up after the time limit and offers a retry", async () => {
    vi.useFakeTimers();
    vi.spyOn(globalThis, "fetch").mockImplementation(hanging);
    render(<BackendStatus baseUrl="https://api.test" />);
    await act(async () => {
      vi.advanceTimersByTime(GIVE_UP_AFTER_MS + 10);
    });
    expect(screen.getByText("Can't reach the server")).toBeInTheDocument();
    expect(screen.getByText(/did not answer within 90 seconds/)).toBeInTheDocument();
  });

  it("recovers when Try again succeeds", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce(healthy());
    render(<BackendStatus baseUrl="https://api.test" />);
    expect(await screen.findByText("Failed to fetch")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Online")).toBeInTheDocument();
    expect(spy).toHaveBeenCalledTimes(2);
  });
});
