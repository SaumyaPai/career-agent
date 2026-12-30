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

---

# Phase 1: sign-in, resume and AI keys

About 15 minutes. Paste each value only into the website field named; never into a chat.

## 7. Free AI keys

1. **Groq** (reads your resume): open **console.groq.com** → sign in → **API Keys** → **Create API Key** named `career-agent`. Save it as `Groq key`.
2. **Gemini** (backup for tasks with no personal data): open **aistudio.google.com** → **Get API key** → **Create API key**. Save it as `Gemini key`.

Your resume text is only ever sent to Groq. Gemini's free tier may use what it receives to improve Google's models, so the app never sends it your resume or profile.

## 8. Supabase sign-in settings

1. Supabase → your project → **Project Settings** → **API Keys**. Copy the **Publishable key** (starts with `sb_publishable_`). Save it as `Publishable key`. (On older projects this is the `anon` key.)
2. **Project Settings** → **General** or the page address gives the `Project ref`; the project URL is `https://<Project ref>.supabase.co`. Save it as `Supabase URL`.
3. **Project Settings** → **JWT Keys**. If the current key type is **ECC** or **RSA**, nothing to do. If it says **Legacy JWT secret**, copy that secret and save it as `JWT secret` (used in step 9).
4. **Authentication** → **URL Configuration**:
   - **Site URL** = App URL
   - **Redirect URLs** → **Add URL** = `App URL/**`
5. **Authentication** → **Sign In / Providers** → **Email**: check it is turned on, with **Confirm email** on. These are the defaults. You'll sign in with your email and a password, which works inside the installed app on iPhone too.
6. Top bar → **Connect** → **Session pooler** → copy the URI. Replace `[YOUR-PASSWORD]` with your `DB password`. Save it as `Database URL`.

## 9. Render: add the backend values

Render → `career-agent-api` → **Environment** → **Add Environment Variable**:

- `DATABASE_URL` = Database URL
- `SUPABASE_URL` = Supabase URL
- `GROQ_API_KEY` = Groq key
- `GEMINI_API_KEY` = Gemini key
- `SUPABASE_JWT_SECRET` = JWT secret (only if step 8.3 said Legacy)

Save; Render redeploys.

## 10. Vercel: add the frontend values

Vercel → `career-agent` project → **Settings** → **Environment Variables**:

- `NEXT_PUBLIC_SUPABASE_URL` = Supabase URL
- `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` = Publishable key

Then **Deployments** → newest → ⋯ → **Redeploy** (these values are built into the app, so it needs a fresh build).

The new database tables are created automatically by the **Apply database migrations** workflow when the Phase 1 PR is merged.

## Phase 1 sign-off checklist

- [ ] CI is green on the PR, and **Apply database migrations** is green after merge
- [ ] Profile page → **Create an account** with your email and a password (8+ characters)
- [ ] The confirmation email arrives; tap its link once (it may open in your browser)
- [ ] Open the installed app → Profile → sign in with your email and password
- [ ] Upload your resume: name, skills and experience look right; fix anything with **Edit profile**
- [ ] "What search tools see" has no name, phone, email, employers or college
- [ ] Add tracks (e.g. AI Product Manager, Growth Product Manager) with cities in your order
- [ ] A 4th track is added as paused

Supabase only sends emails to confirm a new account or reset a password. Its free sender allows only a few per hour, so if one doesn't arrive, wait a bit before asking again.

# Phase 2: Resume studio

Nothing new to set up: no new keys or settings. Merging the Phase 2 PR adds the new table on its own (via **Apply database migrations**), and Render and Vercel redeploy by themselves. AI suggestions use the `GROQ_API_KEY` you already added.

Your resume text goes only to Groq for suggestions, never to Gemini or any search tool.

## Phase 2 sign-off checklist

- [ ] CI is green on the PR, and **Apply database migrations** is green after merge
- [ ] Open the app → **Resume** → **Create version** (from your uploaded resume). Your contact details, roles and skills are filled in
- [ ] Fix anything wrong, then tap **Save**
- [ ] **Check score**: you see a score out of 100, sub-scores, and checks with fixes
- [ ] Paste a real job description and tap **Check again**: the keywords now come from that job
- [ ] On a role, tap **✨ Suggest better wording**: suggestions keep your facts; use one, keep another
- [ ] **+ New version** → a copy for one job → **+ Add a project** with the form → **Save**: "Changes from …" shows only that project
- [ ] **Download PDF** and **Download Word**: on iPhone, choose **Save to Files**; both open and read correctly

**Job descriptions from LinkedIn:** tap **📷 Add screenshots of the job** under the job box and pick up to 5 screenshots. They're read on your phone, not uploaded. Other ways: press and hold text in a screenshot in Photos (Live Text) to copy it, or open the job in Safari with **Share → Copy link**, where the text can be copied.

# Phase 3: Jobs and tracker

Merging the Phase 3 PR adds the new tables on its own. Company career pages (Greenhouse, Lever, Ashby) need no key, so jobs work straight away. For many more jobs, add a free Adzuna key.

## 11. Adzuna key (free, recommended)

1. On your phone, open **developer.adzuna.com** → **Register**. Fill in the form (website: your Vercel app link is fine).
2. After signing in, open **Dashboard** → **API access details**. You'll see an **Application ID** and an **Application Key**.
3. In Render → your backend service → **Environment** → **Add environment variable**:
   - `ADZUNA_APP_ID` = the Application ID
   - `ADZUNA_APP_KEY` = the Application Key
4. Tap **Save, rebuild and deploy**.

## 12. JSearch key (optional)

JSearch adds jobs from LinkedIn, Naukri and others. Its free plan allows about 200 searches a month, so the app uses it at most every 12 hours.

