import { expect, test } from "@playwright/test";

// T0.5: valid manifest, icons, service worker registered, offline page works.

/** Width and height from a PNG header. */
function pngSize(buf: Buffer): [number, number] {
  expect(buf.subarray(1, 4).toString()).toBe("PNG");
  return [buf.readUInt32BE(16), buf.readUInt32BE(20)];
}

test.beforeEach(async ({ page }) => {
  await page.route("**/health", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ status: "ok", version: "0.1.0", env: "test" }),
    }),
  );
});

test("manifest is linked and has what install needs", async ({ page, request }) => {
  await page.goto("/");
  const href = await page.locator('link[rel="manifest"]').getAttribute("href");
  expect(href).toBeTruthy();
  const res = await request.get(href!);
  expect(res.ok()).toBe(true);
  const m = await res.json();
  expect(m.name).toBe("Career agent");
  expect(m.short_name.length).toBeLessThanOrEqual(12);
  expect(m.start_url).toBe("/");
  expect(m.display).toBe("standalone");
  expect(m.theme_color).toMatch(/^#[0-9a-f]{6}$/i);

  for (const size of [192, 512]) {
    const icon = m.icons.find(
      (i: { sizes: string; purpose?: string }) =>
        i.sizes === `${size}x${size}` && i.purpose !== "maskable",
    );
    expect(icon, `${size}px icon`).toBeTruthy();
    const img = await request.get(icon.src);
    expect(img.headers()["content-type"]).toContain("image/png");
    expect(pngSize(await img.body())).toEqual([size, size]);
  }
  expect(m.icons.some((i: { purpose?: string }) => i.purpose === "maskable")).toBe(true);
});

test("iPhone install tags are present", async ({ page, request }) => {
  await page.goto("/");
  const apple = await page.locator('link[rel="apple-touch-icon"]').getAttribute("href");
  expect((await request.get(apple!)).ok()).toBe(true);
  await expect(page.locator('meta[name="theme-color"]')).toHaveAttribute("content", "#1240e0");
  await expect(page.locator('meta[name="viewport"]')).toHaveAttribute(
    "content",
    /width=device-width/,
  );
});

test("service worker registers and serves the offline page", async ({ page, context }) => {
  await page.goto("/");
  const scriptURL = await page.evaluate(async () => {
    const reg = await navigator.serviceWorker.ready;
    return reg.active?.scriptURL;
  });
  expect(scriptURL).toMatch(/\/sw\.js$/);

  // Wait until the worker controls the page, then go offline and reload.
  await page.reload();
  await page.waitForFunction(() => navigator.serviceWorker.controller !== null);
  await context.setOffline(true);
  await page.reload();
  await expect(page.getByRole("heading", { name: "You're offline" })).toBeVisible();
  await context.setOffline(false);
});

test("sw.js is never cached by the browser", async ({ request }) => {
  const res = await request.get("/sw.js");
  expect(res.headers()["cache-control"]).toContain("no-cache");
});
