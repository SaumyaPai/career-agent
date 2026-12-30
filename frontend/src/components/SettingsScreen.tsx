"use client";

import { useCallback, useEffect, useId, useState } from "react";
import {
  type AgentSettings,
  browserTimezone,
  hourLabel,
  type Invite,
  type InviteList,
} from "@/lib/agent";
import { apiFetch } from "@/lib/api";
import { isIos, type PushState, pushState, turnOffPush, turnOnPush } from "@/lib/push";
import { RequireLogin } from "./AppShell";
import { btnPrimary, btnSecondary, Card, ErrorNote, input, label } from "./ui";

type PushApi = {
  state: () => Promise<PushState>;
  on: (token: string) => Promise<void>;
  off: (token: string) => Promise<void>;
};
const realPush: PushApi = { state: pushState, on: turnOnPush, off: turnOffPush };

function PushCard({ token, push }: { token: string; push: PushApi }) {
  const [state, setState] = useState<PushState | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    push.state().then(setState, () => setState("unsupported"));
  }, [push]);

  async function act(fn: () => Promise<void>, done: string) {
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      await fn();
      setNote(done);
      setState(await push.state());
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const test = () =>
    act(async () => {
      await apiFetch("/me/push/test", token, { method: "POST" });
    }, "Test sent. It should arrive in a few seconds.");

  return (
    <Card title="Notifications on this phone">
      {state === null && <p className="text-muted">Checking…</p>}
      {state === "install-first" && (
        <p>
          On iPhone, notifications work only in the installed app. In Safari, tap{" "}
          <strong>Share → Add to Home Screen</strong>, open Career agent from your Home Screen, then
          come back here.
        </p>
      )}
      {state === "unsupported" && (
        <p className="text-muted">This browser can&apos;t show notifications. Use email instead.</p>
      )}
      {state === "blocked" && (
        <p>
          Notifications are blocked.{" "}
          {isIos() ? (
            <>
              Turn them on in <strong>iPhone Settings → Notifications → Career agent</strong>, then
              reopen the app.
            </>
          ) : (
            <>Allow notifications for this site in your browser&apos;s settings, then reload.</>
          )}
        </p>
      )}
      {state === "off" && (
        <>
          <p className="text-muted">Get your morning digest as a notification.</p>
          <button
            type="button"
            className={`${btnPrimary} mt-3`}
            disabled={busy}
            onClick={() => void act(() => push.on(token), "Notifications are on.")}
          >
            {busy ? "Turning on…" : "Turn on notifications"}
          </button>
        </>
      )}
      {state === "on" && (
        <>
          <p>✓ Notifications are on for this phone.</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <button
              type="button"
              className={btnPrimary}
              disabled={busy}
              onClick={() => void test()}
            >
              Send a test notification
            </button>
            <button
              type="button"
              className={btnSecondary}
              disabled={busy}
              onClick={() =>
                void act(() => push.off(token), "Notifications are off for this phone.")
              }
            >
              Turn off
            </button>
          </div>
        </>
      )}
      {note && (
        <p role="status" className="mt-3 text-sm">
          {note}
        </p>
      )}
      <ErrorNote>{error}</ErrorNote>
    </Card>
  );
}

