"""The two Claude Code plugins (skill + CLI, MCP) and the marketplace that lists them stay consistent with the
package: manifests parse, every path they name exists, the shim is executable, and the skill the plugin ships is
byte-for-byte the one the package installs."""
import json
import os
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MARKETPLACE = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
SKILL, MCP = ROOT / "plugins" / "zoho-projects-axi-skill", ROOT / "plugins" / "zoho-projects-axi-mcp"
PLUGINS = (SKILL, MCP)


def test_the_marketplace_lists_both_plugins_at_existing_directories():
    assert MARKETPLACE["name"] == "zoho-projects-axi"
    entries = {p["name"]: p for p in MARKETPLACE["plugins"]}
    assert set(entries) == {"zoho-projects-axi-skill", "zoho-projects-axi-mcp"}
    for name, entry in entries.items():
        assert (ROOT / entry["source"]).is_dir(), name
        assert json.loads((ROOT / entry["source"] / ".claude-plugin" / "plugin.json").read_text())["name"] == name


@pytest.mark.parametrize("plugin", PLUGINS, ids=lambda p: p.name)
def test_each_plugin_has_a_runnable_shim_that_goes_through_uv(plugin):
    shim = plugin / "bin" / "zoho-projects-axi"
    assert os.access(shim, os.X_OK)
    text = shim.read_text()
    assert text.startswith("#!/bin/sh")
    assert 'uvx --quiet --from "$SPEC" zoho-projects-axi "$@"' in text
    assert "ZOHO_PROJECTS_AXI_SPEC" in text


def test_the_skill_plugin_ships_the_packaged_skill_and_a_session_start_hook():
    packaged = ROOT / "zoho_projects_axi" / "skills" / "zoho-projects-axi" / "SKILL.md"
    assert (SKILL / "skills" / "zoho-projects-axi" / "SKILL.md").read_text() == packaged.read_text()
    hooks = json.loads((SKILL / "hooks" / "hooks.json").read_text())["hooks"]["SessionStart"][0]["hooks"][0]
    assert hooks["type"] == "command"
    assert "bin/zoho-projects-axi session-start" in hooks["command"]
    assert hooks["command"].endswith("|| true")  # a missing uv must never show as a hook error


def test_the_mcp_plugin_runs_the_server_through_its_shim():
    server = json.loads((MCP / ".mcp.json").read_text())["mcpServers"]["zoho"]
    assert server == {"command": "${CLAUDE_PLUGIN_ROOT}/bin/zoho-projects-axi", "args": ["mcp"]}


def test_both_plugins_ship_the_same_login_command_and_it_only_allows_auth_calls():
    login = [(p / "commands" / "login.md").read_text() for p in PLUGINS]
    assert login[0] == login[1]
    allowed = re.search(r"^allowed-tools: (.*)$", login[0], re.M).group(1)
    assert allowed == "Bash(zoho-projects-axi auth login:*), Bash(zoho-projects-axi auth status:*)"
    assert "zoho-projects-axi auth login" in login[0]


# --- the prompt hook and the slash commands (token-lean by construction) ---------------------------------

def _prompt_hook_command():
    hooks = json.loads((SKILL / "hooks" / "hooks.json").read_text())["hooks"]["UserPromptSubmit"][0]["hooks"][0]
    assert hooks["type"] == "command" and hooks["timeout"] <= 10
    return hooks["command"]


@pytest.mark.parametrize("prompt,launches", [
    ("refactor the login module", False),
    ("fix i18n and utf-8 handling", False),
    ("look at DM1-T12 please", True),
    ("bug ab1-i5 again", True),
    ("see https://projects.zoho.eu/portal/x#taskdetail/1/2/3", True),
])
def test_the_prompt_hook_only_starts_the_tool_when_the_prompt_names_a_key_or_zoho_link(tmp_path, prompt, launches):
    """uvx is slow and may touch the network; a prompt that cannot name a task must never pay for it."""
    import subprocess

    (tmp_path / "bin").mkdir()
    shim = tmp_path / "bin" / "zoho-projects-axi"
    shim.write_text('#!/bin/sh\necho "RAN $1"\ncat\n')
    shim.chmod(0o755)
    done = subprocess.run(["sh", "-c", _prompt_hook_command()], input=json.dumps({"prompt": prompt}),
                          capture_output=True, text=True, env={**os.environ, "CLAUDE_PLUGIN_ROOT": str(tmp_path)})
    assert done.returncode == 0 and done.stderr == ""
    assert ("RAN prompt-context" in done.stdout) is launches
    if launches:
        assert prompt in done.stdout  # the hook JSON reached the tool on stdin


def test_the_prompt_hook_never_shows_as_an_error_when_the_tool_is_missing(tmp_path):
    import subprocess

    done = subprocess.run(["sh", "-c", _prompt_hook_command()], input='{"prompt": "DM1-T1"}', capture_output=True,
                          text=True, env={**os.environ, "CLAUDE_PLUGIN_ROOT": str(tmp_path / "nowhere")})
    assert done.returncode == 0 and done.stderr == ""


@pytest.mark.parametrize("name", ["zoho-mine", "zoho-start", "zoho-pr", "zoho-doctor"])
def test_the_slash_commands_are_short_and_only_allow_zoho_reads_and_a_few_git_calls(name):
    text = (SKILL / "commands" / f"{name}.md").read_text()
    front, body = text.split("---\n")[1:3]
    assert re.search(r"^description: .{5,60}$", front, re.M)  # the only part that costs tokens while idle
    allowed = re.search(r"^allowed-tools: (.*)$", front, re.M).group(1).split(", ")
    assert allowed and all(re.fullmatch(r"Bash\((zoho-projects-axi (tasks|task|doctor)|git (status|switch|branch|log)):\*\)", a)
                           for a in allowed), allowed
    assert len(body.split()) < 130  # a command body is only read when it is run, but keep it cheap
