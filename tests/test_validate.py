from datetime import UTC, date, datetime

from noisegate.models import (Categories, Digest, Item, NextStep, PathConfig, RawBatch, RawItem, Resource,
                              SourcesConfig, Stage)
from noisegate.validate import load_previous, validate_digest

NOW = datetime(2026, 12, 20, 18, 0, tzinfo=UTC)
SOURCES = SourcesConfig(sources=[], paywalled_domains=[], training_allowlist=["learn.example.com"])
PATH = PathConfig(current_stage=1, stages=[
    Stage(number=1, name="Foundations", goal="G", done_when=["D"],
          resources=[Resource(title="R", url="https://course.example.com/r1", type="course", cost="Free")]),
])


def raw(*urls: str) -> RawBatch:
    return RawBatch(week="2026-W51", collected_at=NOW, items=[
        RawItem(title=u, url=u, source="S", tier="official", category_hint="building", published=NOW) for u in urls
    ])


def item(id: str, url: str, top_pick: bool = False, **kw) -> Item:
    fields = dict(id=id, title="T", url=url, source="S", source_tier="official", published=date(2026, 12, 19),
                  type="article", level="beginner", summary="S.", why_it_matters="W.", top_pick=top_pick)
    fields.update(kw)
    return Item(**fields)


def step(url: str = "https://course.example.com/r1", **kw) -> NextStep:
    fields = dict(stage=1, stage_name="Foundations", text="Do lesson 1.", url=url)
    fields.update(kw)
    return NextStep(**fields)


def digest(week: str = "2026-W51", next_step: NextStep | None = None, status: str = "ok", **categories) -> Digest:
    return Digest(week=week, generated_at=NOW, status=status,
                  next_step=next_step if next_step is not None else step(), categories=Categories(**categories))


RAW = raw("https://a.example.com/1", "https://a.example.com/2")
GOOD = digest(building=[item("building-1", "https://a.example.com/1", top_pick=True),
                        item("building-2", "https://a.example.com/2")])


def errors_for(d: Digest, previous: list[Digest] = (), raw_batch: RawBatch = RAW) -> list[str]:
    return validate_digest(d, raw_batch, SOURCES, PATH, list(previous))


def test_valid_digest_returns_no_errors():
    assert errors_for(GOOD) == []


def test_rejects_more_than_8_in_a_category():
    urls = [f"https://a.example.com/{n}" for n in range(9)]
    d = digest(building=[item(f"building-{n}", u, top_pick=n == 0) for n, u in enumerate(urls)])
    assert any("more than 8" in e for e in errors_for(d, raw_batch=raw(*urls)))


def test_rejects_more_than_25_in_total():
    urls = [f"https://a.example.com/{n}" for n in range(28)]
    cats = {}
    for c, key in enumerate(("frontier", "building", "quality", "learning")):
        cats[key] = [item(f"{key}-{n}", urls[c * 7 + n], top_pick=n == 0) for n in range(7)]
    assert any("more than 25" in e for e in errors_for(digest(**cats), raw_batch=raw(*urls)))


def test_rejects_duplicate_ids():
    d = digest(building=[item("x", "https://a.example.com/1", top_pick=True), item("x", "https://a.example.com/2")])
    assert any("duplicate id" in e for e in errors_for(d))


def test_rejects_category_without_top_pick():
    d = digest(building=[item("building-1", "https://a.example.com/1")])
    assert any("top pick" in e for e in errors_for(d))


def test_rejects_category_with_two_top_picks():
    d = digest(building=[item("building-1", "https://a.example.com/1", top_pick=True),
                         item("building-2", "https://a.example.com/2", top_pick=True)])
    assert any("top pick" in e for e in errors_for(d))


def test_rejects_url_not_in_raw_items():
    d = digest(building=[item("building-1", "https://invented.example.com/x", top_pick=True)])
    assert any("not from the collected items" in e for e in errors_for(d))


def test_url_match_ignores_tracking_params_and_trailing_slash():
    d = digest(building=[item("building-1", "https://a.example.com/1/?utm_source=x", top_pick=True)])
    assert errors_for(d) == []


def test_learning_item_from_allowlist_domain_is_accepted():
    d = digest(learning=[item("learning-1", "https://learn.example.com/new-course", top_pick=True,
                              type="course", cost="Free")])
    assert errors_for(d) == []


def test_frontier_item_from_allowlist_domain_not_in_raw_is_rejected():
    d = digest(frontier=[item("frontier-1", "https://learn.example.com/new-course", top_pick=True)])
    assert any("not from the collected items" in e for e in errors_for(d))


def test_rejects_item_repeated_from_previous_4_digests():
    old = digest(week="2026-W48", building=[item("building-1", "https://a.example.com/1", top_pick=True)])
    assert any("already in 2026-W48" in e for e in errors_for(GOOD, previous=[old]))


def test_allows_item_last_seen_5_digests_ago():
    other_step = step(url="https://learn.example.com/other")
    old = [digest(week=f"2026-W{50 - n}", next_step=other_step) for n in range(4)]
    old.append(digest(week="2026-W46", next_step=other_step,
                      building=[item("building-1", "https://a.example.com/1", top_pick=True)]))
    assert errors_for(GOOD, previous=old) == []


def test_rejects_ok_digest_without_next_step():
    d = GOOD.model_copy(update={"next_step": None})
    assert any("next step is missing" in e for e in errors_for(d))


def test_rejects_next_step_for_wrong_stage():
    d = digest(next_step=step(stage=2, stage_name="Other"))
    assert any("current stage" in e for e in errors_for(d))


def test_rejects_next_step_with_wrong_stage_name():
    d = digest(next_step=step(stage_name="Wrong name"))
    assert any("stage name" in e for e in errors_for(d))


