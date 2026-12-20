"""Per-source health over recent weeks, from the saved raw batches and digests.

Usage: python -m noisegate.health   (prints a Markdown table for the repo in the current directory)
"""

import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from noisegate.config import load_sources
from noisegate.models import Digest, RawBatch, SourcesConfig

WEEK_FILE = re.compile(r"^\d{4}-W\d{2}$")
WINDOW = 8  # weeks of history the Sources page and the monthly review look at
MIN_WEEKS_FOR_FLAGS = 4
FAILING_LOOKBACK = 4
NEVER_PICKED_MIN = 10


@dataclass(frozen=True)
class SourceStats:
    name: str
    category: str
    tier: str
    collected: int
    picked: int
    failed_weeks: int
    newest: date | None
    flags: tuple[str, ...]


def weeks_covered(raws: list[RawBatch]) -> int:
    """How many weeks of data the health stats cover."""
    return min(len(raws), WINDOW)


def source_health(sources: SourcesConfig, raws: list[RawBatch], digests: list[Digest],
                  window: int = WINDOW) -> list[SourceStats]:
    """One entry per source in sources.yaml order, over the `window` most recent raw weeks."""
    recent = sorted(raws, key=lambda r: r.week, reverse=True)[:window]
    weeks = {r.week for r in recent}
    last_failing = recent[:FAILING_LOOKBACK]
    picks = [i.source for d in digests if d.week in weeks for i in d.categories.all_items()]

    stats = []
    for source in sources.sources:
        items = [i for r in recent for i in r.items if i.source == source.name]
        failed = sum(any(f.source == source.name for f in r.failures) for r in recent)
        recent_failed = sum(any(f.source == source.name for f in r.failures) for r in last_failing)
        picked = picks.count(source.name)
        # Quiet means nothing new at all, so count what the feed had before the collect limits dropped any.
        found = sum(r.found.get(source.name, 0) if r.found is not None
                    else sum(i.source == source.name for i in r.items) for r in recent)
        flags = []
        if len(recent) >= MIN_WEEKS_FOR_FLAGS:
            if recent_failed >= 2:
                flags.append("Failing")
            if not found:
                flags.append("Quiet")
            if len(items) >= NEVER_PICKED_MIN and picked == 0:
                flags.append("Never picked")
        stats.append(SourceStats(
            name=source.name, category=source.category, tier=source.tier,
            collected=len(items), picked=picked, failed_weeks=failed,
            newest=max((i.published.date() for i in items), default=None), flags=tuple(flags),
        ))
    return stats


def _load(directory: Path, model):
    loaded = []
    for f in sorted(directory.glob("*.json")):
        if not WEEK_FILE.match(f.stem):
            continue
        try:
            loaded.append(model.model_validate_json(f.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            print(f"warning: skipping {f.name}: {exc}", file=sys.stderr)
    return loaded


def load_history(root: Path) -> tuple[list[RawBatch], list[Digest]]:
    """All readable week files under root/data/raw and root/data/digests."""
    root = Path(root)
    return _load(root / "data" / "raw", RawBatch), _load(root / "data" / "digests", Digest)


def to_markdown(stats: list[SourceStats], weeks: int) -> str:
    lines = [f"Last {weeks} week(s) of data.", "",
             "| Source | Category | Tier | Collected | Picked | Failed weeks | Newest | Flags |",
             "|---|---|---|---|---|---|---|---|"]
    for s in stats:
        newest = s.newest.isoformat() if s.newest else "—"
        lines.append(f"| {s.name} | {s.category} | {s.tier} | {s.collected} | {s.picked} | {s.failed_weeks} "
                     f"| {newest} | {', '.join(s.flags)} |")
    return "\n".join(lines)


def main() -> int:
    raws, digests = load_history(Path("."))
    stats = source_health(load_sources(Path("sources.yaml")), raws, digests)
    print(to_markdown(stats, weeks_covered(raws)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
