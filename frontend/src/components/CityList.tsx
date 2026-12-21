"use client";

import { useState } from "react";
import { MAX_CITIES } from "@/lib/types";
import { btnSecondary, input } from "./ui";

/** An ordered list of cities: first is most preferred. */
export function CityList({
  cities,
  onChange,
  idPrefix,
}: {
  cities: string[];
  onChange: (next: string[]) => void;
  idPrefix: string;
}) {
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);

  function add() {
    const city = draft.trim().replace(/\s+/g, " ");
    if (!city) return;
    if (cities.some((c) => c.toLowerCase() === city.toLowerCase())) {
      setError(`${city} is already in the list.`);
      return;
    }
    if (cities.length >= MAX_CITIES) {
      setError(`You can add up to ${MAX_CITIES} cities.`);
      return;
    }
    onChange([...cities, city]);
    setDraft("");
    setError(null);
  }

  function move(i: number, by: -1 | 1) {
    const next = [...cities];
    [next[i], next[i + by]] = [next[i + by], next[i]];
    onChange(next);
  }

  const small = "min-h-11 min-w-11 rounded-lg border border-line px-2 disabled:opacity-40";
  return (
    <div>
      {cities.length > 0 ? (
        <ol className="space-y-2" aria-label="Cities, most preferred first">
          {cities.map((c, i) => (
            <li key={c} className="flex items-center gap-2 rounded-xl border border-line px-3 py-1">
              <span className="w-5 font-semibold text-muted">{i + 1}</span>
              <span className="min-w-0 flex-1 truncate">{c}</span>
              <button
                type="button"
                className={small}
                disabled={i === 0}
                onClick={() => move(i, -1)}
                aria-label={`Move ${c} up`}
              >
                ↑
              </button>
              <button
                type="button"
                className={small}
                disabled={i === cities.length - 1}
                onClick={() => move(i, 1)}
                aria-label={`Move ${c} down`}
              >
                ↓
              </button>
              <button
                type="button"
                className={small}
                onClick={() => onChange(cities.filter((x) => x !== c))}
                aria-label={`Remove ${c}`}
              >
                ✕
              </button>
            </li>
          ))}
        </ol>
      ) : (
        <p className="text-muted">No cities yet: jobs from anywhere will match.</p>
      )}
      {cities.length < MAX_CITIES && (
        <div className="mt-2 flex gap-2">
          <label htmlFor={`${idPrefix}-city`} className="sr-only">
            Add a city
          </label>
          <input
            id={`${idPrefix}-city`}
            placeholder="Add a city"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                add();
              }
            }}
            className={`${input} mt-0`}
          />
          <button type="button" className={btnSecondary} onClick={add}>
            Add
          </button>
        </div>
      )}
      {error && (
        <p role="alert" className="mt-2 text-sm text-red-700 dark:text-red-300">
          {error}
        </p>
      )}
    </div>
  );
}