def test_rejects_next_step_url_from_nowhere():
    d = digest(next_step=step(url="https://invented.example.com/step"))
    assert any("next step URL" in e for e in errors_for(d))


def test_next_step_may_use_raw_item_or_allowlist():
    assert errors_for(digest(next_step=step(url="https://a.example.com/2"))) == []
    assert errors_for(digest(next_step=step(url="https://learn.example.com/x"))) == []


def test_rejects_next_step_repeated_from_previous_8():
    previous = [digest(week=f"2026-W{50 - n}", next_step=step(url="https://a.example.com/2")) if n == 7
                else digest(week=f"2026-W{50 - n}", next_step=step(url="https://learn.example.com/other"))
                for n in range(8)]
    d = digest(next_step=step(url="https://a.example.com/2"))
    assert any("next step was already used" in e for e in errors_for(d, previous=previous))


def test_rejects_next_step_item_id_not_in_digest():
    d = digest(next_step=step(url="https://a.example.com/1", item_id="building-9"),
               building=[item("building-1", "https://a.example.com/1", top_pick=True)])
    assert any("item_id" in e for e in errors_for(d))


def test_first_run_with_no_previous_digests_is_valid():
    assert errors_for(GOOD, previous=[]) == []


def test_all_categories_empty_is_valid_when_next_step_present():
    assert errors_for(digest()) == []


def test_load_previous_orders_newest_first_and_excludes_current(tmp_path):
    for week in ("2026-W49", "2026-W50", "2026-W51", "2026-W52"):
        (tmp_path / f"{week}.json").write_text(digest(week=week).model_dump_json(), encoding="utf-8")
    assert [d.week for d in load_previous(tmp_path, "2026-W52", 2)] == ["2026-W51", "2026-W50"]


# --- Review fixes ---------------------------------------------------------

import shutil  # noqa: E402
from pathlib import Path  # noqa: E402

from noisegate.validate import validate_file  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def test_rejects_same_url_twice_in_digest():
    d = digest(building=[item("building-1", "https://a.example.com/1", top_pick=True)],
               frontier=[item("frontier-1", "https://a.example.com/1/", top_pick=True)])
    assert any("appears twice" in e for e in errors_for(d))


def make_repo(tmp_path: Path, week: str = "2026-W51", digest_week: str | None = None) -> Path:
    for name in ("sources.yaml", "path.yaml"):
        shutil.copyfile(ROOT / name, tmp_path / name)
    (tmp_path / "data" / "raw").mkdir(parents=True)
    (tmp_path / "data" / "digests").mkdir(parents=True)
    path_cfg = __import__("noisegate.config", fromlist=["load_path"]).load_path(tmp_path / "path.yaml")
    stage = path_cfg.stages[path_cfg.current_stage - 1]
    raw_batch = RAW.model_copy(update={"week": week})
    (tmp_path / "data" / "raw" / f"{week}.json").write_text(raw_batch.model_dump_json(), encoding="utf-8")
    d = GOOD.model_copy(update={"week": digest_week or week, "next_step": step(
        stage=stage.number, stage_name=stage.name, url=stage.resources[0].url)})
    (tmp_path / "data" / "digests" / f"{week}.json").write_text(d.model_dump_json(), encoding="utf-8")
    return tmp_path


def test_validate_file_accepts_good_digest(tmp_path):
    repo = make_repo(tmp_path)
    assert validate_file(repo / "data" / "digests" / "2026-W51.json", repo) == []


def test_validate_file_rejects_week_mismatch_with_filename(tmp_path):
    repo = make_repo(tmp_path, digest_week="2026-W50")
    errors = validate_file(repo / "data" / "digests" / "2026-W51.json", repo)
    assert any("does not match the file name" in e for e in errors)


def test_validate_file_reports_missing_raw_file(tmp_path):
    repo = make_repo(tmp_path)
    (repo / "data" / "raw" / "2026-W51.json").unlink()
    errors = validate_file(repo / "data" / "digests" / "2026-W51.json", repo)
    assert any("raw file not found" in e for e in errors)


def test_validate_file_reports_missing_digest_file(tmp_path):
    repo = make_repo(tmp_path)
    errors = validate_file(repo / "data" / "digests" / "2026-W52.json", repo)
    assert any("not found" in e for e in errors)


def test_load_previous_skips_malformed_file(tmp_path, capsys):
    (tmp_path / "2026-W49.json").write_text("{not json", encoding="utf-8")
    (tmp_path / "2026-W50.json").write_text(digest(week="2026-W50").model_dump_json(), encoding="utf-8")
    assert [d.week for d in load_previous(tmp_path, "2026-W51", 8)] == ["2026-W50"]
    assert "2026-W49.json" in capsys.readouterr().err


def test_load_previous_ignores_non_week_files(tmp_path):
    (tmp_path / "2026-W51-draft.json").write_text(digest(week="2026-W51").model_dump_json(), encoding="utf-8")
    (tmp_path / "2026-W50.json").write_text(digest(week="2026-W50").model_dump_json(), encoding="utf-8")
    assert [d.week for d in load_previous(tmp_path, "2026-W52", 8)] == ["2026-W50"]


def test_rejects_when_most_sources_failed():
    from noisegate.models import Source, SourceFailure
    sources = SourcesConfig(sources=[Source(name=f"s{n}", url=f"https://s{n}.example.com/f", category="building",
                                            tier="community") for n in range(4)],
                            paywalled_domains=[], training_allowlist=["learn.example.com"])
    batch = RAW.model_copy(update={"failures": [SourceFailure(source=f"s{n}", error="403") for n in range(3)]})
    errors = validate_digest(GOOD, batch, sources, PATH, [])
    assert any("most sources failed" in e for e in errors)
