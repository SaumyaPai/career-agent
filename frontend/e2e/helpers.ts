import type { Page, Route } from "@playwright/test";

/** Must match NEXT_PUBLIC_SUPABASE_URL used for the test build (see CI and docs/TESTING.md). */
export const SUPABASE_REF = "fakeproj";

export const json = (route: Route, body: unknown, status = 200) =>
  route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

/** Puts a fake Supabase session in storage so the app treats the browser as signed in. */
export async function signIn(page: Page) {
  const now = Math.floor(Date.now() / 1000);
  const session = {
    access_token: "test-access-token",
    refresh_token: "test-refresh-token",
    token_type: "bearer",
    expires_in: 3600 * 24,
    expires_at: now + 3600 * 24,
    user: {
      id: "00000000-0000-4000-8000-000000000001",
      aud: "authenticated",
      role: "authenticated",
      email: "tester@example.com",
      app_metadata: {},
      user_metadata: {},
      created_at: new Date().toISOString(),
    },
  };
  await page.addInitScript(([key, value]) => window.localStorage.setItem(key, value), [
    `sb-${SUPABASE_REF}-auth-token`,
    JSON.stringify(session),
  ] as const);
}

/** Any call to Supabase in tests is answered locally; tests can add more specific routes. */
export async function stubSupabase(page: Page) {
  await page.route(`https://${SUPABASE_REF}.supabase.co/**`, (route) => json(route, {}));
}

export const PRESETS = [
  {
    slug: "ai-pm",
    name: "AI Product Manager",
    description: "Product roles building AI and LLM features.",
    title_synonyms: ["AI Product Manager"],
    keywords: ["LLM", "roadmap"],
    min_years: 0,
    max_years: 2,
  },
  {
    slug: "growth-pm",
    name: "Growth Product Manager",
    description: "Product roles focused on acquisition and retention.",
    title_synonyms: ["Growth Product Manager"],
    keywords: ["A/B testing", "funnels"],
    min_years: 0,
    max_years: 2,
  },
  {
    slug: "sde",
    name: "Software Engineer",
    description: "Building software.",
    title_synonyms: ["Software Engineer"],
    keywords: ["APIs"],
    min_years: 0,
    max_years: 2,
  },
  {
    slug: "business-analyst",
    name: "Business Analyst",
    description: "Analysis roles.",
    title_synonyms: ["Business Analyst"],
    keywords: ["SQL"],
    min_years: 0,
    max_years: 2,
  },
];

export const PROFILE = {
  full_name: "Test Person",
  headline: null,
  years_experience: "1.5",
  skills: ["SQL", "Figma", "Python"],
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
  education: [{ degree: "B.Tech", institution: "Example Institute", end: "2023" }],
  certifications: [],
  anonymised_summary: "1.5 years of experience. Skills: SQL, Figma, Python.",
};
