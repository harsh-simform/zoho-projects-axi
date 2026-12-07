"""Nothing secret-shaped, and no file that usually holds secrets, may be tracked by git. This is the offline
equivalent of a secret scanner in CI: it reads `git ls-files` (so ignored local files never matter) and fails with
the file and pattern, never the matching text."""
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

# (name, pattern). Zoho client ids and tokens are `1000.` plus hex / upper-case alphanumerics; placeholders in the
# docs are runs of one repeated character (`1000.XXXX...`) and are ignored below.
PATTERNS = [
    ("zoho token", re.compile(r"\b1000\.[0-9a-f]{32}\.[0-9a-f]{32}\b")),
    ("zoho client id", re.compile(r"\b1000\.[A-Z0-9]{32}\b")),
    ("github token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{50,})\b")),
    ("aws key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b")),
    ("api key", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{32,}\b")),
    ("private key", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY")),
]
FORBIDDEN_NAMES = re.compile(r"(^|/)(\.env(\..+)?|config\.toml|secrets\.json|.*\.pem|.*\.key|.*\.p12|.*\.sqlite(-wal|-shm)?|\.claude/.*)$")
ALLOWED_NAMES = {".env.example"}  # placeholders only, by convention
MUST_BE_IGNORED = [".env", "config.toml", "server.pem", "id.key", "cache.sqlite", ".claude/settings.local.json"]


def tracked_files():
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    return [f for f in out.decode().split("\0") if f]


def is_placeholder(match: str) -> bool:
    body = match.split(".", 1)[1] if match.startswith("1000.") else match
    return len(set(body.replace(".", ""))) <= 2  # XXXXXXXX..., 0000..., abababab...


def test_no_tracked_file_contains_a_secret_shaped_string():
    hits = []
    for name in tracked_files():
        path = ROOT / name
        if not path.is_file() or path.stat().st_size > 2_000_000:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for label, pattern in PATTERNS:
            for m in pattern.finditer(text):
                if not is_placeholder(m.group(0)):
                    hits.append(f"{name}: {label}")
    assert not hits, "secret-shaped strings are tracked (values not shown): " + "; ".join(sorted(set(hits)))


def test_no_file_that_usually_holds_secrets_is_tracked():
    bad = [f for f in tracked_files() if FORBIDDEN_NAMES.search(f) and Path(f).name not in ALLOWED_NAMES]
    assert not bad, bad


@pytest.mark.parametrize("name", MUST_BE_IGNORED)
def test_gitignore_covers_the_usual_secret_files(name):
    done = subprocess.run(["git", "check-ignore", "-q", name], cwd=ROOT)
    if done.returncode not in (0, 1):
        pytest.skip("git check-ignore unavailable")
    assert done.returncode == 0, f"{name} is not ignored by .gitignore"


def test_the_detector_itself_works():
    sample = "token = 1000." + "a1b2c3d4" * 4 + "." + "0f9e8d7c" * 4
    assert PATTERNS[0][1].search(sample) and not is_placeholder(PATTERNS[0][1].search(sample).group(0))
    assert is_placeholder("1000." + "X" * 32)
