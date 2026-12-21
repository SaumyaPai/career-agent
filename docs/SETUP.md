# Deploying Career agent (works from a phone)

Four free accounts, each signed in with GitHub. Do them in this order: about 20 minutes in total. Keep a notes app open to paste values between steps.

## 1. Supabase (database)

1. Open **supabase.com** → Sign in with GitHub → **New project**.
2. Name: `career-agent`. Region: **South Asia (Mumbai)**. Click **Generate a password** and save it in your notes as `DB password`.
3. When the project is ready, copy the **project ref**: it is the part after `/project/` in the page address (about 20 letters). Save it as `Project ref`.
4. Avatar menu → **Account preferences** → **Access tokens** → **Generate new token** named `github-actions`. Save it as `Access token`.

## 2. GitHub secrets (lets GitHub set up the database)

1. On github.com open the `career-agent` repo → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**. Add three:
   - `SUPABASE_ACCESS_TOKEN` = Access token
   - `SUPABASE_PROJECT_REF` = Project ref
   - `SUPABASE_DB_PASSWORD` = DB password
2. **Actions** tab → **Apply database migrations** → **Run workflow**. It should finish green.

## 3. Render (backend)

1. Open **render.com** → Sign in with GitHub → **New** → **Blueprint** → pick `career-agent`. Render reads `render.yaml` and proposes the service `career-agent-api` on the free plan.
2. It asks for `ALLOWED_ORIGINS` and `ALLOWED_ORIGIN_REGEX`; type `http://localhost:3000` for the first and leave the second empty for now.
3. Click **Apply**. When the deploy finishes, copy the service address, like `https://career-agent-api.onrender.com`. Save it as `API URL`.
4. Open `API URL/health` in your browser: it should show `"status":"ok"`.

## 4. Vercel (frontend)

1. Open **vercel.com** → Sign in with GitHub → **Add New** → **Project** → import `career-agent`.
2. **Root Directory**: tap Edit → choose `frontend`.
3. **Environment Variables**: `NEXT_PUBLIC_API_URL` = API URL.
4. **Deploy**. Copy the address, like `https://career-agent.vercel.app`. Save it as `App URL`.

## 5. Connect them

1. Render → `career-agent-api` → **Environment**:
   - `ALLOWED_ORIGINS` = App URL (no trailing slash)
   - `ALLOWED_ORIGIN_REGEX` = `https://career-agent-.*\.vercel\.app` (lets preview builds work)
2. Save; Render redeploys in about 2 minutes.
3. Open the App URL on your phone. The Backend card should say **Online** (the first visit can show "Waking up the server" for up to a minute).

## 6. Install on your phone

- **Android (Chrome):** menu ⋮ → **Install app**.
- **iPhone (Safari):** Share → **Add to Home Screen**.

## Phase 0 sign-off checklist

- [ ] CI is green on GitHub (Actions tab)
- [ ] `API URL/health` shows status ok
- [ ] App URL shows Backend **Online**
- [ ] App installs on your phone and opens full screen
- [ ] In airplane mode, opening the installed app shows the "You're offline" page
