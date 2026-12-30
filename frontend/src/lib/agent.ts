/** Types for the daily digest, settings and invites. */

export type DigestJob = {
  id: string;
  title: string;
  company: string;
  place: string;
  fit: number;
  url: string | null;
  reason: string | null;
};

export type DigestContent = {
  date: string;
  headline: string;
  tracks: { track_id: string; name: string; jobs: DigestJob[] }[];
  follow_ups: {
    id: string;
    job_id: string;
    title: string;
    company: string;
    status: string;
    follow_up: string;
  }[];
  new_jobs: number;
  empty: boolean;
};

export type Digest = {
  id: string;
  digest_date: string;
  content: DigestContent;
  sent: { push?: { sent: number }; email?: boolean };
  created_at: string;
};

export type AgentSettings = {
  digest_hour: number;
  timezone: string;
  push_enabled: boolean;
  email_enabled: boolean;
  paused: boolean;
  push_devices: number;
  email_available: boolean;
  is_owner: boolean;
};

export type Invite = { code: string; note: string | null; used: boolean; created_at: string };
export type InviteList = {
  invites: Invite[];
  users: number;
  max_users: number;
  signup_ready: boolean;
};

/** 7 -> "7:00 am", 13 -> "1:00 pm". */
export function hourLabel(h: number): string {
  const suffix = h < 12 ? "am" : "pm";
  const twelve = h % 12 === 0 ? 12 : h % 12;
  return `${twelve}:00 ${suffix}`;
}

/** "Tuesday, 30 December" from 2026-12-30. */
export function dayLabel(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("en-IN", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });
}

export function localDate(now: Date = new Date()): string {
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 10);
}

export function browserTimezone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Kolkata";
  } catch {
    return "Asia/Kolkata";
  }
}
