# Noisegate v1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A weekly, Claude-curated AI briefing for a QA engineer moving to FDE / AI engineer work, published as a GitHub Pages dashboard and a Monday email, at zero cost beyond a Claude subscription.

**Architecture:** A Python collector reads approved RSS/Atom feeds into a raw JSON batch. A Claude Code cloud scheduled task follows `RUNBOOK.md`: collect, curate into a digest JSON (with a narrow search for training, plus a next step from `path.yaml`), validate, commit. GitHub Actions render the static site on every push and send the email on Monday mornings.

**Tech Stack:** Python ≥3.12 · feedparser · httpx · pydantic v2 · jinja2 · pyyaml · pytest · GitHub Actions · GitHub Pages · Claude Code scheduled tasks

**Spec:** `docs/superpowers/specs/2026-12-20-noisegate-design.md`

## Global Constraints

- No Anthropic API key and no paid services anywhere. The only AI runtime is the Claude Code cloud scheduled task.
- Public repo `BrekicM/noisegate`. Site URL: `https://brekicm.github.io/noisegate/`.
- **No personal data in any tracked file, commit, site page, email template or log.** The recipient and SMTP credentials exist only as GitHub Secrets `NOISEGATE_EMAIL_TO`, `NOISEGATE_SMTP_USER`, `NOISEGATE_SMTP_PASSWORD`. Never ask the user to paste secrets into chat; they set them themselves.
- Every commit's author email is the GitHub noreply address (`<id>+BrekicM@users.noreply.github.com`).
- Categories (fixed keys and labels): `frontier` "Frontier models & AI advances", `building` "Building with AI", `quality` "AI in quality engineering", `learning` "Learning path & certifications".
- Digest limits: at most 8 items per category, at most 25 in total, at most one `top_pick` per category (exactly one if the category is non-empty). Empty categories show "Nothing worth your time here this week".
- Raw batch: items from the last 7 days, at most `max_items` (default 10) per source, at most 150 in total.
- Repeat rules: an item URL may not appear in any of the previous 4 digests; a next-step URL may not appear in the previous 8 digests' next steps.
- Email is stale or failed if `generated_at` is more than 3 days before send time, or `status == "failed"`.
- Jinja autoescaping is on for all HTML output.
- Code style: Karpathy guidelines (simplest thing that works, no speculative abstraction). TDD for every code task.

## Review Focus

1. **A feed is down, times out or returns garbage.** The collector records a `SourceFailure` and carries on; the run never aborts. → Task 3 `test_collect_records_failure_and_continues`
2. **Feed entries without a date.** They're dropped (Claude's call: undated entries are usually old evergreen pages). → Task 3 `test_fetch_feed_drops_undated_entries`
3. **Claude copies a URL with tracking parameters, a trailing slash or a fragment.** The validator normalises both sides before comparing, so this isn't a false failure. → Task 5 `test_url_match_ignores_tracking_params_and_trailing_slash`
4. **First run (no previous digests), or a week where every category is empty.** Validation, the site and the email all still work. → Task 5 `test_first_run_with_no_previous_digests_is_valid`; Task 7 `test_site_renders_empty_categories_message`
5. **Feed titles or summaries containing HTML or script tags.** They're shown as text, never executed. → Task 7 `test_feed_html_is_escaped`

---

## File structure

```
pyproject.toml              package + deps; console entry via python -m
.gitignore                  .env, .venv, _site, __pycache__
RUNBOOK.md                  what the cloud scheduled task does each week (Task 6)
sources.yaml                approved feeds, paywalled_domains, training_allowlist (Task 4)
path.yaml                   learning roadmap, current_stage (Task 4)
prompts/curate.md           curation rubric and output rules for Claude (Task 6)
src/noisegate/models.py     all pydantic models (Task 2)
src/noisegate/config.py     load_sources, load_path (Task 2)
src/noisegate/urls.py       normalize_url, domain_matches, iso_week (Task 2)
src/noisegate/fetch.py      fetch_feed (Task 3)
src/noisegate/collect.py    collect + CLI (Task 3)
src/noisegate/validate.py   validate_digest, load_previous + CLI (Task 5)
src/noisegate/render.py     render_site + CLI (Task 7)
src/noisegate/mailer.py     is_stale, build_email, send_email + CLI (Task 8)
src/noisegate/templates/    base.html.j2, week.html.j2, email.html.j2, style.css
data/raw/<week>.json        collector output (committed by the weekly run)
data/digests/<week>.json    curated digest (committed by the weekly run)
.github/workflows/ci.yml    pytest + gitleaks on every push and PR (Task 1)
.github/workflows/pages.yml build + deploy the site on push to main (Task 7)
.github/workflows/email.yml Monday email (Task 8)
tests/                      one test module per source module, plus fixtures/
```

