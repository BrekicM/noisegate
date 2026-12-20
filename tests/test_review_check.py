from datetime import UTC, datetime

from noisegate.fetch import FetchError
from noisegate.models import RawItem, Source, SourcesConfig
from noisegate.review_check import changed_sources, check


def src(name: str, url: str, kind: str = "feed") -> Source:
    return Source(name=name, url=url, category="building", tier="established", kind=kind)


OLD = SourcesConfig(sources=[src("Alpha", "https://alpha.example/feed"), src("Beta", "https://beta.example/feed")])


def test_new_source_is_changed():
    new = SourcesConfig(sources=OLD.sources + [src("Gamma", "https://gamma.example/feed")])
    assert [s.name for s in changed_sources(OLD, new)] == ["Gamma"]


def test_changed_url_is_changed():
    new = SourcesConfig(sources=[src("Alpha", "https://alpha.example/rss.xml"), OLD.sources[1]])
    assert [s.name for s in changed_sources(OLD, new)] == ["Alpha"]


def test_changed_kind_is_changed():
    new = SourcesConfig(sources=[src("Alpha", "https://alpha.example/feed", kind="github_releases"), OLD.sources[1]])
    assert [s.name for s in changed_sources(OLD, new)] == ["Alpha"]


def test_removed_source_not_checked():
    assert changed_sources(OLD, SourcesConfig(sources=OLD.sources[:1])) == []


def test_renamed_source_with_same_url_not_changed():
    new = SourcesConfig(sources=[src("Alpha Blog", "https://alpha.example/feed"), OLD.sources[1]])
    assert changed_sources(OLD, new) == []


def test_check_reports_fetch_errors_and_empty_sources():
    item = RawItem(title="t", url="https://ok.example/1", source="Ok", tier="established",
                   category_hint="building", published=datetime(2026, 12, 18, tzinfo=UTC))

    def fetcher(source: Source):
        if source.name == "Broken":
            raise FetchError("HTTP 404")
        return [] if source.name == "Empty" else [item]

    failures = check([src("Broken", "https://b.example"), src("Empty", "https://e.example"),
                      src("Ok", "https://ok.example")], fetcher)
    assert len(failures) == 2
    assert "Broken" in failures[0] and "HTTP 404" in failures[0]
    assert "Empty" in failures[1]
