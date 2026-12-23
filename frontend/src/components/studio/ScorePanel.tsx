"use client";

import { useId, useState } from "react";
import type { Check, ScoreResult } from "@/lib/studio";
import { btnPrimary, Card, ErrorNote, input, label } from "../ui";

const ICON = { pass: "✓", warn: "!", fail: "✕" } as const;
const TONE = {
  pass: "text-green-700 dark:text-green-400",
  warn: "text-amber-700 dark:text-amber-400",
  fail: "text-red-700 dark:text-red-400",
} as const;
const WORD = { pass: "Passed", warn: "Could be better", fail: "Needs fixing" } as const;

function CheckRow({ check }: { check: Check }) {
  return (
    <li className="py-3">
      <p className="flex gap-2 font-semibold">
        <span aria-hidden className={`w-5 shrink-0 ${TONE[check.status]}`}>
          {ICON[check.status]}
        </span>
        <span>
          <span className="sr-only">{WORD[check.status]}: </span>
          {check.title}
          {check.detail && <span className="font-normal text-muted"> · {check.detail}</span>}
        </span>
      </p>
      {check.status !== "pass" && check.fix && <p className="mt-1 pl-7">{check.fix}</p>}
      {check.status !== "pass" && check.items.length > 0 && (
        <ul className="mt-1 list-disc pl-12 text-sm text-muted">
          {check.items.map((it) => (
            <li key={it}>{it}</li>
          ))}
        </ul>
      )}
    </li>
  );
}

function CheckList({ checks }: { checks: Check[] }) {
  const order = { fail: 0, warn: 1, pass: 2 };
  const todo = checks
    .filter((c) => c.status !== "pass")
    .sort((a, b) => order[a.status] - order[b.status]);
  const done = checks.filter((c) => c.status === "pass");
  return (
    <>
      {todo.length > 0 && (
        <ul className="divide-y divide-line">
          {todo.map((c) => (
            <CheckRow key={c.id} check={c} />
          ))}
        </ul>
      )}
      {done.length > 0 && (
        <details className="mt-2">
          <summary className="min-h-11 cursor-pointer py-2 font-semibold">
            {done.length} check{done.length === 1 ? "" : "s"} passed
          </summary>
          <ul className="divide-y divide-line">
            {done.map((c) => (
              <CheckRow key={c.id} check={c} />
            ))}
          </ul>
        </details>
      )}
    </>
  );
}

export function ScorePanel({
  result,
  jobDescription,
  onScore,
  onAddSkill,
  busy,
  error,
}: {
  result: ScoreResult | null;
  jobDescription: string;
  onScore: (jd: string) => void;
  onAddSkill: (skill: string) => void;
  busy: boolean;
  error: string | null;
}) {
  const id = useId();
  const [jd, setJd] = useState(jobDescription);
  const source = result?.keywords.source;
  return (
    <Card title="ATS score">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onScore(jd);
        }}
      >
        <label htmlFor={id} className={label}>
          Job description{" "}
          <span className="font-normal text-muted">(optional: paste one to compare)</span>
        </label>
        <textarea
          id={id}
          rows={4}
          maxLength={20000}
          value={jd}
          onChange={(e) => setJd(e.target.value)}
          placeholder="Without one, your job track's keywords are used."
          className={input}
        />
        <button type="submit" className={`${btnPrimary} mt-3`} disabled={busy}>
          {busy ? "Checking…" : result ? "Check again" : "Check score"}
        </button>
      </form>
      <ErrorNote>{error}</ErrorNote>

      {result && (
        <div className="mt-5" aria-live="polite">
          <p className="flex items-baseline gap-2">
            <span className="text-5xl font-semibold" data-testid="ats-score">
              {result.score}
            </span>
            <span className="text-muted">out of 100</span>
          </p>
          <ul className="mt-3 space-y-2">
            {result.categories.map((cat) => (
              <li key={cat.id}>
                <div className="flex justify-between text-sm">
                  <span>{cat.label}</span>
                  <span className="font-semibold">{cat.score}</span>
                </div>
                <div className="mt-1 h-2 overflow-hidden rounded-full bg-band" aria-hidden>
                  <div
                    className="h-full rounded-full bg-brand"
                    style={{ width: `${cat.score}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>

          <h3 className="mt-6 font-semibold">Keywords</h3>
          {source === "none" ? (
            <p className="mt-1 text-muted">
              Add a job track or paste a job description to see which keywords you&apos;re missing.
            </p>
          ) : (
            <>
              <p className="mt-1 text-sm text-muted">
                From {source === "job" ? "the job description" : "your job track"}:{" "}
                {result.keywords.found.length} of{" "}
                {result.keywords.found.length + result.keywords.missing.length} found.
              </p>
              {result.keywords.found.length > 0 && (
                <ul className="mt-2 flex flex-wrap gap-2" aria-label="Keywords found">
                  {result.keywords.found.map((k) => (
                    <li key={k.keyword} className="rounded-full bg-band px-3 py-1 text-sm">
                      ✓ {k.keyword}
                      {k.count > 1 && <span className="text-muted"> ×{k.count}</span>}
                    </li>
                  ))}
                </ul>
              )}
              {result.keywords.missing.length > 0 && (
                <>
                  <p className="mt-3 text-sm">
                    Missing. Add one to your skills only if you really have it:
                  </p>
                  <ul className="mt-2 flex flex-wrap gap-2" aria-label="Keywords missing">
                    {result.keywords.missing.map((k) => (
                      <li key={k}>
                        <button
                          type="button"
                          onClick={() => onAddSkill(k)}
                          className="min-h-11 rounded-full border border-dashed border-line px-3 text-sm"
                          aria-label={`Add ${k} to skills`}
                        >
                          + {k}
                        </button>
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </>
          )}

          <h3 className="mt-6 font-semibold">Checks</h3>
          <CheckList checks={result.checks} />

          {result.file_checks.length > 0 && (
            <>
              <h3 className="mt-6 font-semibold">Your uploaded file</h3>
              <p className="mt-1 text-sm text-muted">
                About the file you uploaded on the Profile page. Files you download here are always
                one column with no tables or images.
              </p>
              <CheckList checks={result.file_checks} />
            </>
          )}
        </div>
      )}
    </Card>
  );
}
