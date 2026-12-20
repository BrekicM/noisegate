"""Check a curated digest before it is committed.

Usage: python -m noisegate.validate data/digests/<week>.json
"""

import argparse
import re
import sys
from pathlib import Path

from noisegate.config import load_path, load_sources
from noisegate.models import CATEGORY_LABELS, Digest, PathConfig, RawBatch, SourcesConfig
from noisegate.urls import domain_matches, normalize_url

MAX_PER_CATEGORY = 8
MAX_TOTAL = 25
ITEM_REPEAT_WINDOW = 4
STEP_REPEAT_WINDOW = 8
WEEK_FILE = re.compile(r"^\d{4}-W\d{2}$")


def validate_digest(digest: Digest, raw: RawBatch, sources: SourcesConfig, path: PathConfig,
                    previous: list[Digest]) -> list[str]:
    """Return human-readable problems; an empty list means the digest is valid. `previous` is newest first."""
    errors: list[str] = []
    raw_urls = {normalize_url(i.url) for i in raw.items}
    allowlist = sources.training_allowlist
    items = digest.categories.all_items()

    if sources.sources and len(raw.failures) > len(sources.sources) / 2:
        errors.append(f"most sources failed ({len(raw.failures)} of {len(sources.sources)}): "
                      "check network access before trusting this digest")
    if len(items) > MAX_TOTAL:
        errors.append(f"{len(items)} items: more than {MAX_TOTAL} in total")

    seen_ids: set[str] = set()
    for item in items:
        if item.id in seen_ids:
            errors.append(f"duplicate id {item.id!r}")
        seen_ids.add(item.id)

    recent_items = {normalize_url(i.url): d.week for d in reversed(previous[:ITEM_REPEAT_WINDOW])
                    for i in d.categories.all_items()}
    seen_urls: dict[str, str] = {}
    for key in CATEGORY_LABELS:
        category = getattr(digest.categories, key)
        if len(category) > MAX_PER_CATEGORY:
            errors.append(f"{key}: {len(category)} items, more than {MAX_PER_CATEGORY}")
        if category and sum(i.top_pick for i in category) != 1:
            errors.append(f"{key}: needs exactly one top pick")
        for item in category:
            url = normalize_url(item.url)
            if url in seen_urls:
                errors.append(f"{item.id}: URL appears twice in this digest (also {seen_urls[url]}): {item.url}")
            seen_urls.setdefault(url, item.id)
            if url not in raw_urls and not (key == "learning" and domain_matches(item.url, allowlist)):
                errors.append(f"{item.id}: URL is not from the collected items: {item.url}")
            if url in recent_items:
                errors.append(f"{item.id}: already in {recent_items[url]}: {item.url}")

    errors += _check_next_step(digest, raw_urls, allowlist, path, previous, seen_ids)
    return errors


def _check_next_step(digest: Digest, raw_urls: set[str], allowlist: list[str], path: PathConfig,
                     previous: list[Digest], item_ids: set[str]) -> list[str]:
    step = digest.next_step
    if step is None:
        return ["next step is missing"] if digest.status == "ok" else []

    errors = []
    stage = path.stages[path.current_stage - 1]
    if step.stage != path.current_stage:
        errors.append(f"next step is for stage {step.stage}, but the current stage is {path.current_stage}")
    elif step.stage_name != stage.name:
        errors.append(f"next step stage name {step.stage_name!r} should be {stage.name!r}")

    url = normalize_url(step.url)
    path_urls = {normalize_url(r.url) for s in path.stages for r in s.resources}
    if url not in raw_urls and url not in path_urls and not domain_matches(step.url, allowlist):
        errors.append(f"next step URL is not from the collected items, the allowlist or path.yaml: {step.url}")
    used = {normalize_url(d.next_step.url) for d in previous[:STEP_REPEAT_WINDOW] if d.next_step}
    if url in used:
        errors.append(f"next step was already used in the last {STEP_REPEAT_WINDOW} digests: {step.url}")
    if step.item_id is not None and step.item_id not in item_ids:
        errors.append(f"next step item_id {step.item_id!r} is not an item in this digest")
    return errors


def load_previous(digests_dir: Path, before_week: str, n: int) -> list[Digest]:
    """The newest `n` digests from weeks before `before_week`, newest first.
    Files not named like a week are ignored; unreadable ones are skipped with a warning, so one bad
    old file can't block later runs."""
    files = sorted((f for f in Path(digests_dir).glob("*.json") if WEEK_FILE.match(f.stem) and f.stem < before_week),
                   reverse=True)
    digests = []
    for f in files[:n]:
        try:
            digests.append(Digest.model_validate_json(f.read_text(encoding="utf-8")))
        except ValueError as exc:
            print(f"warning: skipping unreadable previous digest {f.name}: {exc.__class__.__name__}", file=sys.stderr)
    return digests


def validate_file(digest_file: Path, root: Path = Path(".")) -> list[str]:
    """Validate one digest file against the repo at `root`; returns errors (empty means valid)."""
    digest_file = Path(digest_file)
    if not digest_file.exists():
        return [f"digest file not found: {digest_file}"]
    try:
        digest = Digest.model_validate_json(digest_file.read_text(encoding="utf-8"))
    except ValueError as exc:
        return [f"digest does not match the schema:\n{exc}"]
    if digest.week != digest_file.stem:
        return [f"digest week {digest.week!r} does not match the file name {digest_file.name!r}"]

    raw_file = Path(root) / "data" / "raw" / f"{digest.week}.json"
    if not raw_file.exists():
        return [f"raw file not found: {raw_file}"]
    raw = RawBatch.model_validate_json(raw_file.read_text(encoding="utf-8"))
    if raw.week != digest.week:
        return [f"raw file week {raw.week!r} does not match digest week {digest.week!r}"]

    previous = load_previous(digest_file.parent, digest.week, STEP_REPEAT_WINDOW)
    sources = load_sources(Path(root) / "sources.yaml")
    path = load_path(Path(root) / "path.yaml")
    return validate_digest(digest, raw, sources, path, previous)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="noisegate.validate")
    parser.add_argument("digest", type=Path)
    args = parser.parse_args(argv)

    errors = validate_file(args.digest)
    for error in errors:
        print(error)
    if errors:
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
