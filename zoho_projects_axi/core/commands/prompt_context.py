"""`zoho-projects-axi prompt-context`: the Claude Code UserPromptSubmit hook entrypoint.

Claude Code adds the stdout of an exit-0 UserPromptSubmit command to the turn's context and feeds the hook a JSON
document on stdin (`prompt`, `session_id`, ...). When the prompt names a task or bug (`PROJ1-T123`, a Zoho URL), this
prints one line per item (key, title, status, owner, due; no description) so the agent starts the turn already knowing
what the item is, without a tool round trip. Its cost is bounded and mostly zero:

* a prompt that names nothing prints nothing, and costs no request (the key scan is offline);
* at most `MAX_ITEMS` items, a short title each (about 15 tokens per item);
* an item is printed once per session: a small ledger file keyed by `session_id` remembers what was shown;
* only unambiguous mentions count (full keys, URLs, long ids): prose like "task 5" or "T5" is ignored.

A mention the cache does not know costs the same requests `task KEY` would (a Search call, then the detail), and
leaves the cache warm, so the agent's follow-up `task KEY --comments` is mostly free. Like every hook it never fails
loudly: `Silent` or any exception becomes empty output and exit 0 (see cli/main.py).
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Mapping

from ..cache import default_cache_path
from ..result import Hint, Result
from ..status import auth_status
from . import _shape
from ._item import BUG, TASK, ItemKind, fetch_record, resolve_item
from .base import Context
from .resolve import mentioned_items
from .session import Silent

MAX_ITEMS = 3
TITLE_LIMIT = 100          # characters; a ticket title can be a paragraph
MAX_STDIN = 200_000        # characters of hook input read; a prompt with pasted logs can be long
LEDGER_KEEP = 200          # keys remembered per session
LEDGER_MAX_AGE = 7 * 24 * 3600
_KINDS: Mapping[str, ItemKind] = {"task": TASK, "bug": BUG}


def _parse_input(raw: str) -> tuple[str, str]:
    """(prompt, session id) from the hook's JSON; text that is not that JSON is treated as the prompt itself."""
    try:
        doc = json.loads(raw)
    except ValueError:
        return raw, ""
    if not isinstance(doc, dict):
        return raw, ""
    return str(doc.get("prompt") or ""), str(doc.get("session_id") or "")


def _ledger_path(ctx: Context, session: str) -> Path | None:
    if not session:
        return None
    env = os.environ if ctx.env is None else ctx.env
    digest = hashlib.sha256(session.encode()).hexdigest()[:16]
    return default_cache_path(env).parent / "seen" / f"{digest}.json"


def _read_ledger(path: Path | None) -> list[str]:
    if path is None:
        return []
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return []
    return [k for k in data if isinstance(k, str)] if isinstance(data, list) else []


def _write_ledger(path: Path | None, seen: list[str]) -> None:
    """Best effort: a ledger that cannot be written only means an item may be shown twice."""
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(seen[-LEDGER_KEEP:]))
        os.replace(tmp, path)
        cutoff = time.time() - LEDGER_MAX_AGE
        for old in path.parent.glob("*.json"):
            if old != path and old.stat().st_mtime < cutoff:
                old.unlink(missing_ok=True)
    except OSError:
        pass


def _title(record: Mapping[str, object]) -> str:
    text = " ".join(str(record.get("name") or record.get("title") or "").split())
    return text if len(text) <= TITLE_LIMIT else text[:TITLE_LIMIT].rstrip() + "..."


def prompt_context(ctx: Context) -> Result:
    settings = ctx.settings
    if auth_status(settings, online=False)["credentials"] != "complete":
        raise Silent("credentials missing")
    if not (settings.portal_id and settings.project_id):
        raise Silent("no default project")

    prompt, session = _parse_input(ctx.read_stdin(MAX_STDIN))
    mentioned = mentioned_items(ctx, prompt)
    if not mentioned:
        raise Silent("nothing named")

    ledger = _ledger_path(ctx, session)
    seen = _read_ledger(ledger)
    rows: list[dict[str, str]] = []
    hints: list[Hint] = []
    for found in mentioned:
        marker = f"{found.kind}:{found.key}".upper()
        if marker in seen:
            continue
        if len(rows) == MAX_ITEMS:
            break
        try:  # one unreachable item must not hide the others
            portal = found.portal or settings.portal_id
            project = found.project or settings.project_id
            item = resolve_item(ctx, _KINDS[found.kind], found.ref or found.key, portal, project)
            record = fetch_record(ctx, item)
        except Exception:
            continue
        row = _shape.task_row(record)
        if not row["key"] or row["key"] == item.id:
            row["key"] = found.key  # the record carried no key of its own: show the one the prompt used
        row["title"] = _title(record)
        rows.append(row)
        seen.append(marker)
        if not hints:
            hints.append(Hint(found.kind, {"ref": row["key"]}, positional=("ref",)))
    if not rows:
        raise Silent("already shown or unreachable")
    _write_ledger(ledger, seen)
    return Result("mention", rows, help=hints)
