"use client";

import { useId, useState } from "react";
import type { EducationItem, ExperienceItem, ProjectItem } from "@/lib/types";
import { MAX_REWRITE, projectBullets, type ResumeContent, type Rewrite } from "@/lib/studio";
import { btnPrimary, btnSecondary, Card, ErrorNote, input, label, splitList } from "../ui";

export type Improve = (bullets: string[]) => Promise<Rewrite[]>;
type Set = (next: ResumeContent) => void;

const small =
  "inline-flex min-h-11 items-center rounded-lg px-3 text-sm font-semibold text-brand hover:bg-band focus-visible:outline-3 focus-visible:outline-brand";

function Field({
  name,
  value,
  onChange,
  type = "text",
  autoComplete,
  placeholder,
}: {
  name: string;
  value: string | null | undefined;
  onChange: (v: string) => void;
  type?: string;
  autoComplete?: string;
  placeholder?: string;
}) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className={label}>
        {name}
      </label>
      <input
        id={id}
        type={type}
        value={value ?? ""}
        autoComplete={autoComplete}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        className={input}
      />
    </div>
  );
}

function ListField({
  name,
  hint,
  values,
  onChange,
}: {
  name: string;
  hint: string;
  values: string[];
  onChange: (v: string[]) => void;
}) {
  const id = useId();
  const [text, setText] = useState(values.join(", "));
  const [seen, setSeen] = useState(values);
  if (seen !== values && splitList(text).join("|") !== values.join("|")) {
    setSeen(values);
    setText(values.join(", "));
  }
  return (
    <div>
      <label htmlFor={id} className={label}>
        {name} <span className="font-normal text-muted">({hint})</span>
      </label>
      <textarea
        id={id}
        rows={3}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          const next = splitList(e.target.value);
          setSeen(next);
          onChange(next);
        }}
        className={input}
      />
    </div>
  );
}

