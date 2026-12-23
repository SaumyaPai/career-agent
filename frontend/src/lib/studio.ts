/** Types and helpers for the resume studio (Phase 2). Mirrors backend/app/studio. */

import { ApiError, apiBaseUrl, errorMessage } from "./api";
import type { EducationItem, ExperienceItem, ProjectItem } from "./types";

export type Contact = {
  full_name: string | null;
  email: string | null;
  phone: string | null;
  location: string | null;
  links: string[];
};

export type ResumeContent = {
  contact: Contact;
  summary: string | null;
  experience: ExperienceItem[];
  projects: ProjectItem[];
  education: EducationItem[];
  skills: string[];
  certifications: string[];
};

export type VersionSummary = {
  id: string;
  name: string;
  parent_id: string | null;
  track_id: string | null;
  job_title: string | null;
  company: string | null;
  created_at: string;
  updated_at: string;
};

export type Version = VersionSummary & {
  job_description: string | null;
  content: ResumeContent;
};

export type CheckStatus = "pass" | "warn" | "fail";
export type Check = {
  id: string;
  category: string;
  status: CheckStatus;
  title: string;
  detail: string;
  fix: string;
  items: string[];
};
export type ScoreResult = {
  score: number;
  categories: { id: string; label: string; score: number }[];
  checks: Check[];
  keywords: {
    source: "job" | "track" | "none";
    found: { keyword: string; count: number }[];
    missing: string[];
  };
  file_checks: Check[];
};

export type Rewrite = {
  key: string;
  original: string;
  suggestion: string | null;
  reason: string;
};

export type Change = {
  section: string;
  kind: "added" | "removed" | "changed";
  label: string;
  before: string | null;
  after: string | null;
};
export type DiffResult = { against: { id: string; name: string } | null; changes: Change[] };

export const MAX_REWRITE = 12;

export function emptyContent(): ResumeContent {
  return {
    contact: { full_name: null, email: null, phone: null, location: null, links: [] },
    summary: null,
    experience: [],
    projects: [],
    education: [],
    skills: [],
    certifications: [],
  };
}

/** Blank strings become null and empty bullets are dropped, so saves stay tidy. */
export function cleanContent(c: ResumeContent): ResumeContent {
  const n = (v: string | null | undefined) => (v && v.trim() ? v.trim() : null);
  const bullets = (b: string[]) => b.map((x) => x.trim()).filter(Boolean);
  return {
    contact: {
      full_name: n(c.contact.full_name),
      email: n(c.contact.email),
      phone: n(c.contact.phone),
      location: n(c.contact.location),
      links: c.contact.links.map((l) => l.trim()).filter(Boolean),
    },
    summary: n(c.summary),
    experience: c.experience
      .filter((x) => x.title.trim() || x.company.trim())
      .map((x) => ({
        ...x,
        title: x.title.trim(),
        company: x.company.trim(),
        location: n(x.location),
        start: n(x.start),
        end: n(x.end),
        bullets: bullets(x.bullets),
      })),
    projects: c.projects
      .filter((p) => p.name.trim())
      .map((p) => ({ ...p, name: p.name.trim(), date: n(p.date), bullets: bullets(p.bullets) })),
    education: c.education
      .filter((e) => e.degree.trim() || e.institution.trim())
      .map((e) => ({
        ...e,
        degree: e.degree.trim(),
        institution: e.institution.trim(),
        field: n(e.field),
        start: n(e.start),
        end: n(e.end),
        score: n(e.score),
      })),
    skills: c.skills,
    certifications: c.certifications,
  };
}

/** Bullets for the guided "add a project" form. Missing results become placeholders. */
export function projectBullets(p: {
  what: string;
  why: string;
  tools: string[];
  result: string;
}): string[] {
  const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
  const strip = (s: string) => s.trim().replace(/[.\s]+$/, "");
  const what = strip(p.what);
  const why = strip(p.why);
  const result = strip(p.result);
  const out: string[] = [];
  if (what) {
    const verb = /^(built|created|made|designed|developed|automated|wrote)\b/i.test(what)
      ? cap(what)
      : `Built ${what.charAt(0).toLowerCase()}${what.slice(1)}`;
    const tools = p.tools.length ? ` using ${p.tools.join(", ")}` : "";
    out.push(`${verb}${tools}${why ? ` to ${why.charAt(0).toLowerCase()}${why.slice(1)}` : ""}.`);
  }
  out.push(result ? `${cap(result)}.` : "Saved [number] hours a week for [number] people.");
  return out;
}

/** Downloads a file from the API, or opens the share sheet on phones (Save to Files). */
export async function downloadFile(path: string, token: string): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${apiBaseUrl()}${path}`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }
  if (!res.ok) {
    const body: unknown = await res.json().catch(() => null);
    throw new ApiError(res.status, errorMessage(res.status, body));
  }
  const blob = await res.blob();
  const match = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") ?? "");
  const name = match?.[1] ?? "Resume";
  const file = new File([blob], name, { type: blob.type });
  const phone =
    typeof window.matchMedia === "function" && window.matchMedia("(pointer: coarse)").matches;
  if (phone && navigator.canShare?.({ files: [file] })) {
    try {
      await navigator.share({ files: [file], title: name });
      return;
    } catch (err) {
      if ((err as Error)?.name === "AbortError") return;
    }
  }
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
