"""Collect this week's items from every approved source.

Usage: python -m noisegate.collect [--sources sources.yaml] [--out data/raw] [--check]
"""

import argparse
import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from noisegate.config import load_sources
from noisegate.fetch import fetch_source
from noisegate.models import RawBatch, RawItem, Source, SourceFailure, SourcesConfig
from noisegate.urls import domain_matches, iso_week, normalize_url

WINDOW = timedelta(days=7)
TOTAL_CAP = 150
USER_AGENT = "Noisegate/1.0 (personal feed reader)"


def collect(config: SourcesConfig, now: datetime, fetcher: Callable[[Source], list[RawItem]]) -> RawBatch:
    items: list[RawItem] = []
    failures: list[SourceFailure] = []
    seen: set[str] = set()
    found: dict[str, int] = {}

    for source in config.sources:
        try:
            fetched = fetcher(source)
        except Exception as exc:  # one broken feed must never stop the run
            failures.append(SourceFailure(source=source.name, error=str(exc)))
            continue
        recent = sorted((i for i in fetched if now - i.published <= WINDOW), key=lambda i: i.published, reverse=True)
        found[source.name] = len(recent)
        for item in recent[: source.max_items]:
            key = normalize_url(item.url)
            if domain_matches(item.url, config.paywalled_domains) or key in seen:
                continue
            seen.add(key)
            items.append(item)

    items.sort(key=lambda i: i.published, reverse=True)
    return RawBatch(week=iso_week(now), collected_at=now, items=items[:TOTAL_CAP], failures=failures,
                    found=found)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="noisegate.collect")
    parser.add_argument("--sources", type=Path, default=Path("sources.yaml"))
    parser.add_argument("--out", type=Path, default=Path("data/raw"))
    parser.add_argument("--check", action="store_true", help="report per-source status, write nothing")
    args = parser.parse_args(argv)

    config = load_sources(args.sources)
    with httpx.Client(headers={"User-Agent": USER_AGENT}) as client:
        if args.check:
            for source in config.sources:
                try:
                    print(f"OK    {len(fetch_source(source, client)):3d}  {source.name}")
                except Exception as exc:
                    print(f"FAIL       {source.name}: {exc}")
            return 0
        batch = collect(config, datetime.now(UTC), lambda s: fetch_source(s, client))

    args.out.mkdir(parents=True, exist_ok=True)
    out_file = args.out / f"{batch.week}.json"
    out_file.write_text(batch.model_dump_json(indent=2), encoding="utf-8")
    print(f"{out_file} ({len(batch.items)} items, {len(batch.failures)} failed sources)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