function DigestCard({
  token,
  settings,
  onSaved,
}: {
  token: string;
  settings: AgentSettings;
  onSaved: (s: AgentSettings) => void;
}) {
  const hourId = useId();
  const [hour, setHour] = useState(settings.digest_hour);
  const [push, setPush] = useState(settings.push_enabled);
  const [email, setEmail] = useState(settings.email_enabled);
  const [paused, setPaused] = useState(settings.paused);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setSaved(false);
    setError(null);
    try {
      const s = await apiFetch<AgentSettings>("/me/settings", token, {
        method: "PUT",
        json: {
          digest_hour: hour,
          timezone: browserTimezone(),
          push_enabled: push,
          email_enabled: email,
          paused,
        },
      });
      onSaved(s);
      setSaved(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Morning digest">
      <form onSubmit={save} className="space-y-3">
        <div>
          <label htmlFor={hourId} className={label}>
            Send it at
          </label>
          <select
            id={hourId}
            className={input}
            value={hour}
            onChange={(e) => setHour(Number(e.target.value))}
          >
            {Array.from({ length: 24 }, (_, h) => (
              <option key={h} value={h}>
                {hourLabel(h)}
              </option>
            ))}
          </select>
          <p className="mt-1 text-sm text-muted">
            Your time ({browserTimezone()}). It can arrive up to half an hour late.
          </p>
        </div>
        <fieldset className="space-y-1">
          <legend className={label}>Send it as</legend>
          <label className="flex min-h-11 items-center gap-3">
            <input
              type="checkbox"
              className="size-5 accent-brand"
              checked={push}
              onChange={(e) => setPush(e.target.checked)}
            />
            Notification{" "}
            <span className="text-sm text-muted">
              ({settings.push_devices === 1 ? "1 device" : `${settings.push_devices} devices`} on)
            </span>
          </label>
          <label className="flex min-h-11 items-center gap-3">
            <input
              type="checkbox"
              className="size-5 accent-brand"
              checked={email}
              disabled={!settings.email_available}
              onChange={(e) => setEmail(e.target.checked)}
            />
            Email
            {!settings.email_available && (
              <span className="text-sm text-muted">(not set up on the server yet)</span>
            )}
          </label>
        </fieldset>
        <label className="flex min-h-11 items-center gap-3">
          <input
            type="checkbox"
            className="size-5 accent-brand"
            checked={paused}
            onChange={(e) => setPaused(e.target.checked)}
          />
          Pause the digest (e.g. while travelling)
        </label>
        <button type="submit" className={btnPrimary} disabled={busy}>
          {busy ? "Saving…" : "Save"}
        </button>
        {saved && (
          <p role="status" className="text-sm">
            Saved.
          </p>
        )}
        <ErrorNote>{error}</ErrorNote>
      </form>
    </Card>
  );
}

function InvitesCard({ token }: { token: string }) {
  const noteId = useId();
  const [data, setData] = useState<InviteList | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);

  const load = useCallback(
    (signal?: AbortSignal) =>
      apiFetch<InviteList>("/me/invites", token, { signal }).then(setData, (err: unknown) => {
        if ((err as Error)?.name !== "AbortError") setError((err as Error).message);
      }),
    [token],
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiFetch<Invite>("/me/invites", token, { json: { note: note.trim() || null } });
      setNote("");
      await load();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function share(code: string) {
    const text = `Join me on Career agent: ${window.location.origin} . Tap "Have an invite code? Create an account" and use code ${code}`;
    try {
      if (navigator.share) await navigator.share({ text });
      else await navigator.clipboard.writeText(text);
      setCopied(code);
    } catch {
      /* the person closed the share sheet */
    }
  }

  async function remove(code: string) {
    setError(null);
    try {
      await apiFetch(`/me/invites/${code}`, token, { method: "DELETE" });
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <Card title="Invite friends">
      {data && (
        <p className="text-muted">
          {data.users} of {data.max_users} people use the app. Each code works once.
        </p>
      )}
      {data && !data.signup_ready && (
        <p className="mt-2 text-sm">
          Sign-up isn&apos;t switched on yet: add SUPABASE_SECRET_KEY on Render (docs/SETUP.md).
        </p>
      )}
      <form onSubmit={create} className="mt-3 flex flex-wrap items-end gap-2">
        <div className="min-w-0 flex-1">
          <label htmlFor={noteId} className={label}>
            Who is it for? <span className="font-normal text-muted">(optional)</span>
          </label>
          <input
            id={noteId}
            className={input}
            value={note}
            maxLength={80}
            onChange={(e) => setNote(e.target.value)}
          />
        </div>
        <button type="submit" className={btnSecondary} disabled={busy}>
          {busy ? "Making…" : "New invite code"}
        </button>
      </form>
      <ErrorNote>{error}</ErrorNote>
      {data && data.invites.length > 0 && (
        <ul className="mt-4 divide-y divide-line rounded-xl border border-line">
          {data.invites.map((i) => (
            <li key={i.code} className="flex flex-wrap items-center gap-2 px-3 py-2">
              <span className="font-mono text-lg tracking-widest" data-testid="invite-code">
                {i.code}
              </span>
              <span className="flex-1 text-sm text-muted">
                {i.note ?? ""}
                {i.used ? " · used" : ""}
              </span>
              {!i.used && (
                <>
                  <button
                    type="button"
                    className={`${btnSecondary} text-sm`}
                    onClick={() => void share(i.code)}
                  >
                    {copied === i.code ? "Shared" : "Share"}
                  </button>
                  <button
                    type="button"
                    className="min-h-11 min-w-11 rounded-lg text-muted"
                    aria-label={`Delete code ${i.code}`}
                    onClick={() => void remove(i.code)}
                  >
                    ✕
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function SettingsScreen({ token, push = realPush }: { token: string; push?: PushApi }) {
  const [settings, setSettings] = useState<AgentSettings | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch<AgentSettings>("/me/settings", token, { signal: controller.signal }).then(
      setSettings,
      (err: unknown) => {
        if ((err as Error)?.name !== "AbortError") setError((err as Error).message);
      },
    );
    return () => controller.abort();
  }, [token]);

  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (!settings) return <p className="text-muted">Loading…</p>;
  return (
    <div className="space-y-6">
      <PushCard token={token} push={push} />
      <DigestCard token={token} settings={settings} onSaved={setSettings} />
      {settings.is_owner && <InvitesCard token={token} />}
    </div>
  );
}

export function SettingsRoute() {
  return <RequireLogin>{(token) => <SettingsScreen token={token} />}</RequireLogin>;
}
