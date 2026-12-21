import { expect, test } from "@playwright/test";

// T0.4: the home page loads and shows backend status, including the waking-up state.
const HEALTH = "**/health";
const body = JSON.stringify({ status: "ok", version: "0.1.0", env: "test" });

test("shows Online when the backend is healthy", async ({ page }) => {
  await page.route(HEALTH, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body }),
  );
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("job search");
  await expect(page.getByRole("status")).toContainText("Online");
  await expect(page.getByRole("status")).toContainText("Version 0.1.0");
});

test("shows the waking-up state while the server starts", async ({ page }) => {
  await page.route(HEALTH, async (route) => {
    await new Promise((r) => setTimeout(r, 5000));
    await route.fulfill({ status: 200, contentType: "application/json", body });
  });
  await page.goto("/");
  await expect(page.getByRole("status")).toContainText("Waking up the server");
  await expect(page.getByRole("status")).toContainText("Online", { timeout: 10_000 });
});

test("shows an error and recovers on Try again", async ({ page }) => {
  let calls = 0;
  await page.route(HEALTH, (route) =>
    ++calls === 1
      ? route.abort("connectionrefused")
      : route.fulfill({ status: 200, contentType: "application/json", body }),
  );
  await page.goto("/");
  await expect(page.getByRole("status")).toContainText("Can't reach the server");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("status")).toContainText("Online");
});

test("has no horizontal scroll on the page", async ({ page }) => {
  await page.route(HEALTH, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body }),
  );
  await page.goto("/");
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
});
