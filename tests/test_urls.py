from datetime import UTC, datetime

from noisegate.urls import domain_matches, iso_week, normalize_url


def test_normalize_strips_tracking_fragment_and_slash():
    assert normalize_url("https://Example.com/a/?utm_source=x&b=2&ref=hn#top") == "https://example.com/a?b=2"


def test_normalize_sorts_remaining_params():
    assert normalize_url("https://example.com/a?z=1&a=2") == "https://example.com/a?a=2&z=1"


def test_normalize_keeps_root_path():
    assert normalize_url("https://example.com/") == "https://example.com"


def test_domain_matches_subdomains_but_not_lookalikes():
    assert domain_matches("https://learn.microsoft.com/x", ["microsoft.com"])
    assert domain_matches("https://www.istqb.org/x", ["istqb.org"])
    assert not domain_matches("https://notmicrosoft.com/x", ["microsoft.com"])


def test_iso_week_at_year_boundary():
    assert iso_week(datetime(2026, 12, 31, tzinfo=UTC)) == "2026-W53"
    assert iso_week(datetime(2027, 1, 4, tzinfo=UTC)) == "2027-W01"


def test_normalize_ignores_www_scheme_and_default_port():
    assert normalize_url("http://www.Example.com:443/a/") == normalize_url("https://example.com/a")
    assert normalize_url("https://example.com:80/a") == normalize_url("https://example.com/a")