/** Bullet points with per-item AI suggestions the person accepts or ignores. */
export function Bullets({
  owner,
  bullets,
  onChange,
  improve,
}: {
  owner: string;
  bullets: string[];
  onChange: (b: string[]) => void;
  improve: Improve | null;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [suggestions, setSuggestions] = useState<Record<number, Rewrite>>({});

  function set(i: number, text: string) {
    onChange(bullets.map((b, j) => (j === i ? text : b)));
  }
  function drop(i: number, map: Record<number, Rewrite>) {
    const next: Record<number, Rewrite> = {};
    for (const [k, v] of Object.entries(map)) if (Number(k) !== i) next[Number(k)] = v;
    return next;
  }

  async function runImprove() {
    if (!improve) return;
    const picked = bullets
      .map((b, i) => ({ b: b.trim(), i }))
      .filter((x) => x.b.length >= 3)
      .slice(0, MAX_REWRITE);
    if (picked.length === 0) {
      setError("Write a bullet first, then ask for suggestions.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const out = await improve(picked.map((x) => x.b));
      const map: Record<number, Rewrite> = {};
      out.forEach((r, n) => {
        if (picked[n]) map[picked[n].i] = r;
      });
      setSuggestions(map);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <fieldset className="mt-3">
      <legend className={label}>Bullet points</legend>
      <ul className="mt-1 space-y-3">
        {bullets.map((b, i) => {
          const s = suggestions[i];
          return (
            <li key={i}>
              <div className="flex items-start gap-2">
                <textarea
                  aria-label={`${owner}: bullet ${i + 1}`}
                  rows={2}
                  value={b}
                  onChange={(e) => set(i, e.target.value)}
                  className={`${input} mt-0`}
                />
                <button
                  type="button"
                  aria-label={`Remove ${owner} bullet ${i + 1}`}
                  onClick={() => {
                    onChange(bullets.filter((_, j) => j !== i));
                    setSuggestions({});
                  }}
                  className="min-h-11 min-w-11 rounded-lg font-semibold text-muted hover:bg-band"
                >
                  ✕
                </button>
              </div>
              {s?.suggestion && (
                <div className="mt-2 rounded-xl border border-line bg-band p-3">
                  <p className="text-sm font-semibold">Suggestion</p>
                  <p className="mt-1">{s.suggestion}</p>
                  {s.reason && <p className="mt-1 text-sm text-muted">{s.reason}</p>}
                  <div className="mt-2 flex flex-wrap gap-2">
                    <button
                      type="button"
                      className={btnPrimary}
                      onClick={() => {
                        set(i, s.suggestion!);
                        setSuggestions((m) => drop(i, m));
                      }}
                    >
                      Use this
                    </button>
                    <button
                      type="button"
                      className={btnSecondary}
                      onClick={() => setSuggestions((m) => drop(i, m))}
                    >
                      Keep mine
                    </button>
                  </div>
                </div>
              )}
              {s && !s.suggestion && <p className="mt-1 text-sm text-muted">{s.reason}</p>}
            </li>
          );
        })}
      </ul>
      <div className="mt-2 flex flex-wrap gap-1">
        <button
          type="button"
          className={small}
          onClick={() => onChange([...bullets, ""])}
          disabled={bullets.length >= 10}
        >
          + Add bullet
        </button>
        {improve && bullets.length > 0 && (
          <button type="button" className={small} onClick={runImprove} disabled={busy}>
            {busy ? "Thinking…" : "✨ Suggest better wording"}
          </button>
        )}
      </div>
      <ErrorNote>{error}</ErrorNote>
    </fieldset>
  );
}

function ItemShell({
  title,
  onRemove,
  onUp,
  children,
}: {
  title: string;
  onRemove: () => void;
  onUp?: () => void;
  children: React.ReactNode;
}) {
  return (
    <li className="rounded-xl border border-line p-4">
      <div className="mb-2 flex items-center gap-2">
        <h3 className="min-w-0 flex-1 truncate font-semibold">{title}</h3>
        {onUp && (
          <button type="button" className={small} onClick={onUp} aria-label={`Move ${title} up`}>
            ↑
          </button>
        )}
        <button type="button" className={small} onClick={onRemove}>
          Remove
        </button>
      </div>
      {children}
    </li>
  );
}

function move<T>(list: T[], i: number): T[] {
  const next = [...list];
  [next[i - 1], next[i]] = [next[i], next[i - 1]];
  return next;
}

function Experience({ c, set, improve }: { c: ResumeContent; set: Set; improve: Improve | null }) {
  const upd = (i: number, patch: Partial<ExperienceItem>) =>
    set({ ...c, experience: c.experience.map((x, j) => (j === i ? { ...x, ...patch } : x)) });
  return (
    <Card title="Experience">
      <ul className="space-y-4">
        {c.experience.map((x, i) => {
          const title = [x.title, x.company].filter(Boolean).join(" · ") || `Role ${i + 1}`;
          return (
            <ItemShell
              key={i}
              title={title}
              onRemove={() => set({ ...c, experience: c.experience.filter((_, j) => j !== i) })}
              onUp={i > 0 ? () => set({ ...c, experience: move(c.experience, i) }) : undefined}
            >
              <div className="grid gap-3 sm:grid-cols-2">
                <Field name="Job title" value={x.title} onChange={(v) => upd(i, { title: v })} />
                <Field name="Company" value={x.company} onChange={(v) => upd(i, { company: v })} />
                <Field
                  name="Start"
                  value={x.start}
                  placeholder="Jul 2024"
                  onChange={(v) => upd(i, { start: v })}
                />
                <Field
                  name="End"
                  value={x.end}
                  placeholder="Present"
                  onChange={(v) => upd(i, { end: v })}
                />
              </div>
              <Bullets
                owner={title}
                bullets={x.bullets}
                onChange={(b) => upd(i, { bullets: b })}
                improve={improve}
              />
            </ItemShell>
          );
        })}
      </ul>
      <button
        type="button"
        className={`${btnSecondary} mt-4`}
        disabled={c.experience.length >= 15}
        onClick={() =>
          set({
            ...c,
            experience: [...c.experience, { title: "", company: "", bullets: [""] }],
          })
        }
      >
        + Add a role
      </button>
    </Card>
  );
}

/** Guided form: a few plain questions turn into well-formed bullets (test T2.7). */
export function AddProjectForm({
  onAdd,
  onCancel,
}: {
  onAdd: (p: ProjectItem) => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState("");
  const [what, setWhat] = useState("");
  const [why, setWhy] = useState("");
  const [tools, setTools] = useState("");
  const [result, setResult] = useState("");
  const [error, setError] = useState<string | null>(null);
  const tech = splitList(tools);
  const preview = what.trim() ? projectBullets({ what, why, tools: tech, result }) : [];

  return (
    <form
      className="mt-4 space-y-3 rounded-xl border border-brand p-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (!name.trim() || !what.trim()) {
          setError("Give the project a name and say what you built.");
          return;
        }
        onAdd({ name: name.trim(), tech, date: null, bullets: preview });
      }}
      noValidate
    >
      <h3 className="font-semibold">Add a project</h3>
      <Field name="Project name" value={name} onChange={setName} placeholder="Invoice checker" />
      <Field
        name="What did you build?"
        value={what}
        onChange={setWhat}
        placeholder="a tool that checks vendor invoices against orders"
      />
      <Field
        name="Why? What problem did it solve?"
        value={why}
        onChange={setWhy}
        placeholder="stop manual checking by the finance team"
      />
      <Field
        name="Tools used (comma separated)"
        value={tools}
        onChange={setTools}
        placeholder="Python, Google Sheets, Zapier"
      />
      <Field
        name="Result (use a number if you can)"
        value={result}
        onChange={setResult}
        placeholder="cut checking time from 5 hours to 30 minutes a week"
      />
      {preview.length > 0 && (
        <div className="rounded-xl bg-band p-3">
          <p className="text-sm font-semibold">Bullets it will add (you can edit them after)</p>
          <ul className="mt-1 list-disc pl-5">
            {preview.map((b) => (
              <li key={b}>{b}</li>
            ))}
          </ul>
        </div>
      )}
      <ErrorNote>{error}</ErrorNote>
      <div className="flex flex-wrap gap-3">
        <button type="submit" className={btnPrimary}>
          Add project
        </button>
        <button type="button" className={btnSecondary} onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function Projects({ c, set, improve }: { c: ResumeContent; set: Set; improve: Improve | null }) {
  const [adding, setAdding] = useState(false);
  const upd = (i: number, patch: Partial<ProjectItem>) =>
    set({ ...c, projects: c.projects.map((x, j) => (j === i ? { ...x, ...patch } : x)) });
  return (
    <Card title="Projects">
      <ul className="space-y-4">
        {c.projects.map((p, i) => {
          const title = p.name || `Project ${i + 1}`;
          return (
            <ItemShell
              key={i}
              title={title}
              onRemove={() => set({ ...c, projects: c.projects.filter((_, j) => j !== i) })}
              onUp={i > 0 ? () => set({ ...c, projects: move(c.projects, i) }) : undefined}
            >
              <div className="grid gap-3 sm:grid-cols-2">
                <Field name="Project name" value={p.name} onChange={(v) => upd(i, { name: v })} />
                <Field
                  name="Date"
                  value={p.date}
                  placeholder="2025"
                  onChange={(v) => upd(i, { date: v })}
                />
              </div>
              <div className="mt-3">
                <ListField
                  name="Tools"
                  hint="comma separated"
                  values={p.tech}
                  onChange={(v) => upd(i, { tech: v })}
                />
              </div>
              <Bullets
                owner={title}
                bullets={p.bullets}
                onChange={(b) => upd(i, { bullets: b })}
                improve={improve}
              />
            </ItemShell>
          );
        })}
      </ul>
      {adding ? (
        <AddProjectForm
          onCancel={() => setAdding(false)}
          onAdd={(p) => {
            set({ ...c, projects: [...c.projects, p] });
            setAdding(false);
          }}
        />
      ) : (
        <button
          type="button"
          className={`${btnSecondary} mt-4`}
          disabled={c.projects.length >= 15}
          onClick={() => setAdding(true)}
        >
          + Add a project
        </button>
      )}
    </Card>
  );
}

function Education({ c, set }: { c: ResumeContent; set: Set }) {
  const upd = (i: number, patch: Partial<EducationItem>) =>
    set({ ...c, education: c.education.map((x, j) => (j === i ? { ...x, ...patch } : x)) });
  return (
    <Card title="Education">
      <ul className="space-y-4">
        {c.education.map((e, i) => (
          <ItemShell
            key={i}
            title={[e.degree, e.institution].filter(Boolean).join(" · ") || `Education ${i + 1}`}
            onRemove={() => set({ ...c, education: c.education.filter((_, j) => j !== i) })}
          >
            <div className="grid gap-3 sm:grid-cols-2">
              <Field name="Degree" value={e.degree} onChange={(v) => upd(i, { degree: v })} />
              <Field name="Field" value={e.field} onChange={(v) => upd(i, { field: v })} />
              <Field
                name="College"
                value={e.institution}
                onChange={(v) => upd(i, { institution: v })}
              />
              <Field name="Year" value={e.end} onChange={(v) => upd(i, { end: v })} />
              <Field
                name="Grade"
                value={e.score}
                placeholder="8.2 CGPA"
                onChange={(v) => upd(i, { score: v })}
              />
            </div>
          </ItemShell>
        ))}
      </ul>
      <button
        type="button"
        className={`${btnSecondary} mt-4`}
        onClick={() => set({ ...c, education: [...c.education, { degree: "", institution: "" }] })}
      >
        + Add education
      </button>
    </Card>
  );
}

export function Editor({
  content,
  onChange,
  improve,
}: {
  content: ResumeContent;
  onChange: Set;
  improve: Improve | null;
}) {
  const c = content;
  const ct = c.contact;
  const setContact = (patch: Partial<ResumeContent["contact"]>) =>
    onChange({ ...c, contact: { ...ct, ...patch } });
  return (
    <div className="space-y-6">
      <Card title="Contact">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field
            name="Full name"
            value={ct.full_name}
            autoComplete="name"
            onChange={(v) => setContact({ full_name: v })}
          />
          <Field
            name="Email"
            type="email"
            value={ct.email}
            autoComplete="email"
            onChange={(v) => setContact({ email: v })}
          />
          <Field
            name="Phone"
            type="tel"
            value={ct.phone}
            autoComplete="tel"
            placeholder="+91 …"
            onChange={(v) => setContact({ phone: v })}
          />
          <Field
            name="City"
            value={ct.location}
            placeholder="Bangalore"
            onChange={(v) => setContact({ location: v })}
          />
        </div>
        <div className="mt-3">
          <ListField
            name="Links"
            hint="LinkedIn, portfolio; comma separated"
            values={ct.links}
            onChange={(v) => setContact({ links: v.slice(0, 5) })}
          />
        </div>
      </Card>
      <Card title="Summary">
        <SummaryField value={c.summary} onChange={(v) => onChange({ ...c, summary: v })} />
      </Card>
      <Experience c={c} set={onChange} improve={improve} />
      <Projects c={c} set={onChange} improve={improve} />
      <Education c={c} set={onChange} />
      <Card title="Skills and certifications">
        <div className="space-y-3">
          <ListField
            name="Skills"
            hint="comma separated"
            values={c.skills}
            onChange={(v) => onChange({ ...c, skills: v })}
          />
          <ListField
            name="Certifications"
            hint="comma separated"
            values={c.certifications}
            onChange={(v) => onChange({ ...c, certifications: v })}
          />
        </div>
      </Card>
    </div>
  );
}

function SummaryField({
  value,
  onChange,
}: {
  value: string | null;
  onChange: (v: string) => void;
}) {
  const id = useId();
  const words = (value ?? "").trim().split(/\s+/).filter(Boolean).length;
  return (
    <div>
      <label htmlFor={id} className={label}>
        2 to 3 lines about you{" "}
        <span className="font-normal text-muted">
          ({words} words{words > 60 ? ", try under 60" : ""})
        </span>
      </label>
      <textarea
        id={id}
        rows={3}
        maxLength={800}
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
        className={input}
      />
    </div>
  );
}
