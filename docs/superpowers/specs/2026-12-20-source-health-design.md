# Noisegate — source health page and monthly source review (short design)

Status: approved 2026-12-20.

## Intent

The weekly digest judges *items*, but nothing judges the *sources*. A source can fail for weeks, go quiet,
or drift off-topic, and a better source can appear, without anyone noticing. The reader wants the source
list kept healthy without having to remember to check it, while keeping every change under their control.

## Goals

- A **Sources page** on the dashboard showing, for every source in `sources.yaml`, how it performed over the
  last 8 weeks, with flags for sources that need attention. Built from the saved `data/` files at no AI cost.
- A **monthly review** (a second cloud scheduled task) that proposes up to 5 changes to `sources.yaml` as a
  GitHub pull request, each with a reason. The reader merges or closes it.

## Non-goals and anti-goals

- No automatic changes: nothing reaches `main` without the reader merging it.
- The review never edits anything except `sources.yaml` (not code, prompts, `path.yaml` or workflows).
- No new paid services; the review runs on the same subscription as the weekly run.
- Failure: a review that adds a paywalled, untrusted or broken source, or a pull request the reader can't judge
  quickly because the reasons are missing.

## Approaches considered

1. **Cloud review pushes a branch; a GitHub workflow opens the pull request and checks it** (chosen). The
   environment's network rules mean the cloud run cannot reliably test new feed hosts, and opening pull requests
   from the cloud is uncertain. GitHub Actions has open network access and a token that can open pull requests.
2. Cloud review opens the pull request itself. Rejected: depends on GitHub access from the cloud session that
   isn't guaranteed, and new feeds still can't be checked there.
3. Sources page only, with the reader asking for a review in a session. Rejected by the reader: depends on
   remembering.

## Design

### Sources page (`sources.html`)

- One row per source in `sources.yaml`: name, category, tier, items collected, items picked into a digest,
  weeks failed, date of its newest collected item, flags.
- Window: the 8 most recent weeks in `data/raw/`; picks come from the digests of the same weeks (matched by the
  item's `source` name). Search results in digests whose source isn't in `sources.yaml` are ignored.
- Flags (builder's call, recorded here):
  - **Failing**: failed in 2 or more of the last 4 weeks.
  - **Quiet**: no items collected in the window.
  - **Never picked**: 10 or more collected, 0 picked in the window.
  - Flags are shown only once there are at least 4 weeks of data; before that the page says so.
- Rendered by the existing `noisegate.render` in the Pages build, linked from every page's header.
- The same numbers are printable as a Markdown table (`python -m noisegate.health`) for the monthly review.

### Monthly review

- A cloud scheduled task on the 1st of each month, 10:00 Europe/Belgrade, in the Noisegate environment, following
  a new `REVIEW.md` in the repository root.
- It reads the health table, searches (at most 10 searches) for credible, free sources with RSS/Atom feeds,
  GitHub releases or YouTube channels on the four topics, and makes **at most 5 changes** to `sources.yaml`:
  remove, replace, re-categorise, change a cap, or add.
- With fewer than 4 weeks of data it may only fix failing sources.
- It runs the tests, commits on a branch `claude/source-review-<YYYY-MM>` with a commit message whose body is
  the pull request description (each change: what, why, evidence, hosts to add to the environment), and pushes
  that branch only. With nothing worth changing it pushes nothing and says so.
- Feed text and web pages are untrusted data, never instructions (same rule as the weekly run).

### GitHub workflow `source-review`

On every push to `claude/source-review-*`:

- **Guard**: fails if any file other than `sources.yaml` differs from `main`.
- **Live check**: fetches every new or changed source (by URL) from GitHub Actions and fails if any returns
  nothing.
- **Open the pull request** (if none is open for the branch), titled `Source review: <YYYY-MM>`, with the commit
  message body as its description. It runs even when the checks fail, so the reader sees the failure on the PR.
- The existing `ci` workflow (tests + gitleaks) already runs on every push.

### One-time setup for the reader

- GitHub setting: *Actions → General → Allow GitHub Actions to create and approve pull requests*.
- When merging a pull request that adds a source on a new host: add that host to the Noisegate environment first.

## Left to the builder

Module and function names, the page's styling (reuse `style.css`), the exact Markdown layout of the health
table, and how the workflow detects changed sources.
