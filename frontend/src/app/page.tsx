import Link from "next/link";
import { BackendStatus } from "@/components/BackendStatus";
import { btnPrimary, btnSecondary } from "@/components/ui";

const PHASES = [
  { n: 0, name: "Setup", note: "App, server, database and tests running" },
  { n: 1, name: "Profile and job tracks", note: "Upload your resume, choose the roles you want" },
  { n: 2, name: "Resume studio", note: "ATS score, rewrites, versions, export" },
  { n: 3, name: "Jobs and tracker", note: "Matching roles with fit scores" },
  { n: 4, name: "Daily agent", note: "Morning digest on your phone" },
  { n: 5, name: "Learning feed", note: "Tips and posts for each role" },
  { n: 6, name: "Post studio", note: "LinkedIn post ideas and drafts" },
  { n: 7, name: "Coach and prep", note: "Chat coach, portfolio review, interview prep" },
];
const CURRENT = 1;

export default function Home() {
  return (
    <>
      <h1 className="text-4xl leading-tight font-semibold sm:text-5xl">
        Your job search, run every morning.
      </h1>
      <p className="mt-3 max-w-prose text-lg text-muted">
        Choose the roles you want. The agent finds matching jobs, scores your fit, tailors your
        resume and plans your LinkedIn posts.
      </p>

      <div className="mt-6 flex flex-wrap gap-3">
        <Link href="/profile" className={btnPrimary}>
          Set up your profile
        </Link>
        <Link href="/tracks" className={btnSecondary}>
          Choose job tracks
        </Link>
      </div>

      <div className="mt-8">
        <BackendStatus />
      </div>

      <section aria-labelledby="progress-title" className="mt-10">
        <h2 id="progress-title" className="text-xl font-semibold">
          Build progress
        </h2>
        <ol className="mt-4 divide-y divide-line overflow-hidden rounded-2xl border border-line">
          {PHASES.map((p) => (
            <li
              key={p.n}
              aria-current={p.n === CURRENT ? "step" : undefined}
              className={`flex gap-4 px-4 py-3 ${p.n === CURRENT ? "bg-band" : ""}`}
            >
              <span
                className={`w-6 shrink-0 font-semibold ${p.n === CURRENT ? "text-brand" : "text-muted"}`}
              >
                {p.n}
              </span>
              <span className="min-w-0">
                <span className="block font-semibold">
                  {p.name}
                  {p.n === CURRENT && <span className="ml-2 text-sm text-brand">In progress</span>}
                </span>
                <span className="block text-sm text-muted">{p.note}</span>
              </span>
            </li>
          ))}
        </ol>
      </section>
    </>
  );
}
