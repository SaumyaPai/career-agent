"use client";

import { useCallback, useEffect, useId, useState } from "react";
import { apiFetch } from "@/lib/api";
import {
  activeFilterCount,
  type Filters,
  type JobDetail,
  type JobList,
  type JobRow,
  jobsQuery,
  NO_FILTERS,
  place,
  postedLabel,
  type RunStats,
  refreshSummary,
  statusLabel,
} from "@/lib/jobs";
import type { readScreenshots } from "@/lib/ocr";
import type { Track } from "@/lib/types";
import { RequireLogin } from "./AppShell";
import { AddJob } from "./jobs/AddJob";
import { FitBadge, JobDetailView } from "./jobs/JobDetailView";
import { LinkedInLinks, Watchlist } from "./jobs/Watchlist";
import { btnPrimary, btnSecondary, Card, ErrorNote, input, label } from "./ui";

const PAGE = 50; // jobs per page, as the server sends them

function FilterBar({
  filters,
  setFilters,
  tracks,
  cities,
}: {
  filters: Filters;
  setFilters: (f: Filters) => void;
  tracks: Track[];
  cities: string[];
}) {
  const ids = { q: useId(), track: useId(), city: useId(), days: useId(), fit: useId() };
  const set = (patch: Partial<Filters>) => setFilters({ ...filters, ...patch });
  const count = activeFilterCount(filters);
  return (
    <div className="space-y-3">
      <div>
        <label htmlFor={ids.q} className="sr-only">
          Search title or company
        </label>
        <input
          id={ids.q}
          type="search"
          className={input}
          placeholder="Search title or company"
          value={filters.q}
          onChange={(e) => set({ q: e.target.value })}
        />
      </div>
      <details className="rounded-xl border border-line" open={count > 0 || undefined}>
        <summary className="flex min-h-11 cursor-pointer items-center px-3 font-semibold">
          Filters{count > 0 ? ` (${count})` : ""}
        </summary>
        <div className="grid gap-3 px-3 pb-3 sm:grid-cols-2">
          <div>
            <label htmlFor={ids.track} className={label}>
              Job track
            </label>
            <select
              id={ids.track}
              className={input}
              value={filters.track_id}
              onChange={(e) => set({ track_id: e.target.value })}
            >
              <option value="">All tracks</option>
              {tracks.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor={ids.city} className={label}>
              City
            </label>
            <select
              id={ids.city}
              className={input}
              value={filters.city}
              onChange={(e) => set({ city: e.target.value })}
            >
              <option value="">Any city</option>
              {cities.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor={ids.days} className={label}>
              Posted
            </label>
            <select
              id={ids.days}
              className={input}
              value={filters.days}
              onChange={(e) => set({ days: e.target.value })}
            >
              <option value="">Any time (last 14 days)</option>
              <option value="1">Last 24 hours</option>
              <option value="3">Last 3 days</option>
              <option value="7">Last week</option>
            </select>
          </div>
          <div>
            <label htmlFor={ids.fit} className={label}>
              Fit
            </label>
            <select
              id={ids.fit}
              className={input}
              value={filters.min_fit}
              onChange={(e) => set({ min_fit: e.target.value })}
            >
              <option value="">Any fit</option>
              <option value="45">Maybe and better (45+)</option>
              <option value="60">Good and better (60+)</option>
              <option value="75">Great fit only (75+)</option>
            </select>
          </div>
          <label className="flex min-h-11 items-center gap-3">
            <input
              type="checkbox"
              className="size-5 accent-brand"
              checked={filters.remote}
              onChange={(e) => set({ remote: e.target.checked })}
            />
            Remote only
          </label>
          <label className="flex min-h-11 items-center gap-3">
            <input
              type="checkbox"
              className="size-5 accent-brand"
              checked={filters.saas}
              onChange={(e) => set({ saas: e.target.checked })}
            />
            SaaS companies only
          </label>
          {count > 0 && (
            <button
              type="button"
              className={`${btnSecondary} sm:col-span-2`}
              onClick={() => setFilters({ ...NO_FILTERS, q: filters.q })}
            >
              Clear filters
            </button>
          )}
        </div>
      </details>
    </div>
  );
}

function JobItem({
  token,
  job,
  onChanged,
  onHidden,
}: {
  token: string;
  job: JobRow;
  onChanged: () => void;
  onHidden: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [detail, setDetail] = useState<JobDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const panelId = useId();

  async function toggle() {
    const next = !open;
    setOpen(next);
    if (next && !detail) {
      try {
        setDetail(await apiFetch<JobDetail>(`/me/jobs/${job.id}`, token));
      } catch (err) {
        setError((err as Error).message);
      }
    }
  }

  return (
    <li className="py-1">
      <button
        type="button"
        className="flex w-full items-start gap-3 rounded-xl px-1 py-3 text-left hover:bg-band"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => void toggle()}
      >
        <span className="min-w-0 flex-1">
          <span className="block font-semibold">{job.title}</span>
          <span className="block text-sm">{job.company}</span>
          <span className="block text-sm text-muted">
            {[place(job), postedLabel(job.posted_at ?? job.first_seen), job.track_name]
              .filter(Boolean)
              .join(" · ")}
          </span>
          {job.application_status && (
            <span className="mt-1 inline-block rounded-full border border-line px-2 text-xs">
              {statusLabel(job.application_status)}
            </span>
          )}
        </span>
        <FitBadge score={job.fit} />
      </button>
      {open && (
        <div id={panelId} className="px-1 pb-4">
          <ErrorNote>{error}</ErrorNote>
          {!detail && !error && <p className="text-muted">Loading…</p>}
          {detail && (
            <JobDetailView token={token} detail={detail} onSaved={onChanged} onHidden={onHidden} />
          )}
        </div>
      )}
    </li>
  );
}

export function JobsScreen({
  token,
  readImages,
}: {
  token: string;
  readImages?: typeof readScreenshots;
}) {
  const [tracks, setTracks] = useState<Track[] | null>(null);
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [query, setQuery] = useState(NO_FILTERS);
  const [data, setData] = useState<JobList | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshError, setRefreshError] = useState<string | null>(null);
  const [lastStats, setLastStats] = useState<RunStats | null>(null);
  const [reload, setReload] = useState(0);

  // Typing in search waits a moment before asking the server.
  useEffect(() => {
    const t = setTimeout(
      () => {
        if (filters !== query) setLoading(true);
        setQuery(filters);
      },
      filters.q === query.q ? 0 : 400,
    );
    return () => clearTimeout(t);
  }, [filters, query]);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch<Track[]>("/me/tracks", token, { signal: controller.signal }).then(
      (t) => setTracks(t.filter((x) => x.active)),
      () => setTracks([]),
    );
    return () => controller.abort();
  }, [token]);

  const fetchPage = useCallback(
    (q: Filters, p: number, signal?: AbortSignal) =>
      apiFetch<JobList>(`/me/jobs${jobsQuery(q, p)}`, token, { signal }),
    [token],
  );

  useEffect(() => {
    const controller = new AbortController();
    fetchPage(query, 1, controller.signal).then(
      (res) => {
        setData(res);
        setError(null);
        setLoading(false);
      },
      (err: unknown) => {
        if ((err as Error)?.name === "AbortError") return;
        setError((err as Error).message);
        setLoading(false);
      },
    );
    return () => controller.abort();
  }, [query, reload, fetchPage]);

  function reloadList() {
    setLoading(true);
    setReload((n) => n + 1);
  }

  async function showMore() {
    if (!data) return;
    setLoading(true);
    try {
      const res = await fetchPage(query, Math.floor(data.jobs.length / PAGE) + 1);
      setData((cur) => (cur ? { ...res, jobs: [...cur.jobs, ...res.jobs] } : res));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  async function refresh() {
    setRefreshing(true);
    setRefreshError(null);
    try {
      const stats = await apiFetch<RunStats>("/me/jobs/refresh", token, { method: "POST" });
      setLastStats(stats);
      reloadList();
    } catch (err) {
      setRefreshError((err as Error).message);
    } finally {
      setRefreshing(false);
    }
  }

  function removeJob(id: string) {
    setData((cur) =>
      cur ? { ...cur, jobs: cur.jobs.filter((j) => j.id !== id), total: cur.total - 1 } : cur,
    );
  }

  const stats = lastStats ?? data?.last_run?.stats ?? null;
  const summary = stats ? refreshSummary(stats) : null;
  const noTracks = tracks !== null && tracks.length === 0;

  return (
    <div className="space-y-6">
      <Card title="Matching jobs">
        {noTracks ? (
          <p>
            Choose the roles you want first:{" "}
            <a href="/tracks" className="font-semibold text-brand underline">
              Job tracks
            </a>
            .
          </p>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                className={btnPrimary}
                onClick={() => void refresh()}
                disabled={refreshing}
              >
                {refreshing ? "Finding jobs…" : "Refresh jobs"}
              </button>
              <span className="text-sm text-muted" role="status">
                {refreshing
                  ? "Checking job sites and career pages. This takes up to a minute."
                  : data?.last_run
                    ? `Last refreshed ${postedLabel(data.last_run.started_at)}`
                    : "Not refreshed yet"}
              </span>
            </div>
            <ErrorNote>{refreshError}</ErrorNote>
            {summary && (
              <div className="mt-3 text-sm" data-testid="refresh-summary">
                <p>{summary.line}</p>
                {summary.problems.length > 0 && (
                  <details className="mt-1">
                    <summary className="min-h-11 cursor-pointer py-2 text-muted">
                      {summary.problems.length} source
                      {summary.problems.length === 1 ? "" : "s"} had a problem (the rest worked)
                    </summary>
                    <ul className="list-disc pl-5 text-muted">
                      {summary.problems.map((p) => (
                        <li key={p}>{p}</li>
                      ))}
                    </ul>
                  </details>
                )}
              </div>
            )}

            <div className="mt-5">
              <FilterBar
                filters={filters}
                setFilters={setFilters}
                tracks={tracks ?? []}
                cities={data?.cities ?? []}
              />
            </div>

            <ErrorNote>{error}</ErrorNote>
            {data && (
              <p className="mt-4 text-sm text-muted">
                {data.total === 1 ? "1 job" : `${data.total} jobs`}, best fit first
              </p>
            )}
            {data && data.jobs.length === 0 && !loading && (
              <p className="mt-2">
                {data.last_run
                  ? "No jobs match these filters. Try clearing some."
                  : "Tap Refresh jobs to find roles for your tracks."}
              </p>
            )}
            {data && data.jobs.length > 0 && (
              <ul className="mt-2 divide-y divide-line" aria-label="Jobs">
                {data.jobs.map((j) => (
                  <JobItem
                    key={j.id}
                    token={token}
                    job={j}
                    onChanged={reloadList}
                    onHidden={() => removeJob(j.id)}
                  />
                ))}
              </ul>
            )}
            {loading && <p className="mt-3 text-muted">Loading…</p>}
            {data && data.jobs.length < data.total && !loading && (
              <button
                type="button"
                className={`${btnSecondary} mt-3 w-full`}
                onClick={() => void showMore()}
              >
                Show more
              </button>
            )}
          </>
        )}
      </Card>

      <Card title="Add a job you found">
        <p className="mb-3 text-muted">
          Seen a role on LinkedIn or got a referral? Paste it or add screenshots to get a fit check.
        </p>
        <AddJob token={token} readImages={readImages} onAdded={reloadList} />
      </Card>

      <Card title="Search on LinkedIn">
        <LinkedInLinks token={token} />
      </Card>

      <Card title="Companies you follow">
        <Watchlist token={token} />
      </Card>
    </div>
  );
}

export function JobsRoute() {
  return <RequireLogin>{(token) => <JobsScreen token={token} />}</RequireLogin>;
}
