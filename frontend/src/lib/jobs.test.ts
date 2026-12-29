import { describe, expect, it } from "vitest";
import {
  activeFilterCount,
  fitLabel,
  groupByStatus,
  jobsQuery,
  NO_FILTERS,
  place,
  postedLabel,
  refreshSummary,
  today,
} from "./jobs";

describe("job helpers", () => {
  it("builds the jobs query from filters", () => {
    expect(jobsQuery(NO_FILTERS)).toBe("");
    expect(
      jobsQuery({ ...NO_FILTERS, city: "Mumbai", remote: true, min_fit: "60", q: " razorpay " }, 2),
    ).toBe("?city=Mumbai&remote=true&min_fit=60&q=razorpay&page=2");
    expect(activeFilterCount({ ...NO_FILTERS, city: "Pune", saas: true, q: "x" })).toBe(2);
  });

  it("labels fit, place and dates", () => {
    expect([fitLabel(80), fitLabel(62), fitLabel(50), fitLabel(20)]).toEqual([
      "Great fit",
      "Good fit",
      "Maybe",
      "Low fit",
    ]);
    expect(place({ city: "Bangalore", remote: false, location: "Bengaluru, KA" })).toBe(
      "Bangalore",
    );
    expect(place({ city: null, remote: true, location: "Remote - India" })).toBe("Remote");
    expect(place({ city: "India", remote: true, location: "India" })).toBe("Remote · India");
    const now = new Date("2026-12-26T12:00:00Z");
    expect(postedLabel("2026-12-26T08:00:00Z", now)).toBe("today");
    expect(postedLabel("2026-12-25T08:00:00Z", now)).toBe("yesterday");
    expect(postedLabel("2026-12-20T08:00:00Z", now)).toBe("6 days ago");
    expect(today(new Date(2026, 11, 26, 23, 30))).toBe("2026-12-26");
  });

  it("summarises a refresh and lists source problems", () => {
    const s = refreshSummary({
      sources: {
        adzuna: { calls: 3, jobs: 40, errors: [] },
        lever: { calls: 2, jobs: 0, errors: ["CRED: timed out"] },
      },
      fetched: 40,
      unique: 30,
      matched: 12,
      new: 5,
      ai_scored: 5,
    });
    expect(s.line).toBe("5 new jobs (12 matching your tracks) · 5 checked by AI");
    expect(s.problems).toEqual(["Lever — CRED: timed out"]);
  });

  it("groups tracker items by status in pipeline order", () => {
    const groups = groupByStatus([
      { id: "1", status: "applied" as const },
      { id: "2", status: "saved" as const },
      { id: "3", status: "applied" as const },
    ]);
    expect(groups.map((g) => [g.id, g.items.length])).toEqual([
      ["saved", 1],
      ["applied", 2],
      ["referral", 0],
      ["interview", 0],
      ["offer", 0],
      ["rejected", 0],
    ]);
  });
});
