"""`zoho-projects-axi me [NAME]`: show or set who you are, so `tasks --owner me` and the `mine=` count work.

The name is whatever Zoho shows for you (`zoho-projects-axi people` lists them). Writing goes through the same atomic,
re-parsed config editor as `project use`.
"""
from __future__ import annotations

from ..config_edit import set_me
from ..result import Hint, Result
from .base import Context


def me(ctx: Context) -> Result:
    name = ctx.params.get("name")
    if name:
        set_me(ctx.settings.config_path, str(name))
        shown = " ".join(str(name).split())
        warnings = []
        if ctx.settings.sources.get("me") == "env":
            warnings.append("ZOHO_PROJECTS_AXI_ME is set in the environment and still overrides the config file")
        return Result("me", {"me": shown, "config": str(ctx.settings.config_path)}, warnings=warnings,
                      help=[Hint("tasks", {"owner": "me", "status": "open"})])
    if not ctx.settings.me:
        return Result("me", {"me": "not set"}, help=[Hint("people", {"users": True}), Hint("me", {"name": "YOUR NAME"}, positional=("name",))])
    return Result("me", {"me": ctx.settings.me}, help=[Hint("tasks", {"owner": "me", "status": "open"})])
