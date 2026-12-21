/** Small shared building blocks so screens look the same. */

export const btnPrimary =
  "inline-flex min-h-11 items-center justify-center rounded-xl bg-brand px-5 font-semibold text-white disabled:opacity-60 focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-brand";
export const btnSecondary =
  "inline-flex min-h-11 items-center justify-center rounded-xl border border-line bg-panel px-4 font-semibold disabled:opacity-60 focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-brand";
export const input =
  "mt-1 block w-full min-h-11 rounded-xl border border-line bg-panel px-3 py-2 text-base focus-visible:outline-3 focus-visible:outline-offset-1 focus-visible:outline-brand";
export const label = "block text-sm font-semibold";

export function Card({
  title,
  children,
  id,
}: {
  title: string;
  children: React.ReactNode;
  id?: string;
}) {
  const headingId = id ?? `card-${title.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
  return (
    <section
      aria-labelledby={headingId}
      className="rounded-2xl border border-line bg-panel p-5 sm:p-6"
    >
      <h2 id={headingId} className="text-lg font-semibold">
        {title}
      </h2>
      <div className="mt-3">{children}</div>
    </section>
  );
}

export function ErrorNote({ children }: { children: React.ReactNode }) {
  if (!children) return null;
  return (
    <p
      role="alert"
      className="mt-3 rounded-xl border border-red-300 bg-red-50 px-3 py-2 text-red-800 dark:border-red-800 dark:bg-red-950 dark:text-red-200"
    >
      {children}
    </p>
  );
}

export function Chips({ items }: { items: string[] }) {
  if (items.length === 0) return <p className="text-muted">None yet.</p>;
  return (
    <ul className="flex flex-wrap gap-2">
      {items.map((s) => (
        <li key={s} className="rounded-full bg-band px-3 py-1 text-sm">
          {s}
        </li>
      ))}
    </ul>
  );
}

/** "a, b ,c" -> ["a","b","c"] without blanks or repeats. */
export function splitList(text: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of text.split(/[,\n]/)) {
    const v = raw.trim().replace(/\s+/g, " ");
    if (v && !seen.has(v.toLowerCase())) {
      seen.add(v.toLowerCase());
      out.push(v);
    }
  }
  return out;
}
