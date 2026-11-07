# SkillSwap: Architecture (architecture.md)

## 1. Goal and Scope

**Product:** a platform where people list skills they can teach and skills they want, get matched with complementary people, and either swap lessons or team up on a project.

**Reality check:** a hackathon judge will not reward 30 half-working features. A smaller product that works from sign-up to a completed swap is stronger than a big one with broken parts.

### Scope by priority

| Priority | Feature |
|---|---|
| **Must (MVP)** | Sign up / log in, profile, add offer skills and want skills, Explore with search + filters, matching, send / accept / decline request, chat (simple), mark session completed, review |
| **High value** | Categories page, dashboard, match score, availability, report user, no-show count |
| **Useful later** | Projects / team-up board, email notifications, map for nearby |
| **Optional / skip for now** | Real-time chat (WebSockets), payments, AI matching, mobile app, video calls |

---

## 2. Tech Stack (matches your current knowledge)

| Layer | Choice | Why |
|---|---|---|
| Frontend | HTML, CSS, JavaScript (Jinja templates) | You already know HTML/CSS; server-rendered pages are fastest to build |
| Backend | Python + Flask | You know Python; Flask is small and quick |
| Database | SQLite (now), PostgreSQL (later) | SQLite needs no setup. Use SQLAlchemy so switching is easy |
| Auth | Flask sessions + password hashing (`werkzeug.security`) | Simple and enough for MVP |
| UI design | Figma (optional) | Use design.md as the base |
| Version control | Git + GitHub | Needed for team work and proof of work |
| Hosting | Render (or similar) | Free tier is enough for a demo; check current limits before demo day |

**Counterargument:** React would give a smoother UI. But it adds a build step, API layer and new learning. With limited time, Flask + templates is the safer choice. Use small JavaScript (fetch) only for autocomplete and filters.

---

## 3. System Architecture

```
Browser (HTML/CSS/JS)
        │  HTTP requests
        ▼
Flask App
 ├── Routes (auth, explore, profile, requests, chat, projects)
 ├── Services (matching, search, request logic)
 ├── Models (SQLAlchemy)
 └── Templates (Jinja) + Static files
        │
        ▼
SQLite database  →  (later) PostgreSQL
```

Pattern: classic server-rendered MVC. One deployable app, no separate API server.

---

## 4. Folder Structure

```
skillswap/
├── app.py                 # creates Flask app
├── config.py
├── requirements.txt
├── models.py              # database tables
├── routes/
│   ├── auth.py
│   ├── explore.py         # explore, search, categories
│   ├── profile.py
│   ├── requests.py        # send / accept / decline / complete
│   ├── chat.py
│   └── projects.py
├── services/
│   ├── matching.py        # match score
│   └── search.py
├── templates/
│   ├── base.html          # navbar + footer
│   ├── home.html
│   ├── explore.html
│   ├── profile.html
│   ├── categories.html
│   ├── dashboard.html
│   ├── chats.html
│   ├── post.html
│   └── components/        # person_card.html, chip.html ...
├── static/
│   ├── css/ (tokens.css, components.css, pages.css)
│   ├── js/  (search.js, filters.js)
│   └── img/
├── seed.py                # demo data
├── design.md
└── architecture.md
```

---

## 5. Skill Data Model (important)

Skills are stored in a hierarchy so search and matching stay clean:

```
Category (complete skill)  →  Skill (subskill)  →  Tags (tools/topics)
Programming                →  Python Programming  →  Flask, Pandas
Graphic Design             →  Presentation Design →  Canva, PowerPoint
Music                      →  Guitar              →  chords, fingerstyle
```

Users choose a **Skill**. Search also looks at Category and Tags.

---

## 6. Database Schema

```
users
  id, name, email (unique), password_hash, bio, avatar_url,
  city, timezone, is_verified, created_at

categories
  id, name

skills
  id, category_id → categories.id, name

user_skills                      # what each user offers or wants
  id, user_id → users.id, skill_id → skills.id,
  kind ('offer' | 'want'), level ('beginner'|'intermediate'|'advanced'),
  tags (text)

availability
  id, user_id, day_of_week, time_slot ('morning'|'afternoon'|'evening'),
  format ('online'|'in_person'|'chat')

swap_requests
  id, from_user_id, to_user_id,
  offered_skill_id, wanted_skill_id, message,
  type ('swap'|'team_up'),
  status ('pending'|'accepted'|'declined'|'completed'|'cancelled'),
  scheduled_at, created_at

messages
  id, request_id → swap_requests.id, sender_id, body, created_at

reviews
  id, request_id, reviewer_id, reviewee_id, rating (1-5), comment, created_at

reports
  id, reporter_id, reported_user_id, reason, created_at

projects                         # team-up board (Phase 2)
  id, owner_id, title, description, skills_needed, skills_offered,
  team_size, deadline, status
```

Derived values (not stored): rating = average of reviews; swaps completed = count of `completed` requests; no-shows = count of sessions marked no-show (add `no_show_user_id` column on `swap_requests`).

