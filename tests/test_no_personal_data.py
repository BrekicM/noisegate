import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ALLOWED_DOMAINS = ("users.noreply.github.com", "example.com", "example.org", "anthropic.com")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def tracked_files() -> list[Path]:
    return [ROOT / p for p in git("ls-files").splitlines()]


def test_tracked_files_contain_no_email_addresses():
    offenders = []
    for path in tracked_files():
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for match in EMAIL.findall(text):
            if not match.lower().endswith(ALLOWED_DOMAINS):
                offenders.append(f"{path.relative_to(ROOT)}: {match}")
    assert offenders == []


def test_git_author_email_is_noreply():
    assert git("config", "user.email").strip().endswith("@users.noreply.github.com")
