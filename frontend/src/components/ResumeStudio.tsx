"use client";

import { useCallback, useEffect, useId, useState } from "react";
import { apiFetch } from "@/lib/api";
import {
  cleanContent,
  type DiffResult,
  downloadFile,
  type ResumeContent,
  type Rewrite,
  type ScoreResult,
  type Version,
  type VersionSummary,
} from "@/lib/studio";
import type { Track } from "@/lib/types";
import { RequireLogin } from "./AppShell";
import { DiffPanel } from "./studio/DiffPanel";
import { Editor } from "./studio/Editor";
import { ScorePanel } from "./studio/ScorePanel";
import { btnPrimary, btnSecondary, Card, ErrorNote, input, label } from "./ui";

const BASE = "/me/resume-versions";
type Source = "profile" | "blank" | "copy";

function NewVersionForm({
  token,
  tracks,
  current,
  onCreated,
  onCancel,
}: {
  token: string;
  tracks: Track[];
  current: Version | null;
  onCreated: (v: Version) => void;
  onCancel?: () => void;
}) {
  const ids = { name: useId(), track: useId(), title: useId(), company: useId() };
  const [name, setName] = useState(current ? "" : "Main resume");
  const [source, setSource] = useState<Source>(current ? "copy" : "profile");
  const [trackId, setTrackId] = useState(current?.track_id ?? tracks[0]?.id ?? "");
  const [jobTitle, setJobTitle] = useState("");
  const [company, setCompany] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const finalName = name.trim() || [jobTitle, company].filter(Boolean).join(" · ").trim();
    if (!finalName) {
      setError("Give this version a name, e.g. “APM at Razorpay”.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const v = await apiFetch<Version>(BASE, token, {
        json: {
          name: finalName.slice(0, 80),
          source,
          copy_from: source === "copy" ? current?.id : undefined,
          track_id: trackId || undefined,
          job_title: jobTitle.trim() || undefined,
          company: company.trim() || undefined,
        },
      });
      onCreated(v);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const options: { value: Source; text: string; hint: string }[] = [
    ...(current
      ? [
          {
            value: "copy" as const,
            text: `A copy of “${current.name}”`,
            hint: "Best for tailoring to one job.",
          },
        ]
      : []),
    { value: "profile", text: "My uploaded resume", hint: "Fills everything from your Profile." },
    { value: "blank", text: "Blank", hint: "Start from scratch." },
  ];

  return (
    <Card title={current ? "New version" : "Create your first resume version"}>
      {!current && (
        <p className="mb-4 text-muted">
          Keep one main resume, then copy it for each job you apply to. Each copy shows what you
          changed.
        </p>
      )}
      <form onSubmit={submit} className="space-y-4" noValidate>
        <fieldset>
          <legend className={label}>Start from</legend>
          <div className="mt-1 space-y-1">
            {options.map((o) => (
              <label key={o.value} className="flex min-h-11 items-start gap-3 py-1">
                <input
                  type="radio"
                  name="source"
                  value={o.value}
                  checked={source === o.value}
                  onChange={() => setSource(o.value)}
                  className="mt-1 h-5 w-5 accent-brand"
                />
                <span>
                  <span className="font-semibold">{o.text}</span>
                  <span className="block text-sm text-muted">{o.hint}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor={ids.title} className={label}>
              Job title <span className="font-normal text-muted">(optional)</span>
            </label>
            <input
              id={ids.title}
              value={jobTitle}
              onChange={(e) => setJobTitle(e.target.value)}
              maxLength={120}
              className={input}
            />
          </div>
          <div>
            <label htmlFor={ids.company} className={label}>
              Company <span className="font-normal text-muted">(optional)</span>
            </label>
            <input
              id={ids.company}
              value={company}
              onChange={(e) => setCompany(e.target.value)}
              maxLength={120}
              className={input}
            />
          </div>
        </div>
        <div>
          <label htmlFor={ids.name} className={label}>
            Version name
          </label>
          <input
            id={ids.name}
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={80}
            placeholder={[jobTitle, company].filter(Boolean).join(" · ") || "APM at Razorpay"}
            className={input}
          />
        </div>
        {tracks.length > 0 && (
          <div>
            <label htmlFor={ids.track} className={label}>
              Job track for keywords
            </label>
            <select
              id={ids.track}
              value={trackId}
              onChange={(e) => setTrackId(e.target.value)}
              className={input}
            >
              <option value="">None</option>
              {tracks.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </div>
        )}
        <ErrorNote>{error}</ErrorNote>
        <div className="flex flex-wrap gap-3">
          <button type="submit" className={btnPrimary} disabled={busy}>
            {busy ? "Creating…" : "Create version"}
          </button>
          {onCancel && (
            <button type="button" className={btnSecondary} onClick={onCancel}>
              Cancel
            </button>
          )}
        </div>
      </form>
    </Card>
  );
}

export function ResumeStudio({ token }: { token: string }) {
  const pickerId = useId();
  const [versions, setVersions] = useState<VersionSummary[] | null>(null);
  const [tracks, setTracks] = useState<Track[]>([]);
  const [version, setVersion] = useState<Version | null>(null);
  const [content, setContent] = useState<ResumeContent | null>(null);
  const [dirty, setDirty] = useState(false);
  const [creating, setCreating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [score, setScore] = useState<ScoreResult | null>(null);
  const [scoring, setScoring] = useState(false);
  const [scoreError, setScoreError] = useState<string | null>(null);
  const [diff, setDiff] = useState<DiffResult | null>(null);
  const [exporting, setExporting] = useState<string | null>(null);

  const open = useCallback(
    async (id: string) => {
      setError(null);
      setScore(null);
      setScoreError(null);
      setDiff(null);
      try {
        const v = await apiFetch<Version>(`${BASE}/${id}`, token);
        setVersion(v);
        setContent(v.content);
        setDirty(false);
        if (v.parent_id) setDiff(await apiFetch<DiffResult>(`${BASE}/${id}/diff`, token));
      } catch (err) {
        setError((err as Error).message);
      }
    },
    [token],
  );

  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    Promise.all([
      apiFetch<VersionSummary[]>(BASE, token, { signal }),
      apiFetch<Track[]>("/me/tracks", token, { signal }),
    ]).then(
      ([v, t]) => {
        setVersions(v);
        setTracks(t.filter((x) => x.active));
        if (v[0]) void open(v[0].id);
      },
      (err: unknown) => {
        if ((err as Error)?.name !== "AbortError") setLoadError((err as Error).message);
      },
    );
    return () => controller.abort();
  }, [token, attempt, open]);

  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  async function save(extra: Record<string, unknown> = {}): Promise<Version | null> {
    if (!version || !content) return null;
    setSaving(true);
    setError(null);
    try {
      const v = await apiFetch<Version>(`${BASE}/${version.id}`, token, {
        method: "PUT",
        json: { content: cleanContent(content), ...extra },
      });
      setVersion(v);
      setContent(v.content);
      setDirty(false);
      setVersions((list) => (list ? [v, ...list.filter((x) => x.id !== v.id)] : list));
      if (v.parent_id) setDiff(await apiFetch<DiffResult>(`${BASE}/${v.id}/diff`, token));
      return v;
    } catch (err) {
      setError((err as Error).message);
      return null;
    } finally {
      setSaving(false);
    }
  }

  async function runScore(jd: string) {
    if (!version) return;
    setScoring(true);
    setScoreError(null);
    try {
      const jdChanged = (jd.trim() || null) !== (version.job_description || null);
      if (dirty || jdChanged) {
        const saved = await save(jdChanged ? { job_description: jd.trim() || null } : {});
        if (!saved) return;
      }
      setScore(
        await apiFetch<ScoreResult>(`${BASE}/${version.id}/score`, token, {
          json: { job_description: jd.trim() || null },
        }),
      );
    } catch (err) {
      setScoreError((err as Error).message);
    } finally {
      setScoring(false);
    }
  }

  async function improve(bullets: string[]): Promise<Rewrite[]> {
    const out = await apiFetch<{ rewrites: Rewrite[] }>(`${BASE}/${version!.id}/rewrite`, token, {
      json: { bullets: bullets.map((text, i) => ({ key: `b${i}`, text })) },
    });
    const byKey = new Map(out.rewrites.map((r) => [r.key, r]));
    return bullets.map(
      (text, i) =>
        byKey.get(`b${i}`) ?? { key: `b${i}`, original: text, suggestion: null, reason: "" },
    );
  }

  async function remove() {
    if (!version || !window.confirm(`Delete “${version.name}”? This can't be undone.`)) return;
    try {
      await apiFetch(`${BASE}/${version.id}`, token, { method: "DELETE" });
      const rest = (versions ?? []).filter((v) => v.id !== version.id);
      setVersions(rest);
      setVersion(null);
      setContent(null);
      if (rest[0]) await open(rest[0].id);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function exportAs(format: "pdf" | "docx") {
    if (!version) return;
    setExporting(format);
    setError(null);
    try {
      if (dirty && !(await save())) return;
      await downloadFile(`${BASE}/${version.id}/export?format=${format}`, token);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setExporting(null);
    }
  }

  if (loadError && !versions) {
    return (
      <Card title="Resume studio">
        <ErrorNote>{loadError}</ErrorNote>
        <button
          type="button"
          className={`${btnSecondary} mt-4`}
          onClick={() => {
            setLoadError(null);
            setAttempt((n) => n + 1);
          }}
        >
          Try again
        </button>
      </Card>
    );
  }
  if (!versions) {
    return (
      <p role="status" className="text-muted">
        Loading your resumes… (the free server can take up to a minute to wake up)
      </p>
    );
  }

  const created = (v: Version) => {
    setVersions((list) => [v, ...(list ?? [])]);
    setCreating(false);
    void open(v.id);
  };

  if (versions.length === 0 || creating) {
    return (
      <NewVersionForm
        token={token}
        tracks={tracks}
        current={creating ? version : null}
        onCreated={created}
        onCancel={creating ? () => setCreating(false) : undefined}
      />
    );
  }

  return (
    <div className="space-y-6 pb-24">
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-0 flex-1">
          <label htmlFor={pickerId} className={label}>
            Version
          </label>
          <select
            id={pickerId}
            value={version?.id ?? ""}
            onChange={(e) => {
              if (dirty && !window.confirm("You have unsaved changes. Switch anyway?")) return;
              void open(e.target.value);
            }}
            className={input}
          >
            {versions.map((v) => (
              <option key={v.id} value={v.id}>
                {v.name}
              </option>
            ))}
          </select>
        </div>
        <button type="button" className={btnSecondary} onClick={() => setCreating(true)}>
          + New version
        </button>
      </div>

      <ErrorNote>{error}</ErrorNote>

      {version && content ? (
        <>
          <ScorePanel
            key={version.id}
            result={score}
            jobDescription={version.job_description ?? ""}
            onScore={runScore}
            onAddSkill={(skill) => {
              setContent({ ...content, skills: [...content.skills, skill] });
              setDirty(true);
            }}
            busy={scoring}
            error={scoreError}
          />
          {diff && <DiffPanel diff={diff} />}
          <Editor
            key={`editor-${version.id}`}
            content={content}
            onChange={(c) => {
              setContent(c);
              setDirty(true);
            }}
            improve={improve}
          />
          <Card title="Download">
            <p className="text-muted">
              One column, plain text, no tables or images, so ATS read it correctly.
            </p>
            <div className="mt-3 flex flex-wrap gap-3">
              <button
                type="button"
                className={btnPrimary}
                onClick={() => exportAs("pdf")}
                disabled={exporting !== null}
              >
                {exporting === "pdf" ? "Preparing…" : "Download PDF"}
              </button>
              <button
                type="button"
                className={btnSecondary}
                onClick={() => exportAs("docx")}
                disabled={exporting !== null}
              >
                {exporting === "docx" ? "Preparing…" : "Download Word"}
              </button>
            </div>
          </Card>
          <button
            type="button"
            onClick={remove}
            className="min-h-11 font-semibold text-red-700 underline-offset-4 hover:underline dark:text-red-400"
          >
            Delete this version
          </button>
        </>
      ) : (
        !error && (
          <p role="status" className="text-muted">
            Opening…
          </p>
        )
      )}

      {dirty && (
        <div className="fixed inset-x-0 bottom-0 z-10 border-t border-line bg-panel pb-[env(safe-area-inset-bottom)]">
          <div className="mx-auto flex max-w-3xl items-center gap-3 px-4 py-3 sm:px-6">
            <p className="flex-1 text-sm font-semibold">Unsaved changes</p>
            <button type="button" className={btnPrimary} onClick={() => save()} disabled={saving}>
              {saving ? "Saving…" : "Save"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export function ResumeRoute() {
  return <RequireLogin>{(token) => <ResumeStudio token={token} />}</RequireLogin>;
}
