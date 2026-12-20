from datetime import UTC, date, datetime
from pathlib import Path

from noisegate.models import Categories, Digest, Item, NextStep, PathConfig, Resource, Stage
from noisegate.render import render_site

NOW = datetime(2026, 12, 20, 18, 0, tzinfo=UTC)
PATH = PathConfig(current_stage=1, stages=[
    Stage(number=n, name=f"Stage name {n}", goal="G", done_when=["D"],
          resources=[Resource(title="R", url=f"https://example.com/r{n}", type="tutorial")]) for n in range(1, 7)
])


def item(id: str, title: str = "An item", top_pick: bool = False, **kw) -> Item:
    fields = dict(id=id, title=title, url=f"https://example.com/{id}", source="Example Source",
                  source_tier="official", published=date(2026, 12, 18), type="article", level="beginner",
                  summary="A summary.", why_it_matters="It matters.", top_pick=top_pick)
    fields.update(kw)
    return Item(**fields)


def digest(week: str = "2026-W51", status: str = "ok", **cats) -> Digest:
    return Digest(week=week, generated_at=NOW, status=status,
                  next_step=NextStep(stage=1, stage_name="Stage name 1", text="Do the first lesson.",
                                     url="https://example.com/r1"),
                  categories=Categories(**cats))


def render(tmp_path: Path, digests: list[Digest], failed: int = 0) -> str:
    render_site(digests, PATH, failed, tmp_path)
    return (tmp_path / "index.html").read_text(encoding="utf-8")


def test_index_shows_latest_week_and_next_step(tmp_path):
    html = render(tmp_path, [digest("2026-W51"), digest("2026-W50")])
    assert "Week 51, 2026" in html
    assert "Stage 1 of 6" in html and "Stage name 1" in html
    assert "Do the first lesson." in html


def test_week_page_written_for_each_digest(tmp_path):
    render(tmp_path, [digest("2026-W51"), digest("2026-W50")])
    assert (tmp_path / "weeks" / "2026-W51.html").exists()
    assert (tmp_path / "weeks" / "2026-W50.html").exists()
    assert (tmp_path / "style.css").exists()


def test_archive_links_every_week(tmp_path):
    html = render(tmp_path, [digest("2026-W51"), digest("2026-W50")])
    assert "weeks/2026-W50.html" in html


def test_top_pick_rendered_first_with_star(tmp_path):
    html = render(tmp_path, [digest(building=[item("building-1", "Second"), item("building-2", "First", top_pick=True)])])
    assert html.index("First") < html.index("Second")
    assert "★" in html


def test_cost_shown_for_certification(tmp_path):
    html = render(tmp_path, [digest(learning=[item("learning-1", type="certification", cost="Exam ~$100", top_pick=True)])])
    assert "Exam ~$100" in html


def test_site_renders_empty_categories_message(tmp_path):
    html = render(tmp_path, [digest()])
    assert html.count("Nothing worth your time here this week") == 4


def test_failed_digest_shows_banner(tmp_path):
    assert "This week's run failed" in render(tmp_path, [digest(status="failed")])


def test_failed_sources_footer(tmp_path):
    assert "3 sources failed this week" in render(tmp_path, [digest()], failed=3)
    assert "sources failed" not in render(tmp_path, [digest()], failed=0)


def test_feed_html_is_escaped(tmp_path):
    html = render(tmp_path, [digest(frontier=[item("frontier-1", "<script>alert(1)</script>", top_pick=True)])])
    assert "<script>alert" not in html
    assert "&lt;script&gt;" in html


# --- Sources page -------------------------------------------------------------

from noisegate.health import SourceStats  # noqa: E402


def stat(name: str, flags: tuple[str, ...] = (), collected: int = 3) -> SourceStats:
    return SourceStats(name=name, category="frontier", tier="official", collected=collected, picked=1,
                       failed_weeks=0, newest=date(2026, 12, 18), flags=flags)


def sources_page(tmp_path: Path, health: list[SourceStats], weeks: int) -> str:
    render_site([digest()], PATH, 0, tmp_path, health=health, health_weeks=weeks)
    return (tmp_path / "sources.html").read_text(encoding="utf-8")


def test_sources_page_lists_sources_and_flags(tmp_path):
    html = sources_page(tmp_path, [stat("Quiet Blog", ("Quiet",), collected=0), stat("Busy Blog")], weeks=5)
    assert "Quiet Blog" in html and "Busy Blog" in html and "Quiet" in html
    assert "Last 5 weeks" in html
    assert 'class="flagged"' in html
    assert "Flags appear once" not in html


def test_sources_page_says_flags_need_4_weeks(tmp_path):
    html = sources_page(tmp_path, [stat("Busy Blog")], weeks=1)
    assert "Flags appear once there are 4 weeks of data" in html


def test_every_page_links_to_sources(tmp_path):
    render_site([digest()], PATH, 0, tmp_path)
    assert 'href="sources.html"' in (tmp_path / "index.html").read_text(encoding="utf-8")
    assert 'href="../sources.html"' in (tmp_path / "weeks" / "2026-W51.html").read_text(encoding="utf-8")
    assert (tmp_path / "sources.html").exists()


def test_source_names_escaped_on_sources_page(tmp_path):
    html = sources_page(tmp_path, [stat("<script>x</script>")], weeks=4)
    assert "<script>x</script>" not in html and "&lt;script&gt;" in html


def test_render_main_skips_stray_and_corrupt_data_files(tmp_path, monkeypatch):
    import shutil as _shutil

    from noisegate.render import main as render_main

    repo = Path(__file__).resolve().parents[1]
    for name in ("sources.yaml", "path.yaml"):
        _shutil.copy(repo / name, tmp_path / name)
    (tmp_path / "data/raw").mkdir(parents=True)
    (tmp_path / "data/digests").mkdir(parents=True)
    (tmp_path / "data/digests/2026-W51.json").write_text(digest().model_dump_json(), encoding="utf-8")
    (tmp_path / "data/digests/notes.json").write_text("{}", encoding="utf-8")
    (tmp_path / "data/raw/2026-W51.json").write_text("{corrupt", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert render_main(["--out", "_site"]) == 0
    assert "Week 51, 2026" in (tmp_path / "_site/index.html").read_text(encoding="utf-8")
    assert (tmp_path / "_site/sources.html").exists()


def test_sources_page_links_home_when_a_digest_exists(tmp_path):
    assert 'href="index.html"' in sources_page(tmp_path, [stat("Busy Blog")], weeks=1)


def test_sources_page_without_digests_has_no_broken_home_link(tmp_path):
    render_site([], PATH, 0, tmp_path, health=[stat("Busy Blog")], health_weeks=1)
    html = (tmp_path / "sources.html").read_text(encoding="utf-8")
    assert "NOISEGATE" in html and 'href="index.html"' not in html
