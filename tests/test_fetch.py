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


# --- GitHub releases via the API ------------------------------------------

import json  # noqa: E402

from noisegate.fetch import fetch_github_releases, fetch_source  # noqa: E402

RELEASES = json.dumps([
    {"name": "v2.1.353", "tag_name": "v2.1.353", "html_url": "https://github.com/anthropics/claude-code/releases/tag/v2.1.353",
     "published_at": "2026-12-18T10:00:00Z", "draft": False, "prerelease": False,
     "body": "## What's changed\n- Skills from MCP servers are now **generally available**"},
    {"name": "", "tag_name": "v2.1.352", "html_url": "https://github.com/anthropics/claude-code/releases/tag/v2.1.352",
     "published_at": "2026-12-17T10:00:00Z", "draft": False, "prerelease": False, "body": None},
    {"name": "v2.2.0-beta", "tag_name": "v2.2.0-beta", "html_url": "https://github.com/anthropics/claude-code/releases/tag/v2.2.0-beta",
     "published_at": "2026-12-19T10:00:00Z", "draft": False, "prerelease": True, "body": "beta"},
]).encode()
RELEASE_SOURCE = Source(name="Claude Code releases", url="https://api.github.com/repos/anthropics/claude-code/releases?per_page=10",
                        category="building", tier="official", kind="github_releases")


def test_source_kind_defaults_to_feed():
    assert SOURCE.kind == "feed"


def test_fetch_github_releases_parses_stable_releases():
    items = fetch_github_releases(RELEASE_SOURCE, client_returning(200, RELEASES))
    assert [i.title for i in items] == ["v2.1.353", "v2.1.352"]  # prerelease skipped, empty name falls back to tag
    assert items[0].url == "https://github.com/anthropics/claude-code/releases/tag/v2.1.353"
    assert items[0].published.isoformat().startswith("2026-12-18T10:00:00")
    assert "generally available" in items[0].summary and "##" not in items[0].summary
    assert items[1].summary == ""


def test_fetch_github_releases_raises_on_403():
    with pytest.raises(FetchError):
        fetch_github_releases(RELEASE_SOURCE, client_returning(403, b'{"message": "rate limited"}'))


def test_fetch_github_releases_sends_token_when_available(monkeypatch):
    seen = {}

    def handler(request):
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, content=b"[]")

    monkeypatch.setenv("GITHUB_TOKEN", "t0ken")
    fetch_github_releases(RELEASE_SOURCE, httpx.Client(transport=httpx.MockTransport(handler)))
    assert seen["auth"] == "Bearer t0ken"


def test_fetch_source_dispatches_by_kind():
    assert [i.title for i in fetch_source(RELEASE_SOURCE, client_returning(200, RELEASES))] == ["v2.1.353", "v2.1.352"]
    assert len(fetch_source(SOURCE, client_returning(200, FEED))) == 2


def test_fetch_github_releases_error_includes_github_reason():
    with pytest.raises(FetchError, match="API rate limit exceeded"):
        fetch_github_releases(RELEASE_SOURCE, client_returning(403, b'{"message": "API rate limit exceeded for 1.2.3.4"}'))


YOUTUBE_FEED = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/">
  <title>Example Channel</title>
  <entry>
    <title>Full talk: testing AI agents</title>
    <link rel="alternate" href="https://www.youtube.com/watch?v=abc123"/>
    <published>2026-12-18T10:00:00+00:00</published>
    <media:group><media:description>A 40-minute talk on agent evals.</media:description></media:group>
  </entry>
  <entry>
    <title>One quick tip #shorts</title>
    <link rel="alternate" href="https://www.youtube.com/shorts/xyz789"/>
    <published>2026-12-19T10:00:00+00:00</published>
  </entry>
</feed>"""


def test_fetch_feed_drops_youtube_shorts():
    items = fetch_feed(SOURCE, client_returning(200, YOUTUBE_FEED))
    assert [i.url for i in items] == ["https://www.youtube.com/watch?v=abc123"]
    assert items[0].summary == "A 40-minute talk on agent evals."
