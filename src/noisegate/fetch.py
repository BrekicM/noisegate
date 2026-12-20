"""Fetch one RSS/Atom feed into RawItems."""

import calendar
import re
from datetime import UTC, datetime
from html import unescape

import feedparser
import httpx

from noisegate.models import RawItem, Source

TAG = re.compile(r"<[^>]+>")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


class FetchError(Exception):
    pass


def _published(entry) -> datetime | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if not parsed:
        return None
    return datetime.fromtimestamp(calendar.timegm(parsed), tz=UTC)


def _plain(html: str) -> str:
    """Tags stripped, email addresses redacted (feeds can carry third-party addresses), cut to 500 chars."""
    text = " ".join(unescape(TAG.sub(" ", html)).split())
    return EMAIL.sub("[email removed]", text)[:500]


def fetch_feed(source: Source, client: httpx.Client) -> list[RawItem]:
    try:
        response = client.get(source.url, timeout=20, follow_redirects=True)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise FetchError(f"{type(exc).__name__}: {exc}") from exc

    feed = feedparser.parse(response.content)
    if not feed.entries:
        raise FetchError("no entries (not a feed, or empty)")

    items = []
    for entry in feed.entries:
        published = _published(entry)
        link = entry.get("link", "")
        if published is None or not link.startswith(("http://", "https://")):
            continue
        items.append(RawItem(
            title=EMAIL.sub("[email removed]", unescape(entry.get("title", ""))).strip(),
            url=link,
            source=source.name,
            tier=source.tier,
            category_hint=source.category,
            published=published,
            summary=_plain(entry.get("summary", "")),
        ))
    return items
