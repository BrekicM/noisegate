"""Live-check the sources a review branch adds or changes, compared with where the branch left a base ref.

Usage: python -m noisegate.review_check <base_ref>     (for example origin/main)
Prints each one's newest item date. Exit 1 if any fails to fetch, returns nothing,
or has posted nothing for over a year.
"""

import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import yaml

from noisegate.collect import USER_AGENT
from noisegate.config import load_sources
from noisegate.fetch import FetchError, fetch_source
from noisegate.models import RawItem, Source, SourcesConfig


def changed_sources(old: SourcesConfig, new: SourcesConfig) -> list[Source]:
    """Sources in `new` whose (url, kind) isn't in `old`. Renames and removals need no fetch."""
    known = {(s.url, s.kind) for s in old.sources}
    return [s for s in new.sources if (s.url, s.kind) not in known]


STALE_AFTER = timedelta(days=365)


@dataclass
class CheckResult:
    source: Source
    newest: datetime | None
    problem: str | None


def check(sources: list[Source], fetcher: Callable[[Source], list[RawItem]], now: datetime) -> list[CheckResult]:
    """One result per source: its newest item's date, and a problem if it errors,
    returns nothing, or has posted nothing for over a year."""
    results = []
    for source in sources:
        try:
            items = fetcher(source)
        except FetchError as exc:
            results.append(CheckResult(source, None, str(exc)))
            continue
        if not items:
            results.append(CheckResult(source, None, "returned no items"))
            continue
        newest = max(i.published for i in items)
        problem = None
        if now - newest > STALE_AFTER:
            problem = f"newest item is from {newest:%Y-%m-%d}, over a year old"
        results.append(CheckResult(source, newest, problem))
    return results


def format_line(result: CheckResult) -> str:
    if result.problem:
        return f"FAIL  {result.source.name}: {result.problem}  {result.source.url}"
    return f"OK    {result.source.name}  (newest {result.newest:%Y-%m-%d})  {result.source.url}"


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True, encoding="utf-8").stdout


def base_config(base_ref: str) -> SourcesConfig:
    """sources.yaml as it was where this branch left `base_ref`, so later changes on `base_ref` aren't
    mistaken for the branch's own."""
    start = _git("merge-base", base_ref, "HEAD").strip()
    return SourcesConfig.model_validate(yaml.safe_load(_git("show", f"{start}:sources.yaml")))


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: python -m noisegate.review_check <base_ref>", file=sys.stderr)
        return 2
    changed = changed_sources(base_config(argv[0]), load_sources(Path("sources.yaml")))
    if not changed:
        print("no new or changed sources")
        return 0
    with httpx.Client(headers={"User-Agent": USER_AGENT}) as client:
        results = check(changed, lambda s: fetch_source(s, client), datetime.now(UTC))
    for result in results:
        print(format_line(result))
    return 1 if any(r.problem for r in results) else 0

if __name__ == "__main__":
    sys.exit(main())