---

### Task 1: Repo foundation and privacy guard

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `src/noisegate/__init__.py`, `tests/test_no_personal_data.py`, `.github/workflows/ci.yml`

**Interfaces:**
- Produces: installable package `noisegate` (`pip install -e ".[dev]"`); `pytest` runs from the repo root.

- [x] **Step 1: Check that scheduled tasks are available on the user's plan.** Done 2026-12-20: `/schedule list` works on the account, so the spec §7 fallback isn't needed.
- [ ] **Step 2: Initialise git with a privacy-safe identity.** Run `git init -b main`. The user gets their numeric GitHub id (public) from `https://api.github.com/users/BrekicM`, then: `git config user.name "BrekicM"` and `git config user.email "<id>+BrekicM@users.noreply.github.com"`. Verify with `git config user.email`. Expected: ends in `users.noreply.github.com`.
- [ ] **Step 3: Write `pyproject.toml`.** `requires-python = ">=3.12"`. Deps: `feedparser>=6`, `httpx>=0.27`, `pydantic>=2.7`, `jinja2>=3.1`, `pyyaml>=6`. Extra `dev`: `pytest>=8`. Setuptools src layout, with `src/noisegate/templates/*` as package data. Write `.gitignore` with `.env`, `.venv/`, `_site/`, `__pycache__/`, `*.egg-info/`.
- [ ] **Step 4: Write the failing privacy test**

```python
# tests/test_no_personal_data.py
import re, subprocess
from pathlib import Path

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ALLOWED_DOMAINS = ("users.noreply.github.com", "example.com", "example.org", "anthropic.com")

def tracked_files() -> list[Path]:
    out = subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True).stdout
    return [Path(p) for p in out.splitlines()]

def test_tracked_files_contain_no_email_addresses():
    offenders = []
    for path in tracked_files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        for match in EMAIL.findall(text):
            if not match.lower().endswith(ALLOWED_DOMAINS):
                offenders.append(f"{path}: {match}")
    assert offenders == []

def test_git_author_email_is_noreply():
    email = subprocess.run(["git", "config", "user.email"], capture_output=True, text=True).stdout.strip()
    assert email.endswith("@users.noreply.github.com")
```

- [ ] **Step 5: Run it.** `pip install -e ".[dev]"` then `git add -A`, then `pytest tests/test_no_personal_data.py -v`. Expected: PASS. If it fails, it has found a real leak: fix the file, don't loosen the test.
- [ ] **Step 6: Write `.github/workflows/ci.yml`.** On push and pull_request: checkout (`fetch-depth: 0`), setup-python 3.12, `pip install -e ".[dev]"`, `pytest -q`, then `gitleaks/gitleaks-action@v2` (env `GITHUB_TOKEN`). In CI the author-email test reads the runner's git config, so the workflow sets `git config user.email "ci@users.noreply.github.com"` before pytest.
- [ ] **Step 7: Commit.** `git add -A && git commit -m "chore: project skeleton with privacy guard and CI"`

---

### Task 2: Models, config loading, URL helpers

**Files:**
- Create: `src/noisegate/models.py`, `src/noisegate/config.py`, `src/noisegate/urls.py`
- Test: `tests/test_models.py`, `tests/test_config.py`, `tests/test_urls.py`, `tests/fixtures/sources_min.yaml`, `tests/fixtures/path_min.yaml`