Add indexes on: `user_skills(skill_id, kind)`, `swap_requests(to_user_id, status)`, `messages(request_id)`.

---

## 7. Matching Logic (keep it simple)

For the logged-in user **A** and a candidate **B**:

```
score = 0
+50  if B offers something A wants          (A can learn)
+50  if A offers something B wants          (B can learn)  → "mutual match"
+10  per overlapping availability slot (max 30)
+10  if same format (online / in person)
+10  if same city (for in-person)
+5   if B rating >= 4.5
```

Show labels, not raw numbers: **Great match** (mutual), **Good match** (one-way), **Possible**.

This is plain SQL + Python. It is not AI, and that is fine: it is explainable, testable and fast to build. Do not call it "AI-powered" unless you really use a model.

---

## 8. Routes

| Method | Route | Purpose |
|---|---|---|
| GET | `/` | Home |
| GET/POST | `/signup`, `/login`, `/logout` | Auth |
| GET | `/explore` | List people (query: `q`, `category`, `format`, `level`, `sort`) |
| GET | `/api/suggest?q=` | Autocomplete (JSON) |
| GET | `/categories`, `/categories/<id>` | Browse by category |
| GET | `/u/<id>` | Profile |
| GET/POST | `/profile/edit` | Edit profile, skills, availability |
| GET/POST | `/post` | Create offer / request |
| POST | `/requests` | Send request |
| POST | `/requests/<id>/accept` `/decline` `/complete` | Update status |
| GET | `/dashboard` | Matches, requests, sessions |
| GET/POST | `/chats`, `/chats/<request_id>` | Chat |
| POST | `/reviews` | Leave review |
| POST | `/reports` | Report user |
| GET | `/projects`, `/projects/<id>` | Team-up board (Phase 2) |

Chat approach: normal page reload or simple polling every few seconds. Skip WebSockets for the hackathon.

---

## 9. Request State Machine

```
pending ──accept──▶ accepted ──both confirm──▶ completed ──▶ review
   │                    │
   ├─decline─▶ declined └─no-show reported─▶ cancelled (+ no-show count)
   └─cancel──▶ cancelled
```

Rules: only the receiver can accept / decline; only participants can chat; chat opens only after `accepted`; review only after `completed`.

---

## 10. Security, Trust and Edge Cases

| Risk | Handling |
|---|---|
| Weak passwords / stolen data | Hash with `generate_password_hash`; never store plain text |
| Session attacks | Set `SECRET_KEY` from environment variable; `HttpOnly` cookies |
| SQL injection | Use SQLAlchemy / parameterised queries only |
| CSRF | Use Flask-WTF CSRF tokens on all POST forms |
| XSS | Keep Jinja autoescape on; never use `|safe` on user text |
| Spam requests | Limit pending requests per user (e.g. 5) |
| Fake profiles | Email verification (later), report button |
| No-shows | Both users confirm completion; no-show count visible on profile |
| Privacy | Show city only, never exact address; contact details hidden until accepted |
| Unsafe in-person meetings | Safety tips banner; recommend public places and online first |
| Empty search results | Empty state with "Post a request" button |

---

## 11. Performance and Scale
At hackathon scale (tens of users), SQLite is enough. Paginate Explore (12 per page). Add indexes above. Move to PostgreSQL only if you need many concurrent users. Do not build caching or queues now.

---

## 12. Testing Plan
- Manual walkthrough of the full flow: sign up → add skills → search → request → accept → chat → complete → review.
- A few automated tests for `matching.py` (pure function, easy to test).
- Test with 2 browser windows (two users) before the demo.
- Seed 15-20 realistic demo users with `seed.py` so Explore never looks empty.

---

## 13. Build Plan

| Phase | Deliverable | Done when |
|---|---|---|
| 1. Foundation | Flask app, base template, DB models, auth | You can sign up and log in |
| 2. Core | Profile + skills, Explore + search + filters | Searching "Python" shows correct people |
| 3. Exchange | Matching, request flow, dashboard | Two accounts can complete a swap |
| 4. Trust | Chat, reviews, report, no-show | A review appears on a profile |
| 5. Polish | Apply design.md, mobile layout, empty states | Looks consistent at 375px |
| 6. Demo | Seed data, deploy, 2-min demo script | Live link works on your phone |
| Bonus | Projects / team-up board | Only if Phases 1-6 are solid |

---

## 14. What Judges Will Look For (my inference, not a guarantee)
A real problem, a working demo, clear user flow, thoughtful trust and safety, and a clean UI. Build the demo story first: *"Priya teaches design, Sam teaches Python. They find each other in 2 clicks and swap."*

---

## 15. Deployment
- `requirements.txt` with pinned versions.
- Environment variables: `SECRET_KEY`, `DATABASE_URL`.
- Production server: `gunicorn app:app`.
- Note: free hosting may reset a SQLite file on redeploy. For the demo, either re-run `seed.py` or use the host's PostgreSQL option. Check your host's current docs.
