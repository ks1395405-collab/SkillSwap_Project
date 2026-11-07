# SkillSwap: Design System (design.md)

> Tagline: **Exchange skills, not money.**
> Goal: a professional, calm, easy-to-explore website where people find a partner with the skill they need and offer one in return (or team up on a project).

---

## 1. Design Principles

1. **Explore, don't dump.** Each page has ONE job. Nothing important is hidden, nothing is crowded.
2. **Search is always one tap away.** The search bar is in the navbar on every page.
3. **Two clicks to a match.** Home → Explore → Profile → Request. Never deeper.
4. **Trust is visible.** Ratings, verified badge, completed swaps and no-show count are shown on every card.
5. **Calm base, one accent.** Muted backgrounds, strong colour only for actions.

---

## 2. Colour System (Navy + Lavender)

Chosen from your ranking (#1: Navy + Lavender, "premium tech"). Hex values below are my design choices, not an official standard. Adjust if you want.

| Role | Name | Hex | Used for |
|---|---|---|---|
| Background (60%) | Soft White | `#F8F7FC` | Page background |
| Surface | White | `#FFFFFF` | Cards, inputs |
| Primary (30%) | Deep Navy | `#1E1B4B` | Navbar, headings, footer, dark hero |
| Accent (10%) | Lavender | `#7C6BE0` | Buttons, links, active tabs |
| Accent soft | Light Lavender | `#EDE9FE` | Chips, hover, badges |
| Text | Ink | `#1F2937` | Body text |
| Muted text | Slate | `#6B7280` | Captions, meta |
| Border | Mist | `#E5E7EB` | Card borders |
| Success | Green | `#16A34A` | Accepted, confirmed |
| Warning | Amber | `#D97706` | Pending |
| Danger | Red | `#DC2626` | Declined, report |

**Rules**
- 60-30-10: 60% light background, 30% navy, 10% lavender accent.
- Max 2 strong colours on screen at once.
- Strong colours only on buttons, links and key info.
- Check text contrast with a contrast checker before final submit. Light lavender text on white will fail; use navy text on lavender chips.

**Dark section (Hackathon pages):** background `#0F0D2E`, cards `#1E1B4B`, accent `#A78BFA`.

### Page-by-page style mix (from your combined-design plan)

| Area | Style |
|---|---|
| Homepage | Clean minimal |
| Hero section | Creative energy (bold headline, lavender shapes) |
| Member dashboard | Social platform (cards, chats, activity) |
| Hackathon pages | Dark futuristic |
| Project stories | Editorial (big type, long-form cards) |

They share the same colours, fonts and spacing, so the site still feels like one product.

---

## 3. Typography

| Use | Font (Google Fonts) | Weight | Size (desktop / mobile) |
|---|---|---|---|
| Headings | Plus Jakarta Sans | 700-800 | 48 / 32 (H1), 32 / 24 (H2), 20 / 18 (H3) |
| Body | Inter | 400-500 | 16 / 16 |
| Small / meta | Inter | 400 | 14 / 13 |

Line height: 1.6 body, 1.2 headings. Max text width: 65 characters.

---

## 4. Layout and Spacing

- Spacing scale (px): 4, 8, 12, 16, 24, 32, 48, 64, 96.
- Container: max-width 1200px, centred. Side padding 16px mobile, 32px desktop.
- Grid: 12 columns desktop, 4 mobile. Card grid: 3 per row desktop, 2 tablet, 1 mobile.
- Border radius: 12px cards, 8px inputs, 999px chips and buttons.
- Shadow: `0 2px 12px rgba(30,27,75,0.08)`. On hover: `0 8px 24px rgba(30,27,75,0.14)`.
- Build mobile-first. Many hackathon judges open links on phones.

---

## 5. Navigation and Exploration (your main requirement)

### Navbar (every page)
`Logo | Explore | Categories | Projects | How it works | [ Search bar ] | Log in / Sign up`

After login: `Explore | Requests | Chats | [Avatar menu]`
On mobile: logo + search icon + bottom tab bar (Home, Explore, Post, Chats, Profile), like your mockup.

### Site map (each page = one job)

```
Home ─────────── explain + invite to explore
├── Explore ──── browse and filter people (main page)
│   └── Profile ─ see one person, send request
├── Categories ─ browse by skill category
│   └── Category page ─ people in that category
├── Projects ─── hackathon / team-up posts
│   └── Project page
├── How it works  (3 steps)
├── Post ─────── create offer / request
├── Dashboard ── my matches, requests, sessions
├── Chats ────── conversations
└── Login / Sign up
```

### Easy-to-use search (not hard, not tough)

1. **One search box**, placeholder: *"Search a skill, e.g. Python, Guitar, Logo design"*.
2. **Autocomplete** after 2 letters. Suggestions show skill names, then people.
3. **Quick filter chips** under the box (tap to toggle): `Best match` `Online` `Nearby` `Weekends` `Evenings` `Beginner friendly`.
4. **Advanced filters** hidden behind a "Filters" button (skill level, format, availability, rating). Beginners never see them unless needed.
5. **Empty state:** "No match yet. Post a request and we'll notify you." (with a button).
6. Results show a **match score label** ("Great match: you both offer what the other wants").

---

## 6. Pages (what each one contains)

### 6.1 Home
1. **Hero** (creative energy): headline "Trade what you know for what you want to learn." + search bar + 2 buttons (`Find a partner`, `Offer a skill`).
2. **How it works**: 3 cards (1 List skills, 2 Get matched, 3 Meet and swap).
3. **Popular categories**: 6 icon cards.
4. **Featured people** (3 to 6 cards).
5. **Success story** (1 short story; editorial style).
6. **Final call to action** + footer.
> Keep Home short. Detail lives on other pages.

### 6.2 Explore
- Left (desktop): filters. Top: search + chips.
- Grid of **person cards**.
- Sort: Best match (default), Newest, Highest rated.
- Pagination or "Load more" (no endless scroll).

### 6.3 Person card (reusable component)
```
[Avatar + verified tick]  Name           ★ 4.8 (12 swaps)
Offers:  [Graphic Design] [Branding]
Wants:   [Python Programming]
Format: Online · Evenings        Match: Great
[View profile]   [Request swap]
```

### 6.4 Profile
Header (photo, name, bio, rating, swaps completed, no-shows), Offers list, Wants list, Availability, Reviews, buttons `Request swap` and `Message`.

### 6.5 Post (offer / request)
Simple 4-step form: What I offer → What I want → When I'm free → Format (online / in person / chat). Shows a live preview card on the right.

### 6.6 Request flow
`Request sent (Pending) → Accepted / Declined → Session scheduled → Both confirm completed → Leave review`

### 6.7 Dashboard (social style)
Tabs: **Suggested matches**, **Requests** (incoming/outgoing), **Upcoming sessions**, **History**. Small stats: swaps done, rating, learning credits.

### 6.8 Chats
List on left, conversation on right (mobile: separate screens). Pinned banner: "Stay safe: keep chats on SkillSwap until you trust each other."

### 6.9 Projects / Team-up (dark futuristic)
For your "team up and do work" idea: a person posts a project and the skills missing (e.g. "Need a designer, I can code the backend"). Others apply. Cards show: title, skills needed, skills offered, team size, deadline.

---

## 7. Components

| Component | States to design |
|---|---|
| Button primary / secondary / ghost | default, hover, pressed, disabled, loading |
| Input / search | default, focus (lavender ring), error |
| Chip | off, on, removable |
| Person card | default, hover (lift), skeleton loading |
| Status badge | Pending (amber), Accepted (green), Declined (red), Completed (navy) |
| Toast | success, error |
| Modal | confirm request, report user |
| Empty state | icon + one sentence + button |

Accessibility: visible focus ring, alt text, labels on every input, tap targets at least 44px, never use colour alone to show status (add text/icon).

---

## 8. Motion
Subtle only: 150-200ms ease on hover, fade-in on cards. No heavy animation. Respect `prefers-reduced-motion`.

---

## 9. Trust and Safety (design side)
Show on UI: verified badge, ratings, completed swaps, no-show count, `Report` button on profiles and chats, confirmation step before sharing contact details.

---

## 10. Design Checklist Before Submitting
- [ ] Same colours and fonts on every page
- [ ] Search bar present on all pages
- [ ] Works at 375px width (phone)
- [ ] Every page has one clear main button
- [ ] Empty, loading and error states exist
- [ ] Text contrast checked
- [ ] Demo data looks real (not "Lorem ipsum")
