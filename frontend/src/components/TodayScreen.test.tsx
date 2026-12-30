import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { type Digest, localDate } from "@/lib/agent";
import { jsonResponse } from "@/test/fakeSupabase";
import { TodayScreen } from "./TodayScreen";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

function digest(date: string, empty = false): Digest {
  return {
    id: "d1",
    digest_date: date,
    sent: {},
    created_at: "",
    content: {
      date,
      headline: empty
        ? "Nothing new today. Your tracks are up to date."
        : "2 new jobs · 1 follow-up due",
      new_jobs: empty ? 0 : 2,
      empty,
      tracks: [
        {
          track_id: "t1",
          name: "AI Product Manager",
          jobs: empty
            ? []
            : [
                {
                  id: "j1",
                  title: "AI PM",
                  company: "Northwind",
                  place: "Bangalore",
                  fit: 88,
                  url: "https://example.com/j1",
                  reason: "Entry-level role: fits your experience",
                },
                {
                  id: "j2",
                  title: "APM",
                  company: "Contoso",
                  place: "Remote",
                  fit: 70,
                  url: null,
                  reason: null,
                },
              ],
        },
      ],
      follow_ups: empty
        ? []
        : [
            {
              id: "a1",
              job_id: "j9",
              title: "Growth PM",
              company: "Fabrikam",
              status: "applied",
              follow_up: date,
            },
          ],
    },
  };
}

afterEach(() => vi.restoreAllMocks());

describe("TodayScreen (T4.4)", () => {
  it("shows today's digest with jobs per track and follow-ups", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/me/digest")) return jsonResponse(digest(localDate()));
      if (url.endsWith("/me/jobs/j1"))
        return jsonResponse({
          job: {
            id: "j1",
            title: "AI PM",
            company: "Northwind",
            location: "Bengaluru",
            city: "Bangalore",
            remote: false,
            url: "https://example.com/j1",
            posted_at: null,
            salary: null,
            seniority: null,
            min_years: null,
            sources: [],
            description: "Own LLM features.",
            employment_type: null,
          },
          matches: [
            {
              track_id: "t1",
              track_name: "AI Product Manager",
              rule_score: 88,
              ai_score: null,
              fit: 88,
              reasons: ["Great match"],
              gaps: [],
            },
          ],
          application: null,
        });
      throw new Error(`unexpected ${url}`);
    });
    const user = userEvent.setup();
    render(<TodayScreen token="tok" />);
    expect(await screen.findByTestId("digest-headline")).toHaveTextContent(
      "2 new jobs · 1 follow-up due",
    );
    expect(screen.queryByText(/isn't ready yet/)).not.toBeInTheDocument();
    const pm = screen.getByRole("region", { name: "AI Product Manager" });
    expect(within(pm).getAllByRole("button")).toHaveLength(2);
    expect(screen.getByRole("region", { name: "Follow-ups due" })).toHaveTextContent("Fabrikam");
    await user.click(within(pm).getAllByRole("button")[0]);
    expect(await screen.findByText("Great match")).toBeInTheDocument();
  });

  it("offers to make today's digest when only an old one exists, and shows the empty state", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/me/digest")) return jsonResponse(digest("2026-01-01"));
      if (url.endsWith("/me/digest/run") && init?.method === "POST")
        return jsonResponse(digest(localDate(), true));
      throw new Error(`unexpected ${url}`);
    });
    const user = userEvent.setup();
    render(<TodayScreen token="tok" />);
    expect(await screen.findByText(/Last digest/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Make today's digest now" }));
    expect(await screen.findByTestId("digest-headline")).toHaveTextContent("Nothing new today");
    expect(screen.getByText(/No new matches above 40/)).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("works before the first digest", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse(null));
    render(<TodayScreen token="tok" />);
    expect(await screen.findByText(/isn't ready yet/)).toBeInTheDocument();
  });
});
