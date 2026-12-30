"use client";

import { useEffect, useState } from "react";
import { type Digest, type DigestJob, dayLabel, localDate } from "@/lib/agent";
import { apiFetch } from "@/lib/api";
import type { JobDetail } from "@/lib/jobs";
import { RequireLogin } from "./AppShell";
import { FitBadge, JobDetailView } from "./jobs/JobDetailView";
import { btnPrimary, Card, ErrorNote } from "./ui";

function DigestJobItem({ token, job }: { token: string; job: DigestJob }) {
  const [open, setOpen] = useState(false);
  const [detail, setDetail] = useState<JobDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function toggle() {
    setOpen((o) => !o);
    if (!detail) {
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
        onClick={() => void toggle()}
      >
        <span className="min-w-0 flex-1">
          <span className="block font-semibold">{job.title}</span>
          <span className="block text-sm">
            {job.company}
            {job.place ? ` · ${job.place}` : ""}
          </span>
          {job.reason && <span className="block text-sm text-muted">{job.reason}</span>}
        </span>
        <FitBadge score={job.fit} />
      </button>
      {open && (
        <div className="px-1 pb-4">
          <ErrorNote>{error}</ErrorNote>
          {!detail && !error && <p className="text-muted">Loading…</p>}
          {detail && <JobDetailView token={token} detail={detail} />}
        </div>
      )}
    </li>
  );
}

export function TodayScreen({ token }: { token: string }) {
  const [digest, setDigest] = useState<Digest | null | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch<Digest | null>("/me/digest", token, { signal: controller.signal }).then(
      setDigest,
      (err: unknown) => {
        if ((err as Error)?.name !== "AbortError") setError((err as Error).message);
      },
    );
    return () => controller.abort();
  }, [token]);

  async function runNow() {
    setRunning(true);
    setError(null);
    try {
      setDigest(await apiFetch<Digest>("/me/digest/run", token, { method: "POST" }));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setRunning(false);
    }
  }

  if (digest === undefined && !error) return <p className="text-muted">Loading…</p>;
  const isToday = digest?.digest_date === localDate();
  const c = digest?.content;

  return (
    <div className="space-y-6">
      {!isToday && (
        <Card title="Today's digest isn't ready yet">
          <p>
            It arrives every morning at the time set in{" "}
            <a href="/settings" className="font-semibold text-brand underline">
              Settings
            </a>
            . Want it now?
          </p>
          <button
            type="button"
            className={`${btnPrimary} mt-3`}
            onClick={() => void runNow()}
            disabled={running}
          >
            {running ? "Finding today's jobs… (up to a minute)" : "Make today's digest now"}
          </button>
        </Card>
      )}
      <ErrorNote>{error}</ErrorNote>

      {c && (
        <>
          <div>
            <p className="text-sm text-muted">
              {isToday ? "Today" : "Last digest"} · {dayLabel(c.date)}
            </p>
            <h2 className="text-2xl font-semibold" data-testid="digest-headline">
              {c.headline}
            </h2>
          </div>
          {c.follow_ups.length > 0 && (
            <Card title="Follow-ups due">
              <ul className="divide-y divide-line">
                {c.follow_ups.map((f) => (
                  <li key={f.id} className="py-2">
                    <span className="font-semibold">{f.title}</span> · {f.company}
                    <span className="block text-sm text-muted">Due {f.follow_up}</span>
                  </li>
                ))}
              </ul>
              <a
                href="/tracker"
                className="mt-2 inline-flex min-h-11 items-center font-semibold text-brand underline"
              >
                Open tracker
              </a>
            </Card>
          )}
          {c.tracks
            .filter((t) => t.jobs.length > 0)
            .map((t) => (
              <Card key={t.track_id} title={t.name} id={`digest-${t.track_id}`}>
                <ul className="divide-y divide-line">
                  {t.jobs.map((j) => (
                    <DigestJobItem key={j.id} token={token} job={j} />
                  ))}
                </ul>
              </Card>
            ))}
          {c.empty && (
            <p className="text-muted">
              No new matches above 40 fit today. See every job on the{" "}
              <a href="/jobs" className="font-semibold text-brand underline">
                Jobs
              </a>{" "}
              page.
            </p>
          )}
          <p className="text-sm text-muted">
            Tips to read and a post idea join this digest in the next phases.
          </p>
        </>
      )}
    </div>
  );
}

export function TodayRoute() {
  return <RequireLogin>{(token) => <TodayScreen token={token} />}</RequireLogin>;
}
