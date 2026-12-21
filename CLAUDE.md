# Career agent: notes for Claude

- Monorepo: `frontend/` (Next.js 16, read `frontend/AGENTS.md` first: APIs differ from older Next.js), `backend/` (FastAPI), `supabase/migrations/` (SQL, timestamped, re-runnable).
- Built phase by phase; the plan and test IDs (T<phase>.<n>) are in `docs/TESTING.md`. Each new test names its ID in its docstring or describe block.
- Budget is ₹0: only free tiers. No paid APIs, no new hosted services without asking.
- Never commit real resumes, keys or `.env` files. Test fixtures use made-up data.
- External services (AI, job APIs) are mocked in CI; tests marked `live` are run by hand.
- Before committing: `cd backend && ruff check . && ruff format --check . && pytest`, and `cd frontend && npm run lint && npm run typecheck && npm test`.
