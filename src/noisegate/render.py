"""Render the static dashboard from the digest files.

Usage: python -m noisegate.render [--out _site]
"""

import argparse
import shutil
import sys
from pathlib import Path

from jinja2 import Environment, PackageLoader

from noisegate.config import load_path, load_sources
from noisegate.health import SourceStats, load_history, source_health
from noisegate.models import CATEGORY_LABELS, Digest, Item, PathConfig, RawBatch

TEMPLATES = Path(__file__).parent / "templates"


def week_label(week: str) -> str:
    """'2026-W51' -> 'Week 51, 2026'."""
    year, number = week.split("-W")
    return f"Week {int(number)}, {year}"


def ordered(items: list[Item]) -> list[Item]:
    """Top pick first, then digest order."""
    return sorted(items, key=lambda i: not i.top_pick)


def _env() -> Environment:
    env = Environment(loader=PackageLoader("noisegate", "templates"), autoescape=True)
    env.filters["week_label"] = week_label
    env.filters["ordered"] = ordered
    return env


def render_site(digests: list[Digest], path: PathConfig, failed_sources: int, out_dir: Path,
                health: list[SourceStats] | None = None, health_weeks: int = 0) -> None:
    """Write index.html (latest digest), weeks/<week>.html for each digest, sources.html and style.css.

    `digests` is newest first; `health_weeks` is how many weeks of data `health` covers.
    """
    out_dir = Path(out_dir)
    (out_dir / "weeks").mkdir(parents=True, exist_ok=True)
    template = _env().get_template("week.html.j2")
    weeks = [d.week for d in digests]
    common = dict(categories=CATEGORY_LABELS, path=path, weeks=weeks)

    for n, digest in enumerate(digests):
        page = template.render(digest=digest, root="../", failed_sources=failed_sources if n == 0 else 0, **common)
        (out_dir / "weeks" / f"{digest.week}.html").write_text(page, encoding="utf-8")
    if digests:
        index = template.render(digest=digests[0], root="", failed_sources=failed_sources, **common)
        (out_dir / "index.html").write_text(index, encoding="utf-8")
    sources = _env().get_template("sources.html.j2").render(health=health or [], weeks=health_weeks,
                                                           categories=CATEGORY_LABELS)
    (out_dir / "sources.html").write_text(sources, encoding="utf-8")
    shutil.copyfile(TEMPLATES / "style.css", out_dir / "style.css")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="noisegate.render")
    parser.add_argument("--out", type=Path, default=Path("_site"))
    args = parser.parse_args(argv)

    files = sorted(Path("data/digests").glob("*.json"), reverse=True)
    digests = [Digest.model_validate_json(f.read_text(encoding="utf-8")) for f in files]
    failed = 0
    if digests:
        raw_file = Path(f"data/raw/{digests[0].week}.json")
        if raw_file.exists():
            failed = len(RawBatch.model_validate_json(raw_file.read_text(encoding="utf-8")).failures)
    raws, _ = load_history(Path("."))
    health = source_health(load_sources(Path("sources.yaml")), raws, digests)
    render_site(digests, load_path(Path("path.yaml")), failed, args.out, health=health, health_weeks=min(len(raws), 8))
    print(f"rendered {len(digests)} week(s) to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
