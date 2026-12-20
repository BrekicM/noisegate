# Noisegate — Design

Date: 2026-12-20 · Status: reviewed, awaiting the user's approval

## 1. Intent

Noisegate is a personal, weekly AI briefing for one reader who is growing into **AI engineering**, meaning using AI
to build apps from simple ones up to enterprise systems, not training models. The goal is to become an expert,
not only to keep up. The reader profile the curator writes for lives in `prompts/curate.md`.

The AI news stream is huge and mostly noise. Noisegate collects from trusted, free sources, has Claude pick what
matters for the reader's goals, and delivers it sorted by category with a short explanation of why each item is
worth the reader's time.

Success looks like this: on Monday morning the user reads one email in about 10 minutes, opens a few links, and over
the following months uses Noisegate to choose what to learn, build and get certified in next.

## 2. Goals, non-goals, anti-goals

**Goals**
- A weekly digest in four categories:
  1. **Frontier models & AI advances**: new models and capabilities, expert analysis of what changed.
  2. **Building with AI**: tools, agent patterns, setups and workflows for building real apps, from basic to enterprise.
  3. **AI in quality engineering**: AI-assisted testing, testing AI systems, evals, QA tooling.
  4. **Learning path & certifications**: beginner-friendly courses, hands-on tutorials, and certifications employers recognise.
- Ranking favours what helps the reader grow into AI engineering: hands-on and actionable beats opinion, credible
  beats viral.
- Delivery: a **web dashboard** (current week plus an archive of past weeks) and a **Monday-morning email**.
- Zero cost beyond the user's Claude subscription and free tiers.

**Non-goals (v1)**
- Other users, accounts or logins.
- Chat delivery (Telegram, Slack and so on), Notion, n8n.
- A feedback loop (likes, hiding sources). Possible later.
- Daily or real-time updates.

**Anti-goals: failure even if it "works"**
- A firehose. More than about 25 items a week defeats the purpose.
- Paywalled content (paid certifications are the one exception, see §5).
- Invented or broken links, hype or clickbait.
- **Any personal data visible in the public repo, site, logs or commit history.**
- A system too clever for the user to understand and maintain.

## 3. Constraints

- **No Anthropic API key.** API usage is billed separately from claude.ai plans. The AI step runs as a **Claude Code
  cloud scheduled task**, which uses the subscription's usage allowance.
- Must stay comfortably within the subscription's usage limits: one run a week, with code doing all the fetching and
  pre-filtering before Claude sees anything.
- **Public GitHub repo** under the user's account (`BrekicM`). Hosting on **GitHub Pages**; emails and checks on **GitHub
  Actions** (free and unlimited for public repos).
- All content must be fully readable for free, except certifications, which are shown with their price.
- Subscription auth is for personal use. If Noisegate ever serves other people, it moves to an API key. Out of scope now.

## 4. Approaches considered

| | Approach | Trade-off |
|-|----------|-----------|
| A | **Search-only agent.** Claude searches the web each week and writes the digest. | Quickest to build, but results vary week to week, it uses the most allowance, and it's hard to guarantee sources are credible and free. |
| B | **Collector + curator.** Python reads RSS feeds and free APIs from an approved source list; Claude only picks, ranks and summarises those items. | Repeatable, testable, every link traceable, light on usage. Training and certification pages rarely have feeds, so category 4 would be thin. |
| **C** | **B + narrow search for training** *(chosen)* | B's reliability; for category 4 only, Claude also searches a short allowlist of training and certification sites and notes prices. |

**The user chose C.**

## 5. Design

### 5.1 Weekly flow

```
Sunday evening: Claude Code cloud scheduled task
  1. collect   python -m noisegate.collect   → data/raw/<YYYY-Www>.json
               fetches every source in sources.yaml, keeps items from the last 7 days,
               drops known-paywalled domains, de-duplicates, caps at ~150 items
  2. curate    Claude follows prompts/curate.md:
               - selects and ranks from raw items (categories 1–3, and 4 where feeds exist)
               - category 4 only: web search restricted to training_allowlist in sources.yaml
               - picks "This week's step" from path.yaml's current stage (§5.4a)
               - writes data/digests/<YYYY-Www>.json (schema in 5.3)
  3. validate  python -m noisegate.validate      → fails on: schema errors, a URL that is neither
               in the raw items nor on the training allowlist, items repeated from the last
               4 digests, >8 items in a category, >25 items in total
               on failure: Claude fixes the digest and re-runs validate (max 2 attempts),
               then commits anyway with the digest's status set to "failed"
  4. commit & push to main (digest + raw items)

On push to main: GitHub Action "pages"  → builds the static site, deploys to GitHub Pages
Monday morning:  GitHub Action "email"  → renders the latest digest as HTML email, sends it
```

The cloud task's prompt is just "follow RUNBOOK.md in the repo", so its instructions are versioned with the code.

### 5.2 Ranking rubric (in `prompts/curate.md`)

Score each candidate on:
1. **Career relevance** to the reader's goals in `prompts/curate.md` (highest weight)
2. **Actionability**: something to try, build or learn > news about it > opinion
3. **Credibility**: source tier (official vendor > established publication > community)
4. **Significance / novelty**: a real change, not a repeat of known news

Per category: aim for 3–8 items, one marked **top pick**. 3 is a target, not a floor: in a thin week a category
may have 0–2 items, and the dashboard and email then show "Nothing worth your time here this week". Never pad
with weak items. Hard cap: 25 items per digest. *(Claude's call, for the user to check.)* Each item gets a **level** (beginner / intermediate /
advanced), a **2-sentence summary**, and a **"why it matters"** line written for this reader.
Each digest also has one **"This week's step"** from the learning path (§5.4a).

