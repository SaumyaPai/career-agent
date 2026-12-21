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
