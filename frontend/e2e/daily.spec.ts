import { expect, test } from "@playwright/test";
import { json, signIn, stubSupabase } from "./helpers";

// Phase 4 in the browser: make today's digest, open a job from it; change the digest time.
// (A real notification on the phone is checked by hand: T4.6 in docs/SETUP.md.)

const today = (() => {
  const d = new Date();
  return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
})();

test("make today's digest and open a job from it", async ({ page }) => {
  await stubSupabase(page);
  await signIn(page);
  await page.route("**/me/digest", (route) => json(route, null));
  await page.route("**/me/digest/run", (route) =>
    json(route, {
      id: "d1",
      digest_date: today,
      sent: {},
      created_at: "",
      content: {
        date: today,
        headline: "1 new job",
        new_jobs: 1,
        empty: false,
        follow_ups: [],
        tracks: [
          {
            track_id: "t1",
            name: "AI Product Manager",
            jobs: [
              {
                id: "j1",
                title: "AI PM",
                company: "Northwind",
                place: "Bangalore",
                fit: 86,
                url: "https://example.com/j1",
                reason: "In Bangalore",
              },
            ],
          },
        ],
      },
    }),
  );
  await page.route("**/me/jobs/j1", (route) =>
    json(route, {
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
          rule_score: 86,
          ai_score: null,
          fit: 86,
          reasons: ["In Bangalore"],
          gaps: ["Asks for: evals"],
        },
      ],
      application: null,
    }),
  );

  await page.goto("/");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Today" }).click();
  await page.getByRole("button", { name: "Make today's digest now" }).click();
  await expect(page.getByTestId("digest-headline")).toHaveText("1 new job");
  await page.getByRole("region", { name: "AI Product Manager" }).getByRole("button").click();
  await expect(page.getByText("Asks for: evals")).toBeVisible();
});

test("change the digest time in Settings", async ({ page }) => {
  await stubSupabase(page);
  await signIn(page);
  let saved: Record<string, unknown> | null = null;
  const settings = {
    digest_hour: 7,
    timezone: "Asia/Kolkata",
    push_enabled: true,
    email_enabled: false,
    paused: false,
    push_devices: 0,
    email_available: true,
    is_owner: false,
  };
  await page.route("**/me/settings", (route) => {
    if (route.request().method() === "PUT") {
      saved = route.request().postDataJSON();
      return json(route, { ...settings, ...saved });
    }
    return json(route, settings);
  });
  await page.goto("/");
  await page.getByRole("link", { name: "Settings" }).click();
  await expect(page.getByRole("region", { name: "Notifications on this phone" })).toBeVisible();
  await page.getByLabel("Send it at").selectOption("6");
  await page.getByRole("checkbox", { name: /Email/ }).check();
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  expect(saved).toMatchObject({ digest_hour: 6, email_enabled: true, push_enabled: true });
  expect(typeof saved!.timezone).toBe("string");
});