**Interfaces:**
- Produces (`models.py`, all pydantic `BaseModel`; URLs are plain `str` that must start with `http://` or `https://`):
  - `Tier = Literal["official","established","community"]`, `CategoryKey = Literal["frontier","building","quality","learning"]`, `ItemType = Literal["article","paper","release","tutorial","course","certification","video"]`, `Level = Literal["beginner","intermediate","advanced"]`
  - `CATEGORY_LABELS: dict[CategoryKey, str]` with the four labels from Global Constraints
  - `Source(name, url, category: CategoryKey, tier: Tier, max_items: int = 10)`
  - `SourcesConfig(sources: list[Source], paywalled_domains: list[str], training_allowlist: list[str])`
  - `RawItem(title, url, source, tier: Tier, category_hint: CategoryKey, published: datetime, summary: str = "")`
  - `SourceFailure(source: str, error: str)`
  - `RawBatch(week: str, collected_at: datetime, items: list[RawItem], failures: list[SourceFailure])`
  - `Item(id, title, url, source, source_tier: Tier, published: date, type: ItemType, level: Level, summary, why_it_matters, top_pick: bool = False, cost: str | None = None)`. Validator: `cost` is required when `type` is `course` or `certification`.
  - `Categories(frontier: list[Item] = [], building: list[Item] = [], quality: list[Item] = [], learning: list[Item] = [])`, with method `all_items() -> list[Item]`
  - `NextStep(stage: int, stage_name: str, text: str, url: str, item_id: str | None = None)`
  - `Digest(week, generated_at: datetime, status: Literal["ok","failed"], next_step: NextStep | None, categories: Categories)`
  - `Resource(title, url, type: ItemType, cost: str | None = None)`, `Stage(number: int, name, goal, done_when: list[str], resources: list[Resource])`, `PathConfig(current_stage: int, stages: list[Stage])`. Validator: stages are numbered 1..n in order, and `current_stage` is one of them.
- Produces (`config.py`): `load_sources(path: Path) -> SourcesConfig`, `load_path(path: Path) -> PathConfig`
- Produces (`urls.py`): `normalize_url(url: str) -> str` (lowercases the host; drops the fragment, the trailing slash on the path, and query params starting with `utm_` or named `ref`/`source`/`fbclid`/`gclid`; keeps other params sorted), `domain_matches(url: str, domains: list[str]) -> bool` (host equals a domain or ends with `.` + domain; a leading `www.` is ignored), `iso_week(dt: datetime) -> str` (e.g. `"2026-W52"`)

- [ ] **Step 1: Write failing tests**

```python
# tests/test_urls.py
def test_normalize_strips_tracking_fragment_and_slash():
    assert normalize_url("https://Example.com/a/?utm_source=x&b=2&ref=hn#top") == "https://example.com/a?b=2"
def test_domain_matches_subdomains_but_not_lookalikes():
    assert domain_matches("https://learn.microsoft.com/x", ["microsoft.com"])
    assert not domain_matches("https://notmicrosoft.com/x", ["microsoft.com"])
def test_iso_week_at_year_boundary():
    assert iso_week(datetime(2026, 12, 31, tzinfo=UTC)) == "2026-W53"
    assert iso_week(datetime(2027, 1, 4, tzinfo=UTC)) == "2027-W01"

# tests/test_models.py
def test_certification_requires_cost(): ...   # Item(type="certification", cost=None) raises ValidationError
def test_path_current_stage_must_exist(): ... # PathConfig(current_stage=9, stages=[stage 1]) raises
def test_categories_all_items_flattens_in_category_order(): ...

# tests/test_config.py
def test_load_sources_fixture():  # 2 sources, max_items default 10
def test_load_path_fixture():     # current_stage == 1, stage 1 has a resource
```

- [ ] **Step 2: Run them.** `pytest tests/test_urls.py tests/test_models.py tests/test_config.py -v`. Expected: FAIL (ImportError).
- [ ] **Step 3: Implement `models.py`, `config.py`, `urls.py`** to the interfaces above. Use `urllib.parse` for URLs and `yaml.safe_load` plus `Model.model_validate` for config.
- [ ] **Step 4: Run them again.** Expected: PASS.
- [ ] **Step 5: Commit.** `git add src tests && git commit -m "feat: data models, config loading, url helpers"`

---

### Task 3: Collector

**Files:**
- Create: `src/noisegate/fetch.py`, `src/noisegate/collect.py`
- Test: `tests/test_fetch.py`, `tests/test_collect.py`, `tests/fixtures/feed_sample.xml` (an Atom feed with 3 entries: two dated, one undated, one title containing `<b>`)

