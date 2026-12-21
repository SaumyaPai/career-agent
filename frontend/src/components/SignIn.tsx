"use client";

import { useState } from "react";
import { useAuth } from "./AuthProvider";
import { btnPrimary, btnSecondary, Card, ErrorNote, input, label } from "./ui";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/**
 * Email sign-in. Supabase emails a link and a 6-digit code. The link works in a browser;
 * the code is for the installed app, which can't receive links from the email app.
 */
export function SignIn() {
  const { supabase } = useAuth();
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [sentTo, setSentTo] = useState<string | null>(null);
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

  async function sendEmail(e: React.FormEvent) {
    e.preventDefault();
    const value = email.trim();
    if (!EMAIL_RE.test(value)) {
      setError("Enter a valid email address.");
      return;
    }
    setBusy(true);
    setError(null);
    const { error: err } = await supabase!.auth.signInWithOtp({
      email: value,
      options: { emailRedirectTo: window.location.href.split("#")[0] },
    });
    setBusy(false);
    if (err) setError(err.message || "Couldn't send the email. Try again in a minute.");
    else setSentTo(value);
  }

  async function verify(e: React.FormEvent) {
    e.preventDefault();
    const token = code.replace(/\s/g, "");
    if (!/^\d{6,10}$/.test(token)) {
      setError("Enter the code from the email.");
      return;
    }
    setBusy(true);
    setError(null);
    const { error: err } = await supabase!.auth.verifyOtp({ email: sentTo!, token, type: "email" });
    setBusy(false);
    if (err) setError("That code didn't work. It may have expired; send a new one.");
  }

  if (sentTo) {
    return (
      <Card title="Check your email">
        <p>
          We sent a sign-in link to <strong className="break-all">{sentTo}</strong>. Tap the link in
          that email to sign in. It can take a minute to arrive; check spam too.
        </p>
        <button
          type="button"
          className={`${btnSecondary} mt-4`}
          onClick={() => {
            setSentTo(null);
            setCode("");
            setError(null);
          }}
        >
          Use another email
        </button>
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
            <button type="submit" disabled={busy} className={`${btnPrimary} mt-4`}>
              {busy ? "Checking…" : "Sign in"}
            </button>
          </form>
        </details>
      </Card>
    );
  }

  return (
    <Card title="Sign in">
      <p className="text-muted">No password needed. We&apos;ll email you a sign-in link.</p>
      <form onSubmit={sendEmail} className="mt-4" noValidate>
        <label htmlFor="email" className={label}>
          Email
        </label>
        <input
          id="email"
          type="email"
          inputMode="email"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className={input}
        />
        <ErrorNote>{error}</ErrorNote>
        <button type="submit" disabled={busy} className={`${btnPrimary} mt-4`}>
          {busy ? "Sending…" : "Email me a sign-in link"}
        </button>
      </form>
    </Card>
  );
}
