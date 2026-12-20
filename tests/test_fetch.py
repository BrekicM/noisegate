from pathlib import Path

import httpx
import pytest

from noisegate.fetch import FetchError, fetch_feed
from noisegate.models import Source

FEED = (Path(__file__).parent / "fixtures" / "feed_sample.xml").read_bytes()
SOURCE = Source(name="Example Blog", url="https://blog.example.com/feed.xml", category="building", tier="official")


def client_returning(status: int, body: bytes) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(status, content=body)))


def test_fetch_feed_parses_entries():
    items = fetch_feed(SOURCE, client_returning(200, FEED))
    assert [i.url for i in items] == ["https://blog.example.com/agents", "https://blog.example.com/testing"]
    assert all(i.source == "Example Blog" and i.tier == "official" and i.category_hint == "building" for i in items)
    assert items[0].published.isoformat().startswith("2026-12-18T10:00:00")


def test_fetch_feed_strips_tags_from_summary():
    items = fetch_feed(SOURCE, client_returning(200, FEED))
    assert items[0].summary == "How to build agents well."


def test_fetch_feed_drops_undated_entries():
    items = fetch_feed(SOURCE, client_returning(200, FEED))
    assert "https://blog.example.com/about" not in [i.url for i in items]


def test_fetch_feed_raises_on_http_500():
    with pytest.raises(FetchError):
        fetch_feed(SOURCE, client_returning(500, b"oops"))


def test_fetch_feed_raises_on_garbage():
    with pytest.raises(FetchError):
        fetch_feed(SOURCE, client_returning(200, b"<html>not a feed</html>"))


def test_fetch_feed_redacts_email_addresses():
    items = fetch_feed(SOURCE, client_returning(200, FEED))
    assert "jane.doe@example.org" not in items[1].summary
    assert "[email removed]" in items[1].summary
