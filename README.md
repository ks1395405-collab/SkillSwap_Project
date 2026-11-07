# SkillSwap — Exchange skills, not money 🔄

A production-style **skill-exchange platform**: members list the skills they can teach and
the skills they want to learn, get matched with complementary people, send swap requests,
chat, and showcase projects. **Nothing is visible before login.**

Built with **Flask + SQLite** (server-side sessions, hashed passwords) and a vanilla JS SPA,
plus a **server-rendered, role-protected admin dashboard**.

---

## ⚡ Quick start (Windows CMD)

```bat
:: 1) go to the project folder
cd skillswap

:: 2) virtual environment
python -m venv venv
venv\Scripts\activate

:: 3) dependencies
pip install -r requirements.txt

:: 4) create the database + demo members
python init_db.py

:: 5) create YOUR admin account (prompts for the password, never echoes it)
python init_db.py --email you@example.com

:: 6) run
python app.py
```

Open <http://localhost:3000> and sign in with the admin email + the password you chose.
The dashboard is at <http://localhost:3000/admin>.

**macOS / Linux / Git Bash**

```bash
cd skillswap
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python init_db.py --email you@example.com
python app.py
```

> `python init_db.py` **without** `--email` creates only the demo members, so no admin
> password is ever generated behind your back.

---

## 🛡️ Admin account — how it actually works

| Topic | Implementation |
|---|---|
| Where the role lives | `users.is_admin` (with `users.role` kept in sync) in **SQLite** — the single source of truth |
| How it is created | `python init_db.py --email … [--password …]`, `flask --app app create-admin`, or `ADMIN_EMAIL`/`ADMIN_PASSWORD` in `.env` |
| Password storage | `werkzeug.security.generate_password_hash` (PBKDF2-SHA256, salted). Plain passwords are never stored, logged or returned |
| Where the password is typed | Only in your terminal (`getpass`) or `.env` — never in HTML/JS |
| How login is verified | `POST /api/auth/login` checks the hash **and** reads `is_admin` from the row; the session stores only `uid` |
| How routes are guarded | `@admin_required` on every `/api/admin/*` route and a server-side check in `/admin` — both re-read the DB on **every request** |
| Normal user hitting an admin URL | `403 Admin access only` (JSON) / a 403 page for `/admin` — no client-side check is trusted |
| Anonymous visitor hitting `/admin` | `302` redirect to the login page (`/?next=/admin`), then straight back after a successful admin login |
| Multiple admins | Yes — promote/demote from the dashboard. The last admin cannot be removed and you cannot demote yourself |
| Admin logout | `POST /api/auth/logout` (SPA) and `POST /admin/logout` both call `session.clear()` server-side |
| What the browser knows | `is_admin: true/false` so the menu item can be shown — that flag is *presentation only*; the API rejects unauthorised calls regardless |

### Create the admin (three equivalent ways)

```bat
:: A. setup command (recommended)
python init_db.py --email you@example.com

:: B. interactive full password prompt
python init_db.py --email you@example.com --password "YourStrongPass!23"

:: C. Flask CLI (after `set FLASK_APP=app`)
flask --app app create-admin
flask --app app list-admins
flask --app app reset-admin-password
```

If the email already exists, that account is promoted to admin and its password is reset —
so the same command doubles as "forgot the admin password".

Store the credentials in `.env` if you prefer to keep them out of your shell history:

```bat
copy .env.example .env
:: then edit .env
:: ADMIN_EMAIL=you@example.com
:: ADMIN_PASSWORD=YourStrongPass!23
:: SECRET_KEY=<run: python -c "import secrets;print(secrets.token_urlsafe(48))">
```

`.env` and `instance/secret_key` are in `.gitignore` — **never** commit them.

---

## 📊 Admin dashboard (`/admin`)

Everything is computed by SQL in `admin_queries.py` — no mock, sample or random values.

| Section | What it shows |
|---|---|
| **Platform overview** | Registered users (total / last 7 days / today), online now, active today, admins, banned, verified, projects, skills, messages, reviews |
| **Swap requests** | Total, pending, accepted, declined, completed, cancelled + completion rate |
| **Registrations chart** | Real sign-ups per day for the last 7 days (UTC) |
| **Most listed skills** | Top skills by number of members offering/wanting them |
| **Currently active users** | Accounts with `last_seen` inside the online window (default 300 s) |
| **Recently registered** | Newest accounts with city, projects, swap count, timestamp |
| **All registered users** | Full directory: id, name, email, role, online/offline, verified, skills, projects, logins, joined, last seen + live filter box |
| **User actions** | Verify / unverify, ban / unban, grant / revoke admin, delete member (server-enforced) |
| **Login history** | Every `login`, `admin_login`, `logout`, `register`, `password_reset` and failed attempt with IP + user agent + timestamp |
| **Platform activity** | Union feed of sign-ups, published projects, swap requests and reviews |
| **Recent swap requests** | From → to, status, message, created at |
| **Projects** | All projects with delete action |