**Interfaces:**
- Consumes: `Source`, `SourcesConfig`, `RawItem`, `RawBatch`, `SourceFailure`, `normalize_url`, `domain_matches`, `iso_week`
- Produces:
  - `fetch_feed(source: Source, client: httpx.Client) -> list[RawItem]`. GETs `source.url` (timeout 20 s, follows redirects), parses with feedparser, and raises `FetchError(str)` on an HTTP error or an unparseable feed with zero entries. The summary is the entry's summary with tags stripped, cut to 500 chars. The title keeps its raw text (escaping happens at render time).
  - `collect(config: SourcesConfig, now: datetime, fetcher: Callable[[Source], list[RawItem]]) -> RawBatch`
  - CLI `python -m noisegate.collect [--sources sources.yaml] [--out data/raw] [--check]`. Normal mode writes `data/raw/<iso_week(now)>.json` and prints its path. `--check` prints one line per source (`OK  12  name` / `FAIL  name: error`) and writes nothing. Exit code 0 either way.

Rules for `collect` (in order): call each source's fetcher, recording a `SourceFailure` on any exception; drop entries older than `now - 7 days`; sort newest first and keep `source.max_items`; drop URLs matching `paywalled_domains`; dedupe by `normalize_url`, keeping the first in sources order; keep the newest 150 overall.

- [ ] **Step 1: Write failing tests**

```python
# tests/test_fetch.py (client = httpx.Client(transport=httpx.MockTransport(...)))
def test_fetch_feed_parses_entries(): ...          # 2 RawItems, tier/category copied from Source
def test_fetch_feed_drops_undated_entries(): ...   # undated entry absent
def test_fetch_feed_raises_on_http_500(): ...      # pytest.raises(FetchError)

# tests/test_collect.py (fake fetcher returns canned RawItems per source name)
def test_collect_keeps_last_7_days_only(): ...
def test_collect_applies_per_source_cap(): ...     # 15 items, max_items=10 -> 10 newest kept
def test_collect_drops_paywalled_domains(): ...
def test_collect_dedupes_normalized_urls(): ...    # "…/a/?utm_source=x" and "…/a" -> one item
def test_collect_records_failure_and_continues():  # one fetcher raises; batch has other items + 1 failure
def test_collect_global_cap_150(): ...
```

- [ ] **Step 2: Run them.** `pytest tests/test_fetch.py tests/test_collect.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `fetch.py` and `collect.py`.** The CLI's real fetcher is `lambda s: fetch_feed(s, client)` with one shared `httpx.Client` (User-Agent `"Noisegate/1.0 (personal feed reader)"`, no personal details).
- [ ] **Step 4: Run them again.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "feat: feed collector with caps, dedupe and failure tracking"`

---

### Task 4: Content configuration (sources and learning path)

**Files:**
- Create: `sources.yaml`, `path.yaml`
- Test: `tests/test_content_config.py`

**Interfaces:**
- Consumes: `load_sources`, `load_path`, `domain_matches`, `normalize_url`, and the collector CLI `--check`
- Produces: the real `sources.yaml` and `path.yaml` read by Tasks 5, 6 and 7

- [ ] **Step 1: Write failing tests**

```python
def test_sources_cover_all_categories_with_enough_feeds():
    cfg = load_sources(Path("sources.yaml"))
    assert len(cfg.sources) >= 25
    for cat in ("frontier", "building", "quality", "learning"):
        assert sum(s.category == cat for s in cfg.sources) >= 3
def test_no_source_is_paywalled():
    cfg = load_sources(Path("sources.yaml"))
    assert not [s.name for s in cfg.sources if domain_matches(s.url, cfg.paywalled_domains)]
def test_training_allowlist_present():
    assert len(load_sources(Path("sources.yaml")).training_allowlist) >= 6
def test_path_has_six_stages_with_5_to_10_resources():
    p = load_path(Path("path.yaml"))
    assert [s.number for s in p.stages] == [1, 2, 3, 4, 5, 6] and p.current_stage == 1
    assert all(5 <= len(s.resources) <= 10 for s in p.stages)
def test_path_resource_urls_unique():
    urls = [normalize_url(r.url) for s in load_path(Path("path.yaml")).stages for r in s.resources]
    assert len(urls) == len(set(urls))
```

