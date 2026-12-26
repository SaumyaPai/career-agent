import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { TrackerItem } from "@/lib/jobs";
import { jsonResponse } from "@/test/fakeSupabase";
import { TrackerScreen } from "./TrackerScreen";

function item(over: Partial<TrackerItem>): TrackerItem {
  return {
    id: "a1",
    job_id: "j1",
    track_id: "t1",
    status: "saved",
    notes: null,
    follow_up: null,
    resume_version_id: null,
    applied_at: null,
    created_at: "",
    updated_at: "",
    title: "Associate Product Manager",
    company: "Northwind",
    city: "Bangalore",
    remote: false,
    url: "https://example.com/j1",
    location: "Bengaluru",
    track_name: "AI Product Manager",
    ...over,
  };
}

function mockApi(items: TrackerItem[]) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input));
    const key = `${init?.method ?? "GET"} ${url.pathname}`;
    if (key === "GET /me/applications") return jsonResponse(items);
    if (key === "GET /me/tracks")
      return jsonResponse([
        { id: "t1", name: "AI Product Manager" },
        { id: "t2", name: "Growth Product Manager" },
      ]);
    if (key === "GET /me/resume-versions")
      return jsonResponse([{ id: "v1", name: "Main resume", parent_id: null }]);
    if (init?.method === "PATCH") {
      const id = url.pathname.split("/").pop();
      const current = items.find((i) => i.id === id)!;
      return jsonResponse({ ...current, ...JSON.parse(String(init.body)) });
    }
    throw new Error(`unexpected ${key}`);
  });
}

afterEach(() => vi.restoreAllMocks());

describe("TrackerScreen (T3.10)", () => {
  it("groups by status and moves an item when its status changes", async () => {
    const fetchMock = mockApi([
      item({}),
      item({
        id: "a2",
        title: "Growth PM",
        status: "applied",
        track_id: "t2",
        track_name: "Growth Product Manager",
      }),
    ]);
    const user = userEvent.setup();
    render(<TrackerScreen token="tok" />);
    const saved = await screen.findByRole("region", { name: "Saved (1)" });
    expect(screen.getByRole("region", { name: "Applied (1)" })).toBeInTheDocument();

    await user.selectOptions(within(saved).getByLabelText(/Status for/), "interview");
    expect(await screen.findByRole("region", { name: "Interview (1)" })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: /Saved/ })).not.toBeInTheDocument();
    const patch = fetchMock.mock.calls.find(([, i]) => i?.method === "PATCH")!;
    expect(String(patch[0])).toContain("/me/applications/a1");
    expect(JSON.parse(String(patch[1]!.body))).toEqual({ status: "interview" });

    await user.selectOptions(screen.getByLabelText("Job track"), "t2");
    expect(screen.queryByText("Associate Product Manager ↗")).not.toBeInTheDocument();
    expect(screen.getByText("Growth PM ↗")).toBeInTheDocument();
  });

  it("saves notes, a follow-up date and the resume used", async () => {
    const fetchMock = mockApi([item({ follow_up: "2020-01-01" })]);
    const user = userEvent.setup();
    render(<TrackerScreen token="tok" />);
    expect(await screen.findByText(/Follow up due/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Add notes/ }));
    await user.type(screen.getByLabelText("Notes"), "Referral from Priya");
    await user.selectOptions(screen.getByLabelText("Resume used"), "v1");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.getByText("Saved.")).toBeInTheDocument());
    const patch = fetchMock.mock.calls.find(([, i]) => i?.method === "PATCH")!;
    expect(JSON.parse(String(patch[1]!.body))).toEqual({
      notes: "Referral from Priya",
      follow_up: "2020-01-01",
      resume_version_id: "v1",
    });
  });

  it("explains how to add jobs when empty", async () => {
    mockApi([]);
    render(<TrackerScreen token="tok" />);
    expect(await screen.findByText(/Save to tracker/)).toBeInTheDocument();
  });
});
