from pathlib import Path

from noisegate.config import load_path, load_sources

FIXTURES = Path(__file__).parent / "fixtures"


def test_load_sources_fixture():
    cfg = load_sources(FIXTURES / "sources_min.yaml")
    assert [s.name for s in cfg.sources] == ["Example Blog", "Example Papers"]
    assert cfg.sources[0].max_items == 10
    assert cfg.sources[1].max_items == 5
    assert cfg.paywalled_domains == ["paywall.example.com"]


def test_load_path_fixture():
    path = load_path(FIXTURES / "path_min.yaml")
    assert path.current_stage == 1
    assert path.stages[0].resources[0].title == "Example Python course"
