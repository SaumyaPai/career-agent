"use client";

import type { AuthError } from "@supabase/supabase-js";
import { useState } from "react";
import { apiBaseUrl, errorMessage } from "@/lib/api";
import { useAuth } from "./AuthProvider";
import { btnPrimary, Card, ErrorNote, input, label } from "./ui";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
export const MIN_PASSWORD = 8;

type Mode = "signin" | "signup" | "reset";
type Sent = { kind: "reset"; email: string };

/** Accounts are made by the server, only with an invite code from the app's owner. */
export async function createAccount(email: string, password: string, code: string): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${apiBaseUrl()}/signup`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, invite_code: code }),
    });
  } catch {
    throw new Error("Can't reach the server. Check your connection and try again.");
  }
  if (!res.ok) {
    const body: unknown = await res.json().catch(() => null);
    throw new Error(errorMessage(res.status, body));
  }
}

const TITLES: Record<Mode, string> = {
  signin: "Sign in",
  signup: "Create your account",
  reset: "Reset your password",
};

/** Supabase's messages, said plainly. */
export function authMessage(err: AuthError | { message?: string; status?: number }): string {
  const msg = err.message ?? "";
  if (err.status === 429 || /rate limit/i.test(msg)) {
    return "Too many emails were sent. Please wait a while and try again.";
  }
  if (/invalid login credentials/i.test(msg)) return "Wrong email or password.";
  if (/email not confirmed/i.test(msg)) {
    return "Confirm your email first: tap the link in the email we sent when you created your account.";
  }
  return msg || "Something went wrong. Please try again.";
}

/**
 * Sign-in by email and password, so it works inside the installed app on iPhone, where
 * email links open in Safari instead. Emails are only sent to confirm a new account or
 * reset a password.
 */
export function SignIn() {
  const { supabase } = useAuth();
  const [mode, setMode] = useState<Mode>("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [sent, setSent] = useState<Sent | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!supabase) {
    return (
      <Card title="Sign-in isn't set up yet">
        <p className="text-muted">
          Add the Supabase URL and publishable key to the app&apos;s settings on Vercel. See
          docs/SETUP.md, Phase 1.
        </p>
      </Card>
    );
  }
  const auth = supabase.auth;

  function go(next: Mode) {
    setMode(next);
    setSent(null);
    setError(null);
  }

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch {
      setError("Can't reach the sign-in service. Check your connection and try again.");
    } finally {
      setBusy(false);
    }
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const value = email.trim();
    if (!EMAIL_RE.test(value)) return setError("Enter a valid email address.");
    const needsPassword = mode === "signin" || mode === "signup";
    if (needsPassword && !password) return setError("Enter your password.");
    if (mode === "signup" && password.length < MIN_PASSWORD) {
      return setError(`Use at least ${MIN_PASSWORD} characters for your password.`);
    }
    if (mode === "signup" && code.trim().length < 6) {
      return setError("Enter the invite code you were sent.");
    }
    void run(async () => {
      if (mode === "signin") {
        const { error: err } = await auth.signInWithPassword({ email: value, password });
        if (err) setError(authMessage(err));
      } else if (mode === "signup") {
        try {
          await createAccount(value, password, code.trim());
        } catch (err) {
          setError((err as Error).message);
          return;
        }
        const { error: err } = await auth.signInWithPassword({ email: value, password });
        if (err) setError(authMessage(err));
      } else {
        const { error: err } = await auth.resetPasswordForEmail(value, {
          redirectTo: `${window.location.origin}/profile`,
        });
        if (err) setError(authMessage(err));
        else setSent({ kind: "reset", email: value });
      }
    });
  }

  const linkBtn =
    "min-h-11 text-left font-semibold text-brand underline-offset-4 hover:underline focus-visible:outline-3 focus-visible:outline-brand";

  if (sent) {
    const where = <strong className="break-all">{sent.email}</strong>;
    return (
      <Card title="Check your email">
        <p>
          We sent a password reset link to {where}. Tap it to choose a new password, then sign in
          here with the new password.
        </p>
        <button type="button" className={`${btnPrimary} mt-4`} onClick={() => go("signin")}>
          Back to sign in
        </button>
      </Card>
    );
  }

  const submitLabel = {
    signin: busy ? "Signing in…" : "Sign in",
    signup: busy ? "Creating…" : "Create account",
    reset: busy ? "Sending…" : "Email me a reset link",
  }[mode];

  return (
    <Card title={TITLES[mode]}>
      {mode === "signup" && (
        <p className="text-muted">
          Career agent is invite-only. Enter the code you were sent; you&apos;ll be signed in
          straight away.
        </p>
      )}
      <form onSubmit={submit} className="space-y-4" noValidate>
        <div>
          <label htmlFor="email" className={label}>
            Email
          </label>
          <input
            id="email"
            type="email"
            inputMode="email"
            autoComplete={mode === "signup" ? "email" : "username"}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className={input}
          />
        </div>
        {(mode === "signin" || mode === "signup") && (
          <div>
            <label htmlFor="password" className={label}>
              Password
              {mode === "signup" && (
                <span className="font-normal text-muted">
                  {" "}
                  (at least {MIN_PASSWORD} characters)
                </span>
              )}
            </label>
            <input
              id="password"
              type={showPassword ? "text" : "password"}
              autoComplete={mode === "signup" ? "new-password" : "current-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={input}
            />
            <label className="mt-2 flex min-h-11 items-center gap-3 text-sm">
              <input
                type="checkbox"
                checked={showPassword}
                onChange={(e) => setShowPassword(e.target.checked)}
                className="h-5 w-5 accent-brand"
              />
              Show password
            </label>
          </div>
        )}
        {mode === "signup" && (
          <div>
            <label htmlFor="invite" className={label}>
              Invite code
            </label>
            <input
              id="invite"
              value={code}
              onChange={(e) => setCode(e.target.value.toUpperCase())}
              autoCapitalize="characters"
              autoCorrect="off"
              autoComplete="off"
              maxLength={16}
              className={`${input} uppercase tracking-widest`}
            />
          </div>
        )}
        <ErrorNote>{error}</ErrorNote>
        <button type="submit" disabled={busy} className={btnPrimary}>
          {submitLabel}
        </button>
      </form>
      <div className="mt-4 flex flex-col items-start">
        {mode === "signin" && (
          <>
            <button type="button" className={linkBtn} onClick={() => go("signup")}>
              Have an invite code? Create an account
            </button>
            <button type="button" className={linkBtn} onClick={() => go("reset")}>
              Forgot password?
            </button>
          </>
        )}
        {mode !== "signin" && (
          <button type="button" className={linkBtn} onClick={() => go("signin")}>
            {mode === "signup" ? "Already have an account? Sign in" : "Back to sign in"}
          </button>
        )}
      </div>
    </Card>
  );
}

/** Shown after a password reset link is opened: Supabase has signed you in to set a new one. */
export function SetNewPassword() {
  const { supabase, clearRecovery } = useAuth();
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (password.length < MIN_PASSWORD) {
      setError(`Use at least ${MIN_PASSWORD} characters for your password.`);
      return;
    }
    setBusy(true);
    setError(null);
    const { error: err } = await supabase!.auth.updateUser({ password });
    setBusy(false);
    if (err) setError(authMessage(err));
    else clearRecovery();
  }

  return (
    <Card title="Choose a new password">
      <form onSubmit={save} className="space-y-4" noValidate>
        <div>
          <label htmlFor="new-password" className={label}>
            New password{" "}
            <span className="font-normal text-muted">(at least {MIN_PASSWORD} characters)</span>
          </label>
          <input
            id="new-password"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className={input}
          />
        </div>
        <ErrorNote>{error}</ErrorNote>
        <button type="submit" disabled={busy} className={btnPrimary}>
          {busy ? "Saving…" : "Save new password"}
        </button>
      </form>
    </Card>
  );
}