### 5.4a Learning path ("Your path")

The user chose a **roadmap plus new items** (option B of three: new-only, roadmap, roadmap with automatic progress).

- `path.yaml` in the repo holds an ordered roadmap of stages from QA to FDE / AI engineer. Starting draft:
  1. Python & Git foundations
  2. APIs, data & how LLMs work
  3. Building with Claude & agents
  4. Evaluating & testing AI systems (draws on the QA background)
  5. Shipping to production & enterprise integration
  6. Certifications employers recognise

  Each stage has a goal, a few "done when" signs, and 5–10 hand-picked evergreen resources (free where possible;
  certifications carry a `cost`). One field, `current_stage`, marks where the user is. **The user edits it by hand to
  move on**, which takes one line on GitHub. There is no automatic progress tracking in v1.
- Each week, the curator picks **one concrete next step within the current stage**. It prefers a fitting new item from
  this week, otherwise the next unused resource from the stage. It reads the steps from the last 8 digests so it
  doesn't repeat one and moves forward through the stage's resources.
- The **Learning** tab still shows what's new this week (courses, tutorials, certifications) and may be empty.
- The validator accepts a step URL if it appears in the raw items, on the training allowlist, or in `path.yaml`.
  The 4-digest repeat rule doesn't apply to path resources.
- The builder drafts the stage resources; **the user reviews `path.yaml` before the first scheduled run.**

### 5.3 Digest data (JSON, validated with pydantic)

```
Digest:  week ("2026-W52"), generated_at, status (ok | failed),
         next_step {stage (number + name), text, url, item_id (if it's an item in this digest)},
         categories: {frontier, building, quality, learning}: [Item]
Item:    id, title, url, source, source_tier (official | established | community),
         published (date), type (article | paper | release | tutorial | course | certification | video),
         level, summary, why_it_matters, top_pick (bool),
         cost (only for courses and certifications: e.g. "Free", "Exam ~€250 · materials free")
```

### 5.4 Sources

`sources.yaml` lists each source with: name, feed or API URL, category hint, tier. It also holds
`paywalled_domains` (always dropped) and `training_allowlist` (domains category-4 search may use).
Start with about 25–40 sources; the builder curates and checks that each feed works. Starting points: Anthropic,
OpenAI, Google DeepMind, Meta AI and Hugging Face blogs; arXiv (cs.AI, cs.CL, cs.SE); GitHub releases of key
tools (Claude Code, Playwright and others); Simon Willison; Latent Space; Hacker News via the Algolia API (filtered by
points); Ministry of Testing; Google Testing Blog; Anthropic Academy, DeepLearning.AI, Microsoft Learn, Google, AWS,
ISTQB (for the training allowlist).

The collector logs failed sources in the raw file, and the dashboard footer shows "N sources failed this week".

### 5.5 Dashboard (GitHub Pages)

Static HTML generated from the digest JSON. No framework, minimal JS for tabs.

```
NOISEGATE · Week 52, 2026                                  [Archive ▾]
Your path: Stage 3 of 6 · Building with Claude & agents
This week's step: Do lesson 2 of "Building agents with Claude" (free)  →
[Frontier] [Building] [Quality] [Learning]
┌───────────────────────────────────────────────────────────────┐
│ ★ TOP PICK · Beginner · Official                               │
│ Title of the item                          Source · 18 Dec     │
│ Two-sentence summary of what it is.                            │
│ Why it matters: one line written for the reader.               │
│ Cost: Free                                             Open → │
└───────────────────────────────────────────────────────────────┘
```

### 5.6 Email

HTML email: "This week's step" at the top, then the top 3 items per category with links, then a link to the full
dashboard. If the latest digest's `generated_at` is more than 3 days old, or its status is `failed`, the email says the run failed and
links to the run, so problems aren't silent. Sent via **Gmail SMTP with an app password** (the builder may choose an
equivalent free service).

### 5.7 Sensitive data: hard rules

- The recipient address and SMTP credentials exist **only in GitHub Actions Secrets** (`NOISEGATE_EMAIL_TO`,
  `NOISEGATE_SMTP_USER`, `NOISEGATE_SMTP_PASSWORD`). Never in code, config, docs, digests, the site or logs.
- The cloud scheduled task never receives the email secrets. It only needs push access to the repo.
- Commits use the GitHub **noreply** address; the user enables GitHub's "Block command line pushes that expose my
  email". Set up before the first commit.
- GitHub **secret scanning and push protection** turned on; `.env` and local config are gitignored.
- No personal details (name, email, employer) on the site, in the email template, or in the repo. The repo owner's
  GitHub username is the only identity shown.

## 6. Tech stack

Python 3.12 · `feedparser`, `httpx`, `pydantic`, `jinja2`, `pyyaml` · `pytest` · plain HTML/CSS + a little JS ·
GitHub Actions · GitHub Pages · Claude Code cloud scheduled task.
Code follows the Karpathy guidelines (simple, surgical, verifiable) and the Superpowers flow (plan → TDD → review).

## 7. Risks

| Risk | Mitigation |
|------|------------|
| Cloud scheduled tasks unavailable or limited on the plan | Verify first (milestone 0). Fallback: headless `claude -p` from Windows Task Scheduler running the same RUNBOOK. |
| A run eats too much usage allowance | Pre-filtering in code, ~150-item cap, a single weekly run |
| Invented links | The validator rejects URLs not found in raw items or on the training allowlist |
| Feeds die or change | Failed sources are logged and shown on the dashboard |
| Personal data leak | §5.7 rules plus push protection |

## 8. Left to the builder

Exact source list and feeds; file and module layout; site styling; email template styling; test design;
the exact cron times (Sunday evening run, Monday ~07:00 email in the user's local time zone).
