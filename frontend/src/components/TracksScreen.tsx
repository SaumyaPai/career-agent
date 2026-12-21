"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import {
  MAX_ACTIVE_TRACKS,
  type Preset,
  type Track,
  type TrackFields,
  type TrackPrefs,
} from "@/lib/types";
import { CityList } from "./CityList";
import { RequireLogin } from "./AppShell";
import { btnPrimary, btnSecondary, Card, Chips, ErrorNote, input, label, splitList } from "./ui";

export function TracksScreen({ token }: { token: string }) {
  const [presets, setPresets] = useState<Preset[] | null>(null);
  const [tracks, setTracks] = useState<Track[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    Promise.all([
      apiFetch<Preset[]>("/tracks/presets", token, { signal }),
      apiFetch<Track[]>("/me/tracks", token, { signal }),
    ]).then(
      ([p, t]) => {
        setPresets(p);
        setTracks(t);
      },
      (err: unknown) => {
        if ((err as Error)?.name !== "AbortError") setError((err as Error).message);
      },
    );
    return () => controller.abort();
  }, [token, attempt]);

  if (error && !tracks) {
    return (
      <Card title="Job tracks">
        <ErrorNote>{error}</ErrorNote>
        <button
          type="button"
          className={`${btnSecondary} mt-4`}
          onClick={() => {
            setError(null);
            setAttempt((n) => n + 1);
          }}
        >
          Try again
        </button>
      </Card>
    );
  }
  if (!presets || !tracks) {
    return (
      <p role="status" className="text-muted">
        Loading your job tracks… (the free server can take up to a minute to wake up)
      </p>
    );
  }

  const activeCount = tracks.filter((t) => t.active).length;
  const replace = (t: Track) => setTracks(tracks.map((x) => (x.id === t.id ? t : x)));
  const sorted = [...tracks].sort(
    (a, b) => Number(b.active) - Number(a.active) || a.priority - b.priority,
  );

  return (
    <div className="space-y-6">
      <p className="text-muted">
        A job track is a kind of role you want. Each one has its own search words, cities and fit
        checks. You can have up to {MAX_ACTIVE_TRACKS} active tracks ({activeCount} active now).
      </p>
      {sorted.length > 0 && (
        <ul className="space-y-4" aria-label="Your job tracks">
          {sorted.map((t) => (
            <li key={t.id}>
              <TrackCard
                token={token}
                track={t}
                canActivate={activeCount < MAX_ACTIVE_TRACKS}
                onChange={replace}
                onDelete={() => setTracks(tracks.filter((x) => x.id !== t.id))}
              />
            </li>
          ))}
        </ul>
      )}
      <AddTrack
        token={token}
        presets={presets}
        tracks={tracks}
        full={activeCount >= MAX_ACTIVE_TRACKS}
        onAdded={(t) => setTracks([...tracks, t])}
      />
    </div>
  );
}

function prefsOf(t: Track): TrackPrefs {
  return {
    cities: t.cities,
    remote_ok: t.remote_ok,
    industries: t.industries,
    min_years: t.min_years,
    max_years: t.max_years,
    priority: t.priority,
    active: t.active,
  };
}

