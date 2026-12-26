"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { apiFetch } from "@/lib/api";
import {
  type Application,
  fitLabel,
  fitTone,
  type JobDetail,
  place,
  postedLabel,
  sourceName,
  statusLabel,
} from "@/lib/jobs";
import { btnPrimary, btnSecondary, ErrorNote } from "../ui";

export function FitBadge({ score }: { score: number }) {
  return (
    <span
      className={`inline-flex shrink-0 items-baseline gap-1 rounded-full px-3 py-1 text-sm font-semibold ${fitTone(score)}`}
    >
      <span data-testid="fit-score">{score}</span>
      <span className="font-normal">· {fitLabel(score)}</span>
    </span>
  );
}

/** Reasons, gaps and actions for one job: open it, save it, tailor a resume, hide it. */
export function JobDetailView({
  token,
  detail,
  onSaved,
  onHidden,
}: {
  token: string;
  detail: JobDetail;
  onSaved?: (a: Application) => void;
  onHidden?: () => void;
}) {
  const router = useRouter();
  const { job, matches } = detail;
  const best = matches[0];
  const [application, setApplication] = useState(detail.application);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showText, setShowText] = useState(false);

  async function run(what: string, fn: () => Promise<void>) {
    setBusy(what);
    setError(null);
    try {
      await fn();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(null);
    }
  }

  const save = () =>
    run("save", async () => {
      const a = await apiFetch<Application>("/me/applications", token, {
        json: { job_id: job.id, track_id: best?.track_id },
      });
      setApplication(a);
      onSaved?.(a);
    });

  const tailor = () =>
    run("tailor", async () => {
      await apiFetch(`/me/jobs/${job.id}/tailor`, token, {
        json: { track_id: best?.track_id },
      });
      router.push("/resume");
    });

  const hide = () =>
    run("hide", async () => {
      await apiFetch(`/me/jobs/${job.id}/hide`, token, { json: { hidden: true } });
      onHidden?.();
    });

  const facts = [
    place(job),
    job.salary,
    job.min_years != null ? `${Number(job.min_years)}+ years asked` : null,
    job.posted_at ? `Posted ${postedLabel(job.posted_at)}` : null,
  ].filter(Boolean);

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted">{facts.join(" · ")}</p>

      {matches.map((m) => (
        <div key={m.track_id} className="rounded-xl bg-band p-4">
          <div className="flex flex-wrap items-center gap-2">
            <FitBadge score={m.fit} />
            <span className="text-sm text-muted">
              for {m.track_name}
              {m.ai_score != null ? " · checked by AI" : ""}
            </span>
          </div>
          {m.reasons.length > 0 && (
            <>
              <h4 className="mt-3 text-sm font-semibold">Why it fits</h4>
              <ul className="mt-1 list-disc space-y-1 pl-5">
                {m.reasons.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
            </>
          )}
          {m.gaps.length > 0 && (
            <>
              <h4 className="mt-3 text-sm font-semibold">Gaps</h4>
              <ul className="mt-1 list-disc space-y-1 pl-5">
                {m.gaps.map((g) => (
                  <li key={g}>{g}</li>
                ))}
              </ul>
            </>
          )}
        </div>
      ))}

      <div className="flex flex-wrap gap-2">
        {job.url && (
          <a href={job.url} target="_blank" rel="noopener noreferrer" className={btnPrimary}>
            Open job ↗
          </a>
        )}
        {application ? (
          <a href="/tracker" className={btnSecondary}>
            In tracker: {statusLabel(application.status)}
          </a>
        ) : (
          <button type="button" className={btnSecondary} onClick={save} disabled={!!busy}>
            {busy === "save" ? "Saving…" : "Save to tracker"}
          </button>
        )}
        <button type="button" className={btnSecondary} onClick={tailor} disabled={!!busy}>
          {busy === "tailor" ? "Making a copy…" : "Tailor resume"}
        </button>
        {onHidden && (
          <button type="button" className={btnSecondary} onClick={hide} disabled={!!busy}>
            {busy === "hide" ? "Hiding…" : "Not for me"}
          </button>
        )}
      </div>
      <ErrorNote>{error}</ErrorNote>

      {job.description && (
        <div>
          <button
            type="button"
            className="min-h-11 font-semibold text-brand underline-offset-4 hover:underline"
            aria-expanded={showText}
            onClick={() => setShowText((s) => !s)}
          >
            {showText ? "Hide job description" : "Show job description"}
          </button>
          {showText && (
            <p className="mt-2 max-h-96 overflow-y-auto whitespace-pre-line rounded-xl border border-line p-3 text-sm">
              {job.description}
            </p>
          )}
        </div>
      )}
      {job.sources.length > 0 && (
        <p className="text-xs text-muted">
          Found on {[...new Set(job.sources.map((s) => sourceName(s.source)))].join(", ")}
        </p>
      )}
    </div>
  );
}