The same data is available as JSON (all admin-only):

```
GET    /api/admin/summary          full dashboard payload
GET    /api/admin/stats            KPI counters
GET    /api/admin/users            member directory (?q=search)
GET    /api/admin/login-history    audit log (?limit=, ?email=)
GET    /api/admin/requests         swap-request breakdown
GET    /api/admin/activity         platform activity feed
POST   /api/admin/users/<id>/ban       toggle suspension
POST   /api/admin/users/<id>/verify    toggle verified badge
POST   /api/admin/users/<id>/admin     grant/revoke admin
DELETE /api/admin/users/<id>           delete a member
GET    /api/admin/projects         all projects
DELETE /api/admin/projects/<id>    remove a project
GET    /api/admin/reports          low-rated members
```

Inside the SPA the same numbers also appear under **🛡️ Admin** in the sidebar, using
`/api/admin/summary` — one code path, no duplicated fake data.

---

## 🗄️ Database — new tables & migration

`ensure_schema()` runs on every start and is **idempotent**, so an existing `skillswap.db`
is upgraded in place and your users/projects/messages are preserved.

* New column `users.is_admin` (ALTER TABLE, only if missing)
* New column `users.last_login`
* New table `login_history (id, user_id, email, event, success, ip, user_agent, detail, created_at)`
* Indexes on `login_history(created_at)` and `login_history(user_id, created_at)`
* `UPDATE users SET is_admin = 1 WHERE role = 'admin'` — keeps old rows consistent

Scripts:

```bat
python init_db.py                  :: create/upgrade + reseed demo data (wipes data!)
python init_db.py --no-seed        :: create/upgrade only, keep existing data
python init_db.py --email me@x.io  :: create/promote an admin (data untouched)
```

---

## ✨ Existing features (unchanged and still working)

| Area | What works |
|---|---|
| 🔐 **Login page** | Split-screen sign in / sign up / reset, inline validation, show/hide password, remember me, loading + error states |
| 👤 **Real accounts** | Register with email + password, unique email, hashed passwords, session cookies, logout |
| 🧪 **Demo accounts** | Member chips fill the form (they then log in through the real backend). There is **no** demo admin chip in the real app |
| 🎨 **Two themes** | Dark *Midnight Indigo* (default) and Light *Cloud White + Royal Indigo*, one toggle, persisted |
| 👥 **Profiles** | Bio, city, offer/want skills with levels, ratings, followers, verified badge, online status |
| 🔎 **Explore / matching** | Skill search + autocomplete, sort by best match / rating / newest, +50 scoring per complementary skill |
| 🤝 **Swap requests** | Pending → accept/decline → completed → review, 5-pending spam limit |
| 💬 **Messaging** | Conversation list, unread counts, previews, online dots, polled from SQLite, private (403 for outsiders) |
| 🛠️ **Showcase** | Projects with tools + GitHub/demo links, likes and comments |
| 📊 **Dashboard** | Personal swaps, requests, followers, projects, rating, suggested matches |
| 📱 **Responsive** | Desktop, laptop, tablet, mobile |

---

## 🧪 Verification performed

A test suite runs the real app with Flask's test client against a throwaway SQLite file:

```
python tests/test_admin.py
```

It asserts, among others:

* admin login → `/api/admin/summary` returns **200** and real counters;
* `/admin` returns **200** for the admin and contains genuine rows;
* a normal member gets **403** on `/api/admin/summary`, `/users`, `/login-history`,
  `/requests`, `/activity`, `/projects`, `/stats`, and on the HTML `/admin`;
* an anonymous client gets **401** on the API and **302 → login** on `/admin`;
* a member cannot reach admin by sending `is_admin`/`role` in the request body or by
  registering with a crafted payload;
* admin logout clears the session (further admin calls return 401);
* signup, member login, explore, feed, messaging, requests, themes assets, `/css/style.css`,
  `/js/app.js` and the demo file all return **200**;
