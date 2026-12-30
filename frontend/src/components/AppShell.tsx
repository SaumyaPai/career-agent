"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { AuthProvider, useAuth } from "./AuthProvider";
import { SetNewPassword, SignIn } from "./SignIn";

const NAV = [
  { href: "/", name: "Home" },
  { href: "/today", name: "Today" },
  { href: "/profile", name: "Profile" },
  { href: "/tracks", name: "Job tracks" },
  { href: "/resume", name: "Resume" },
  { href: "/jobs", name: "Jobs" },
  { href: "/tracker", name: "Tracker" },
];

function Header() {
  const pathname = usePathname();
  const { session, signOut } = useAuth();
  return (
    <header className="bg-header text-white">
      <div className="mx-auto flex max-w-3xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 sm:px-6">
        <Link href="/" className="flex items-center gap-3">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/icons/icon-192.png" alt="" width={32} height={32} className="rounded-lg" />
          <span className="text-lg font-semibold">Career agent</span>
        </Link>
        {session && (
          <Link
            href="/settings"
            className="ml-auto inline-flex min-h-11 items-center rounded-lg px-2 text-sm font-semibold underline-offset-4 hover:underline"
          >
            Settings
          </Link>
        )}
        {session && (
          <button
            type="button"
            onClick={signOut}
            className="min-h-11 rounded-lg px-2 text-sm font-semibold underline-offset-4 hover:underline"
          >
            Sign out
          </button>
        )}
        <nav aria-label="Main" className="w-full sm:order-none sm:w-auto">
          <ul className="-mx-1 flex flex-wrap gap-1">
            {NAV.map((n) => {
              const current = n.href === "/" ? pathname === "/" : pathname.startsWith(n.href);
              return (
                <li key={n.href}>
                  <Link
                    href={n.href}
                    aria-current={current ? "page" : undefined}
                    className={`inline-flex min-h-11 items-center whitespace-nowrap rounded-lg px-3 font-semibold ${current ? "bg-white/20" : "hover:bg-white/10"}`}
                  >
                    {n.name}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
      </div>
    </header>
  );
}

function LinkErrorNote() {
  const { linkError, clearLinkError } = useAuth();
  if (!linkError) return null;
  return (
    <div
      role="status"
      className="mb-6 flex items-start gap-3 rounded-xl border border-line bg-band px-4 py-3"
    >
      <p className="flex-1">{linkError}</p>
      <button
        type="button"
        onClick={clearLinkError}
        aria-label="Dismiss"
        className="min-h-11 min-w-11 rounded-lg font-semibold"
      >
        ✕
      </button>
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <AuthProvider>
      <Header />
      <main className="mx-auto max-w-3xl px-4 py-6 sm:px-6 sm:py-10">
        <LinkErrorNote />
        {children}
      </main>
    </AuthProvider>
  );
}

/** Shows the sign-in form until the user is signed in, then renders children with the token. */
export function RequireLogin({ children }: { children: (token: string) => React.ReactNode }) {
  const { session, loading, recovery } = useAuth();
  if (loading) {
    return (
      <p role="status" className="text-muted">
        Loading…
      </p>
    );
  }
  if (!session) return <SignIn />;
  if (recovery) return <SetNewPassword />;
  return <>{children(session.access_token)}</>;
}
