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
