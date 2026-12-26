/** Types and small helpers for the Jobs and Tracker screens. */

export type Source = { source: string; id: string; url?: string | null };

export type JobRow = {
  id: string;
  title: string;
  company: string;
  location: string | null;
  city: string | null;
  remote: boolean;
  url: string | null;
  posted_at: string | null;
  first_seen: string;
  salary: string | null;
  seniority: string | null;
  min_years: number | string | null;
  sources: Source[];
  track_id: string;
  track_name: string | null;
  rule_score: number;
  ai_score: number | null;
  fit: number;
  reasons: string[];
  gaps: string[];
  application_status: Status | null;
};

export type RunStats = {
  sources: Record<string, { calls: number; jobs: number; errors: string[] }>;
  fetched: number;
  unique: number;
  matched: number;
  new: number;
  ai_scored: number;
  jsearch_skipped?: boolean;
};

export type JobList = {
  jobs: JobRow[];
  total: number;
  cities: string[];
  last_run: { started_at: string; stats: RunStats } | null;
};

export type Match = {
  track_id: string;
  track_name: string;
  rule_score: number;
  ai_score: number | null;
  fit: number;
  reasons: string[];
  gaps: string[];
};

export type JobDetail = {
  job: Omit<
    JobRow,
    | "track_id"
    | "track_name"
    | "fit"
    | "reasons"
    | "gaps"
    | "rule_score"
    | "ai_score"
    | "application_status"
    | "first_seen"
  > & {
    description: string | null;
    employment_type: string | null;
  };
  matches: Match[];
  application: Application | null;
};

export const STATUSES = [
  { id: "saved", label: "Saved" },
  { id: "applied", label: "Applied" },
  { id: "referral", label: "Referral asked" },
  { id: "interview", label: "Interview" },
  { id: "offer", label: "Offer" },
  { id: "rejected", label: "Rejected" },
] as const;
export type Status = (typeof STATUSES)[number]["id"];

export function statusLabel(s: Status): string {
  return STATUSES.find((x) => x.id === s)?.label ?? s;
}

export type Application = {
  id: string;
  job_id: string;
  track_id: string | null;
  status: Status;
  notes: string | null;
  follow_up: string | null;
  resume_version_id: string | null;
  applied_at: string | null;
  created_at: string;
  updated_at: string;
};

export type TrackerItem = Application & {
  title: string;
  company: string;
  city: string | null;
  remote: boolean;
  url: string | null;
  location: string | null;
  track_name: string | null;
};

export type WatchItem = {
  id: string;
  company: string;
  ats: "greenhouse" | "lever" | "ashby";
  slug: string;
  active: boolean;
  open_jobs?: number;
};

export type LinkedInGroup = {
  track_id: string;
  track_name: string;
  links: { label: string; url: string }[];
};

export type Filters = {
  track_id: string;
  city: string;
  remote: boolean;
  days: string;
  min_fit: string;
  saas: boolean;
  q: string;
};

export const NO_FILTERS: Filters = {
  track_id: "",
  city: "",
  remote: false,
  days: "",
  min_fit: "",
  saas: false,
  q: "",
};

export function jobsQuery(f: Filters, page = 1): string {
  const p = new URLSearchParams();
  if (f.track_id) p.set("track_id", f.track_id);
  if (f.city) p.set("city", f.city);
  if (f.remote) p.set("remote", "true");
  if (f.days) p.set("days", f.days);
  if (f.min_fit) p.set("min_fit", f.min_fit);
  if (f.saas) p.set("saas", "true");
  if (f.q.trim()) p.set("q", f.q.trim());
  if (page > 1) p.set("page", String(page));
  const s = p.toString();
  return s ? `?${s}` : "";
}

export function activeFilterCount(f: Filters): number {
  return Object.entries(f).filter(([k, v]) => k !== "q" && v !== "" && v !== false).length;
}

export function fitLabel(score: number): string {
  if (score >= 75) return "Great fit";
  if (score >= 60) return "Good fit";
  if (score >= 45) return "Maybe";
  return "Low fit";
}

export function fitTone(score: number): string {
  if (score >= 75) return "bg-green-100 text-green-900 dark:bg-green-950 dark:text-green-100";
  if (score >= 60) return "bg-band text-brand";
  if (score >= 45) return "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-100";
  return "bg-band text-muted";
}

export function place(job: { city: string | null; remote: boolean; location: string | null }) {
  const where = job.city && job.city !== "India" ? job.city : job.location || job.city || "";
  if (job.remote) return where && !/remote/i.test(where) ? `Remote · ${where}` : "Remote";
  return where || "Location not given";
}

/** "today", "yesterday", "5 days ago". */
export function postedLabel(iso: string | null, now: Date = new Date()): string {
  if (!iso) return "";
  const days = Math.floor((now.getTime() - new Date(iso).getTime()) / 86_400_000);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  return `${days} days ago`;
}

const SOURCE_NAMES: Record<string, string> = {
  adzuna: "Adzuna",
  jsearch: "JSearch",
  greenhouse: "Greenhouse",
  lever: "Lever",
  ashby: "Ashby",
  manual: "added by you",
};

export function sourceName(s: string): string {
  return SOURCE_NAMES[s] ?? s;
}

/** One line on what a refresh found, and any source problems. */
export function refreshSummary(stats: RunStats): { line: string; problems: string[] } {
  const problems = Object.entries(stats.sources).flatMap(([src, s]) =>
    s.errors.map((e) => `${sourceName(src)} — ${e}`),
  );
  const jobs = stats.new === 1 ? "1 new job" : `${stats.new} new jobs`;
  const parts = [`${jobs} (${stats.matched} matching your tracks)`];
  if (stats.ai_scored) parts.push(`${stats.ai_scored} checked by AI`);
  return { line: parts.join(" · "), problems };
}

export function groupByStatus<T extends { status: Status }>(items: T[]) {
  return STATUSES.map((s) => ({ ...s, items: items.filter((i) => i.status === s.id) }));
}

/** Today's date as yyyy-mm-dd in the phone's own time zone. */
export function today(now: Date = new Date()): string {
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 10);
}
