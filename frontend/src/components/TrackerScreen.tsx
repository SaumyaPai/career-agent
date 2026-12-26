"use client";

import { useEffect, useId, useState } from "react";
import { apiFetch } from "@/lib/api";
import {
  type Application,
  groupByStatus,
  place,
  STATUSES,
  type Status,
  today,
  type TrackerItem,
} from "@/lib/jobs";
import type { VersionSummary } from "@/lib/studio";
import type { Track } from "@/lib/types";
import { RequireLogin } from "./AppShell";
import { btnPrimary, btnSecondary, Card, ErrorNote, input, label } from "./ui";

function TrackerRow({
  token,
  item,
  versions,
  onChange,
  onRemove,
}: {
  token: string;
  item: TrackerItem;
  versions: VersionSummary[];
  onChange: (a: Partial<TrackerItem> & { id: string }) => void;
  onRemove: (id: string) => void;
}) {
  const ids = { status: useId(), notes: useId(), follow: useId(), version: useId() };
  const [open, setOpen] = useState(false);
  const [notes, setNotes] = useState(item.notes ?? "");
  const [followUp, setFollowUp] = useState(item.follow_up ?? "");
  const [versionId, setVersionId] = useState(item.resume_version_id ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  async function patch(values: Record<string, unknown>) {
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      const a = await apiFetch<Application>(`/me/applications/${item.id}`, token, {
        method: "PATCH",
        json: values,
      });
      onChange(a);
      return true;
    } catch (err) {
      setError((err as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function saveDetails(e: React.FormEvent) {
    e.preventDefault();
    const ok = await patch({
      notes: notes.trim() || null,
      follow_up: followUp || null,
      resume_version_id: versionId || null,
    });
    if (ok) setSaved(true);
  }

  async function remove() {
    if (!window.confirm(`Remove ${item.title} at ${item.company} from your tracker?`)) return;
    try {
      await apiFetch(`/me/applications/${item.id}`, token, { method: "DELETE" });
      onRemove(item.id);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  const due = item.follow_up && item.follow_up <= today() && item.status !== "rejected";
  return (
    <li className="py-3" data-testid="tracker-item">
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <p className="font-semibold">
            {item.url ? (
              <a
                href={item.url}
                target="_blank"
                rel="noopener noreferrer"
                className="underline-offset-4 hover:underline"
              >
                {item.title} ↗
              </a>
            ) : (
              item.title
            )}
          </p>
          <p className="text-sm">{item.company}</p>
          <p className="text-sm text-muted">
            {[place(item), item.track_name].filter(Boolean).join(" · ")}
          </p>
          {due && (
            <p className="mt-1 text-sm font-semibold text-amber-800 dark:text-amber-300">
              Follow up due ({item.follow_up})
            </p>
          )}
        </div>
        <div className="w-full sm:w-44">
          <label htmlFor={ids.status} className="sr-only">
            Status for {item.title}
          </label>
          <select
            id={ids.status}
            className={`${input} mt-0`}
            value={item.status}
            disabled={busy}
            onChange={(e) => void patch({ status: e.target.value as Status })}
          >
            {STATUSES.map((s) => (
              <option key={s.id} value={s.id}>
                {s.label}
              </option>
            ))}
          </select>
        </div>
      </div>
      <button
        type="button"
        className="mt-1 min-h-11 text-sm font-semibold text-brand underline-offset-4 hover:underline"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
      >
        {open ? "Hide details" : item.notes ? "Notes and details" : "Add notes, follow-up date"}
      </button>
      {open && (
        <form onSubmit={saveDetails} className="mt-2 space-y-3 rounded-xl bg-band p-3">
          <div>
            <label htmlFor={ids.notes} className={label}>
              Notes
            </label>
            <textarea
              id={ids.notes}
              className={`${input} min-h-24`}
              value={notes}
              maxLength={4000}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Who you spoke to, referral asked from, interview rounds…"
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor={ids.follow} className={label}>
                Follow up on
              </label>
              <input
                id={ids.follow}
                type="date"
                className={input}
                value={followUp}
                onChange={(e) => setFollowUp(e.target.value)}
              />
            </div>
            <div>
              <label htmlFor={ids.version} className={label}>
                Resume used
              </label>
              <select
                id={ids.version}
                className={input}
                value={versionId}
                onChange={(e) => setVersionId(e.target.value)}
              >
                <option value="">Not set</option>
                {versions.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="submit" className={btnPrimary} disabled={busy}>
              {busy ? "Saving…" : "Save"}
            </button>
            <button type="button" className={btnSecondary} onClick={() => void remove()}>
              Remove from tracker
            </button>
          </div>
          {saved && (
            <p role="status" className="text-sm">
              Saved.
            </p>
          )}
        </form>
      )}
      <ErrorNote>{error}</ErrorNote>
    </li>
  );
}

export function TrackerScreen({ token }: { token: string }) {
  const trackId = useId();
  const [items, setItems] = useState<TrackerItem[] | null>(null);
  const [tracks, setTracks] = useState<Track[]>([]);
  const [versions, setVersions] = useState<VersionSummary[]>([]);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    Promise.all([
      apiFetch<TrackerItem[]>("/me/applications", token, { signal }),
      apiFetch<Track[]>("/me/tracks", token, { signal }),
      apiFetch<VersionSummary[]>("/me/resume-versions", token, { signal }).catch(() => []),
    ]).then(
      ([a, t, v]) => {
        setItems(a);
        setTracks(t);
        setVersions(v);
      },
      (err: unknown) => {
        if ((err as Error)?.name !== "AbortError") setError((err as Error).message);
      },
    );
    return () => controller.abort();
  }, [token]);

  function update(a: Partial<TrackerItem> & { id: string }) {
    setItems((cur) => cur?.map((i) => (i.id === a.id ? { ...i, ...a } : i)) ?? null);
  }

  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (items === null) return <p className="text-muted">Loading…</p>;

  const shown = filter ? items.filter((i) => i.track_id === filter) : items;
  const groups = groupByStatus(shown);
  const usedTracks = tracks.filter((t) => items.some((i) => i.track_id === t.id));

  return (
    <div className="space-y-6">
      {items.length === 0 ? (
        <Card title="Nothing saved yet">
          <p>
            Open a job on the{" "}
            <a href="/jobs" className="font-semibold text-brand underline">
              Jobs
            </a>{" "}
            page and tap <strong>Save to tracker</strong>.
          </p>
        </Card>
      ) : (
        <>
          <div className="flex flex-wrap items-end gap-3">
            <p className="flex-1 text-muted" aria-live="polite">
              {groups
                .filter((g) => g.items.length)
                .map((g) => `${g.items.length} ${g.label.toLowerCase()}`)
                .join(" · ")}
            </p>
            {usedTracks.length > 1 && (
              <div className="w-full sm:w-56">
                <label htmlFor={trackId} className={label}>
                  Job track
                </label>
                <select
                  id={trackId}
                  className={input}
                  value={filter}
                  onChange={(e) => setFilter(e.target.value)}
                >
                  <option value="">All tracks</option>
                  {usedTracks.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>
          {groups
            .filter((g) => g.items.length > 0)
            .map((g) => (
              <Card key={g.id} title={`${g.label} (${g.items.length})`} id={`status-${g.id}`}>
                <ul className="divide-y divide-line">
                  {g.items.map((item) => (
                    <TrackerRow
                      key={item.id}
                      token={token}
                      item={item}
                      versions={versions}
                      onChange={update}
                      onRemove={(id) => setItems((cur) => cur?.filter((i) => i.id !== id) ?? null)}
                    />
                  ))}
                </ul>
              </Card>
            ))}
        </>
      )}
    </div>
  );
}

export function TrackerRoute() {
  return <RequireLogin>{(token) => <TrackerScreen token={token} />}</RequireLogin>;
}