export function TrackCard({
  token,
  track,
  canActivate,
  onChange,
  onDelete,
}: {
  token: string;
  track: Track;
  canActivate: boolean;
  onChange: (t: Track) => void;
  onDelete: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  async function patch(values: Partial<TrackPrefs>) {
    setBusy(true);
    setError(null);
    try {
      onChange(
        await apiFetch<Track>(`/me/tracks/${track.id}`, token, { method: "PATCH", json: values }),
      );
      return true;
    } catch (err) {
      setError((err as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch<void>(`/me/tracks/${track.id}`, token, { method: "DELETE" });
      onDelete();
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  const headingId = `track-${track.id}`;
  return (
    <article
      aria-labelledby={headingId}
      className={`rounded-2xl border p-5 sm:p-6 ${track.active ? "border-line bg-panel" : "border-dashed border-line bg-bg"}`}
    >
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h3 id={headingId} className="text-lg font-semibold">
          {track.name}
        </h3>
        <span className={`text-sm font-semibold ${track.active ? "text-brand" : "text-muted"}`}>
          {track.active ? `Active · priority ${track.priority}` : "Paused"}
        </span>
      </div>
      {editing ? (
        <PrefsForm
          idPrefix={track.id}
          initial={prefsOf(track)}
          busy={busy}
          onCancel={() => {
            setEditing(false);
            setError(null);
          }}
          onSave={async (p) => {
            const values: Partial<TrackPrefs> = { ...p };
            delete values.active; // pausing is a separate button
            if (await patch(values)) setEditing(false);
          }}
        />
      ) : (
        <>
          <p className="mt-2 text-sm text-muted">
            {track.cities.length > 0 ? track.cities.join(" → ") : "Any city"}
            {track.remote_ok ? " · remote OK" : ""} · {track.min_years}–{track.max_years} years
            {track.industries.length > 0 ? ` · ${track.industries.join(", ")}` : ""}
          </p>
          <details className="mt-3">
            <summary className="cursor-pointer text-sm font-semibold">Search words</summary>
            <div className="mt-2 space-y-2">
              <Chips items={track.title_synonyms} />
              <Chips items={track.keywords} />
            </div>
          </details>
          <div className="mt-4 flex flex-wrap gap-2">
            <button
              type="button"
              className={btnSecondary}
              disabled={busy}
              onClick={() => setEditing(true)}
            >
              Edit preferences
            </button>
            {track.active ? (
              <button
                type="button"
                className={btnSecondary}
                disabled={busy}
                onClick={() => patch({ active: false })}
              >
                Pause
              </button>
            ) : (
              <button
                type="button"
                className={btnSecondary}
                disabled={busy || !canActivate}
                title={
                  canActivate
                    ? undefined
                    : `Pause another track first (max ${MAX_ACTIVE_TRACKS} active)`
                }
                onClick={() => patch({ active: true })}
              >
                Resume
              </button>
            )}
            {confirmDelete ? (
              <>
                <button
                  type="button"
                  className={`${btnSecondary} border-red-400 text-red-700 dark:text-red-300`}
                  disabled={busy}
                  onClick={remove}
                >
                  Yes, delete
                </button>
                <button
                  type="button"
                  className={btnSecondary}
                  onClick={() => setConfirmDelete(false)}
                >
                  Keep
                </button>
              </>
            ) : (
              <button
                type="button"
                className={btnSecondary}
                disabled={busy}
                onClick={() => setConfirmDelete(true)}
              >
                Delete
              </button>
            )}
          </div>
          {!track.active && !canActivate && (
            <p className="mt-2 text-sm text-muted">
              Pause another track to resume this one (max {MAX_ACTIVE_TRACKS} active).
            </p>
          )}
        </>
      )}
      <ErrorNote>{error}</ErrorNote>
    </article>
  );
}

export function PrefsForm({
  idPrefix,
  initial,
  busy,
  onSave,
  onCancel,
  saveLabel = "Save",
}: {
  idPrefix: string;
  initial: TrackPrefs;
  busy: boolean;
  onSave: (p: TrackPrefs) => void;
  onCancel: () => void;
  saveLabel?: string;
}) {
  const [p, setP] = useState(initial);
  const [industries, setIndustries] = useState(initial.industries.join(", "));
  const [error, setError] = useState<string | null>(null);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (p.min_years > p.max_years) {
      setError("Minimum years can't be more than maximum years.");
      return;
    }
    setError(null);
    onSave({ ...p, industries: splitList(industries).slice(0, 10) });
  }

  const years = Array.from({ length: 16 }, (_, i) => i);
  const id = (s: string) => `${idPrefix}-${s}`;
  return (
    <form onSubmit={submit} className="mt-4 space-y-4" noValidate>
      <fieldset>
        <legend className={label}>Cities, most preferred first</legend>
        <div className="mt-2">
          <CityList
            idPrefix={idPrefix}
            cities={p.cities}
            onChange={(cities) => setP({ ...p, cities })}
          />
        </div>
      </fieldset>
      <label className="flex min-h-11 items-center gap-3">
        <input
          type="checkbox"
          checked={p.remote_ok}
          onChange={(e) => setP({ ...p, remote_ok: e.target.checked })}
          className="h-5 w-5 accent-brand"
        />
        <span>Remote jobs are OK</span>
      </label>
      <div>
        <label htmlFor={id("industries")} className={label}>
          Preferred industries{" "}
          <span className="font-normal text-muted">(optional, separate with commas)</span>
        </label>
        <input
          id={id("industries")}
          value={industries}
          onChange={(e) => setIndustries(e.target.value)}
          placeholder="e.g. SaaS, Fintech"
          className={input}
        />
      </div>
      <div className="flex flex-wrap gap-4">
        <div>
          <label htmlFor={id("min")} className={label}>
            Min years
          </label>
          <select
            id={id("min")}
            value={p.min_years}
            onChange={(e) => setP({ ...p, min_years: Number(e.target.value) })}
            className={`${input} w-28`}
          >
            {years.map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor={id("max")} className={label}>
            Max years
          </label>
          <select
            id={id("max")}
            value={p.max_years}
            onChange={(e) => setP({ ...p, max_years: Number(e.target.value) })}
            className={`${input} w-28`}
          >
            {years.map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor={id("priority")} className={label}>
            Priority
          </label>
          <select
            id={id("priority")}
            value={p.priority}
            onChange={(e) => setP({ ...p, priority: Number(e.target.value) })}
            className={`${input} w-36`}
          >
            <option value={1}>1 (highest)</option>
            <option value={2}>2</option>
            <option value={3}>3</option>
          </select>
        </div>
      </div>
      <ErrorNote>{error}</ErrorNote>
      <div className="flex flex-wrap gap-3">
        <button type="submit" disabled={busy} className={btnPrimary}>
          {busy ? "Saving…" : saveLabel}
        </button>
        <button type="button" className={btnSecondary} onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function defaultPrefs(tracks: Track[], full: boolean): TrackPrefs {
  const first = tracks[0];
  return {
    cities: first?.cities ?? [],
    remote_ok: first?.remote_ok ?? true,
    industries: first?.industries ?? [],
    min_years: first?.min_years ?? 0,
    max_years: first?.max_years ?? 2,
    priority: Math.min(3, tracks.filter((t) => t.active).length + 1),
    active: !full,
  };
}

type Choice = { kind: "preset"; preset: Preset } | { kind: "custom"; fields: TrackFields };

export function AddTrack({
  token,
  presets,
  tracks,
  full,
  onAdded,
}: {
  token: string;
  presets: Preset[];
  tracks: Track[];
  full: boolean;
  onAdded: (t: Track) => void;
}) {
  const [choice, setChoice] = useState<Choice | null>(null);
  const [customOpen, setCustomOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const used = new Set(tracks.map((t) => t.preset_slug).filter(Boolean));
  const available = presets.filter((p) => !used.has(p.slug));

  async function create(prefs: TrackPrefs) {
    if (!choice) return;
    const body =
      choice.kind === "preset"
        ? { ...prefs, preset_slug: choice.preset.slug }
        : { ...prefs, fields: choice.fields };
    setBusy(true);
    setError(null);
    try {
      onAdded(await apiFetch<Track>("/me/tracks", token, { json: body }));
      setChoice(null);
      setCustomOpen(false);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (choice) {
    const name = choice.kind === "preset" ? choice.preset.name : choice.fields.name;
    return (
      <Card title={`Add: ${name}`} id="add-track">
        {full && (
          <p className="rounded-xl bg-band px-3 py-2 text-sm">
            You already have {MAX_ACTIVE_TRACKS} active tracks, so this one will be added as paused.
          </p>
        )}
        <PrefsForm
          idPrefix="new"
          initial={defaultPrefs(tracks, full)}
          busy={busy}
          saveLabel="Add track"
          onSave={create}
          onCancel={() => {
            setChoice(null);
            setError(null);
          }}
        />
        <ErrorNote>{error}</ErrorNote>
      </Card>
    );
  }

  if (customOpen) {
    return (
      <CustomTrackForm
        token={token}
        onCancel={() => setCustomOpen(false)}
        onDrafted={(fields) => setChoice({ kind: "custom", fields })}
      />
    );
  }

  return (
    <Card title="Add a job track" id="add-track">
      <ul className="grid gap-3 sm:grid-cols-2">
        {available.map((p) => (
          <li key={p.slug}>
            <button
              type="button"
              onClick={() => setChoice({ kind: "preset", preset: p })}
              className="h-full min-h-11 w-full rounded-xl border border-line px-4 py-3 text-left hover:bg-band focus-visible:outline-3 focus-visible:outline-brand"
            >
              <span className="block font-semibold">{p.name}</span>
              <span className="block text-sm text-muted">{p.description}</span>
            </button>
          </li>
        ))}
      </ul>
      <button type="button" className={`${btnSecondary} mt-4`} onClick={() => setCustomOpen(true)}>
        Make a custom track from job posts
      </button>
    </Card>
  );
}

const MIN_JD_CHARS = 200;

export function CustomTrackForm({
  token,
  onDrafted,
  onCancel,
}: {
  token: string;
  onDrafted: (f: TrackFields) => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState("");
  const [jds, setJds] = useState(["", "", ""]);
  const [draft, setDraft] = useState<TrackFields | null>(null);
  const [titles, setTitles] = useState("");
  const [keywords, setKeywords] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function makeDraft(e: React.FormEvent) {
    e.preventDefault();
    const filled = jds.map((j) => j.trim()).filter(Boolean);
    if (!name.trim()) return setError("Give the track a name.");
    if (filled.length < 2) return setError("Paste at least 2 job descriptions.");
    if (filled.some((j) => j.length < MIN_JD_CHARS))
      return setError(`Each job description needs at least ${MIN_JD_CHARS} characters.`);
    setBusy(true);
    setError(null);
    try {
      const d = await apiFetch<TrackFields>("/me/tracks/custom-draft", token, {
        json: { name: name.trim(), job_descriptions: filled },
      });
      setDraft(d);
      setTitles(d.title_synonyms.join(", "));
      setKeywords(d.keywords.join(", "));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (draft) {
    return (
      <Card title={`Check the draft: ${draft.name}`} id="custom-track">
        <p className="text-muted">
          These were taken from the job posts you pasted. Remove anything that doesn&apos;t fit.
        </p>
        <form
          className="mt-4 space-y-4"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            const t = splitList(titles);
            const k = splitList(keywords);
            if (t.length === 0 || k.length === 0) {
              setError("Keep at least one job title and one keyword.");
              return;
            }
            onDrafted({ ...draft, title_synonyms: t.slice(0, 20), keywords: k.slice(0, 60) });
          }}
        >
          <div>
            <label htmlFor="draft-titles" className={label}>
              Job titles to search for
            </label>
            <textarea
              id="draft-titles"
              rows={3}
              value={titles}
              onChange={(e) => setTitles(e.target.value)}
              className={input}
            />
          </div>
          <div>
            <label htmlFor="draft-keywords" className={label}>
              Keywords
            </label>
            <textarea
              id="draft-keywords"
              rows={5}
              value={keywords}
              onChange={(e) => setKeywords(e.target.value)}
              className={input}
            />
          </div>
          <ErrorNote>{error}</ErrorNote>
          <div className="flex flex-wrap gap-3">
            <button type="submit" className={btnPrimary}>
              Next: preferences
            </button>
            <button type="button" className={btnSecondary} onClick={onCancel}>
              Cancel
            </button>
          </div>
        </form>
      </Card>
    );
  }

  return (
    <Card title="Custom track from job posts" id="custom-track">
      <p className="text-muted">
        Paste 2 or 3 job descriptions for the role you want. The agent pulls out job titles and
        keywords from them. No resume details are sent.
      </p>
      <form onSubmit={makeDraft} className="mt-4 space-y-4" noValidate>
        <div>
          <label htmlFor="custom-name" className={label}>
            Track name
          </label>
          <input
            id="custom-name"
            value={name}
            maxLength={80}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Solutions Engineer"
            className={input}
          />
        </div>
        {jds.map((jd, i) => (
          <div key={i}>
            <label htmlFor={`jd-${i}`} className={label}>
              Job description {i + 1}
              {i === 2 && <span className="font-normal text-muted"> (optional)</span>}
            </label>
            <textarea
              id={`jd-${i}`}
              rows={5}
              value={jd}
              onChange={(e) => setJds(jds.map((x, j) => (j === i ? e.target.value : x)))}
              className={input}
            />
          </div>
        ))}
        <ErrorNote>{error}</ErrorNote>
        <div className="flex flex-wrap gap-3">
          <button type="submit" disabled={busy} className={btnPrimary}>
            {busy ? "Reading the job posts…" : "Make a draft"}
          </button>
          <button type="button" className={btnSecondary} onClick={onCancel}>
            Cancel
          </button>
        </div>
      </form>
    </Card>
  );
}

export function TracksRoute() {
  return <RequireLogin>{(token) => <TracksScreen token={token} />}</RequireLogin>;
}
