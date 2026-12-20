from datetime import UTC, date, datetime
from pathlib import Path

from noisegate.health import WINDOW, load_history, source_health, to_markdown, weeks_covered
from noisegate.models import (Categories, Digest, Item, NextStep, RawBatch, RawItem, Source, SourceFailure,
                              SourcesConfig)

WEEKS = [f"2026-W{n}" for n in range(42, 52)]  # 2026-W42 .. 2026-W51, oldest first
CONFIG = SourcesConfig(sources=[
    Source(name="Alpha", url="https://alpha.example/feed", category="frontier", tier="official"),
    Source(name="Beta", url="https://beta.example/feed", category="quality", tier="community"),
])


def raw_item(source: str, n: int, day: int = 15) -> RawItem:
    return RawItem(title=f"{source} {n}", url=f"https://{source.lower()}.example/{n}-{day}", source=source,
                   tier="official", category_hint="frontier", published=datetime(2026, 12, day, tzinfo=UTC))


def batch(week: str, items: list[RawItem] = (), failed: tuple[str, ...] = (),
          found: dict[str, int] | None = None) -> RawBatch:
    return RawBatch(week=week, collected_at=datetime(2026, 12, 20, tzinfo=UTC), items=list(items),
                    failures=[SourceFailure(source=s, error="boom") for s in failed], found=found)


def picked(source: str, n: int) -> Item:
    return Item(id=f"frontier-{n}", title="t", url=f"https://{source.lower()}.example/{n}", source=source,
                source_tier="official", published=date(2026, 12, 15), type="article", level="beginner",
                summary="s", why_it_matters="w", top_pick=n == 1)


def digest(week: str, items: list[Item] = ()) -> Digest:
    return Digest(week=week, generated_at=datetime(2026, 12, 20, tzinfo=UTC), status="ok",
                  next_step=NextStep(stage=1, stage_name="S", text="Do it.", url="https://x.example/r"),
                  categories=Categories(frontier=list(items)))


def stats_for(name, stats):
    return next(s for s in stats if s.name == name)


def test_counts_collected_picked_failed_and_newest():
    raws = [batch("2026-W50", [raw_item("Alpha", 1, 8)]),
            batch("2026-W51", [raw_item("Alpha", 2, 15), raw_item("Alpha", 3, 17)], failed=()),
            batch("2026-W49", failed=("Alpha",))]
    a = stats_for("Alpha", source_health(CONFIG, raws, [digest("2026-W51", [picked("Alpha", 1)])]))
    assert (a.collected, a.picked, a.failed_weeks, a.newest) == (3, 1, 1, date(2026, 12, 17))
    assert (a.category, a.tier) == ("frontier", "official")


def test_window_uses_8_most_recent_weeks():
    raws = [batch(w) for w in WEEKS[1:]] + [batch(WEEKS[0], [raw_item("Alpha", 1)])]
    assert stats_for("Alpha", source_health(CONFIG, raws, [])).collected == 0


def test_no_flags_with_fewer_than_4_weeks():
    raws = [batch(w, failed=("Alpha",)) for w in WEEKS[-3:]]
    assert stats_for("Alpha", source_health(CONFIG, raws, [])).flags == ()


def test_failing_flag():
    items = [raw_item("Alpha", 1)]

    def weeks(failed_in: set[str], names=("2026-W47", "2026-W48", "2026-W49", "2026-W50", "2026-W51")):
        return [batch(w, items, ("Alpha",) if w in failed_in else ()) for w in names]

    def flags(raws):
        return stats_for("Alpha", source_health(CONFIG, raws, [])).flags

    assert "Failing" in flags(weeks({"2026-W49", "2026-W51"}))      # 2 of the last 4
    assert "Failing" not in flags(weeks({"2026-W51"}))              # 1 of the last 4
    assert "Failing" not in flags(weeks({"2026-W47", "2026-W51"}))  # W47 is outside the last 4


def test_quiet_flag():
    raws = [batch(w, [raw_item("Alpha", i)]) for i, w in enumerate(WEEKS[-4:])]
    assert stats_for("Beta", source_health(CONFIG, raws, [])).flags == ("Quiet",)