1. Open **rapidapi.com**, sign up, search **JSearch** (by OpenWeb Ninja) → **Pricing** → subscribe to **Basic (free)**.
2. On the JSearch page → **Endpoints**: copy the value shown as **X-RapidAPI-Key**.
3. In Render → **Environment**: add `JSEARCH_API_KEY` = that value → **Save, rebuild and deploy**.

Never paste keys into chat; only into Render.

Check: open **API URL/health/setup**. Under `"jobs"` you should see `"adzuna": "ok"` (and `"jsearch": "ok"` if added). It never shows the keys.

## Phase 3 sign-off checklist

- [ ] CI is green on the PR, and **Apply database migrations** is green after merge
- [ ] `/health/setup` shows `"adzuna": "ok"` (if you added the key)
- [ ] Open the app → **Jobs** → **Refresh jobs**. Within a minute you see new jobs, best fit first. If a source had a problem, it says which; the rest still show
- [ ] Open a job: you see why it fits and the gaps. **Open job** opens the real posting
- [ ] Try **Filters** (city, fit, posted): the list changes
- [ ] **Save to tracker** on a job → **Tracker**: it's under **Saved**. Change it to **Applied**, add a note and a follow-up date, close and reopen the app: still there
- [ ] **Tailor resume** on a job: the Resume studio opens a new version named after the job, with the job description filled in for **Check score**
- [ ] **Search on LinkedIn**: the links open LinkedIn's search for your roles and cities
- [ ] **Add a job you found**: add 1–2 screenshots of a LinkedIn job → **Check fit**: you get a fit score
- [ ] **Companies you follow**: turn one off, or add one (from its careers link, e.g. `jobs.lever.co/<name>`)

# Phase 4: Daily agent

Merging the Phase 4 PR adds the new tables and the hourly **Daily agent** job on GitHub. Three things to set up, all on your phone. Never paste these values into chat.

## 13. Run password (CRON_SECRET)

The hourly GitHub job uses this to start the run; without it nobody else can.

1. Make a long random password: iPhone **Settings → Passwords → +**, tap the password field and choose the **Strong Password** it suggests, then copy it. (Or type any 30+ random letters and numbers.)
2. GitHub → **career-agent** repo → **Settings → Secrets and variables → Actions → New repository secret**: name `CRON_SECRET`, paste the value, **Add secret**.
3. Render → your backend service → **Environment → Add environment variable**: `CRON_SECRET`, the **same** value → **Save, rebuild and deploy**.

## 14. Invite-only sign-up (SUPABASE_SECRET_KEY)

1. Supabase → your project → **Project Settings → API Keys** → **Secret keys**. Copy the secret key (starts with `sb_secret_`; tap **Create new secret key** if there's none). Keep it private: it can manage all accounts.
2. Render → **Environment**: add `SUPABASE_SECRET_KEY` = that key → **Save, rebuild and deploy**.
3. Supabase → **Authentication → Sign In / Providers** → turn **off** "Allow new users to sign up" → **Save**. Your account keeps working; new people can join only with your invite codes.

## 15. Email digest (optional, Brevo)

1. Sign up at **brevo.com** (free plan).
2. **Senders, Domains & IPs → Senders → Add a sender**: your Gmail. Brevo emails you a code to confirm it.
3. **SMTP & API → API Keys → Generate a new API key**, copy it.
4. Render → **Environment**: `BREVO_API_KEY` = the key, `DIGEST_FROM_EMAIL` = your Gmail → **Save, rebuild and deploy**.

The first emails may land in spam: mark one **Not spam**.

Check: **API URL/health/setup** shows, under `"daily"`: `"schedule": "ok"`, `"invites": "ok"` and (if added) `"email": "ok"`.

## Phase 4 sign-off checklist

- [ ] CI is green on the PR, and **Apply database migrations** is green after merge
- [ ] `/health/setup` shows `"schedule": "ok"` and `"invites": "ok"`
- [ ] Open the app **from your Home Screen** → **Settings** → **Turn on notifications** → allow → **Send a test notification**: it arrives on your phone (T4.6)
- [ ] **Settings → Morning digest**: check the time (7:00 am) and channels, **Save**
- [ ] **Today** → **Make today's digest now**: you see today's top jobs; open one
- [ ] GitHub → **Actions → Daily agent → Run workflow**: the run is green (it prints only counts)
- [ ] Next morning: the notification arrives around your digest time; tapping it opens **Today**
- [ ] **Settings → Invite friends → New invite code → Share**: a friend can create an account with it (and only once)

**Good to know:** GitHub pauses scheduled jobs in a public repo after 60 days without any commits. If the digest stops, open **Actions → Daily agent** and tap **Enable workflow**.

## If something doesn't work

**The home-screen app won't sign you in, but Safari does:** your account was probably made with an email link and has no password. In Safari, open **Profile** → **Account** → **Set or change password**. Then sign in in the app with that password. (Or use **Forgot password?** in the app.)

Open **API URL/health/setup** in your browser (for example `https://career-agent-api-cs7u.onrender.com/health/setup`). It checks each setup value and says in plain words what to fix. It never shows passwords or keys.

- `"database": {"status": "ok"}`: the database is fine.
- `"status": "error"` with a `hint`: follow the hint, then fix `DATABASE_URL` on Render and save.
- `"address"` → `"problems"`: paste mistakes found in `DATABASE_URL` (quotes, brackets, spaces, symbols, wrong username or port). It shows the username, host and password *length*, never the password.
- `"login": {"status": "missing"}`: add `SUPABASE_URL` on Render.
- `"groq": "missing"`: add `GROQ_API_KEY` on Render (resumes are still read with basic rules without it, but **✨ Suggest better wording** won't work).

The first visit after a while can take up to a minute while the free server wakes up.
