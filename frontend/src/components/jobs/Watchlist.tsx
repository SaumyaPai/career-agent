"use client";

import { useEffect, useId, useState } from "react";
import { apiFetch } from "@/lib/api";
import type { WatchItem } from "@/lib/jobs";
import { btnSecondary, ErrorNote, input, label } from "../ui";

const ATS = [
  { id: "greenhouse", name: "Greenhouse", example: "boards.greenhouse.io/<name>" },
  { id: "lever", name: "Lever", example: "jobs.lever.co/<name>" },
  { id: "ashby", name: "Ashby", example: "jobs.ashbyhq.com/<name>" },
] as const;

/** Companies whose career pages are checked on every refresh. */
export function Watchlist({ token }: { token: string }) {
  const ids = { company: useId(), ats: useId(), slug: useId() };
  const [items, setItems] = useState<WatchItem[] | null>(null);
  const [company, setCompany] = useState("");
  const [ats, setAts] = useState<WatchItem["ats"]>("greenhouse");
  const [slug, setSlug] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch<WatchItem[]>("/me/watchlist", token, { signal: controller.signal }).then(
      setItems,
      (err: unknown) => {
        if ((err as Error)?.name !== "AbortError") setError((err as Error).message);
      },
    );
    return () => controller.abort();
  }, [token]);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      const w = await apiFetch<WatchItem>("/me/watchlist", token, {
        json: { company: company.trim(), ats, slug: slug.trim() },
      });
      setItems((cur) => [...(cur ?? []), w].sort((a, b) => a.company.localeCompare(b.company)));
      setNote(`Added ${w.company}: ${w.open_jobs ?? 0} open jobs right now.`);
      setCompany("");
      setSlug("");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function toggle(w: WatchItem) {
    setError(null);
    try {
      const updated = await apiFetch<WatchItem>(`/me/watchlist/${w.id}`, token, {
        method: "PATCH",
        json: { active: !w.active },
      });
      setItems((cur) => cur?.map((x) => (x.id === w.id ? updated : x)) ?? null);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function remove(w: WatchItem) {
    if (!window.confirm(`Stop checking ${w.company}?`)) return;
    setError(null);
    try {
      await apiFetch(`/me/watchlist/${w.id}`, token, { method: "DELETE" });
      setItems((cur) => cur?.filter((x) => x.id !== w.id) ?? null);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  const example = ATS.find((a) => a.id === ats)?.example;
  return (
    <div>
      <p className="text-muted">
        Their career pages are checked each time you refresh. Turn off the ones you don&apos;t want.
      </p>
      {items === null && !error && <p className="mt-3 text-muted">Loading…</p>}
      {items && items.length === 0 && <p className="mt-3 text-muted">No companies yet.</p>}
      {items && items.length > 0 && (
        <ul className="mt-3 divide-y divide-line rounded-xl border border-line">
          {items.map((w) => (
            <li key={w.id} className="flex items-center gap-2 px-3 py-1">
              <label className="flex min-h-11 flex-1 items-center gap-3">
                <input
                  type="checkbox"
                  className="size-5 accent-brand"
                  checked={w.active}
                  onChange={() => void toggle(w)}
                />
                <span className={w.active ? "" : "text-muted line-through"}>{w.company}</span>
                <span className="text-xs text-muted">{w.ats}</span>
              </label>
              <button
                type="button"
                className="min-h-11 min-w-11 rounded-lg text-muted hover:text-red-700"
                aria-label={`Remove ${w.company}`}
                onClick={() => void remove(w)}
              >
                ✕
              </button>
            </li>
          ))}
        </ul>
      )}

      <form onSubmit={add} className="mt-5 space-y-3">
        <h3 className="font-semibold">Add a company</h3>
        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label htmlFor={ids.company} className={label}>
              Company
            </label>
            <input
              id={ids.company}
              className={input}
              value={company}
              onChange={(e) => setCompany(e.target.value)}
              required
              maxLength={120}
            />
          </div>
          <div>
            <label htmlFor={ids.ats} className={label}>
              Careers site
            </label>
            <select
              id={ids.ats}
              className={input}
              value={ats}
              onChange={(e) => setAts(e.target.value as WatchItem["ats"])}
            >
              {ATS.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor={ids.slug} className={label}>
              Name in the link
            </label>
            <input
              id={ids.slug}
              className={input}
              value={slug}
              onChange={(e) => setSlug(e.target.value)}
              required
              pattern="[A-Za-z0-9._\-]{1,80}"
              autoCapitalize="none"
              autoCorrect="off"
            />
          </div>
        </div>
        <p className="text-sm text-muted">
          Open the company&apos;s careers page. If the link looks like {example}, choose{" "}
          {ATS.find((a) => a.id === ats)?.name} and type the name part.
        </p>
        <button type="submit" className={btnSecondary} disabled={busy}>
          {busy ? "Checking their page…" : "Add company"}
        </button>
        {note && (
          <p role="status" className="text-sm">
            {note}
          </p>
        )}
        <ErrorNote>{error}</ErrorNote>
      </form>
    </div>
  );
}

export function LinkedInLinks({ token }: { token: string }) {
  const [groups, setGroups] = useState<
    { track_id: string; track_name: string; links: { label: string; url: string }[] }[] | null
  >(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch<typeof groups>("/me/jobs/linkedin-links", token, { signal: controller.signal }).then(
      setGroups,
      (err: unknown) => {
        if ((err as Error)?.name !== "AbortError") setError((err as Error).message);
      },
    );
    return () => controller.abort();
  }, [token]);

  return (
    <div>
      <p className="text-muted">
        LinkedIn doesn&apos;t let apps search its jobs, so these open LinkedIn with your filters set
        (past week, entry level). Found one you like? Add it below with screenshots.
      </p>
      <ErrorNote>{error}</ErrorNote>
      {groups?.map((g) => (
        <div key={g.track_id} className="mt-4">
          <h3 className="font-semibold">{g.track_name}</h3>
          <ul className="mt-2 flex flex-wrap gap-2">
            {g.links.map((l) => (
              <li key={l.url}>
                <a
                  href={l.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={`${btnSecondary} text-sm`}
                >
                  {l.label} ↗
                </a>
              </li>
            ))}
          </ul>
        </div>
      ))}
      {groups && groups.length === 0 && (
        <p className="mt-3 text-muted">
          Turn on a job track to get links.{" "}
          <a href="/tracks" className="text-brand underline">
            Job tracks
          </a>
        </p>
      )}
    </div>
  );
}
