# Career agent: notes for Claude

- Monorepo: `frontend/` (Next.js 16, read `frontend/AGENTS.md` first: APIs differ from older Next.js), `backend/` (FastAPI), `supabase/migrations/` (SQL, timestamped, re-runnable).
- Built phase by phase; the plan and test IDs (T<phase>.<n>) are in `docs/TESTING.md`. Each new test names its ID in its docstring or describe block.
- Budget is ₹0: only free tiers. No paid APIs, no new hosted services without asking.
- Never commit real resumes, keys or `.env` files. Test fixtures use made-up data.
- External services (AI, job APIs) are mocked in CI; tests marked `live` are run by hand.
- Before committing: `cd backend && ruff check . && ruff format --check . && pytest`, and `cd frontend && npm run lint && npm run typecheck && npm test`.
- Privacy: resume text and profile go only to Groq (`personal_data=True`). Gemini and any web search get only the anonymised summary or public text. Only extracted resume text is stored, never the file.
- Every DB query in `backend/app/repo.py` filters by `user_id`: the backend's connection bypasses RLS.
- Frontend E2E builds need `NEXT_PUBLIC_SUPABASE_URL=https://fakeproj.supabase.co` (see `docs/TESTING.md`).
- Sign-in is email + password (Supabase), so it works inside the installed iPhone app. No email-link (magic link) sign-in: custom email templates need custom SMTP, and links open outside the app.
- Resume studio (`backend/app/studio/`): the ATS score is fixed rules only (no AI), so it is repeatable. AI rewrites must pass `invented_facts()`: no number, tool or name that isn't in the original bullet. Exports stay one column with no tables or images.
- Screenshot OCR runs in the browser (tesseract.js). `frontend/scripts/copy-ocr.mjs` copies its files to `public/ocr/` before `dev`/`build`; that folder is gitignored and must not be committed.
- Jobs (`backend/app/jobs/`): sources in `sources/` (the job text is public; scoring sends the AI only the anonymised summary, `personal_data=False`). The rule score in `scoring.py` covers every job; AI re-scores at most 15 new jobs per refresh. Each source is isolated in `pipeline.run_tasks`: a failure becomes a short code in `job_runs.stats`, never a URL (Adzuna's key is in its URL). `jobs` is shared (read-only to users); per-user rows live in `job_matches`, `applications`, `watchlist`, `job_settings`. Job-board replies in tests are recorded fixtures.

- Daily agent (`backend/app/agent/`): `.github/workflows/daily-agent.yml` calls `POST /internal/run` hourly at :30 UTC with `X-Cron-Secret`. `daily.due()` picks people whose local digest hour has passed and who have no digest today; `collect()` fetches each source once for all of them; `score_for_user()` then `save_digest()` (unique per user and day; `job_matches.digested_at` keeps jobs out of later digests). The Actions log is public: print counts only. Push: the VAPID key lives in `app_secrets` (made on first use); only Apple/Google/Mozilla/Microsoft push hosts are allowed. Sign-up goes through `POST /signup` (invite code, Supabase admin API, cap `MAX_USERS`); Supabase open sign-up stays off. The owner is the first account.
