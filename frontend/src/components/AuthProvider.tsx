"use client";

import type { Session, SupabaseClient } from "@supabase/supabase-js";
import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { getSupabase } from "@/lib/supabase";

type AuthState = {
  supabase: SupabaseClient | null;
  session: Session | null;
  loading: boolean;
  /** True after a password reset link was opened, until a new password is saved. */
  recovery: boolean;
  clearRecovery: () => void;
  /** A problem with an email link (e.g. expired), read from the page address. */
  linkError: string | null;
  clearLinkError: () => void;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({
  children,
  client,
}: {
  children: React.ReactNode;
  client?: SupabaseClient | null;
}) {
  const supabase = useMemo(() => (client === undefined ? getSupabase() : client), [client]);
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(supabase !== null);
  const [recovery, setRecovery] = useState(false);
  const [linkError, setLinkError] = useState<string | null>(null);

  useEffect(() => {
    const message = readLinkError(window.location.hash);
    if (!message) return;
    // Remove "#error=..." from the address bar so a reload doesn't show it again.
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
    queueMicrotask(() => setLinkError(message));
  }, []);

  useEffect(() => {
    if (!supabase) return;
    let active = true;
    supabase.auth.getSession().then(({ data }) => {
      if (!active) return;
      setSession(data.session);
      setLoading(false);
    });
    const { data } = supabase.auth.onAuthStateChange((event, s) => {
      if (!active) return;
      if (event === "PASSWORD_RECOVERY") setRecovery(true);
      setSession(s);
      setLoading(false);
    });
    return () => {
      active = false;
      data.subscription.unsubscribe();
    };
  }, [supabase]);

  const value = useMemo<AuthState>(
    () => ({
      supabase,
      session,
      loading,
      recovery,
      clearRecovery: () => setRecovery(false),
      linkError,
      clearLinkError: () => setLinkError(null),
      signOut: async () => {
        await supabase?.auth.signOut();
        setSession(null);
        setRecovery(false);
      },
    }),
    [supabase, session, loading, recovery, linkError],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}

/** Turns Supabase's "#error=...&error_code=otp_expired" into a sentence, or null. */
export function readLinkError(hash: string): string | null {
  const params = new URLSearchParams(hash.replace(/^#/, ""));
  const code = params.get("error_code");
  if (!params.get("error") && !code) return null;
  if (code === "otp_expired") {
    return "That email link has expired or was already used. If you're signed in, you can carry on; otherwise sign in with your password.";
  }
  return (
    params.get("error_description") ??
    "That email link didn't work. Please sign in with your password."
  );
}
