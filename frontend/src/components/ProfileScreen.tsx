"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiError, apiFetch } from "@/lib/api";
import type { Profile, ProfileResponse, ResumeInfo, UploadResponse } from "@/lib/types";
import { AccountCard } from "./AccountCard";
import { RequireLogin } from "./AppShell";
import { btnPrimary, btnSecondary, Card, Chips, ErrorNote, input, label, splitList } from "./ui";

const MAX_BYTES = 5 * 1024 * 1024;
const SLOW_AFTER_MS = 4000;

export function ProfileScreen({ token }: { token: string }) {
  const [data, setData] = useState<ProfileResponse | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [note, setNote] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch<ProfileResponse>("/me/profile", token, { signal: controller.signal }).then(
      (d) => setData(d),
      (err: unknown) => {
        if ((err as Error)?.name !== "AbortError") setLoadError((err as Error).message);
      },
    );
    return () => controller.abort();
  }, [token, attempt]);

  const onUploaded = useCallback((res: UploadResponse) => {
    setData({ profile: res.profile, resume: res.resume });
    setNote(
      res.extraction === "ai"
        ? "Resume read. Check the details below and fix anything that's wrong."
        : "Resume read with basic rules (AI was unavailable). Check the details below.",
    );
  }, []);

  if (loadError) {
    return (
      <Card title="Your profile">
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
  if (!data) {
    return (
      <p role="status" className="text-muted">
        Loading your profile… (the free server can take up to a minute to wake up)
      </p>
    );
  }

  return (
    <div className="space-y-6">
      <ResumeUpload token={token} resume={data.resume} onUploaded={onUploaded} />
      {note && (
        <p role="status" className="rounded-xl bg-band px-4 py-3">
          {note}
        </p>
      )}
      {data.profile && (
        <ProfileEditor
          token={token}
          profile={data.profile}
          onSaved={(p) => setData({ ...data, profile: p })}
        />
      )}
    </div>
  );
}

export function ResumeUpload({
  token,
  resume,
  onUploaded,
}: {
  token: string;
  resume: ResumeInfo | null;
  onUploaded: (r: UploadResponse) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [slow, setSlow] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function upload(file: File) {
    setError(null);
    const name = file.name.toLowerCase();
    if (!name.endsWith(".pdf") && !name.endsWith(".docx")) {
      setError("Please upload your resume as a PDF or a Word (.docx) file.");
      return;
    }
    if (file.size > MAX_BYTES) {
      setError("That file is over 5 MB. Please upload a smaller file.");
      return;
    }
    const form = new FormData();
    form.append("file", file);
    setBusy(true);
    const timer = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    try {
      onUploaded(await apiFetch<UploadResponse>("/me/resume", token, { form }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed. Please try again.");
    } finally {
      clearTimeout(timer);
      setBusy(false);
      setSlow(false);
    }
  }

  return (
    <Card title="Resume">
      {resume ? (
        <p className="text-muted">
          Using <strong className="break-all text-ink">{resume.source_filename}</strong> (version{" "}
          {resume.version}). Upload a new file to replace it.
        </p>
      ) : (
        <p className="text-muted">
          Upload your resume (PDF or Word, up to 5 MB). Only the text is kept; the file itself is
          not stored.
        </p>
      )}
      <label
        className={`${btnPrimary} mt-4 cursor-pointer ${busy ? "pointer-events-none opacity-60" : ""}`}
      >
        {busy ? "Reading your resume…" : resume ? "Upload a new resume" : "Upload resume"}
        <input
          type="file"
          accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
          className="sr-only"
          disabled={busy}
          aria-label="Resume file"
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (f) void upload(f);
          }}
        />
      </label>
      {slow && (
        <p role="status" className="mt-3 text-muted">
          Still working. The free server may be waking up; this can take up to a minute.
        </p>
      )}
      <ErrorNote>{error}</ErrorNote>
    </Card>
  );
}

function toForm(p: Profile) {
  return {
    full_name: p.full_name ?? "",
    headline: p.headline ?? "",
    years: p.years_experience == null ? "" : String(Number(p.years_experience)),
    skills: p.skills.join(", "),
    certifications: p.certifications.join(", "),
  };
}

export function ProfileEditor({
  token,
  profile,
  onSaved,
}: {
  token: string;
  profile: Profile;
  onSaved: (p: Profile) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState(() => toForm(profile));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const years = form.years.trim() === "" ? null : Number(form.years);
    if (years !== null && (!Number.isFinite(years) || years < 0 || years > 50)) {
      setError("Years of experience must be a number from 0 to 50.");
      return;
    }
    const body = {
      full_name: form.full_name.trim() || null,
      headline: form.headline.trim() || null,
      years_experience: years,
      skills: splitList(form.skills),
      certifications: splitList(form.certifications),
      experience: profile.experience,
      projects: profile.projects,
      education: profile.education,
    };
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch<{ profile: Profile }>("/me/profile", token, {
        method: "PUT",
        json: body,
      });
      onSaved(res.profile);
      setEditing(false);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (editing) {
    const set =
      (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
        setForm({ ...form, [k]: e.target.value });
    return (
      <Card title="Edit profile">
        <form onSubmit={save} className="space-y-4" noValidate>
          <div>
            <label htmlFor="full_name" className={label}>
              Name
            </label>
            <input
              id="full_name"
              value={form.full_name}
              onChange={set("full_name")}
              className={input}
            />
          </div>
          <div>
            <label htmlFor="headline" className={label}>
              Headline
            </label>
            <input
              id="headline"
              value={form.headline}
              onChange={set("headline")}
              maxLength={200}
              className={input}
            />
          </div>
          <div>
            <label htmlFor="years" className={label}>
              Years of experience
            </label>
            <input
              id="years"
              inputMode="decimal"
              value={form.years}
              onChange={set("years")}
              className={`${input} max-w-32`}
            />
          </div>
          <div>
            <label htmlFor="skills" className={label}>
              Skills <span className="font-normal text-muted">(separate with commas)</span>
            </label>
            <textarea
              id="skills"
              rows={4}
              value={form.skills}
              onChange={set("skills")}
              className={input}
            />
          </div>
          <div>
            <label htmlFor="certifications" className={label}>
              Certifications <span className="font-normal text-muted">(separate with commas)</span>
            </label>
            <textarea
              id="certifications"
              rows={2}
              value={form.certifications}
              onChange={set("certifications")}
              className={input}
            />
          </div>
          <ErrorNote>{error}</ErrorNote>
          <div className="flex flex-wrap gap-3">
            <button type="submit" disabled={busy} className={btnPrimary}>
              {busy ? "Saving…" : "Save"}
            </button>
            <button
              type="button"
              className={btnSecondary}
              onClick={() => {
                setForm(toForm(profile));
                setError(null);
                setEditing(false);
              }}
            >
              Cancel
            </button>
          </div>
        </form>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <Card title="Profile">
        <dl className="space-y-3">
          <div>
            <dt className="text-sm font-semibold text-muted">Name</dt>
            <dd>{profile.full_name || "Not found"}</dd>
          </div>
          {profile.headline && (
            <div>
              <dt className="text-sm font-semibold text-muted">Headline</dt>
              <dd>{profile.headline}</dd>
            </div>
          )}
          <div>
            <dt className="text-sm font-semibold text-muted">Years of experience</dt>
            <dd>
              {profile.years_experience == null ? "Not found" : Number(profile.years_experience)}
            </dd>
          </div>
          <div>
            <dt className="mb-1 text-sm font-semibold text-muted">Skills</dt>
            <dd>
              <Chips items={profile.skills} />
            </dd>
          </div>
          {profile.certifications.length > 0 && (
            <div>
              <dt className="mb-1 text-sm font-semibold text-muted">Certifications</dt>
              <dd>
                <Chips items={profile.certifications} />
              </dd>
            </div>
          )}
        </dl>
        <button type="button" className={`${btnSecondary} mt-4`} onClick={() => setEditing(true)}>
          Edit profile
        </button>
      </Card>

      {profile.experience.length > 0 && (
        <Card title="Experience">
          <ul className="space-y-4">
            {profile.experience.map((x, i) => (
              <li key={i}>
                <p className="font-semibold">
                  {x.title} · {x.company}
                </p>
                {(x.start || x.end) && (
                  <p className="text-sm text-muted">
                    {[x.start, x.end].filter(Boolean).join(" – ")}
                  </p>
                )}
                {x.bullets.length > 0 && (
                  <ul className="mt-1 list-disc space-y-1 pl-5">
                    {x.bullets.map((b, j) => (
                      <li key={j}>{b}</li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}

      {profile.projects.length > 0 && (
        <Card title="Projects">
          <ul className="space-y-4">
            {profile.projects.map((x, i) => (
              <li key={i}>
                <p className="font-semibold">{x.name}</p>
                {x.tech.length > 0 && <p className="text-sm text-muted">{x.tech.join(", ")}</p>}
                {x.bullets.length > 0 && (
                  <ul className="mt-1 list-disc space-y-1 pl-5">
                    {x.bullets.map((b, j) => (
                      <li key={j}>{b}</li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}

      {profile.education.length > 0 && (
        <Card title="Education">
          <ul className="space-y-2">
            {profile.education.map((x, i) => (
              <li key={i}>
                <p className="font-semibold">{x.degree}</p>
                <p className="text-sm text-muted">
                  {[x.institution, x.end].filter(Boolean).join(" · ")}
                </p>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {profile.anonymised_summary && (
        <Card title="What search tools see">
          <p className="text-sm text-muted">
            Job and post searches use only this summary. Your name, contact details, employers and
            colleges are removed.
          </p>
          <p className="mt-2 rounded-xl bg-band px-3 py-2 text-sm whitespace-pre-line">
            {profile.anonymised_summary}
          </p>
        </Card>
      )}
    </div>
  );
}

export function ProfileRoute() {
  return (
    <RequireLogin>
      {(token) => (
        <div className="space-y-6">
          <ProfileScreen token={token} />
          <AccountCard />
        </div>
      )}
    </RequireLogin>
  );
}