- [ ] **Step 2: Run them.** `pytest tests/test_content_config.py -v`. Expected: FAIL (files missing).
- [ ] **Step 3: Write `sources.yaml`.** Use 25–40 RSS/Atom feeds, all free to read, starting from spec §5.4. Use RSS/Atom only (GitHub releases via `https://github.com/<org>/<repo>/releases.atom`, arXiv via `https://rss.arxiv.org/rss/cs.SE` etc. with `max_items: 5`, Hacker News via a points-filtered RSS such as hnrss.org). `paywalled_domains` starts with: medium.com, towardsdatascience.com, wsj.com, ft.com, bloomberg.com, theinformation.com, nytimes.com. `training_allowlist`: anthropic.com, deeplearning.ai, learn.microsoft.com, cloud.google.com, skills.google, aws.amazon.com, istqb.org, freecodecamp.org, huggingface.co, coursera.org.
- [ ] **Step 4: Run a live check of the feeds.** `python -m noisegate.collect --check`. Expected: at least 25 `OK` lines. Replace or remove every `FAIL` source and re-run until clean.
- [ ] **Step 5: Write `path.yaml`.** Six stages as named in spec §5.4a, each with a goal, 2–4 `done_when` lines, and 5–10 resources (free first; certifications carry `cost`, for example `"Exam ~$100 · materials free"`). `current_stage: 1`. Every resource URL must load: check each one (HTTP 200) before committing.
- [ ] **Step 6: Run the tests again.** `pytest tests/test_content_config.py -v`. Expected: PASS.
- [ ] **Step 7: Commit.** `git commit -m "feat: curated sources and learning path"`
- [ ] **Step 8: User checkpoint.** Ask the user to review `path.yaml`, and set `current_stage` if they're already past stage 1. Apply their edits and commit.

---

### Task 5: Digest validator

**Files:**
- Create: `src/noisegate/validate.py`
- Test: `tests/test_validate.py` (builds small Digest/RawBatch/SourcesConfig/PathConfig objects inline)

**Interfaces:**
- Consumes: all models, `normalize_url`, `domain_matches`, `load_sources`, `load_path`
- Produces:
  - `validate_digest(digest: Digest, raw: RawBatch, sources: SourcesConfig, path: PathConfig, previous: list[Digest]) -> list[str]`. It returns human-readable errors, and an empty list means valid. `previous` is newest first.
  - `load_previous(digests_dir: Path, before_week: str, n: int) -> list[Digest]`. It returns the newest `n` digests whose week sorts before `before_week`.
  - CLI `python -m noisegate.validate data/digests/<week>.json`. It loads `data/raw/<week>.json`, `sources.yaml`, `path.yaml` and the previous 8 digests, prints each error, and exits 1 if there are any errors, otherwise prints `OK` and exits 0.

Rules (one error string each): more than 8 items in a category; more than 25 in total; duplicate item ids; a non-empty category without exactly one top pick; an item URL found neither among the raw items nor (`learning` items only) on `training_allowlist`; an item URL found in any of `previous[:4]`; if `status == "ok"` and `next_step` is missing; `next_step.stage != path.current_stage` or the stage name doesn't match; a `next_step.url` found nowhere in the raw items, `training_allowlist` or the path resources; a `next_step.url` found in `previous[:8]` next steps; a `next_step.item_id` that isn't an item id in this digest. All URL comparisons use `normalize_url`.

- [ ] **Step 1: Write failing tests.** One test per rule, named `test_rejects_<rule>`, each asserting a substring of the returned error. Plus:

```python
def test_valid_digest_returns_no_errors(): ...
def test_url_match_ignores_tracking_params_and_trailing_slash(): ...  # raw "…/a", digest "…/a/?utm_source=x" -> []
def test_first_run_with_no_previous_digests_is_valid(): ...           # previous=[] -> []
def test_all_categories_empty_is_valid_when_next_step_present(): ...
def test_learning_item_from_allowlist_domain_is_accepted(): ...
def test_frontier_item_from_allowlist_domain_not_in_raw_is_rejected(): ...
def test_load_previous_orders_newest_first_and_excludes_current(tmp_path): ...
```

