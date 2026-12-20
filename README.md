# Noisegate

A weekly, Claude-curated AI briefing for growing into AI engineering. It filters the AI news firehose down to
what matters, sorted into four categories (frontier models, building with AI, AI in quality engineering, learning
and certifications), with a learning path that moves forward week by week.

**Dashboard:** https://brekicm.github.io/noisegate/

## How it works

```
Sunday evening   Claude Code cloud scheduled task follows RUNBOOK.md:
                 collect feeds -> curate with Claude -> validate -> commit data/
On every push    GitHub Action "pages" renders the static site to GitHub Pages
Monday morning   GitHub Action "email" sends the top items by email
```

- `sources.yaml`: the approved, free-to-read feeds, plus paywalled domains to drop and the training allowlist.
- `path.yaml`: the learning roadmap. **To move to the next stage, change `current_stage`** (edit it on GitHub).
- `prompts/curate.md`: how Claude picks and writes up items.
- `data/raw/` and `data/digests/`: each week's collected items and the curated digest.

There is no Anthropic API key and no paid service: the AI step runs on a Claude subscription through Claude Code.

## Run it locally

```bash
python -m venv .venv && .venv/Scripts/activate      # macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
python -m pytest -q                                 # tests, including the privacy check
python -m noisegate.collect --check                 # is every feed working?
python -m noisegate.validate data/digests/<week>.json
python -m noisegate.render --out _site              # then open _site/index.html
```

## Privacy

The email recipient and SMTP credentials live only in GitHub Actions secrets. Commits use a GitHub noreply
address, and a test fails if any personal email address appears in a tracked file.
