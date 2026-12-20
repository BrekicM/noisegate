from datetime import UTC, datetime, timedelta

from noisegate.collect import collect
from noisegate.models import RawItem, Source, SourcesConfig

NOW = datetime(2026, 12, 20, 18, 0, tzinfo=UTC)


def src(name: str, max_items: int = 10) -> Source:
    return Source(name=name, url=f"https://{name}.example.com/feed", category="building", tier="community",
                  max_items=max_items)


def item(source: str, url: str, days_ago: float = 1) -> RawItem:
    return RawItem(title=url, url=url, source=source, tier="community", category_hint="building",
                   published=NOW - timedelta(days=days_ago))


def config(*sources: Source, paywalled=()) -> SourcesConfig:
    return SourcesConfig(sources=list(sources), paywalled_domains=list(paywalled), training_allowlist=[])


def fetcher_for(mapping: dict):
    def fetch(source: Source):
        result = mapping[source.name]
        if isinstance(result, Exception):
            raise result
        return result
    return fetch


def test_collect_sets_week_and_time():
    batch = collect(config(src("a")), NOW, fetcher_for({"a": []}))
    assert batch.week == "2026-W51"
    assert batch.collected_at == NOW


def test_collect_keeps_last_7_days_only():
    items = [item("a", "https://a.example.com/new", 2), item("a", "https://a.example.com/old", 8)]
    batch = collect(config(src("a")), NOW, fetcher_for({"a": items}))
    assert [i.url for i in batch.items] == ["https://a.example.com/new"]


def test_collect_applies_per_source_cap():
    items = [item("a", f"https://a.example.com/{n}", days_ago=n * 0.1) for n in range(15)]
    batch = collect(config(src("a", max_items=10)), NOW, fetcher_for({"a": items}))
    assert len(batch.items) == 10
    assert batch.items[0].url == "https://a.example.com/0"
    assert "https://a.example.com/14" not in [i.url for i in batch.items]


def test_collect_drops_paywalled_domains():
    items = [item("a", "https://paywall.example.com/x"), item("a", "https://free.example.com/y")]
    batch = collect(config(src("a"), paywalled=["paywall.example.com"]), NOW, fetcher_for({"a": items}))
    assert [i.url for i in batch.items] == ["https://free.example.com/y"]


def test_collect_dedupes_normalized_urls():
    fetch = fetcher_for({
        "a": [item("a", "https://x.example.com/a/?utm_source=feed")],
        "b": [item("b", "https://x.example.com/a")],
    })
    batch = collect(config(src("a"), src("b")), NOW, fetch)
    assert len(batch.items) == 1
    assert batch.items[0].source == "a"


def test_collect_records_failure_and_continues():
    fetch = fetcher_for({"a": RuntimeError("timeout"), "b": [item("b", "https://b.example.com/1")]})
    batch = collect(config(src("a"), src("b")), NOW, fetch)
    assert [i.url for i in batch.items] == ["https://b.example.com/1"]
    assert [(f.source, f.error) for f in batch.failures] == [("a", "timeout")]


def test_collect_global_cap_150():
    sources = [src(f"s{n}", max_items=10) for n in range(20)]
    mapping = {s.name: [item(s.name, f"https://{s.name}.example.com/{k}", days_ago=1 + k * 0.01) for k in range(10)]
               for s in sources}
    batch = collect(config(*sources), NOW, fetcher_for(mapping))
    assert len(batch.items) == 150
    assert not [i.url for i in batch.items if i.url.endswith(("/8", "/9"))]  # oldest dropped


def test_collect_counts_new_items_per_source_before_limits():
    a_items = [item("a", f"https://a.example.com/{k}") for k in range(4)] + [item("a", "https://a.example.com/old", days_ago=10)]
    fetch = fetcher_for({"a": a_items, "b": [], "c": RuntimeError("timeout")})
    batch = collect(config(src("a", max_items=2), src("b"), src("c")), NOW, fetch)
    assert len(batch.items) == 2
    assert batch.found == {"a": 4, "b": 0}  # failed sources are left out; old items don't count
