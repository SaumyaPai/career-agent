"use client";

import { useId, useState } from "react";
import { apiFetch } from "@/lib/api";
import type { JobDetail } from "@/lib/jobs";
import type { readScreenshots } from "@/lib/ocr";
import { ScreenshotReader } from "../studio/ScorePanel";
import { btnPrimary, btnSecondary, ErrorNote, input, label } from "../ui";
import { JobDetailView } from "./JobDetailView";

/** A job you found yourself (LinkedIn, a referral): paste it or add screenshots, get a fit
 *  check, then save it or tailor a resume (tests T3.11, T3.12). */
export function AddJob({
  token,
  onAdded,
  readImages,
}: {
  token: string;
  onAdded?: () => void;
  readImages?: typeof readScreenshots;
}) {
  const ids = { title: useId(), company: useId(), location: useId(), url: useId(), jd: useId() };
  const [title, setTitle] = useState("");
  const [company, setCompany] = useState("");
  const [location, setLocation] = useState("");
  const [url, setUrl] = useState("");
  const [jd, setJd] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<JobDetail | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (jd.trim().length < 50) {
      setError("Paste the job description (or add screenshots of it) first.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const d = await apiFetch<JobDetail>("/me/jobs/manual", token, {
        json: {
          title: title.trim(),
          company: company.trim(),
          location: location.trim() || null,
          url: url.trim() || null,
          description: jd.trim(),
        },
      });
      setResult(d);
      onAdded?.();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    setResult(null);
    setTitle("");
    setCompany("");
    setLocation("");
    setUrl("");
    setJd("");
  }

  if (result) {
    return (
      <div aria-live="polite">
        <h3 className="font-semibold">
          {result.job.title} · {result.job.company}
        </h3>
        <div className="mt-3">
          <JobDetailView token={token} detail={result} />
        </div>
        <button type="button" className={`${btnSecondary} mt-4`} onClick={reset}>
          Add another job
        </button>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label htmlFor={ids.title} className={label}>
            Job title
          </label>
          <input
            id={ids.title}
            className={input}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            required
            minLength={2}
            maxLength={200}
          />
        </div>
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
          <label htmlFor={ids.location} className={label}>
            City <span className="font-normal text-muted">(optional)</span>
          </label>
          <input
            id={ids.location}
            className={input}
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            placeholder="Bangalore, or Remote"
            maxLength={200}
          />
        </div>
        <div>
          <label htmlFor={ids.url} className={label}>
            Link <span className="font-normal text-muted">(optional)</span>
          </label>
          <input
            id={ids.url}
            className={input}
            type="url"
            inputMode="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://www.linkedin.com/jobs/view/…"
            maxLength={1000}
          />
        </div>
      </div>
      <div>
        <label htmlFor={ids.jd} className={label}>
          Job description
        </label>
        <textarea
          id={ids.jd}
          className={`${input} min-h-40`}
          value={jd}
          onChange={(e) => setJd(e.target.value)}
          maxLength={30000}
          placeholder="Paste it here, or add screenshots below."
        />
      </div>
      <ScreenshotReader
        read={readImages}
        onText={(text) => setJd((cur) => (cur.trim() ? `${cur.trim()}\n\n${text}` : text))}
      />
      <button type="submit" className={btnPrimary} disabled={busy}>
        {busy ? "Checking fit…" : "Check fit"}
      </button>
      <ErrorNote>{error}</ErrorNote>
    </form>
  );
}
