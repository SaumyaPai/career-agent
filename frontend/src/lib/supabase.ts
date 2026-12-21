import { createClient, type SupabaseClient } from "@supabase/supabase-js";

/**
 * Supabase is used only for sign-in. The publishable (anon) key is safe in the browser:
 * the backend checks every request's login token itself.
 */
let client: SupabaseClient | null | undefined;

export function getSupabase(): SupabaseClient | null {
  if (client !== undefined) return client;
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
  client =
    url && key
      ? createClient(url, key, {
          auth: {
            persistSession: true,
            autoRefreshToken: true,
            detectSessionInUrl: true,
            // "implicit" lets an email link opened in another browser (e.g. Gmail's) still work.
            flowType: "implicit",
          },
        })
      : null;
  return client;
}

/** For tests only. */
export function setSupabaseForTests(c: SupabaseClient | null | undefined): void {
  client = c;
}
