"use client";

import type { AuthError } from "@supabase/supabase-js";
import { useState } from "react";
import { useAuth } from "./AuthProvider";
import { btnPrimary, btnSecondary, Card, ErrorNote, input, label } from "./ui";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
export const MIN_PASSWORD = 8;

type Mode = "signin" | "signup" | "link" | "reset";
type Sent = { kind: "confirm" | "link" | "reset"; email: string };

const TITLES: Record<Mode, string> = {
  signin: "Sign in",
  signup: "Create your account",
  link: "Sign in with an email link",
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
 * email links open in Safari instead. Email links (and codes) remain as a backup.
 */
export function SignIn() {
  const { supabase } = useAuth();
  const [mode, setMode] = useState<Mode>("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [code, setCode] = useState("");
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
    setCode("");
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
    const here = window.location.href.split("#")[0];
    void run(async () => {
      if (mode === "signin") {
        const { error: err } = await auth.signInWithPassword({ email: value, password });
        if (err) setError(authMessage(err));
      } else if (mode === "signup") {
        const { data, error: err } = await auth.signUp({
          email: value,
          password,
          options: { emailRedirectTo: here },
        });
        if (err) setError(authMessage(err));
        else if (!data.session) setSent({ kind: "confirm", email: value });
      } else if (mode === "link") {
        const { error: err } = await auth.signInWithOtp({
          email: value,
          options: { emailRedirectTo: here },
        });
        if (err) setError(authMessage(err));
        else setSent({ kind: "link", email: value });
      } else {
        const { error: err } = await auth.resetPasswordForEmail(value, {
          redirectTo: `${window.location.origin}/profile`,
        });
        if (err) setError(authMessage(err));
        else setSent({ kind: "reset", email: value });
      }
    });
  }

  function verify(e: React.FormEvent) {
    e.preventDefault();
    const token = code.replace(/\s/g, "");
    if (!/^\d{6,10}$/.test(token)) return setError("Enter the code from the email.");
    void run(async () => {
      const { error: err } = await auth.verifyOtp({ email: sent!.email, token, type: "email" });
      if (err) setError("That code didn't work. It may have expired; send a new one.");
    });
  }

  const linkBtn =
    "min-h-11 text-left font-semibold text-brand underline-offset-4 hover:underline focus-visible:outline-3 focus-visible:outline-brand";

  if (sent) {
    const where = <strong className="break-all">{sent.email}</strong>;
    return (
      <Card title="Check your email">
        {sent.kind === "confirm" && (
          <p>
            We sent a confirmation link to {where}. Tap it once to confirm your account (it may open
            in your browser). Then come back here and sign in with your password.
          </p>
        )}
        {sent.kind === "link" && (
          <p>
            We sent a sign-in link to {where}. Tap the link in that email to sign in. It can take a
            minute to arrive; check spam too.
          </p>
        )}
        {sent.kind === "reset" && (
          <p>
            We sent a password reset link to {where}. Tap it to choose a new password, then sign in
            here with the new password.
          </p>
        )}
        <button type="button" className={`${btnPrimary} mt-4`} onClick={() => go("signin")}>
          Back to sign in
        </button>
        {sent.kind === "link" && (
          <details className="mt-4">
            <summary className="cursor-pointer text-sm font-semibold">Got a code instead?</summary>
            <form onSubmit={verify} className="mt-3" noValidate>
              <label htmlFor="otp" className={label}>
                Code
              </label>
              <input
                id="otp"
                inputMode="numeric"
                autoComplete="one-time-code"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                className={`${input} max-w-48 tracking-widest`}
              />
              <ErrorNote>{error}</ErrorNote>
              <button type="submit" disabled={busy} className={`${btnSecondary} mt-4`}>
                {busy ? "Checking…" : "Sign in with code"}
              </button>
            </form>
          </details>
        )}
      </Card>
    );
  }

  const submitLabel = {
    signin: busy ? "Signing in…" : "Sign in",
    signup: busy ? "Creating…" : "Create account",
    link: busy ? "Sending…" : "Email me a sign-in link",
    reset: busy ? "Sending…" : "Email me a reset link",
  }[mode];

  return (
    <Card title={TITLES[mode]}>
      {mode === "signup" && (
        <p className="text-muted">
          We&apos;ll email you once to confirm it&apos;s you. After that, sign in with your email
          and password, also inside the installed app.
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
        <ErrorNote>{error}</ErrorNote>
        <button type="submit" disabled={busy} className={btnPrimary}>
          {submitLabel}
        </button>
      </form>
      <div className="mt-4 flex flex-col items-start">
        {mode === "signin" && (
          <>
            <button type="button" className={linkBtn} onClick={() => go("signup")}>
              New here? Create an account
            </button>
            <button type="button" className={linkBtn} onClick={() => go("reset")}>
              Forgot password?
            </button>
            <button type="button" className={linkBtn} onClick={() => go("link")}>
              Email me a sign-in link instead
            </button>
          </>
        )}
        {mode !== "signin" && (
          <button type="button" className={linkBtn} onClick={() => go("signin")}>
            {mode === "signup" ? "Already have an account? Sign in" : "Sign in with password"}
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
