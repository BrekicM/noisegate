from datetime import UTC, datetime

from noisegate.fetch import FetchError
from noisegate.models import RawItem, Source, SourcesConfig
from noisegate.review_check import CheckResult, changed_sources, check, format_line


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


NOW = datetime(2026, 12, 20, tzinfo=UTC)


def item(published: datetime) -> RawItem:
    return RawItem(title="t", url="https://ok.example/1", source="Ok", tier="established",
                   category_hint="building", published=published)


def test_check_reports_fetch_errors_and_empty_sources():
    def fetcher(source: Source):
        if source.name == "Broken":
            raise FetchError("HTTP 404")
        return [] if source.name == "Empty" else [item(datetime(2026, 12, 18, tzinfo=UTC))]

    results = check([src("Broken", "https://b.example"), src("Empty", "https://e.example"),
                     src("Ok", "https://ok.example")], fetcher, NOW)
    assert "HTTP 404" in results[0].problem
    assert results[1].problem == "returned no items"
    assert results[2].problem is None


def test_check_gives_newest_date():
    old, new = datetime(2026, 11, 1, tzinfo=UTC), datetime(2026, 12, 18, tzinfo=UTC)
    [result] = check([src("Ok", "https://ok.example")], lambda s: [item(old), item(new)], NOW)
    assert result.newest == new
    assert result.problem is None


def test_check_fails_source_with_nothing_in_a_year():
    stale = datetime(2025, 12, 1, tzinfo=UTC)
    [result] = check([src("Old", "https://old.example")], lambda s: [item(stale)], NOW)
    assert result.newest == stale
    assert result.problem == "newest item is from 2025-12-01, over a year old"


def test_check_accepts_source_just_under_a_year_old():
    [result] = check([src("Rare", "https://rare.example")], lambda s: [item(datetime(2025, 12, 22, tzinfo=UTC))], NOW)
    assert result.problem is None


def test_format_lines():
    ok = CheckResult(src("Ok", "https://ok.example"), datetime(2026, 12, 18, tzinfo=UTC), None)
    stale = CheckResult(src("Old", "https://old.example"), datetime(2025, 12, 1, tzinfo=UTC),
                        "newest item is from 2025-12-01, over a year old")
    broken = CheckResult(src("Broken", "https://b.example"), None, "HTTP 404")
    assert format_line(ok) == "OK    Ok  (newest 2026-12-18)  https://ok.example"
    assert format_line(stale) == "FAIL  Old: newest item is from 2025-12-01, over a year old  https://old.example"
    assert format_line(broken) == "FAIL  Broken: HTTP 404  https://b.example"


def test_base_config_uses_where_the_branch_started(tmp_path, monkeypatch):
    import subprocess

    import yaml

    from noisegate.review_check import base_config

    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                       cwd=tmp_path, check=True, capture_output=True)

    def write(*sources):
        data = {"sources": [s.model_dump() for s in sources]}
        (tmp_path / "sources.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")

    alpha, beta, gamma = (src(n, f"https://{n.lower()}.example/feed") for n in ("Alpha", "Beta", "Gamma"))
    git("init", "-q", "-b", "main")
    write(alpha)
    git("add", "sources.yaml"); git("commit", "-q", "-m", "start")
    git("checkout", "-q", "-b", "review")
    write(alpha, beta)                                   # the review adds Beta
    git("commit", "-q", "-am", "review")
    git("checkout", "-q", "main")
    write(alpha, gamma)                                  # main adds Gamma after the branch started
    git("commit", "-q", "-am", "main moves on")
    git("checkout", "-q", "review")

    monkeypatch.chdir(tmp_path)
    current = SourcesConfig.model_validate(yaml.safe_load((tmp_path / "sources.yaml").read_text(encoding="utf-8")))
    assert [s.name for s in changed_sources(base_config("main"), current)] == ["Beta"]
