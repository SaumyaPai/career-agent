# Career agent

A free, installable web app that runs a job search for the roles you choose (AI PM, Growth PM, SDE, Business Analyst and more). It reads your resume, finds matching jobs every morning, scores your fit, tailors your resume and plans your LinkedIn posts.

**Status:** Phase 3 (jobs and tracker) of 8. See the [architecture and phase plan](https://claude.ai/artifact/ShiQuajNRyKU7drnZ5vhEt).

## How it fits together

| Part | Tech | Hosted on (free) |
| --- | --- | --- |
| `frontend/` | Next.js, TypeScript, Tailwind, installable PWA | Vercel |
| `backend/` | FastAPI, Python 3.12 | Render |
| `supabase/` | Postgres + pgvector migrations | Supabase |
| `.github/workflows/` | CI, database migrations, daily run (Phase 4) | GitHub Actions |

The frontend only talks to the backend; all API keys live on the backend.

## Run it locally

Backend:

```bash
cd backend
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload          # http://localhost:8000/health
```

Frontend:

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev                            # http://localhost:3000
```

## Tests

| Command | Runs |
| --- | --- |
| `cd backend && pytest` | Backend unit and API tests; DB tests too when `DATABASE_URL` is set |
| `cd frontend && npm test` | Frontend unit tests (Vitest) |
| `cd frontend && npm run build && npm run test:e2e` | Browser tests (Playwright), desktop and phone sizes |

CI runs all of them, plus a secret scan, on every push and pull request. Test cases per phase are listed in [docs/TESTING.md](docs/TESTING.md).

## Deploy

Step-by-step, phone-friendly instructions: [docs/SETUP.md](docs/SETUP.md).

## Budget

Everything runs on free tiers: Vercel Hobby, Render free, Supabase free, Gemini and Groq free tiers, GitHub Actions. Target cost: ₹0 a month.