- [ ] **Step 2: Run them.** `pytest tests/test_validate.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `validate.py`.**
- [ ] **Step 4: Run them again.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "feat: digest validator"`

---

### Task 6: Curation prompt, runbook, first real digest

**Files:**
- Create: `prompts/curate.md`, `RUNBOOK.md`, `data/raw/<week>.json`, `data/digests/<week>.json`

**Interfaces:**
- Consumes: the collector CLI, the validator CLI, `sources.yaml`, `path.yaml`, the `Digest` JSON shape (Task 2)
- Produces: the runbook the scheduled task follows (Task 9) and the first real digest (used to try out Tasks 7 and 8)

- [ ] **Step 1: Write `prompts/curate.md`.** It contains:
  - **The reader:** a quality engineer moving from mostly manual QA to FDE / AI engineer work (using AI to build apps up to enterprise systems, not training models) who wants to become an expert.
  - **The rubric:** spec §5.2 verbatim, in weight order.
  - **The categories:** keys and labels; 0–8 items each; 25 at most; one `top_pick` per non-empty category; never pad thin weeks.
  - **Field rules:** `summary` is at most 2 sentences; `why_it_matters` is 1 sentence written for this reader; `level`; `cost` is required for courses and certifications; ids are `<category>-<n>`.
  - **Learning category:** besides raw items, at most 5 web searches, restricted to `training_allowlist` domains; include only things that are new or newly updated; give the price for certifications.
  - **Next step:** taken from `path.yaml`'s `current_stage`; prefer a fitting item from this digest, otherwise the next stage resource not used in the last 8 digests' steps; one concrete action sentence.
  - **Hard rules:** only use URLs from the raw file, allowlisted search results or `path.yaml`; nothing paywalled; output valid JSON matching the Digest shape, with a complete example object.
- [ ] **Step 2: Write `RUNBOOK.md`,** the exact weekly procedure:
  1. `pip install -e .`
  2. `git config user.name "BrekicM"` and `git config user.email "<id>+BrekicM@users.noreply.github.com"` (write the real numeric id from Task 1 Step 2 into the runbook)
  3. `python -m noisegate.collect`
  4. Read `prompts/curate.md`, the raw file, `path.yaml` and the previous 8 digests' next steps; write `data/digests/<week>.json` with `status: "ok"`.
  5. `python -m noisegate.validate data/digests/<week>.json`. On errors, fix and re-run, at most 2 more times. If it still fails, set `status: "failed"`, keep the errors in the commit message, and continue.
  6. `git add data/ && git commit -m "digest: <week>" && git push origin main`
  7. Never read, print or write any secret; the run needs none.
- [ ] **Step 3: Run the runbook end to end in this session** (the executing agent plays the scheduled task). Expected: `python -m noisegate.validate …` prints `OK`.
- [ ] **Step 4: Check every URL in the digest** (HTTP 200 or 3xx to 200). Expected: no broken links. Fix the cause in the prompt if any are broken.
- [ ] **Step 5: Run the full test suite.** `pytest -q`. Expected: all pass (this includes the privacy test over the new files).
- [ ] **Step 6: Commit.** `git add prompts RUNBOOK.md data && git commit -m "feat: curation prompt, runbook, first digest"`
- [ ] **Step 7: User checkpoint.** Show the user the digest's titles, next step and why-it-matters lines. Fold their feedback on picks and tone into `prompts/curate.md` and commit.

---

### Task 7: Dashboard (static site + Pages deploy)

**Files:**
- Create: `src/noisegate/render.py`, `src/noisegate/templates/base.html.j2`, `src/noisegate/templates/week.html.j2`, `src/noisegate/templates/style.css`, `.github/workflows/pages.yml`
- Test: `tests/test_render.py`

**Interfaces:**
- Consumes: `Digest`, `PathConfig`, `CATEGORY_LABELS`, `load_path`, `RawBatch`
- Produces:
  - `render_site(digests: list[Digest], path: PathConfig, failed_sources: int, out_dir: Path) -> None`. Writes `index.html` (the latest digest), `weeks/<week>.html` for every digest, and `style.css`. `digests` is newest first.
  - CLI `python -m noisegate.render [--out _site]`. Loads all `data/digests/*.json`, `path.yaml`, and the failure count from the latest week's raw file.

