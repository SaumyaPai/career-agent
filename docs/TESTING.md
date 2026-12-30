# Test cases by phase

A phase is done when every test below passes in CI and the manual checks are signed off. The full plan lives in the [architecture doc](https://claude.ai/artifact/ShiQuajNRyKU7drnZ5vhEt).

## Phase 0: Setup

| ID | Test | Where |
| --- | --- | --- |
| T0.1 | `GET /health` returns 200 with status ok and app version | `backend/tests/test_health.py` |
| T0.2 | Vercel origin and preview URLs allowed; other origins blocked by CORS | `backend/tests/test_cors.py` |
| T0.3 | Migrations apply to an empty database; re-running is a no-op | `backend/tests/test_migrations.py` (CI Postgres with pgvector) |
| T0.4 | Home page loads and shows backend status: checking, waking up, online, error with retry | `frontend/src/components/BackendStatus.test.tsx`, `frontend/e2e/home.spec.ts` |
| T0.5 | Manifest valid, icons correct size, iPhone tags present, service worker registered, offline page served | `frontend/e2e/pwa.spec.ts` |
| T0.6 | No secrets committed | `secrets` job in `.github/workflows/ci.yml` (gitleaks) |
| Manual | Deployed app shows Online; installs on phone; offline page in airplane mode | `docs/SETUP.md` checklist |

## Phase 1: Profile and job tracks

| ID | Test | Where |
| --- | --- | --- |
| T1.1 | PDF resume: text, sections and bullets extracted | `backend/tests/test_parser.py` |
| T1.2 | Word (.docx) resume: same sections as the PDF | `backend/tests/test_parser.py` |
| T1.3 | Rejects empty, wrong type, over 5 MB and scanned PDFs with a clear message; nothing saved | `backend/tests/test_parser.py`, `backend/tests/test_api.py` |
| T1.4 | Profile extraction: AI result is checked against the resume text (made-up skills dropped); rules used when AI is down | `backend/tests/test_extract.py`, `backend/tests/test_api.py` |
| T1.5 | Anonymised summary has no name, email, phone, links, employers or colleges | `backend/tests/test_anonymise.py` |
| T1.6 | Login required (no token, expired, wrong signer, wrong audience = 401); users only see and change their own rows, in the API and in the database (RLS) | `backend/tests/test_api.py`, `backend/tests/test_rls.py` |
| T1.7 | All 9 track presets load and are valid | `backend/tests/test_presets.py` |
| T1.8 | Custom track from 2–3 job posts: only titles and keywords found in the posts are kept; no resume data sent | `backend/tests/test_custom_track.py` |
| T1.9 | At most 3 active tracks (API 409 and database trigger); a paused 4th is allowed; city list max 5 | `backend/tests/test_api.py`, `backend/tests/test_rls.py`, `frontend/src/components/TracksScreen.test.tsx` |
| T1.10 | Phone and desktop: create account, sign in with email and password, forgot password, resume upload, profile edit, add track, city order, 3-track limit, sign out, no sideways scroll | `frontend/e2e/profile.spec.ts`, `frontend/e2e/tracks.spec.ts`, unit tests in `frontend/src/**/*.test.tsx` |
| T1.11 | Setup problems are explained: a wrong `DATABASE_URL` gives a plain hint (never the password), errors reach the browser with CORS headers, `/health/setup` checks database, login and AI keys; expired email links show a clear note | `backend/tests/test_diagnostics.py`, `frontend/src/components/SignIn.test.tsx`, `frontend/e2e/profile.spec.ts` |
| T1.12 | Signed in (e.g. in Safari), you can set or change your password, so the installed app can sign in | `frontend/src/components/AccountCard.test.tsx`, `frontend/e2e/profile.spec.ts` |
| Manual | Account confirmation email arrives; password sign-in works in the installed app; real resume upload on the deployed app | `docs/SETUP.md` Phase 1 checklist |

Run the frontend E2E tests locally with the same fake Supabase values as CI:
`NEXT_PUBLIC_SUPABASE_URL=https://fakeproj.supabase.co NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=x npm run build && npm run test:e2e`

## Phase 2: Resume studio

| ID | Test | Where |
| --- | --- | --- |
| T2.1 | ATS checks pass and fail on fixtures: missing contact, weak or unquantified bullets, placeholders, over one page; uploaded-file checks for two columns, tables, images and pages | `backend/tests/test_ats.py`, `backend/tests/test_layout.py` |
| T2.2 | The same resume and job get the same score every time | `backend/tests/test_ats.py`, `backend/tests/test_studio_api.py` |
| T2.3 | Keyword matching ignores case and plurals ("A/B test" matches "A/B testing", "LLM" matches "large language models") and counts correctly | `backend/tests/test_ats.py` |
| T2.4 | AI rewrites never add a number, company or tool that isn't in the original; only Groq is asked; you accept or keep each suggestion | `backend/tests/test_rewrite.py`, `frontend/src/components/studio/Editor.test.tsx` |
| T2.5 | Word export reads back with the same sections and bullets | `backend/tests/test_export.py`, `backend/tests/test_studio_api.py` |
| T2.6 | PDF export is one column, has selectable text, and fits the sample on one page | `backend/tests/test_export.py` |
| T2.7 | Copy a version, add a project with the guided form, and the changes show only that project | `backend/tests/test_diff.py`, `backend/tests/test_studio_api.py`, `frontend/e2e/resume.spec.ts` |
| T2.8 | Resume versions are private to each user (database rules and API) | `backend/tests/test_rls.py`, `backend/tests/test_studio_api.py` |
| T2.9 | A job description can be read from screenshots on the phone (no upload): the text lands in the job box for review | `frontend/src/lib/ocr.test.ts`, `frontend/src/components/studio/ScorePanel.test.tsx`, `frontend/e2e/resume.spec.ts` |
| T2.10 | Links behind clickable text (e.g. the word "LinkedIn") are read from PDF and Word; education and projects are found even when the AI misses them or leaves a field blank | `backend/tests/test_resume_fixes.py` |

## Phase 3: Jobs and tracker

| ID | Test | Where |
| --- | --- | --- |
| T3.1 | Each source (Adzuna, JSearch, Greenhouse, Lever, Ashby) turns its recorded reply into jobs with title, company, place, link and date | `backend/tests/test_jobs.py` (fixtures in `backend/tests/fixtures/jobs/`) |
| T3.2 | Clean-up: Bengaluru/BLR → Bangalore, Gurugram → Delhi NCR, remote only when open to India, "3+ years" / "2-4 years" read, levels (intern, entry, II, senior, head) read | `backend/tests/test_jobs.py` |
| T3.3 | The same job from two sources is listed once, with both sources and the fuller description | `backend/tests/test_jobs.py`, `backend/tests/test_jobs_api.py` |
| T3.4 | Each track searches only its own titles and cities; turned-off tracks aren't searched | `backend/tests/test_jobs.py` |
| T3.5 | Jobs list is best fit first, then your city order; filters (track, city, remote, posted, fit, company, SaaS) work | `backend/tests/test_jobs_api.py`, `frontend/src/components/JobsScreen.test.tsx`, `frontend/e2e/jobs.spec.ts` |
| T3.6 | A software engineer job scores much higher on the SDE track than on the AI PM track | `backend/tests/test_jobs.py` |
| T3.7 | An entry-level job beats an 8-years job; roles far above your experience can't score above 45 | `backend/tests/test_jobs.py`, `backend/tests/test_jobs_api.py` |
| T3.8 | LinkedIn links open a search with the track's title, each city, past week, entry level, plus remote | `backend/tests/test_jobs.py` |
| T3.9 | A source that times out, is rate-limited or rejects the key is noted in the refresh summary; the others' jobs are still saved; no key appears in the notes | `backend/tests/test_jobs.py`, `backend/tests/test_jobs_api.py` |
| T3.10 | Save a job to the tracker, change status, add notes and a follow-up date; it's still there after reload; other users can't see or change it | `backend/tests/test_jobs_api.py`, `backend/tests/test_rls.py`, `frontend/src/components/TrackerScreen.test.tsx`, `frontend/e2e/jobs.spec.ts` |
| T3.11 | Add a job yourself (pasted or from screenshots): it gets a fit check against your tracks and can be saved | `backend/tests/test_jobs_api.py`, `frontend/src/components/JobsScreen.test.tsx` |
| T3.12 | Tailor resume makes a copy of your main resume with the job filled in, and links it to the tracker item | `backend/tests/test_jobs_api.py`, `frontend/src/components/JobsScreen.test.tsx` |

## Phase 4: Daily agent

| ID | Test | Where |
| --- | --- | --- |
| T4.1 | Calling the run endpoint with no or a wrong secret gets 401 and nothing runs; with no secret set on the server it gets 503 | `backend/tests/test_agent_api.py` |
| T4.2 | A second run the same day finds nobody due; no duplicate jobs or digests; "Run now" returns the same digest; a job is never in two digests | `backend/tests/test_agent_api.py` |
| T4.3 | A source that fails mid-run is logged in the run's stats and the run still finishes and sends | `backend/tests/test_agent_api.py` |
| T4.4 | Digest with data (top 5 per track, each job once, follow-ups due) and with nothing new (friendly empty state); push and email text | `backend/tests/test_agent.py`, `frontend/src/components/TodayScreen.test.tsx`, `frontend/e2e/daily.spec.ts` |
| T4.5 | The schedule runs every hour at :30 UTC (on the hour in India); 01:30 UTC is 07:00 IST, the default digest hour | `backend/tests/test_agent.py` |
| T4.6 | A test notification is encrypted, signed and sent only to real push services; turning on and testing from Settings; **on your phone: the notification arrives (by hand)** | `backend/tests/test_agent.py`, `backend/tests/test_agent_api.py`, `frontend/src/components/SettingsScreen.test.tsx` |
| T4.7 | Sign-up without a valid invite is refused; with one it works once; when the app is full the next person gets a waitlist message (tested with a cap of 3; the real cap is 20) | `backend/tests/test_agent_api.py`, `frontend/src/components/SignIn.test.tsx`, `frontend/e2e/profile.spec.ts` |
| T4.8 | Two people with different tracks run the same morning: each digest holds only their tracks; a career page both follow is fetched once | `backend/tests/test_agent_api.py`, `backend/tests/test_jobs.py` |

