"""Live-check the sources a review branch adds or changes, compared with a base ref.

Usage: python -m noisegate.review_check <base_ref>     (for example origin/main)
Exit 1 if any new or changed source fails to fetch or returns nothing.
"""

import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import httpx
import yaml

from noisegate.collect import USER_AGENT
from noisegate.config import load_sources
from noisegate.fetch import FetchError, fetch_source
from noisegate.models import Source, SourcesConfig


def changed_sources(old: SourcesConfig, new: SourcesConfig) -> list[Source]:
    """Sources in `new` whose (url, kind) isn't in `old`. Renames and removals need no fetch."""
    known = {(s.url, s.kind) for s in old.sources}
    return [s for s in new.sources if (s.url, s.kind) not in known]


def check(sources: list[Source], fetcher: Callable[[Source], list]) -> list[str]:
    """One failure line per source that errors or returns no items."""
    failures = []
    for source in sources:
        try:
            items = fetcher(source)
        except FetchError as exc:
            failures.append(f"{source.name}: {exc}")
            continue
        if not items:
            failures.append(f"{source.name}: returned no items")
    return failures


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: python -m noisegate.review_check <base_ref>", file=sys.stderr)
        return 2
    old_text = subprocess.run(["git", "show", f"{argv[0]}:sources.yaml"], capture_output=True, text=True,
                              check=True, encoding="utf-8").stdout
    old = SourcesConfig.model_validate(yaml.safe_load(old_text))
    changed = changed_sources(old, load_sources(Path("sources.yaml")))
    if not changed:
        print("no new or changed sources")
        return 0
    with httpx.Client(headers={"User-Agent": USER_AGENT}) as client:
        failures = check(changed, lambda s: fetch_source(s, client))
    for source in changed:
        failed = next((f for f in failures if f.startswith(f"{source.name}: ")), None)
        print(f"FAIL  {failed}" if failed else f"OK    {source.name}  {source.url}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
