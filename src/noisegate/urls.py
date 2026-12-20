"""URL normalisation, domain matching and ISO week helpers."""

from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_PARAMS = {"ref", "source", "fbclid", "gclid"}


def normalize_url(url: str) -> str:
    """Canonical form for comparing URLs: https, lowercase host without www. or default port,
    no fragment, no trailing slash, no tracking params, remaining params sorted."""
    parts = urlsplit(url.strip())
    params = sorted(
        (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_PARAMS
    )
    host = (parts.hostname or "").removeprefix("www.")
    if parts.port not in (None, 80, 443):
        host = f"{host}:{parts.port}"
    # http and https are treated as the same page
    return urlunsplit(("https", host, parts.path.rstrip("/"), urlencode(params), ""))


def _host(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    return host.removeprefix("www.")


def domain_matches(url: str, domains: list[str]) -> bool:
    """True if the URL's host is one of the domains or a subdomain of one."""
    host = _host(url)
    return any(host == d.lower() or host.endswith("." + d.lower()) for d in domains)


def iso_week(dt: datetime) -> str:
    year, week, _ = dt.isocalendar()
    return f"{year}-W{week:02d}"