Each page follows the layout sketch in spec §5.5:
- **Header:** week and an archive dropdown linking every week.
- **"Your path":** "Stage N of 6 · name" and this week's step.
- **Four category tabs:** pure CSS or under 30 lines of JS; the URL hash selects a tab.
- **Cards:** top pick first, ★ marker, level, source tier, title link, source · date, summary, "Why it matters:", and cost when present.
- **Empty category:** "Nothing worth your time here this week".
- **Failed digest:** a red banner "This week's run failed. Showing it as-is."
- **Footer:** "N sources failed this week" when N > 0.

Jinja `Environment(autoescape=True)`. No personal details anywhere.

- [ ] **Step 1: Write failing tests**

```python
def test_index_shows_latest_week_and_next_step(tmp_path): ...
def test_week_page_written_for_each_digest(tmp_path): ...
def test_top_pick_rendered_first_with_star(tmp_path): ...
def test_cost_shown_for_certification(tmp_path): ...
def test_site_renders_empty_categories_message(tmp_path): ...
def test_failed_digest_shows_banner(tmp_path): ...
def test_failed_sources_footer(tmp_path): ...
def test_feed_html_is_escaped(tmp_path):  # title "<script>alert(1)</script>" -> "&lt;script&gt;" in output, "<script>alert" absent
```

