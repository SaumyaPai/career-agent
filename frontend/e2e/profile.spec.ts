import { expect, test } from "@playwright/test";
import { json, PROFILE, signIn, stubSupabase, SUPABASE_REF } from "./helpers";

// T1.10 (part): sign-in, resume upload and profile editing, on desktop and phone.

test("sign in with email and password", async ({ page }) => {
  await stubSupabase(page);
  let body: Record<string, unknown> | null = null;
  await page.route(`https://${SUPABASE_REF}.supabase.co/auth/v1/token**`, (route) => {
    body = route.request().postDataJSON();
    return json(
      route,
      {
        error: "invalid_grant",
        error_description: "Invalid login credentials",
        msg: "Invalid login credentials",
      },
      400,
    );
  });
  await page.goto("/profile");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await page.getByLabel("Email", { exact: true }).fill("tester@example.com");
  await page.getByLabel("Password", { exact: true }).fill("not-the-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("alert").filter({ hasText: "Wrong email or password" }),
  ).toBeVisible();
  expect(body).toMatchObject({ email: "tester@example.com", password: "not-the-password" });
});

test("create an account with an invite code, then you're signed in (T4.7)", async ({ page }) => {
  await stubSupabase(page);
  let signup: Record<string, unknown> | null = null;
  let login: Record<string, unknown> | null = null;
  await page.route("**/signup", (route) => {
    signup = route.request().postDataJSON();
    if (signup?.invite_code !== "ABCD2345") {
      return json(route, { detail: "That invite code isn't valid, or it was already used." }, 403);
    }
    return json(route, { created: true }, 201);
  });
  await page.route(`https://${SUPABASE_REF}.supabase.co/auth/v1/token**`, (route) => {
    login = route.request().postDataJSON();
    const now = Math.floor(Date.now() / 1000);
    return json(route, {
      access_token: "new-token",
      refresh_token: "r",
      token_type: "bearer",
      expires_in: 3600,
      expires_at: now + 3600,
      user: {
        id: "00000000-0000-4000-8000-000000000002",
        aud: "authenticated",
        email: "new@example.com",
        app_metadata: {},
        user_metadata: {},
      },
    });
  });
  await page.route("**/me/profile", (route) => json(route, { profile: null, resume: null }));
  await page.route("**/me/tracks", (route) => json(route, []));
  await page.goto("/profile");
  await page.getByRole("button", { name: "Have an invite code? Create an account" }).click();
  await page.getByLabel("Email", { exact: true }).fill("new@example.com");
  await page.getByLabel(/^Password/).fill("a-good-password");
  await page.getByLabel("Invite code").fill("wrong123");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "isn't valid" })).toBeVisible();
  expect(login).toBeNull();

  await page.getByLabel("Invite code").fill("abcd2345");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Create your account" })).toHaveCount(0);
  expect(signup).toMatchObject({ email: "new@example.com", invite_code: "ABCD2345" });
  expect(login).toMatchObject({ email: "new@example.com", password: "a-good-password" });
});

test("upload a resume, then edit the profile", async ({ page }) => {
  await stubSupabase(page);
  await signIn(page);
  let profile: typeof PROFILE | null = null;
  let auth = "";
  await page.route("**/me/profile", async (route) => {
    auth = route.request().headers()["authorization"] ?? "";
    if (route.request().method() === "PUT") {
      profile = { ...PROFILE, ...route.request().postDataJSON() };
      return json(route, { profile });
    }
    return json(route, { profile, resume: null });
  });
  await page.route("**/me/resume", (route) => {
    profile = PROFILE;
    return json(
      route,
      {
        profile,
        resume: {
          version: 1,
          source_filename: "my-resume.pdf",
          source_type: "pdf",
          created_at: "",
        },
        extraction: "ai",
      },
      201,
    );
  });

  await page.goto("/profile");
  await expect(page.getByRole("heading", { name: "Resume" })).toBeVisible();
  expect(auth).toBe("Bearer test-access-token");

  await page.getByLabel("Resume file").setInputFiles({
    name: "my-resume.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("%PDF-1.4 fake"),
  });
  await expect(page.getByText("Resume read. Check the details")).toBeVisible();
  await expect(page.getByText("Test Person")).toBeVisible();
  await expect(page.getByText("Built a dashboard used by 40 people")).toBeVisible();
  await expect(page.getByRole("heading", { name: "What search tools see" })).toBeVisible();

  await page.getByRole("button", { name: "Edit profile" }).click();
  await page.getByLabel(/Skills/).fill("SQL, Figma, Python, Roadmapping");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("listitem").filter({ hasText: /^Roadmapping$/ })).toBeVisible();
});

test("a rejected file shows the server's reason", async ({ page }) => {
  await stubSupabase(page);
  await signIn(page);
  await page.route("**/me/profile", (route) => json(route, { profile: null, resume: null }));
  await page.route("**/me/resume", (route) =>
    json(route, { detail: "This looks like a scanned PDF. Please upload a text PDF." }, 400),
  );
  await page.goto("/profile");
  await page.getByLabel("Resume file").setInputFiles({
    name: "scan.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("%PDF-1.4 fake"),
  });
  await expect(page.getByRole("alert").filter({ hasText: "scanned PDF" })).toBeVisible();
});

test("sign out returns to the sign-in form", async ({ page }) => {
  await stubSupabase(page);
  await signIn(page);
  await page.route("**/me/profile", (route) => json(route, { profile: null, resume: null }));
  await page.goto("/profile");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByLabel("Email", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Password", { exact: true })).toBeVisible();
});

test("an expired email link shows a clear note and cleans the address", async ({ page }) => {
  await stubSupabase(page);
  await page.goto(
    "/profile#error=access_denied&error_code=otp_expired&error_description=Email+link+is+invalid+or+has+expired",
  );
  await expect(page.getByText("That email link has expired or was already used")).toBeVisible();
  await expect(page).toHaveURL(/\/profile$/);
  await page.getByRole("button", { name: "Dismiss" }).click();
  await expect(page.getByText("That email link has expired")).toHaveCount(0);
});

test("the server's database message is shown", async ({ page }) => {
  await stubSupabase(page);
  await signIn(page);
  await page.route("**/me/profile", (route) =>
    json(route, { detail: "The database password in DATABASE_URL is wrong." }, 503),
  );
  await page.goto("/profile");
  await expect(page.getByRole("alert").filter({ hasText: "DATABASE_URL is wrong" })).toBeVisible();
});

test("set a password while signed in", async ({ page }) => {
  await stubSupabase(page);
  await signIn(page);
  let body: Record<string, unknown> | null = null;
  await page.route(`https://${SUPABASE_REF}.supabase.co/auth/v1/user**`, (route) => {
    if (route.request().method() === "PUT") body = route.request().postDataJSON();
    return json(route, { id: "00000000-0000-4000-8000-000000000001", email: "tester@example.com" });
  });
  await page.route("**/me/profile", (route) => json(route, { profile: null, resume: null }));
  await page.goto("/profile");
  await expect(page.getByText("tester@example.com")).toBeVisible();
  await page.getByRole("button", { name: "Set or change password" }).click();
  await page.getByLabel(/New password/).fill("a-new-password");
  await page.getByRole("button", { name: "Save password" }).click();
  await expect(page.getByText(/Password saved/)).toBeVisible();
  expect(body).toMatchObject({ password: "a-new-password" });
});
