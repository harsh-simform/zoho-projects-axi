"""`zoho-projects-axi doctor [--offline]`: one screen that says what is set up, what is not, and the next command.

Meant for the first five minutes ("why does nothing show up?") and for support. It reports *where* a setting
comes from and whether a file's permissions are safe, never a secret's value, and it makes at most one request
(the token check, which `--offline` skips). It always exits 0: a diagnosis is a result, not a failure.
"""
from __future__ import annotations

import os
import shutil
import stat
from pathlib import Path

from ..auth import ZohoAuth
from ..cache import default_cache_path
from ..config import REPO_FILE, VALID_DATA_CENTERS
from ..result import Hint, Result
from ..status import auth_status
from .base import Context

_SECRETS = ("client_id", "client_secret", "refresh_token")


def _mode_note(path: Path, label: str) -> tuple[str, str] | None:
    """(status, note) when `path` is readable by other users, else None. POSIX only."""
    if os.name == "nt" or not path.exists():
        return None
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        return "warn", f"{label} is readable by other users; run `chmod 600 {path}`"
    return None


def doctor(ctx: Context) -> Result:
    s = ctx.settings
    rows: list[dict[str, str]] = []
    hints: list[Hint] = []

    def add(check: str, status: str, note: str, hint: Hint | None = None) -> None:
        rows.append({"check": check, "status": status, "note": note})
        if hint is not None and status != "ok":
            hints.append(hint)

    # config file and its permissions
    if not s.config_path.is_file():
        add("config", "warn", f"no file at {s.config_path}", Hint("auth login-help"))
    elif (loose := _mode_note(s.config_path, "config")):
        add("config", *loose)
    else:
        add("config", "ok", f"{s.config_path} (mode 600)" if os.name != "nt" else str(s.config_path))

    # credentials: names only, plus where each came from
    missing = [k for k in _SECRETS if not getattr(s, k)]
    if missing == ["refresh_token"]:
        add("credentials", "fail", "client set, not signed in", Hint("auth login"))
    elif missing:
        add("credentials", "fail", f"missing {', '.join(missing)}", Hint("auth login-help"))
    else:
        from_env = [k for k in _SECRETS if s.sources.get(k) == "env"]
        add("credentials", "ok", "complete" + (f" ({', '.join(from_env)} from the environment)" if from_env else ""))

    # token: the only request doctor makes
    if missing:
        add("token", "warn", "skipped: credentials incomplete")
    elif ctx.params.get("offline"):
        add("token", "warn", "not checked (--offline)")
    else:
        status = auth_status(s, auth=ZohoAuth(s, post=ctx.gateway.token_post), online=True)
        token = status["token"]
        if token == "valid":
            add("token", "ok", "valid")
        elif token == "invalid":
            add("token", "fail", f"rejected by Zoho ({status.get('token_error', 'invalid')})", Hint("auth login"))
        else:
            add("token", "warn", f"{token} ({status.get('token_error', '')}); check the network and `dc`".replace(" ()", ""))

    add("data center", "ok" if s.dc in VALID_DATA_CENTERS else "fail",
        f"{s.dc} (from {s.sources.get('dc', 'default')})")

    # default project, and whether a repository file chose it
    if s.portal_id and s.project_id:
        where = "this repository's " + REPO_FILE if s.sources.get("project_id") == "repo" else s.sources.get("project_id", "config")
        add("project", "ok", f"{s.portal_id}:{s.project_id} (from {where})")
    else:
        add("project", "warn", "no default project", Hint("project use", {"ref": "NAME"}, positional=("ref",)))

    add("me", "ok" if s.me else "warn", s.me or "not set, so `tasks --owner me` cannot work",
        Hint("me", {"name": "YOUR NAME"}, positional=("name",)))

    cache = default_cache_path(os.environ if ctx.env is None else ctx.env)
    if (loose := _mode_note(cache, "cache")):
        add("cache", *loose)
    else:
        add("cache", "ok", str(cache) if cache.exists() else "not created yet")

    if s.warnings:
        add("settings", "warn", "; ".join(w.split(";")[0] for w in s.warnings)[:200])

    add("uv", "ok" if shutil.which("uvx") else "warn",
        "uvx found" if shutil.which("uvx") else "uvx not on PATH; the Claude Code plugin needs it (brew install uv)")

    counts = {name: sum(r["status"] == name for r in rows) for name in ("ok", "warn", "fail")}
    return Result("check", rows, counts={k: v for k, v in counts.items() if v or k == "ok"}, help=hints[:2])
