"""Checks on the real sources.yaml and path.yaml."""

from pathlib import Path

from noisegate.config import load_path, load_sources
from noisegate.urls import domain_matches, normalize_url

ROOT = Path(__file__).resolve().parents[1]


def test_sources_cover_all_categories_with_enough_feeds():
    cfg = load_sources(ROOT / "sources.yaml")
    assert len(cfg.sources) >= 25
    for cat in ("frontier", "building", "quality", "learning"):
        assert sum(s.category == cat for s in cfg.sources) >= 3, cat


def test_source_names_unique():
    names = [s.name for s in load_sources(ROOT / "sources.yaml").sources]
    assert len(names) == len(set(names))


def test_no_source_is_paywalled():
    cfg = load_sources(ROOT / "sources.yaml")
    assert not [s.name for s in cfg.sources if domain_matches(s.url, cfg.paywalled_domains)]


def test_training_allowlist_present():
    assert len(load_sources(ROOT / "sources.yaml").training_allowlist) >= 6


def test_path_has_six_stages_with_5_to_10_resources():
    p = load_path(ROOT / "path.yaml")
    assert [s.number for s in p.stages] == [1, 2, 3, 4, 5, 6]
    assert all(5 <= len(s.resources) <= 10 for s in p.stages)


def test_path_resource_urls_unique():
    urls = [normalize_url(r.url) for s in load_path(ROOT / "path.yaml").stages for r in s.resources]
    assert len(urls) == len(set(urls))
