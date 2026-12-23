"use client";

import { useEffect, useState } from "react";
import { apiBaseUrl, fetchHealth, type Health } from "@/lib/api";

/** After this long without an answer, the free Render server is probably waking up. */
export const WAKING_AFTER_MS = 3000;
/** Render's cold start can take about a minute; give up after 90 seconds. */
export const GIVE_UP_AFTER_MS = 90_000;

type State =
  | { kind: "checking" }
  | { kind: "waking" }
  | { kind: "online"; health: Health }
  | { kind: "offline"; reason: string };

export function BackendStatus({ baseUrl = apiBaseUrl() }: { baseUrl?: string }) {
  const [state, setState] = useState<State>({ kind: "checking" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    const waking = setTimeout(() => active && setState({ kind: "waking" }), WAKING_AFTER_MS);
    const giveUp = setTimeout(() => controller.abort(), GIVE_UP_AFTER_MS);
    fetchHealth(baseUrl, controller.signal)
      .then(
        (health) => active && setState({ kind: "online", health }),
        (err: unknown) => {
          if (!active) return;
          const reason = controller.signal.aborted
            ? "The server did not answer within 90 seconds."
            : err instanceof Error
              ? err.message
              : "Could not reach the server.";
          setState({ kind: "offline", reason });
        },
      )
      .finally(() => {
        clearTimeout(waking);
        clearTimeout(giveUp);
      });
    return () => {
      active = false;
      clearTimeout(waking);
      clearTimeout(giveUp);
      controller.abort();
    };
  }, [baseUrl, attempt]);

  const retry = () => {
    setState({ kind: "checking" });
    setAttempt((n) => n + 1);
  };

  const dot = {
    checking: "bg-slate-400",
    waking: "bg-amber-500 animate-pulse motion-reduce:animate-none",
    online: "bg-emerald-500",
    offline: "bg-red-500",
  }[state.kind];

  return (
    <section
      aria-labelledby="backend-status-title"
      className="rounded-2xl border border-line bg-panel p-5 sm:p-6"
    >
      <h2 id="backend-status-title" className="text-sm font-semibold text-muted">
        Backend
      </h2>
      <div role="status" aria-live="polite" className="mt-2 flex items-start gap-3">
        <span aria-hidden className={`mt-2 h-3 w-3 shrink-0 rounded-full ${dot}`} />
        <div className="min-w-0">
          {state.kind === "checking" && <p className="text-lg font-semibold">Checking…</p>}
          {state.kind === "waking" && (
            <>
              <p className="text-lg font-semibold">Waking up the server</p>
              <p className="text-muted">
                The free server sleeps when idle. This can take up to a minute.
              </p>
            </>
          )}
          {state.kind === "online" && (
            <>
              <p className="text-lg font-semibold">Online</p>
              <p className="text-muted">
                Version {state.health.version} · {state.health.env}
              </p>
            </>
          )}
          {state.kind === "offline" && (
            <>
              <p className="text-lg font-semibold">Can&apos;t reach the server</p>
              <p className="text-muted">{state.reason}</p>
            </>
          )}
        </div>
      </div>
      {state.kind === "offline" && (
        <button
          type="button"
          onClick={retry}
          className="mt-4 min-h-11 rounded-xl bg-brand px-5 font-semibold text-white focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-brand"
        >
          Try again
        </button>
      )}
    </section>
  );
}