* no admin password appears in `public/` or `demo/`.

---

## 🖥️ Standalone `index.html` (demo file)

`demo/index.html` (the file you open directly in a browser) stays a **front-end preview**
with mock data. It now says so explicitly:

* a banner stating that nothing there is real authentication;
* the admin chip is labelled **“Demo only”** with a note that it is simulated;
* the demo Admin screen carries a **“Demo Admin view — simulated data”** notice.

Standalone HTML cannot hold a session, cannot read SQLite and cannot enforce a role —
so the real admin dashboard is only served by Flask at `/admin`.

---

## 📁 Project structure

```
skillswap/
├── app.py                 # app factory, /admin gate, static + SPA serving, CLI commands
├── config.py              # env-driven config, .env loader, dev SECRET_KEY generation
├── db.py                  # per-request SQLite connection + query helpers
├── helpers.py             # login_required / admin_required, audit trail, serialisation
├── admin_queries.py       # every SQL aggregation behind the dashboard
├── init_db.py             # schema + migrations + seed + create_admin (CLI)
├── routes_auth.py         # register / login / logout / me / profile / reset / bootstrap
├── routes_api.py          # explore, matches, feed, requests, reviews, chats, poll, stats
├── routes_admin.py        # /api/admin/* JSON + dashboard_page()
├── templates/
│   └── admin.html         # server-rendered dashboard (Jinja2, both themes)
├── public/                # the real app
│   ├── index.html
│   ├── css/style.css
│   └── js/app.js
├── demo/index.html        # standalone preview (no backend)
├── tests/test_admin.py    # verification suite
├── requirements.txt
├── .env.example
└── .gitignore
```

---

## 🔐 Security notes

* Passwords hashed with werkzeug PBKDF2-SHA256; `password_hash` is never selected by any
  admin endpoint or rendered anywhere.
* Session cookie: `HttpOnly`, `SameSite=Lax`, signed with `SECRET_KEY`; set `COOKIE_SECURE=1`
  behind HTTPS.
* `SECRET_KEY`: from env, otherwise a random key is generated once into
  `instance/secret_key` (git-ignored). Never a hardcoded literal.
* Brute-force guard: 5 failed logins per email → 15-minute lockout (configurable), all
  attempts recorded in `login_history`.
* Admin password reset is **not** available from the public reset endpoint — only via CLI.
* Self-registration forces `role='user', is_admin=0`; client input cannot set them.
* Parameterised SQL everywhere; user content HTML-escaped on render.
* Chat history scoped to participants (403 otherwise); banned accounts blocked at auth layer.

Before a public deployment: set a real `SECRET_KEY`, `DEMO_MODE=0` to hide demo chips, and
replace the MVP password-reset flow with an emailed expiring token.

---

## ☁️ Deploy (Render / Railway / PythonAnywhere)

1. Push to GitHub (`.gitignore` excludes `.env`, `instance/`, `*.db`, caches).
2. Build: `pip install -r requirements.txt`
3. Start: `python app.py` (or `gunicorn app:app`).
4. Set `SECRET_KEY` (and optionally `ADMIN_EMAIL`/`ADMIN_PASSWORD`) in the host's environment.
5. Run the admin setup once against the hosted database (or let the host run
   `python init_db.py --no-seed` then `flask --app app create-admin` in a one-off shell).
6. Free hosts may reset the SQLite file on redeploy — re-run `python init_db.py`.

---

## 🧾 Changelog — admin release

* **New:** real admin authentication (`is_admin` in SQLite), `flask create-admin`,
  `init_db.py --email/--password`, `.env` bootstrap.
* **New:** `@admin_required` on every admin route; `/admin` HTML gate; 403 page for members.
* **New:** server-rendered dashboard `templates/admin.html` (KPIs, registrations chart,
  online users, member directory with actions, login history, activity feed, swap requests).
* **New:** `login_history` table + `/api/admin/login-history`; `last_seen` heartbeat;
  `users.last_login`.
* **New:** login lockout after 5 failures; `admin_login` events; admin logout endpoint.
* **New:** `admin_queries.py` single source of SQL truth; `/api/admin/summary`.
* **Changed:** SPA admin section now feeds from `/api/admin/summary` (real data only).
* **Changed:** demo admin chip removed from the real app; disclaimers added to `demo/index.html`.
* **Changed:** `GET /api/auth/bootstrap` no longer returns any admin credentials.
* **Changed:** idempotent migrations so existing databases upgrade without data loss.
