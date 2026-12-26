import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { JobDetail, JobList, JobRow } from "@/lib/jobs";
import { jsonResponse } from "@/test/fakeSupabase";
import { JobsScreen } from "./JobsScreen";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

const TRACK = { id: "t1", name: "AI Product Manager", active: true };

function row(over: Partial<JobRow>): JobRow {
  return {
    id: "j1",
    title: "Associate Product Manager - AI",
    company: "Northwind",
    location: "Bengaluru",
    city: "Bangalore",
    remote: false,
    url: "https://example.com/j1",
    posted_at: new Date().toISOString(),
    first_seen: new Date().toISOString(),
    salary: null,
    seniority: "entry",
    min_years: null,
    sources: [{ source: "greenhouse", id: "1" }],
    track_id: "t1",
    track_name: "AI Product Manager",
    rule_score: 82,
    ai_score: null,
    fit: 82,
    reasons: [],
    gaps: [],
    application_status: null,
    ...over,
  };
}

const LIST: JobList = {
  jobs: [row({}), row({ id: "j2", title: "Senior Product Manager", fit: 40, city: "Mumbai" })],
  total: 2,
  cities: ["Bangalore", "Mumbai"],
  last_run: null,
};

const DETAIL: JobDetail = {
  job: { ...row({}), description: "Own LLM features. 0-2 years.", employment_type: null },
  matches: [
    {
      track_id: "t1",
      track_name: "AI Product Manager",
      rule_score: 82,
      ai_score: 85,
      fit: 85,
      reasons: ["Entry-level role: fits your experience"],
      gaps: ["Asks for: evals"],
    },
  ],
  application: null,
};

function mockApi(overrides: Record<string, (init?: RequestInit) => Response> = {}) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input));
    const key = `${init?.method ?? "GET"} ${url.pathname}`;
    if (overrides[key]) return overrides[key](init);
    switch (key) {
      case "GET /me/tracks":
        return jsonResponse([TRACK]);
      case "GET /me/jobs":
        return jsonResponse(LIST);
      case "GET /me/jobs/j1":
        return jsonResponse(DETAIL);
      case "GET /me/jobs/linkedin-links":
        return jsonResponse([]);
      case "GET /me/watchlist":
        return jsonResponse([
          { id: "w1", company: "Okta", ats: "greenhouse", slug: "okta", active: true },
        ]);
      default:
        throw new Error(`unexpected ${key}`);
    }
  });
}

afterEach(() => vi.restoreAllMocks());

describe("JobsScreen (T3.5, T3.10, T3.11, T3.12)", () => {
  it("lists jobs best first and opens one with reasons and gaps", async () => {
    mockApi();
    const user = userEvent.setup();
    render(<JobsScreen token="tok" />);
    const list = await screen.findByRole("list", { name: "Jobs" });
    const items = within(list).getAllByRole("button", { expanded: false });
    expect(items[0]).toHaveTextContent("Associate Product Manager - AI");
    expect(items[0]).toHaveTextContent("82· Great fit");
    await user.click(items[0]);
    expect(await screen.findByText("Entry-level role: fits your experience")).toBeInTheDocument();
    expect(screen.getByText("Asks for: evals")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open job ↗" })).toHaveAttribute(
      "href",
      "https://example.com/j1",
    );
  });

  it("sends filters to the server", async () => {
    const fetchMock = mockApi();
    const user = userEvent.setup();
    render(<JobsScreen token="tok" />);
    await screen.findByRole("list", { name: "Jobs" });
    await user.click(screen.getByText("Filters"));
    await user.selectOptions(screen.getByLabelText("City"), "Mumbai");
    await user.selectOptions(screen.getByLabelText("Fit"), "60");
    await waitFor(() =>
      expect(fetchMock.mock.calls.map(([u]) => String(u))).toContainEqual(
        expect.stringContaining("/me/jobs?city=Mumbai&min_fit=60"),
      ),
    );
  });

  it("refreshes and shows what was found, including a failing source", async () => {
    mockApi({
      "POST /me/jobs/refresh": () =>
        jsonResponse({
          sources: { lever: { calls: 1, jobs: 0, errors: ["CRED: timed out"] } },
          fetched: 10,
          unique: 8,
          matched: 3,
          new: 3,
          ai_scored: 0,
        }),
    });
    const user = userEvent.setup();
    render(<JobsScreen token="tok" />);
    await user.click(await screen.findByRole("button", { name: "Refresh jobs" }));
    const summary = await screen.findByTestId("refresh-summary");
    expect(summary).toHaveTextContent("3 new jobs (3 matching your tracks)");
    expect(summary).toHaveTextContent("1 source had a problem");
  });

  it("saves a job to the tracker and tailors a resume", async () => {
    const fetchMock = mockApi({
      "POST /me/applications": () =>
        jsonResponse({ id: "a1", job_id: "j1", status: "saved", track_id: "t1" }, 201),
      "POST /me/jobs/j1/tailor": () => jsonResponse({ id: "v9" }, 201),
    });
    const user = userEvent.setup();
    render(<JobsScreen token="tok" />);
    const list = await screen.findByRole("list", { name: "Jobs" });
    await user.click(within(list).getAllByRole("button")[0]);
    await user.click(await screen.findByRole("button", { name: "Save to tracker" }));
    expect(await screen.findByRole("link", { name: "In tracker: Saved" })).toBeInTheDocument();
    const post = fetchMock.mock.calls.find(
      ([u, i]) => String(u).endsWith("/me/applications") && i?.method === "POST",
    )!;
    expect(JSON.parse(String(post[1]!.body))).toEqual({ job_id: "j1", track_id: "t1" });

    await user.click(screen.getByRole("button", { name: "Tailor resume" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/resume"));
  });

  it("adds a job from screenshots and shows its fit", async () => {
    const fetchMock = mockApi({
      "POST /me/jobs/manual": () => jsonResponse(DETAIL, 201),
    });
    const read = vi.fn(async () => "Own LLM features end to end. 0-2 years. SQL, PRDs, A/B tests.");
    const user = userEvent.setup();
    render(<JobsScreen token="tok" readImages={read} />);
    const card = await screen.findByRole("region", { name: "Add a job you found" });
    await user.type(within(card).getByLabelText("Job title"), "APM");
    await user.type(within(card).getByLabelText("Company"), "Northwind");
    const file = new File(["x"], "jd.png", { type: "image/png" });
    await user.upload(within(card).getByTestId("jd-screenshots"), file);
    await waitFor(() =>
      expect(within(card).getByLabelText("Job description")).toHaveValue(
        "Own LLM features end to end. 0-2 years. SQL, PRDs, A/B tests.",
      ),
    );
    await user.click(within(card).getByRole("button", { name: "Check fit" }));
    expect(await within(card).findByTestId("fit-score")).toHaveTextContent("85");
    const post = fetchMock.mock.calls.find(([u]) => String(u).endsWith("/me/jobs/manual"))!;
    expect(JSON.parse(String(post[1]!.body))).toMatchObject({
      title: "APM",
      company: "Northwind",
      url: null,
    });
  });

  it("asks for a job track first when there are none", async () => {
    mockApi({ "GET /me/tracks": () => jsonResponse([]) });
    render(<JobsScreen token="tok" />);
    expect(await screen.findByText(/Choose the roles you want first/)).toBeInTheDocument();
  });
});