def test_not_quiet_when_new_items_were_dropped_by_limits():
    raws = [batch(w, [raw_item("Alpha", i)], found={"Alpha": 1, "Beta": 3}) for i, w in enumerate(WEEKS[-4:])]
    assert stats_for("Beta", source_health(CONFIG, raws, [])).flags == ()


def test_quiet_when_nothing_new_was_found():
    raws = [batch(w, [raw_item("Alpha", i)], found={"Alpha": 1, "Beta": 0}) for i, w in enumerate(WEEKS[-4:])]
    assert stats_for("Beta", source_health(CONFIG, raws, [])).flags == ("Quiet",)


def test_weeks_covered_is_capped_at_window():
    assert WINDOW == 8
    assert weeks_covered([batch(w) for w in WEEKS[:3]]) == 3
    assert weeks_covered([batch(w) for w in WEEKS]) == 8


def test_never_picked_flag():
    ten = [batch(w, [raw_item("Alpha", i * 10 + k) for k in range(5)]) for i, w in enumerate(WEEKS[-2:])]
    nine = [batch(w, [raw_item("Alpha", i * 10 + k) for k in range(5 - i)]) for i, w in enumerate(WEEKS[-2:])]
    pad = [batch(w) for w in WEEKS[-4:-2]]
    assert "Never picked" in stats_for("Alpha", source_health(CONFIG, pad + ten, [])).flags
    assert "Never picked" not in stats_for("Alpha", source_health(CONFIG, pad + nine, [])).flags


def test_unknown_sources_ignored():
    raws = [batch("2026-W51", [raw_item("Gone", 1)], failed=("Gone",))]
    stats = source_health(CONFIG, raws, [digest("2026-W51", [picked("Gone", 1)])])
    assert [s.name for s in stats] == ["Alpha", "Beta"]
    assert all(s.collected == s.picked == s.failed_weeks == 0 for s in stats)


def test_raw_week_without_digest():
    raws = [batch("2026-W50", [raw_item("Alpha", 1)]), batch("2026-W51", [raw_item("Alpha", 2)])]
    a = stats_for("Alpha", source_health(CONFIG, raws, [digest("2026-W51", [picked("Alpha", 2)])]))
    assert (a.collected, a.picked) == (2, 1)


def test_picks_outside_window_ignored():
    raws = [batch(w) for w in WEEKS[-8:]]
    a = stats_for("Alpha", source_health(CONFIG, raws, [digest(WEEKS[0], [picked("Alpha", 1)])]))
    assert a.picked == 0


def test_load_history_skips_stray_and_corrupt_files(tmp_path: Path, capsys):
    raw_dir, dig_dir = tmp_path / "data/raw", tmp_path / "data/digests"
    raw_dir.mkdir(parents=True), dig_dir.mkdir(parents=True)
    (raw_dir / "2026-W51.json").write_text(batch("2026-W51").model_dump_json(), encoding="utf-8")
    (raw_dir / "2026-W50.json").write_text("{not json", encoding="utf-8")
    (raw_dir / "notes.json").write_text("{}", encoding="utf-8")
    (dig_dir / "2026-W51.json").write_text(digest("2026-W51").model_dump_json(), encoding="utf-8")
    raws, digests = load_history(tmp_path)
    assert [r.week for r in raws] == ["2026-W51"] and [d.week for d in digests] == ["2026-W51"]
    assert "2026-W50.json" in capsys.readouterr().err


def test_markdown_table_lists_every_source_with_flags():
    raws = [batch(w, [raw_item("Alpha", i)]) for i, w in enumerate(WEEKS[-4:])]
    md = to_markdown(source_health(CONFIG, raws, []), weeks=4)
    lines = md.splitlines()
    assert lines[0] == "Last 4 week(s) of data."
    assert "| Source | Category | Tier | Collected | Picked | Failed weeks | Newest | Flags |" in md
    assert "| Alpha | frontier | official | 4 | 0 | 0 | 2026-12-15 |  |" in md
    assert "| Beta | quality | community | 0 | 0 | 0 | — | Quiet |" in md
