"use client";

import type { DiffResult } from "@/lib/studio";
import { Card } from "../ui";

const KIND = {
  added: { sign: "+", word: "Added", tone: "text-green-700 dark:text-green-400" },
  removed: { sign: "−", word: "Removed", tone: "text-red-700 dark:text-red-400" },
  changed: { sign: "~", word: "Changed", tone: "text-amber-700 dark:text-amber-400" },
} as const;

export function DiffPanel({ diff }: { diff: DiffResult }) {
  if (!diff.against) return null;
  return (
    <Card title={`Changes from “${diff.against.name}”`} id="card-changes">
      {diff.changes.length === 0 ? (
        <p className="text-muted">No changes yet (saved changes show here).</p>
      ) : (
        <ul className="divide-y divide-line">
          {diff.changes.map((c, i) => {
            const k = KIND[c.kind];
            return (
              <li key={i} className="py-3">
                <p className="flex gap-2">
                  <span aria-hidden className={`w-4 shrink-0 font-semibold ${k.tone}`}>
                    {k.sign}
                  </span>
                  <span>
                    <span className="font-semibold">
                      {k.word} in {c.section}:
                    </span>{" "}
                    {c.label}
                  </span>
                </p>
                {c.before && c.kind === "changed" && (
                  <p className="mt-1 pl-6 text-sm text-muted line-through">{c.before}</p>
                )}
                {c.after && <p className="mt-1 pl-6 text-sm whitespace-pre-line">{c.after}</p>}
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
