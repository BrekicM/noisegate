"""Fetch one source (RSS/Atom feed or GitHub releases) into RawItems."""

import calendar
import os
import re
from datetime import UTC, datetime
from html import unescape

import feedparser
import httpx

from noisegate.models import RawItem, Source

TAG = re.compile(r"<[^>]+>")
MARKDOWN = re.compile(r"[#*`>]+")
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
        if "youtube.com/shorts/" in link:  # Shorts are too thin to be worth a digest slot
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


def fetch_github_releases(source: Source, client: httpx.Client) -> list[RawItem]:
    """Stable releases from a GitHub API releases URL (the releases.atom feed is refused from cloud sessions)."""
    headers = {"Accept": "application/vnd.github+json"}
    if token := os.environ.get("GITHUB_TOKEN"):  # optional: raises the anonymous rate limit; never logged
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = client.get(source.url, headers=headers, timeout=20, follow_redirects=True)
    except httpx.HTTPError as exc:
        raise FetchError(f"{type(exc).__name__}: {exc}") from exc
    if response.status_code != 200:
        # GitHub explains refusals (rate limits, blocks) in the body; keep a short excerpt for the failure log.
        raise FetchError(f"HTTP {response.status_code}: {response.text[:200]}")
    try:
        releases = response.json()
    except ValueError as exc:
        raise FetchError(f"not JSON: {exc}") from exc

    items = []
    for release in releases:
        if release.get("draft") or release.get("prerelease") or not release.get("published_at"):
            continue
        items.append(RawItem(
            title=release.get("name") or release["tag_name"],
            url=release["html_url"],
            source=source.name,
            tier=source.tier,
            category_hint=source.category,
            published=datetime.fromisoformat(release["published_at"].replace("Z", "+00:00")),
            summary=_plain(MARKDOWN.sub(" ", release.get("body") or "")),
        ))
    return items


def fetch_source(source: Source, client: httpx.Client) -> list[RawItem]:
    if source.kind == "github_releases":
        return fetch_github_releases(source, client)
    return fetch_feed(source, client)
