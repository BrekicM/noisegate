from datetime import UTC, date, datetime, timedelta

import pytest

from noisegate import mailer
from noisegate.mailer import build_email, is_stale, send_email
from noisegate.models import Categories, Digest, Item, NextStep

NOW = datetime(2026, 12, 21, 6, 0, tzinfo=UTC)
SITE = "https://brekicm.github.io/noisegate/"
RUN = "https://github.com/BrekicM/noisegate/actions"


def item(id: str, title: str, top_pick: bool = False) -> Item:
    return Item(id=id, title=title, url=f"https://example.com/{id}", source="S", source_tier="official",
                published=date(2026, 12, 18), type="article", level="beginner", summary="Sum.",
                why_it_matters="Why.", top_pick=top_pick)


def digest(generated_at=NOW - timedelta(hours=11), status="ok", **cats) -> Digest:
    return Digest(week="2026-W52", generated_at=generated_at, status=status,
                  next_step=NextStep(stage=1, stage_name="Foundations", text="Do lesson one.",
                                     url="https://example.com/step"),
                  categories=Categories(**cats))


def test_is_stale_rules():
    assert is_stale(None, NOW)
    assert is_stale(digest(status="failed"), NOW)
    assert is_stale(digest(generated_at=NOW - timedelta(days=4)), NOW)
    assert not is_stale(digest(), NOW)


def test_email_subject_uses_week():
    subject, _ = build_email(digest(), NOW, SITE, RUN)
    assert subject == "Noisegate · Week 52, 2026"


def test_email_starts_with_next_step_and_links_dashboard():
    _, html = build_email(digest(), NOW, SITE, RUN)
    assert html.index("Do lesson one.") < html.index("Building with AI")
    assert SITE in html


def test_email_lists_top_three_per_category():
    items = [item(f"building-{n}", f"Item {n}", top_pick=n == 4) for n in range(1, 6)]
    _, html = build_email(digest(building=items), NOW, SITE, RUN)
    assert "Item 4" in html and "Item 1" in html and "Item 2" in html
    assert "Item 3" not in html and "Item 5" not in html
    assert html.index("Item 4") < html.index("Item 1")


def test_email_empty_category_message():
    _, html = build_email(digest(), NOW, SITE, RUN)
    assert html.count("Nothing worth your time here this week") == 4


def test_stale_email_links_run():
    subject, html = build_email(None, NOW, SITE, RUN)
    assert subject == "Noisegate · weekly run failed"
    assert RUN in html and SITE in html


def test_email_escapes_feed_html():
    _, html = build_email(digest(frontier=[item("frontier-1", "<script>x</script>", top_pick=True)]), NOW, SITE, RUN)
    assert "<script>x" not in html


ENV = {"NOISEGATE_SMTP_USER": "sender@example.com", "NOISEGATE_SMTP_PASSWORD": "pw",
       "NOISEGATE_EMAIL_TO": "reader@example.com", "NOISEGATE_SITE_URL": SITE, "NOISEGATE_RUN_URL": RUN}


def test_cli_reports_missing_variable_name_only(monkeypatch, capsys):
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("NOISEGATE_EMAIL_TO")
    assert mailer.main([]) == 1
    out = capsys.readouterr()
    assert "NOISEGATE_EMAIL_TO" in out.out + out.err
    assert "sender@example.com" not in out.out + out.err and "pw" not in out.out + out.err


class FakeSMTP:
    instances = []

    def __init__(self, host, port, **kw):
        self.host, self.port, self.sent, self.login_args = host, port, [], None
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, user, password):
        self.login_args = (user, password)

    def send_message(self, msg):
        self.sent.append(msg)


def test_send_email_uses_ssl_smtp(monkeypatch):
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", FakeSMTP)
    send_email("Subj", "<p>hi</p>", user="sender@example.com", password="pw", to="reader@example.com")
    smtp = FakeSMTP.instances[-1]
    assert (smtp.host, smtp.port) == ("smtp.gmail.com", 465)
    assert smtp.login_args == ("sender@example.com", "pw")
    msg = smtp.sent[0]
    assert msg["Subject"] == "Subj" and msg["To"] == "reader@example.com" and msg["From"] == "sender@example.com"
