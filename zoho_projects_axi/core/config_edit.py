"""Write settings into the user's config file without disturbing anything else in it.

`set_default_project` and `set_refresh_token` edit the file as text, never by re-serializing TOML, so comments, ordering,
blank lines, other keys and tables survive byte for byte; only the lines of the keys being set
change (a trailing `# comment` on such a line is kept) or, when a key is missing, are inserted at the
end of the top-level keys. The result is re-parsed and compared with the original before anything is
written, and the write is atomic: a temp file in the same directory (mode 600), fsync, rename. A failure
at any point leaves the original file as it was.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

from .errors import ConfigError, UsageError

_SAFE_ID = re.compile(r"^[A-Za-z0-9_.-]+$")
_SAFE_TOKEN = re.compile(r"^[A-Za-z0-9_.~+/=-]{8,512}$")
_SAFE_NAME = re.compile(r"^[^\W_][\w .'-]{0,79}$")  # a person's name as Zoho shows it: letters, digits, space . ' -
_TABLE = re.compile(r"^\s*\[")
# key = value [# comment]; the value is a basic string, a literal string or a bare token.
_VALUE = r'("(?:[^"\\]|\\.)*"|\'[^\']*\'|[^#\s]+)'


def _line_for(key: str) -> re.Pattern:
    return re.compile(rf"^(?P<head>\s*{key}\s*=\s*){_VALUE}(?P<tail>\s*(?:#.*)?)$")


def _edit(text: str, values: dict[str, str], remove: tuple[str, ...] = ()) -> str:
    lines = text.splitlines(keepends=True)
    table_at = next((i for i, line in enumerate(lines) if _TABLE.match(line)), len(lines))
    for key in remove:  # top-level `key = value` lines only; a same-named key inside a [table] is not ours
        pattern = _line_for(key)
        keep = [i for i, line in enumerate(lines) if not (i < table_at and pattern.match(line.rstrip("\r\n")))]
        table_at -= len(lines) - len(keep)
        lines = [lines[i] for i in keep]
    missing: list[str] = []
    for key, value in values.items():
        pattern = _line_for(key)
        for i in range(table_at):
            body = lines[i].rstrip("\r\n")
            m = pattern.match(body)
            if m:
                ending = lines[i][len(body):] or "\n"
                lines[i] = f"{m.group('head')}{json.dumps(value)}{m.group('tail')}{ending}"
                break
        else:
            missing.append(key)
    if missing:
        at = table_at
        while at > 0 and not lines[at - 1].strip():  # keep the blank line that separates the first table
            at -= 1
        if at > 0 and not lines[at - 1].endswith("\n"):
            lines[at - 1] += "\n"
        lines[at:at] = [f"{key} = {json.dumps(values[key])}\n" for key in missing]
    return "".join(lines)


def set_default_project(path: Path, portal_id: str, project_id: str) -> None:
    for name, value in (("portal_id", portal_id), ("project_id", project_id)):
        if not _SAFE_ID.match(value):
            raise UsageError("usage.invalid_arguments", f"{name} {value!r} is not a valid Zoho id",
                             hint="Zoho ids are digits; pass the project's id or its name.")
    wanted = {"portal_id": portal_id, "project_id": project_id}
    _write(path, wanted, f"portal_id = \"{portal_id}\", project_id = \"{project_id}\"")


def set_refresh_token(path: Path, refresh_token: str, dc: str | None = None) -> None:
    """Save the refresh token, and `dc` too when sign-in found the account lives in another data center."""
    if not _SAFE_TOKEN.match(refresh_token):
        raise ConfigError("config.unwritable", "Zoho returned a refresh token in an unexpected format; nothing was saved.")
    wanted = {"refresh_token": refresh_token}
    if dc is not None:
        wanted["dc"] = dc
    # The token is a secret, so the by-hand fallback names the key but never echoes the value.
    _write(path, wanted, "refresh_token = \"<the token>\"" + (f", dc = \"{dc}\"" if dc is not None else ""))


def set_me(path: Path, name: str) -> None:
    """Save who the user is, so `tasks --owner me` knows. Not a secret, but validated like everything we write."""
    name = " ".join(name.split())
    if not _SAFE_NAME.match(name):
        raise UsageError("usage.invalid_arguments", f"{name!r} is not a name this setting accepts",
                         hint="Use the name Zoho shows for you (letters, digits, spaces, . ' -), up to 80 characters.")
    _write(path, {"me": name}, f"me = \"{name}\"")


def remove_keys(path: Path, keys: tuple[str, ...]) -> bool:
    """Delete top-level `keys` from the config file, leaving every other byte alone. True when anything was
    removed; a missing file or key is not an error. Same guarantees as the setters: re-parsed, atomic, mode 600."""
    path = Path(os.path.realpath(path))
    if not path.is_file():
        return False
    before = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    if not any(k in before for k in keys):
        return False
    _write(path, {}, ", ".join(f"remove {k}" for k in keys), remove=keys)
    return True


def _write(path: Path, wanted: dict[str, str], by_hand: str, remove: tuple[str, ...] = ()) -> None:
    path = Path(os.path.realpath(path))  # write through a symlinked config rather than replacing the link
    original = path.read_text(encoding="utf-8") if path.is_file() else ""
    updated = _edit(original, wanted, remove)

    try:
        before, after = tomllib.loads(original), tomllib.loads(updated)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError("config.invalid", f"{path} is not valid TOML: {exc}", hint=f"Fix the syntax in {path}.") from None
    expected = {**{k: v for k, v in before.items() if k not in remove}, **wanted}
    if after != expected:  # an unusual layout we do not understand: refuse rather than corrupt the file
        raise ConfigError("config.unwritable", f"Could not safely update {', '.join(wanted)} in {path}.",
                          hint=f"Edit the file by hand: {by_hand}.")

    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(prefix=".config-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(updated)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise
