import { expect, test, type Page } from "@playwright/test";
import { json, PRESETS, signIn, stubSupabase } from "./helpers";

// T1.10 (part) and T1.9 in the UI: pick tracks, order cities, the 3-active limit.

type Track = Record<string, unknown> & { id: string; active: boolean };

async function mockTracks(page: Page, tracks: Track[]) {
  let n = tracks.length;
  await page.route("**/tracks/presets", (route) => json(route, PRESETS));
  await page.route("**/me/tracks", async (route) => {
    if (route.request().method() === "POST") {
      const body = route.request().postDataJSON();
      const preset = PRESETS.find((p) => p.slug === body.preset_slug)!;
      const t = { ...preset, ...body, id: `t${++n}`, created_at: "", updated_at: "" };
      tracks.push(t);
      return json(route, t, 201);
    }
    return json(route, tracks);
  });
  await page.route("**/me/tracks/*", async (route) => {
    const id = route.request().url().split("/").pop()!;
    const i = tracks.findIndex((t) => t.id === id);
    if (route.request().method() === "DELETE") {
      tracks.splice(i, 1);
      return route.fulfill({ status: 204 });
    }
    tracks[i] = { ...tracks[i], ...route.request().postDataJSON() };
    return json(route, tracks[i]);
  });
  return tracks;
}

const saved = (slug: string, over: Partial<Track> = {}): Track => ({
  ...PRESETS.find((p) => p.slug === slug)!,
  id: slug,
  preset_slug: slug,
  cities: ["Bangalore"],
  remote_ok: true,
  industries: [],
  min_years: 0,
  max_years: 2,
  priority: 1,
  active: true,
  created_at: "",
  updated_at: "",
  ...over,
});

test("pick a preset and set city order", async ({ page }) => {
  await stubSupabase(page);
  await signIn(page);
  const tracks = await mockTracks(page, []);
  await page.goto("/tracks");

  await page.getByRole("button", { name: /AI Product Manager/ }).click();
  for (const city of ["Mumbai", "Bangalore", "Hyderabad"]) {
    await page.getByLabel("Add a city").fill(city);
    await page.getByRole("button", { name: "Add", exact: true }).click();
  }
  await page.getByRole("button", { name: "Move Bangalore up" }).click();
  await page.getByLabel("Preferred industries").fill("SaaS");
  await page.getByRole("button", { name: "Add track" }).click();

  await expect(page.getByRole("heading", { name: "AI Product Manager" })).toBeVisible();
  await expect(page.getByText("Bangalore → Mumbai → Hyderabad")).toBeVisible();
  expect(tracks[0]).toMatchObject({
    preset_slug: "ai-pm",
    cities: ["Bangalore", "Mumbai", "Hyderabad"],
    industries: ["SaaS"],
    active: true,
  });
});

test("a 4th track is added paused until another is paused", async ({ page }) => {
  await stubSupabase(page);
  await signIn(page);
  await mockTracks(page, [
    saved("ai-pm"),
    saved("growth-pm", { priority: 2 }),
    saved("sde", { priority: 3 }),
  ]);
  await page.goto("/tracks");
  await expect(page.getByText("(3 active now)")).toBeVisible();

  await page.getByRole("button", { name: /Business Analyst/ }).click();
  await expect(page.getByText("will be added as paused")).toBeVisible();
  await page.getByRole("button", { name: "Add track" }).click();

  const ba = page.getByRole("article").filter({ hasText: "Business Analyst" });
  await expect(ba.getByText("Paused")).toBeVisible();
  await expect(ba.getByRole("button", { name: "Resume" })).toBeDisabled();

  const sde = page.getByRole("article").filter({ hasText: "Software Engineer" });
  await sde.getByRole("button", { name: "Pause" }).click();
  await expect(ba.getByRole("button", { name: "Resume" })).toBeEnabled();
  await ba.getByRole("button", { name: "Resume" }).click();
  await expect(page.getByText("(3 active now)")).toBeVisible();
});

test("delete asks for confirmation", async ({ page }) => {
  await stubSupabase(page);
  await signIn(page);
  await mockTracks(page, [saved("ai-pm")]);
  await page.goto("/tracks");
  const card = page.getByRole("article").filter({ hasText: "AI Product Manager" });
  await card.getByRole("button", { name: "Delete" }).click();
  await card.getByRole("button", { name: "Yes, delete" }).click();
  await expect(page.getByRole("article")).toHaveCount(0);
});

for (const path of ["/profile", "/tracks"]) {
  test(`no horizontal scroll on ${path}`, async ({ page }) => {
    await stubSupabase(page);
    await signIn(page);
    await mockTracks(page, [saved("ai-pm", { cities: ["Bangalore", "Mumbai", "Hyderabad"] })]);
    await page.route("**/me/profile", (route) => json(route, { profile: null, resume: null }));
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.waitForLoadState("networkidle");
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(0);
  });
}