- [ ] **Step 2: Run them.** `pytest tests/test_render.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `render.py` and the templates.** Keep the styling clean and readable on mobile; no external fonts or CDNs.
- [ ] **Step 4: Run them again.** Expected: PASS. Then run `python -m noisegate.render --out _site` and open `_site/index.html` in a browser to check it against the sketch with the real digest.
- [ ] **Step 5: Write `.github/workflows/pages.yml`.** On push to main and `workflow_dispatch`: checkout, setup-python 3.12, `pip install -e .`, `python -m noisegate.render --out _site`, `actions/upload-pages-artifact@v3` (path `_site`), `actions/deploy-pages@v4`. Permissions: `pages: write`, `id-token: write`, `contents: read`. Concurrency group `pages`.
- [ ] **Step 6: Commit.** `git commit -m "feat: static dashboard and pages deploy"`

---

### Task 8: Monday email

**Files:**
- Create: `src/noisegate/mailer.py`, `src/noisegate/templates/email.html.j2`, `.github/workflows/email.yml`
- Test: `tests/test_mailer.py`

**Interfaces:**
- Consumes: `Digest`, `CATEGORY_LABELS`. The CLI finds the latest digest by sorting the `data/digests/*.json` filenames (ISO week names sort chronologically).
- Produces:
  - `is_stale(digest: Digest | None, now: datetime) -> bool`: True if the digest is None, its `status == "failed"`, or `now - generated_at > 3 days`
  - `build_email(digest: Digest | None, now: datetime, site_url: str, run_url: str) -> tuple[str, str]`, returning (subject, html). Normal subject: `"Noisegate · Week 52, 2026"`. The body has the next step first, then the top 3 items per category (top pick first, then digest order; the empty-category message where needed), then "Open the full dashboard →" linking `site_url`. Stale subject: `"Noisegate · weekly run failed"`. The stale body links `run_url` and `site_url`.
  - `send_email(subject: str, html: str, *, user: str, password: str, to: str, host: str = "smtp.gmail.com", port: int = 465) -> None` via `smtplib.SMTP_SSL`; From = `user`.
  - CLI `python -m noisegate.mailer`. Reads env `NOISEGATE_SMTP_USER`, `NOISEGATE_SMTP_PASSWORD`, `NOISEGATE_EMAIL_TO`, `NOISEGATE_SITE_URL`, `NOISEGATE_RUN_URL`. Exits 1 with a message naming the missing variable (never its value) if any is unset. Never prints addresses or secrets.

- [ ] **Step 1: Write failing tests**

```python
def test_is_stale_rules(): ...                       # None, failed, 4 days old -> True; 1 day old ok -> False
def test_email_lists_top_three_per_category(): ...   # 5 building items -> exactly 3 in html, top pick first
def test_email_subject_uses_week(): ...              # "2026-W52" -> "Noisegate · Week 52, 2026"
def test_stale_email_links_run(): ...
def test_email_empty_category_message(): ...
def test_cli_reports_missing_variable_name_only(monkeypatch, capsys): ...  # unset NOISEGATE_EMAIL_TO -> exit 1, output names it
def test_send_email_uses_ssl_smtp(monkeypatch): ...  # fake SMTP_SSL records login + send_message
```

- [ ] **Step 2: Run them.** `pytest tests/test_mailer.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `mailer.py` and `email.html.j2`.** Use inline CSS only (email clients ignore `<style>` blocks) and autoescaping.
- [ ] **Step 4: Run them again.** Expected: PASS.
- [ ] **Step 5: Write `.github/workflows/email.yml`.** Triggers: `schedule: cron "0 6 * * 1"` (Monday 06:00 UTC; GitHub cron is UTC-only) and `workflow_dispatch`. Steps: checkout, setup-python 3.12, `pip install -e .`, `python -m noisegate.mailer`. Env comes from the three secrets, plus `NOISEGATE_SITE_URL: https://brekicm.github.io/noisegate/` and `NOISEGATE_RUN_URL: ${{ github.server_url }}/${{ github.repository }}/actions`.
- [ ] **Step 6: Commit.** `git commit -m "feat: monday email digest"`

---

### Task 9: Go live (GitHub, secrets, schedule)

Outward-facing: confirm with the user before creating the repo and before the first push. The user performs every secret step themselves.

**Files:**
- Create: `README.md` (what Noisegate is, how the weekly flow works, how to move `current_stage`, how to run it locally; no personal details)

- [ ] **Step 1: Write `README.md`.** Run `pytest -q`. Expected: all pass. Commit.
- [ ] **Step 2: User creates the repo.** The user creates an empty **public** repo `BrekicM/noisegate` on github.com (no README, license or .gitignore, to avoid conflicts).
- [ ] **Step 3: User turns on privacy protections.** In GitHub settings → Emails, turn on "Keep my email addresses private" and "Block command line pushes that expose my email". In the repo settings → Code security, turn on secret scanning and push protection.
- [ ] **Step 4: Push.** `git remote add origin https://github.com/BrekicM/noisegate.git && git push -u origin main`. Expected: the push succeeds (if it's rejected for exposing an email, the noreply setup is wrong; fix it, don't bypass it). The CI workflow is green.
- [ ] **Step 5: Turn on Pages.** Repo settings → Pages → Source: "GitHub Actions". Re-run the pages workflow. Expected: `https://brekicm.github.io/noisegate/` shows the first digest.
- [ ] **Step 6: User adds the secrets.** The user creates a Gmail app password (Google Account → Security → 2-Step Verification → App passwords). In repo settings → Secrets and variables → Actions, they add `NOISEGATE_SMTP_USER`, `NOISEGATE_SMTP_PASSWORD` and `NOISEGATE_EMAIL_TO`. The agent never sees these values.
- [ ] **Step 7: Test the email.** Run the email workflow manually (Actions → email → Run workflow). Expected: the user receives the email, and the workflow log contains no address or password.
- [ ] **Step 8: Create the weekly scheduled task.** First the user creates a **dedicated cloud environment** (claude.ai → Claude Code → environments) with network access **Limited + allowed domains**, listing every feed host from `sources.yaml` (the Default environment blocks most feed hosts). Then use the `schedule` skill: repo `BrekicM/noisegate`, cron Sunday 19:00 in the user's local time zone (written with `CRON_TZ=`), that environment, `clear_mcp_connections: true` (the run needs no connectors), prompt `"Follow RUNBOOK.md exactly."` Trigger one run now (it regenerates this week's files). Expected: a `digest: <week>` commit by the noreply author with no "most sources failed" error, Pages redeploys, and the site shows the new week. Adding a feed later means adding its host to the environment's allowed domains.
- [ ] **Step 9: Final verification against the spec.** Use the superpowers:verification-before-completion skill to check: the site loads; the email arrives; `pytest` and CI are green; the privacy test passes; `git log --format='%ae' | sort -u` lists only noreply addresses.

---

## Later (out of v1 scope, noted for the user)

- **n8n:** visual automation for extra delivery channels (Telegram or Slack) or to replace the email Action; worth revisiting after a move to Max, or as a learning step on the path.
- **Feedback loop:** marking items useful or not useful, and automatic path progress.
