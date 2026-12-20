"""Build and send the Monday email.

Usage (GitHub Action): python -m noisegate.mailer
Reads NOISEGATE_SMTP_USER, NOISEGATE_SMTP_PASSWORD, NOISEGATE_EMAIL_TO, NOISEGATE_SITE_URL, NOISEGATE_RUN_URL.
Never prints addresses or secrets.
"""

import os
import re
import smtplib
import sys
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

from jinja2 import Environment, PackageLoader

from noisegate.models import CATEGORY_LABELS, Digest
from noisegate.render import ordered, week_label

STALE_AFTER = timedelta(days=3)
TOP_PER_CATEGORY = 3
REQUIRED_ENV = ("NOISEGATE_SMTP_USER", "NOISEGATE_SMTP_PASSWORD", "NOISEGATE_EMAIL_TO",
                "NOISEGATE_SITE_URL", "NOISEGATE_RUN_URL")
WEEK_FILE = re.compile(r"^\d{4}-W\d{2}$")


def is_stale(digest: Digest | None, now: datetime) -> bool:
    return digest is None or digest.status == "failed" or now - digest.generated_at > STALE_AFTER


def build_email(digest: Digest | None, now: datetime, site_url: str, run_url: str) -> tuple[str, str]:
    """Return (subject, html)."""
    env = Environment(loader=PackageLoader("noisegate", "templates"), autoescape=True)
    template = env.get_template("email.html.j2")
    if is_stale(digest, now):
        return "Noisegate · weekly run failed", template.render(stale=True, site_url=site_url, run_url=run_url)
    top = {key: ordered(getattr(digest.categories, key))[:TOP_PER_CATEGORY] for key in CATEGORY_LABELS}
    html = template.render(stale=False, digest=digest, top=top, categories=CATEGORY_LABELS,
                           week=week_label(digest.week), site_url=site_url)
    return f"Noisegate · {week_label(digest.week)}", html


def send_email(subject: str, html: str, *, user: str, password: str, to: str,
               host: str = "smtp.gmail.com", port: int = 465) -> None:
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, user, to
    msg.set_content("This email needs an HTML-capable mail client.")
    msg.add_alternative(html, subtype="html")
    with smtplib.SMTP_SSL(host, port) as smtp:
        smtp.login(user, password)
        smtp.send_message(msg)


def latest_digest(digests_dir: Path = Path("data/digests")) -> Digest | None:
    files = sorted((f for f in digests_dir.glob("*.json") if WEEK_FILE.match(f.stem)), reverse=True)
    for f in files[:1]:
        try:
            return Digest.model_validate_json(f.read_text(encoding="utf-8"))
        except ValueError:
            return None
    return None


def main(argv: list[str] | None = None) -> int:
    missing = [name for name in REQUIRED_ENV if not os.environ.get(name)]
    if missing:
        print(f"missing environment variable(s): {', '.join(missing)}", file=sys.stderr)
        return 1
    env = {name: os.environ[name] for name in REQUIRED_ENV}
    subject, html = build_email(latest_digest(), datetime.now(UTC), env["NOISEGATE_SITE_URL"], env["NOISEGATE_RUN_URL"])
    send_email(subject, html, user=env["NOISEGATE_SMTP_USER"], password=env["NOISEGATE_SMTP_PASSWORD"],
               to=env["NOISEGATE_EMAIL_TO"])
    print(f"sent: {subject}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
