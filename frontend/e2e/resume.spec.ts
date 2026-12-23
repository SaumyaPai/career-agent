import { expect, test, type Page } from "@playwright/test";
import { json, signIn, stubSupabase } from "./helpers";

// T2.7 in the browser: make a main version, copy it, add a project with the form, and the
// changes panel shows only that project. Also score and download.

type V = Record<string, unknown> & { id: string; name: string; content: Record<string, unknown> };

const CONTENT = {
  contact: {
    full_name: "Test Person",
    email: "t@example.com",
    phone: null,
    location: null,
    links: [],
  },
  summary: null,
  experience: [
    {
      title: "Analyst",
      company: "Acme",
      start: "2024",
      end: "Present",
      bullets: ["Built a dashboard used by 40 people"],
    },
  ],
  projects: [],
  education: [],
  skills: ["SQL"],
  certifications: [],
};

async function mockStudio(page: Page) {
  const versions: V[] = [];
  let n = 0;
  const now = () => new Date(Date.now() + n * 1000).toISOString();
  await page.route("**/me/tracks", (route) => json(route, []));
  await page.route("**/me/resume-versions", async (route) => {
    if (route.request().method() === "POST") {
      const body = route.request().postDataJSON();
      const parent = versions.find((v) => v.id === body.copy_from);
      const v: V = {
        id: `v${++n}`,
        name: body.name,
        parent_id: parent?.id ?? null,
        track_id: null,
        job_title: body.job_title ?? null,
        company: body.company ?? null,
        job_description: null,
        created_at: now(),
        updated_at: now(),
        content: structuredClone(parent ? parent.content : CONTENT),
      };
      versions.unshift(v);
      return json(route, v, 201);
    }
    return json(route, versions);
  });
  await page.route("**/me/resume-versions/*", async (route) => {
    const id = new URL(route.request().url()).pathname.split("/").pop()!;
    const i = versions.findIndex((v) => v.id === id);
    if (route.request().method() === "PUT") {
      versions[i] = { ...versions[i], ...route.request().postDataJSON() };
    }
    return json(route, versions[i]);
  });
  await page.route("**/me/resume-versions/*/diff", (route) => {
    const id = new URL(route.request().url()).pathname.split("/").at(-2);
    const v = versions.find((x) => x.id === id)!;
    const parent = versions.find((x) => x.id === v.parent_id)!;
    const before = (parent.content.projects as { name: string }[]).map((p) => p.name);
    const changes = (v.content.projects as { name: string; bullets: string[] }[])
      .filter((p) => !before.includes(p.name))
      .map((p) => ({
        section: "projects",
        kind: "added",
        label: p.name,
        before: null,
        after: p.bullets.join("\n"),
      }));
    return json(route, { against: { id: parent.id, name: parent.name }, changes });
  });
  await page.route("**/me/resume-versions/*/score", (route) =>
    json(route, {
      score: 64,
      categories: [{ id: "content", label: "Bullet quality", score: 70 }],
      checks: [
        {
          id: "numbers",
          category: "content",
          status: "warn",
          title: "Bullets show results with numbers",
          detail: "1 of 2",
          fix: "Add a number to show impact.",
          items: [],
        },
      ],
      keywords: { source: "job", found: [{ keyword: "SQL", count: 1 }], missing: ["Jira"] },
      file_checks: [],
    }),
  );
  await page.route("**/me/resume-versions/*/export**", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/pdf",
      headers: {
        "Access-Control-Expose-Headers": "Content-Disposition",
        "Content-Disposition": 'attachment; filename="Test Person - Main resume.pdf"',
      },
      body: "%PDF-1.4 fake",
    }),
  );
  return versions;
}

test("make a version, copy it, add a project, see only that change", async ({ page }) => {
  await stubSupabase(page);
  await signIn(page);
  const versions = await mockStudio(page);
  await page.goto("/resume");

  await expect(
    page.getByRole("heading", { name: "Create your first resume version" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Create version" }).click();
  await expect(page.getByLabel("Version", { exact: true })).toHaveValue("v1");
  await expect(page.getByLabel("Full name")).toHaveValue("Test Person");

  await page.getByRole("button", { name: "+ New version" }).click();
  await expect(page.getByLabel(/A copy of “Main resume”/)).toBeChecked();
  await page.getByLabel(/Job title/).fill("APM");
  await page.getByLabel(/Company/).fill("Razorpay");
  await page.getByRole("button", { name: "Create version" }).click();
  await expect(page.getByLabel("Version", { exact: true })).toHaveValue("v2");
  await expect(page.getByText("No changes yet")).toBeVisible();

  await page.getByRole("button", { name: "+ Add a project" }).click();
  await page.getByLabel("Project name").fill("Invoice Bot");
  await page.getByLabel("What did you build?").fill("a bot that checks invoices");
  await page.getByLabel(/Result/).fill("saved 5 hours a week");
  await page.getByRole("button", { name: "Add project" }).click();
  await expect(page.getByText("Unsaved changes")).toBeVisible();
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Unsaved changes")).toBeHidden();

  const changes = page.getByRole("region", { name: /Changes from “Main resume”/ });
  await expect(changes.getByRole("listitem")).toHaveCount(1);
  await expect(changes).toContainText("Added in projects: Invoice Bot");
  expect(versions.find((v) => v.id === "v2")!.name).toBe("APM · Razorpay");
});

test("check the score with a job description and download a PDF", async ({ page }) => {
  await stubSupabase(page);
  await signIn(page);
  const versions = await mockStudio(page);
  await page.goto("/resume");
  await page.getByRole("button", { name: "Create version" }).click();
  await page.getByLabel(/Job description/).fill("Need SQL and Jira");
  await page.getByRole("button", { name: "Check score" }).click();
  await expect(page.getByTestId("ats-score")).toHaveText("64");
  await expect(page.getByText("Add a number to show impact.")).toBeVisible();
  expect(versions[0].job_description).toBe("Need SQL and Jira");

  await page.getByRole("button", { name: "Add Jira to skills" }).click();
  await expect(page.getByRole("textbox", { name: /^Skills \(/ })).toHaveValue("SQL, Jira");

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download PDF" }).click();
  expect((await download).suggestedFilename()).toBe("Test Person - Main resume.pdf");
  expect(versions[0].content.skills).toEqual(["SQL", "Jira"]); // saved before export
});

test("read a job description from a screenshot, on the device", async ({ page, browser }) => {
  test.setTimeout(90_000);
  // Make a screenshot of a made-up job post, like one taken on LinkedIn.
  const shotPage = await browser.newPage({ viewport: { width: 600, height: 400 } });
  await shotPage.setContent(
    `<body style="font:20px/1.5 Arial;padding:24px">
      <h2>Associate Product Manager</h2>
      <p>Own the onboarding funnel. Run A/B testing with design and engineering.</p>
      <ul><li>Strong SQL and stakeholder management</li><li>Experience with Jira</li></ul>
    </body>`,
  );
  const png = await shotPage.screenshot();
  await shotPage.close();

  await stubSupabase(page);
  await signIn(page);
  await mockStudio(page);
  await page.goto("/resume");
  await page.getByRole("button", { name: "Create version" }).click();
  await page
    .getByTestId("jd-screenshots")
    .setInputFiles({ name: "job.png", mimeType: "image/png", buffer: png });
  await expect(page.getByText(/Text added below/)).toBeVisible({ timeout: 60_000 });
  const jd = page.getByLabel(/Job description/);
  await expect(jd).toHaveValue(/Associate Product Manager/);
  await expect(jd).toHaveValue(/A\/B testing/);
  await expect(jd).toHaveValue(/Jira/);
});
