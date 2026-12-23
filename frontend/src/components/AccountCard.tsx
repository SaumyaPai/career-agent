"use client";

import { useState } from "react";
import { useAuth } from "./AuthProvider";
import { authMessage, MIN_PASSWORD } from "./SignIn";
import { btnPrimary, btnSecondary, Card, ErrorNote, input, label } from "./ui";

/**
 * Set or change the password while signed in. Accounts first made with an email link
 * have no password, and the installed iPhone app needs one to sign in.
 */
export function AccountCard() {
  const { supabase, session } = useAuth();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  if (!supabase || !session) return null;
  const email = session.user?.email;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (password.length < MIN_PASSWORD) {
      setError(`Use at least ${MIN_PASSWORD} characters for your password.`);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const { error: err } = await supabase!.auth.updateUser({ password });
      if (err) setError(authMessage(err));
      else {
        setSaved(true);
        setOpen(false);
        setPassword("");
      }
    } catch {
      setError("Can't reach the sign-in service. Check your connection and try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Account">
      {email && (
        <p className="text-muted">
          Signed in as <strong className="break-all text-ink">{email}</strong>
        </p>
      )}
      {saved && (
        <p role="status" className="mt-3 rounded-xl bg-band px-3 py-2">
          Password saved. You can now sign in with it, including in the app on your home screen.
        </p>
      )}
      {open ? (
        <form onSubmit={save} className="mt-4 space-y-4" noValidate>
          <div>
            <label htmlFor="account-password" className={label}>
              New password{" "}
              <span className="font-normal text-muted">(at least {MIN_PASSWORD} characters)</span>
            </label>
            <input
              id="account-password"
              type={show ? "text" : "password"}
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={input}
            />
            <label className="mt-2 flex min-h-11 items-center gap-3 text-sm">
              <input
                type="checkbox"
                checked={show}
                onChange={(e) => setShow(e.target.checked)}
                className="h-5 w-5 accent-brand"
              />
              Show password
            </label>
          </div>
          <ErrorNote>{error}</ErrorNote>
          <div className="flex flex-wrap gap-3">
            <button type="submit" disabled={busy} className={btnPrimary}>
              {busy ? "Saving…" : "Save password"}
            </button>
            <button
              type="button"
              className={btnSecondary}
              onClick={() => {
                setOpen(false);
                setError(null);
              }}
            >
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <>
          <p className="mt-2 text-sm text-muted">
            Made your account with an email link? Set a password to sign in from the app on your
            home screen.
          </p>
          <button
            type="button"
            className={`${btnSecondary} mt-3`}
            onClick={() => {
              setOpen(true);
              setSaved(false);
            }}
          >
            Set or change password
          </button>
        </>
      )}
    </Card>
  );
}
