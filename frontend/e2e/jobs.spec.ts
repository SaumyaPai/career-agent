import { expect, test, type Page } from "@playwright/test";
import { json, signIn, stubSupabase } from "./helpers";

// Phase 3 in the browser: refresh, filter, open a job, save it, move it through the tracker,
// and the status is still there after a reload (T3.10). The fake server keeps state.

const now = new Date().toISOString();
const TRACK = { id: "t1", name: "AI Product Manager", active: true, cities: ["Bangalore"] };

function job(id: string, title: string, fit: number, city: string) {
  return {
    id,
    title,
    company: "Northwind",
    location: city,
    city,
    remote: false,
    url: `https://example.com/${id}`,
    posted_at: now,
    first_seen: now,
    salary: null,
    seniority: null,
    min_years: null,
    sources: [{ source: "greenhouse", id }],
    track_id: "t1",
    track_name: "AI Product Manager",
    rule_score: fit,
    ai_score: null,
    fit,
    reasons: ["In Bangalore (your #1 city)"],
    gaps: [],
    application_status: null as string | null,
  };
}

async function mockJobs(page: Page) {
  let refreshed = false;
  const jobs = [
    job("j1", "Associate Product Manager - AI", 84, "Bangalore"),
    job("j2", "Product Manager II", 52, "Mumbai"),
  ];
  const apps: Record<string, unknown>[] = [];

  await page.route("**/me/tracks", (route) => json(route, [TRACK]));
  await page.route("**/me/jobs/linkedin-links", (route) =>
    json(route, [
      {
        track_id: "t1",
        track_name: "AI Product Manager",
        links: [
          {
            label: "AI Product Manager · Bangalore",
            url: "https://www.linkedin.com/jobs/search/?keywords=AI",
          },
        ],
      },
    ]),
  );
  await page.route("**/me/watchlist", (route) => json(route, []));
  await page.route("**/me/jobs/refresh", (route) => {
    refreshed = true;
    return json(route, {
      sources: { greenhouse: { calls: 2, jobs: 2, errors: [] } },
      fetched: 2,
      unique: 2,
      matched: 2,
      new: 2,
      ai_scored: 0,
    });
  });
  await page.route(/\/me\/jobs(\?.*)?$/, (route) => {
    const url = new URL(route.request().url());
    const city = url.searchParams.get("city");
    const shown = refreshed ? jobs.filter((j) => !city || j.city === city) : [];
    for (const j of shown) {
      j.application_status = (apps.find((a) => a.job_id === j.id)?.status as string) ?? null;
    }
    return json(route, {
      jobs: shown,
      total: shown.length,
      cities: ["Bangalore", "Mumbai"],
      last_run: refreshed ? { started_at: now, stats: {} } : null,
    });
  });
  await page.route(/\/me\/jobs\/j\d$/, (route) => {
    const id = new URL(route.request().url()).pathname.split("/").pop()!;
    const j = jobs.find((x) => x.id === id)!;
    return json(route, {
      job: { ...j, description: "Own LLM features. 0-2 years.", employment_type: null },
      matches: [
        {
          track_id: "t1",
          track_name: "AI Product Manager",
          rule_score: j.fit,
          ai_score: null,
          fit: j.fit,
          reasons: j.reasons,
          gaps: ["Asks for: evals"],
        },
      ],
      application: apps.find((a) => a.job_id === id) ?? null,
    });
  });
  await page.route("**/me/applications", (route) => {
    if (route.request().method() === "POST") {
      const body = route.request().postDataJSON();
      const j = jobs.find((x) => x.id === body.job_id)!;
      const a = {
        id: `a${apps.length + 1}`,
        job_id: j.id,
        track_id: "t1",
        status: "saved",
        notes: null,
        follow_up: null,
        resume_version_id: null,
        applied_at: null,
        created_at: now,
        updated_at: now,
        title: j.title,
        company: j.company,
        city: j.city,
        remote: false,
        url: j.url,
        location: j.location,
        track_name: "AI Product Manager",
      };
      apps.push(a);
      return json(route, a, 201);
    }
    return json(route, apps);
  });
  await page.route("**/me/applications/*", (route) => {
    const id = new URL(route.request().url()).pathname.split("/").pop();
    const a = apps.find((x) => x.id === id)!;
    Object.assign(a, route.request().postDataJSON());
    return json(route, a);
  });
  await page.route("**/me/resume-versions", (route) => json(route, []));
}

test("refresh, filter, save a job and move it through the tracker", async ({ page }) => {
  await stubSupabase(page);
  await signIn(page);
  await mockJobs(page);
  await page.goto("/jobs");

  await expect(page.getByText("Tap Refresh jobs to find roles")).toBeVisible();
  await page.getByRole("button", { name: "Refresh jobs" }).click();
  await expect(page.getByTestId("refresh-summary")).toContainText("2 new jobs");
  const list = page.getByRole("list", { name: "Jobs" });
  await expect(list.getByRole("button")).toHaveCount(2);
  await expect(list.getByRole("button").first()).toContainText("Associate Product Manager - AI");

  await page.getByText("Filters", { exact: true }).click();
  await page.getByLabel("City", { exact: true }).selectOption("Mumbai");
  await expect(list.getByRole("button")).toHaveCount(1);
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(list.getByRole("button")).toHaveCount(2);

  await list.getByRole("button").first().click();
  await expect(page.getByText("Asks for: evals")).toBeVisible();
  await page.getByRole("button", { name: "Save to tracker" }).click();
  await expect(page.getByRole("link", { name: "In tracker: Saved" })).toBeVisible();
  await expect(page.getByRole("link", { name: /AI Product Manager · Bangalore/ })).toHaveAttribute(
    "href",
    /linkedin\.com\/jobs\/search/,
  );

  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "Tracker" })
    .click();
  const saved = page.getByRole("region", { name: "Saved (1)" });
  await expect(saved).toContainText("Associate Product Manager - AI");
  await saved.getByLabel(/Status for/).selectOption("applied");
  await expect(page.getByRole("region", { name: "Applied (1)" })).toBeVisible();

  await page.reload();
  await expect(page.getByRole("region", { name: "Applied (1)" })).toContainText(
    "Associate Product Manager - AI",
  );
});
