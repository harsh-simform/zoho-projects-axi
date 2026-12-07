# zoho-projects-axi

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
![Zoho access: read-only](https://img.shields.io/badge/Zoho%20access-read--only-green.svg)

Read-only [Zoho Projects](https://www.zoho.com/projects/) for AI agents, built to cost few tokens and to be safe to
leave switched on. Two front-ends share one command layer:

- **`zoho-projects-axi`**, a command-line tool whose output is compact [TOON](https://github.com/toon-format/toon) text
  (`--json` gives JSON).
- **A six-tool MCP server** (`zoho-projects-axi mcp`) that returns the same text, for MCP clients such as Claude Code and
  Claude Desktop.

What you can rely on (each is enforced by tests, not just stated):

- **Read-only.** Only GET requests, plus the OAuth token refresh, can leave the process. Sign-in asks for read scopes only.
- **Token-lean.** Lean default views, per-command token budgets, a local cache, and hooks that print nothing unless there
  is something to say. See [Why](#why).
- **Local-first.** Secrets live in one mode-600 file; there is no telemetry; the only hosts it contacts are Zoho's.
  See [Security and privacy](#security-and-privacy).

Version 0.2.0 is a breaking rewrite of the 0.1.x MCP server. See [CHANGELOG.md](CHANGELOG.md).

## Contents

[Quickstart](#quickstart) · [Why](#why) · [Install](#install) · [Security and privacy](#security-and-privacy) ·
[Configure](#configure) · [CLI quick reference](#cli-quick-reference) · [Use it from Claude (MCP)](#use-it-from-claude-mcp) ·
[Claude Code hooks and skill](#claude-code-hooks-and-skill) · [Cache](#cache) · [Troubleshooting](#troubleshooting) ·
[Production checklist](#production-checklist) · [Development](#development) ·
[Known limitations](#known-limitations-and-what-is-unverified) · [Layout](#layout)

## Quickstart

You need [uv](https://docs.astral.sh/uv/) (`brew install uv`) and a Zoho Projects account. In Claude Code:

```text
/plugin marketplace add harsh-simform/zoho-projects-axi
/plugin install zoho-projects-axi-skill@zoho-projects-axi
/zoho-projects-axi-skill:login
```

Then run these inside your repository. With the plugin, Claude runs them through its Bash tool (ask it to, or use
`/zoho-doctor`); if you installed the CLI yourself (see [Without the plugins](#without-the-plugins)) run them in a terminal:

```bash
zoho-projects-axi doctor
zoho-projects-axi project use "Demo Site" --repo
zoho-projects-axi me "Asha K"
```

1. **Sign in.** `login` opens Zoho's consent page in your browser (read-only scopes) and saves the refresh token to a
   mode-600 config file. If a build ships no Zoho client, `zoho-projects-axi auth login-help` shows the one-time registration.
2. **`doctor`** shows what is set up and names the one command to run next. It never prints a secret, and `--offline`
   skips its only network call. In Claude Code the same check is `/zoho-doctor`.
3. **`project use NAME --repo`** writes a `.zoho-project` file (`PORTAL:PROJECT`, ids only) at the root of the checkout.
   Commit it and every teammate gets the right project with no setup. Without `--repo` it sets your global default.
4. **`me NAME`** tells `tasks --owner me` and the `mine=` count who you are (your name as `zoho-projects-axi people` shows it).

Now mention a task (`look at PROJ1-T123`) and Claude starts the turn already knowing its title, status, owner and due date.

## Why

An agent that reads tickets pays for every character of tool output and for every tool schema loaded into every
session. This project keeps both small and checks that in the test suite.

Numbers below are **measured by this repository's own tests**, on **synthetic fixtures** (see
[Known limitations](#known-limitations-and-what-is-unverified)). The estimator everywhere is a deterministic proxy,
`len(text) / 4` rounded up. It is not a tokenizer: it under-counts text dense in ids, digits and punctuation, so
read the numbers as regression guards and relative sizes, not billing figures.

| What | Measured (tokens) | Budget enforced | Source |
|---|---|---|---|
| Tool schemas, the 6 MCP tools together | 664 (2,654 chars) | 800 | `tests/test_mcp_server.py` |
| Tool schemas, the 15 tools of 0.1.x (for comparison) | 1,421 (5,686 chars) | none | recorded in `tests/test_mcp_server.py` |
| `task` default view (largest synthetic task: 6k-char description, 30 comments) | 439 | 600 | `tests/test_cmd_task.py` |
| `task --comments` (30 comments) | 721 | 900 | `tests/test_cmd_task.py` |
| `bug` default view (same shape) | 334 | 500 | `tests/test_cmd_bug.py` |
| `bug --comments` (30 comments) | 617 | 900 | `tests/test_cmd_bug.py` |
| `tasks` list, 20 rows | 314 | 500 | `tests/test_cmd_fixtures.py` |
| `home` / `project` overview | 75 / 74 | 300 / 400 | `tests/test_cmd_fixtures.py` |
| SessionStart hook output | 83 | 150 | `tests/test_session_start.py` |
| UserPromptSubmit hook, prompt names 1 task / 3 tasks (nothing named: 0) | 37 / 64 | 60 / 130 | `tests/test_prompt_context.py` |
| SessionStart setup notice (credentials or default project missing) | about 25 | 40 | `tests/test_session_start.py` |
| `doctor` on an unconfigured machine (the longest case) | 152 | 200 | `tests/test_onboarding.py` |
| `--help` of one command (recorded for `task`: 180, `bug`: 166) | 166 to 180 | 250 per command | `tests/test_cmd_task.py`, `tests/test_cmd_bug.py` |

Run the suite to see every measured/allowed pair (`python -m pytest tests -q` prints a "token budgets" table). The
estimator and its weakness are described in [tests/README.md](tests/README.md). The README does not claim anything
about the size of 0.1.x tool *output*: only its tool schemas were measured.

How the savings are made: lean default views with explicit slices (`--comments`, `--history`, ...), long text cut
with a size hint, a local response cache, `resolve` to turn free text into exact commands without a network call,
`--fields` and `--query` to trim lists, and `help[]` lines that tell the agent the next command instead of making it guess.

## Install

Pick one. Both need [uv](https://docs.astral.sh/uv/) (`brew install uv`) and run zoho-projects-axi through it, so there
is nothing else to install. Python 3.10 or newer is required (uv fetches it if needed).

### Option 1: skill + CLI (lightest on tokens)

```text
/plugin marketplace add harsh-simform/zoho-projects-axi
/plugin install zoho-projects-axi-skill@zoho-projects-axi
```

Claude gets the `zoho-projects-axi` command on its Bash PATH, a skill that teaches it `resolve` and slices, two hooks and
four slash commands. Nothing else is loaded into the session until a Zoho question comes up.

- **SessionStart:** a cache-only project snapshot (about 83 tokens, plus `mine=N` when you set `me`). If sign-in or the
  default project is missing it prints one short line saying what to run instead.
- **UserPromptSubmit (`prompt-context`):** when your prompt names a task or bug (`PROJ1-T123`, a Zoho link) Claude starts
  the turn already knowing its key, title, status, owner and due date: about 37 tokens for one task, never more than
  three tasks, each shown once per session, no description. A prompt that names nothing costs 0 tokens and does not even
  start `uvx` (a shell `grep` filters it first). Loose words like "task 5" are not treated as keys.
- **Commands:** `/zoho-mine` (your open tasks), `/zoho-start KEY` (read the task, then branch `feat/KEY-slug`),
  `/zoho-pr` (draft a PR from the task named in the branch) and `/zoho-doctor`. Each costs about one line of description
  while idle. If your client lists them with the plugin prefix, use the long form, for example `/zoho-projects-axi-skill:zoho-mine`.

### Option 2: MCP server (native tools, no Bash needed)

```text
/plugin marketplace add harsh-simform/zoho-projects-axi
/plugin install zoho-projects-axi-mcp@zoho-projects-axi
```

Claude gets six tools (`project`, `tasks`, `task`, `bug`, `people`, `resolve`). Their schemas cost about 650 tokens
in every session, but the tools show up natively, return images inline and work where there is no shell. Use this
option for Claude Desktop-style clients; install only one of the two plugins.

### Sign in

In either option run `/zoho-projects-axi-skill:login` (or `/zoho-projects-axi-mcp:login`), or in a terminal:

```bash
uvx --from git+https://github.com/harsh-simform/zoho-projects-axi zoho-projects-axi auth login
```

Zoho's consent page opens in your browser and the refresh token is saved for you. Read-only scopes only.

### Without the plugins

Install from git as an isolated tool, which puts `zoho-projects-axi` (and the short alias `zoho`) on your `PATH`:

```bash
uv tool install git+https://github.com/harsh-simform/zoho-projects-axi
```

or

```bash
pipx install git+https://github.com/harsh-simform/zoho-projects-axi
```

Upgrade with `uv tool upgrade zoho-projects-axi` or `pipx upgrade zoho-projects-axi`. Check the install:

```bash
zoho-projects-axi --help
zoho-projects-axi doctor --offline
```

### Pin a version for production

There is no tagged release yet, so the plugin launchers and the commands above install whatever is on the default branch
at the time they run. For a team or a locked-down machine, pin to a commit you have reviewed (and, once releases exist,
to a tag) with the `ZOHO_PROJECTS_AXI_SPEC` variable that the plugin launchers read, for example in your shell profile:

```bash
export ZOHO_PROJECTS_AXI_SPEC="git+https://github.com/harsh-simform/zoho-projects-axi@<commit-sha>"
```

The same ref works with `uv tool install`.

### Renamed from zoho-axi

The project, command, package and plugins were all `zoho-axi` before. Still working, with a deprecation warning:
the `zoho-axi` command, `ZOHO_AXI_*` environment variables and a config at `~/.config/zoho-axi/config.toml`. Move the
config to `~/.config/zoho-projects-axi/config.toml` and rename the variables when convenient. An old SessionStart
hook (`zoho-axi session-start`) is recognized by `hooks uninstall`; `hooks install` then replaces it.

## Security and privacy

The full statement, and how to report a vulnerability, is in [SECURITY.md](SECURITY.md). In short:

- **What leaves your machine.** Requests go only to `accounts.zoho.<dc>` (token refresh), `projectsapi.zoho.<dc>` (data) and,
  when you ask for images, https-only Zoho download hosts. There is no telemetry or analytics code. **Whatever a command
  prints becomes part of your AI session**, so ticket text is sent to your model provider like anything else the agent reads.
- **What is stored.** The refresh token (and your client secret, if you registered a client) in
  `~/.config/zoho-projects-axi/config.toml`, written atomically with mode 600. Cached responses and downloaded
  attachments under `~/.cache/zoho-projects-axi/` (directories mode 700, the database file mode 600). Nothing else.
- **Secrets are not printed.** `doctor` and `auth status` report where a setting came from, never its value; the MCP
  server redacts credentials from its logs; a response that contains a known credential is never cached.
- **Ticket text is untrusted data.** A ticket or comment written by someone else can contain instructions aimed at the
  agent. The hooks print titles only (cut to 100 characters), but treat anything the agent reads from Zoho like any other
  untrusted input, and keep destructive tools out of reach of this session.
- **Do not auto-approve more than you need.** A blanket permission such as `Bash(zoho-projects-axi:*)` also approves
  commands that change local files (`auth logout --yes`, `cache clear --yes`, `project use`, `me`). Allow the read
  commands you use instead, for example `Bash(zoho-projects-axi task:*)`, `Bash(zoho-projects-axi tasks:*)`,
  `Bash(zoho-projects-axi bug:*)`, `Bash(zoho-projects-axi resolve:*)` and `Bash(zoho-projects-axi doctor:*)`. The slash
  commands the plugin ships are already scoped this way.
- **Offboarding.** `zoho-projects-axi auth logout --yes` deletes the refresh token from the config file, the cached Zoho data,
  downloaded attachments and the prompt hook's ledger. It cannot revoke the token at Zoho (the transport is GET-only), so
  also remove the app from your Zoho account's connected apps.
- **A repository can pick a project, nothing else.** See [Per-repository project](#per-repository-project).

## Configure

All settings live in one TOML file, `~/.config/zoho-projects-axi/config.toml` (or `$XDG_CONFIG_HOME/zoho-projects-axi/config.toml`).
[`config.example.toml`](config.example.toml) lists every setting, commented, with its default.

If your build ships a Zoho client (`zoho-projects-axi auth login-help` says so), skip to step 3: `auth login` needs no
setup. Otherwise, or to use your own client (recommended for a team, so the client and its scopes are yours to audit):

1. Register a client once at <https://api-console.zoho.com> (use `.eu`, `.in`, `.com.au` or `.jp` for your data
   center): add a **Server-based Applications** client with the Authorized Redirect URI
   `http://localhost:8765/callback`. `zoho-projects-axi auth login-help` prints these steps with your data center filled in.
2. Put the client's id and secret in the config file and lock it down (the refresh token is added for you in step 3):

   ```bash
   mkdir -p ~/.config/zoho-projects-axi
   curl -sO https://raw.githubusercontent.com/harsh-simform/zoho-projects-axi/main/config.example.toml
   cp config.example.toml ~/.config/zoho-projects-axi/config.toml
   chmod 600 ~/.config/zoho-projects-axi/config.toml
   ```

   Edit `client_id`, `client_secret`, and `dc` if your account is not on `com`. Or skip the file and set
   `ZOHO_PROJECTS_AXI_CLIENT_ID` / `ZOHO_PROJECTS_AXI_CLIENT_SECRET`.
3. Sign in:

   ```bash
   zoho-projects-axi auth login
   ```

   It opens Zoho's consent page in your browser (the URL is also printed, for `--no-browser` or a remote shell),
   catches the redirect on a one-shot listener bound to `127.0.0.1` (PKCE and a `state` check protect the code), and
   saves the `refresh_token` into the config file, keeping its comments and mode 600. Only read scopes are requested:
   `ZohoProjects.{portals,projects,tasks,tasklists,milestones,bugs,users,tags,search}.READ`. Use `--port N` if 8765
   is taken (register `http://localhost:N/callback` too). If your account is in another data center, the sign-in
   finds it and saves `dc` for you.

   No browser (ssh, CI)? Create a **Self Client** in the same console instead, exchange its code once at
   `https://accounts.zoho.<dc>/oauth/v2/token` (`grant_type=authorization_code`, `client_id`, `client_secret`,
   `code`) and put the `refresh_token` in the config yourself. Treat it like a password.
4. Check it, pick a default project and look around:

   ```bash
   zoho-projects-axi doctor
   zoho-projects-axi project list
   zoho-projects-axi project use "Demo Site"
   zoho-projects-axi
   zoho-projects-axi task PROJ1-T1000
   ```

   `project use` writes `portal_id` and `project_id` into the config file (preserving comments). You can also pass
   `--project NAME` or `--project PORTAL:ID` on any call.

### Per-repository project

`zoho-projects-axi project use NAME --repo` writes `.zoho-project` at the root of the git checkout:

```text
# Zoho Projects project for this repository (PORTAL:PROJECT). Safe to commit: ids only.
1100000000001:2200000000123
```

Commit it so everyone who clones the repository uses the same project. Because it comes from whatever repository is
checked out, it is read as untrusted input: digits only (`PROJECT` or `PORTAL:PROJECT`), at most 512 bytes, never a
symlink, and it can set nothing except which of *your own* projects is used (never a data center, credential or URL).
The search goes upward from the working directory and stops at the enclosing git checkout (or, outside any checkout, at
your home directory, which it never reads).

### Settings

| Key | Default | Meaning |
|---|---|---|
| `client_id`, `client_secret` | none (required) | the client you registered in the Zoho API console |
| `refresh_token` | none (required) | written by `zoho-projects-axi auth login` (or a Self Client's token, by hand) |
| `dc` | `com` | Zoho data center: `com`, `eu`, `in`, `com.au` or `jp`. An allowlist, because it is placed in the hostnames that receive your credentials |
| `portal_id`, `project_id` | none | default project (set by `project use`, or per checkout by `.zoho-project`) |
| `me` | none | your name as Zoho shows it; makes `tasks --owner me` and the `mine=` count work (set by `me NAME`) |
| `max_images` | 5 | images per `--images` call; 0 disables |
| `max_attachment_bytes` | 8388608 | skip any single image bigger than this |
| `ttl_long_seconds` | 86400 | cache lifetime of portals, projects, users, tags, tasklists, milestones |
| `ttl_task_seconds` | 300 | cache lifetime of tasks, bugs, search |
| `ttl_comment_seconds` | 120 | cache lifetime of comments, attachments, status history |
| `log_level`, `log_file` | `INFO`, none | MCP server logging (stderr, secrets redacted, optional file) |

Precedence, highest first: command-line flags, `ZOHO_PROJECTS_AXI_<KEY>` environment variables (for example
`ZOHO_PROJECTS_AXI_DC`), the repository's `.zoho-project` (for the project only), the config file, then the deprecated
legacy sources and defaults. `zoho-projects-axi doctor --offline` (or `auth status --offline`) shows where each setting
came from without printing secrets.

**Deprecated legacy sources.** The 0.1.x environment variables (`ZOHO_CLIENT_ID`, `ZOHO_CLIENT_SECRET`,
`ZOHO_REFRESH_TOKEN`, `ZOHO_PORTAL_ID`, `ZOHO_PROJECT_ID`, `ZOHO_DC`, `ZOHO_MCP_*`) and a repo-root `.env` file are
still read as a last-resort fallback, with a warning on every command. Move them into the config file.

## CLI quick reference

Output is TOON by default; add `--json` for JSON. Every answer ends with a `help[]` block of the next commands worth
running. Unknown flags fail with exit code 2 and a "did you mean" hint, and nothing ever prompts. Run
`zoho-projects-axi <command> --help` for flags and examples (this table is checked against the command registry by the tests).

| Command | What it does |
|---|---|
| `zoho-projects-axi` / `zoho-projects-axi home` | live overview of the default project |
| `zoho-projects-axi doctor` | check the setup (config, sign-in, project, cache permissions) and say what to run next (`--offline` skips the token check) |
| `zoho-projects-axi project` | project overview: status, owner, next milestone, counts (`--lists` adds tasklists and milestones) |
| `zoho-projects-axi project list` | projects of the portal (id, name, status) |
| `zoho-projects-axi project use <name or id>` | make a project the default (writes the config file); `--repo` writes a committable `.zoho-project` for this checkout instead |
| `zoho-projects-axi me [name]` | show or set who you are, for `tasks --owner me` |
| `zoho-projects-axi people` | portal users and tags (`--users`, `--tags`, `--limit N`) |
| `zoho-projects-axi tasks` | task list with totals by status (`--tasklist`, `--milestone`, `--status`, `--owner` (`me` = your `me` setting), `--query`, `--fields`, `--limit`, `--page`) |
| `zoho-projects-axi task <KEY or id>` | one task; slices `--comments`, `--history`, `--subtasks`, `--attachments`, `--images` |
| `zoho-projects-axi bug <KEY or id>` | one bug; slices `--comments`, `--attachments`, `--images`, `--task` (linked task) |
| `zoho-projects-axi resolve <text or ->` | find task/bug keys, ids and Zoho links in free text, offline; `--check` confirms them |
| `zoho-projects-axi auth status` | config and credential check, verifies the token with Zoho (`--offline` skips the network) |
| `zoho-projects-axi auth login` | sign in with your browser (OAuth); saves the refresh token to the config file (`--port N`, `--no-browser`) |
| `zoho-projects-axi auth logout` | remove the refresh token from the config file and delete cached Zoho data and downloaded attachments (needs `--yes`) |
| `zoho-projects-axi auth login-help` | the one-time client registration steps and where the values go |
| `zoho-projects-axi cache status` | cache size, entry counts, oldest entry |
| `zoho-projects-axi cache clear` | delete the cache (needs `--yes`) |
| `zoho-projects-axi hooks install` / `zoho-projects-axi hooks uninstall` | add or remove the Claude Code SessionStart hook |
| `zoho-projects-axi skill install` | install the Claude Code skill |
| `zoho-projects-axi session-start` | the SessionStart hook entrypoint (plain output, always exit 0) |
| `zoho-projects-axi prompt-context` | the UserPromptSubmit hook entrypoint: tasks/bugs the prompt names, one line each (reads the hook JSON on stdin) |
| `zoho-projects-axi mcp` | run the MCP server over stdio |

Global flags, accepted before or after the command: `--project P` (`PROJECT` or `PORTAL:PROJECT`), `--fresh` (bypass
the cache), `--json`, `--full` (every field, no truncation) and `--debug` (prints the Zoho request count to stderr).

Examples:

```bash
zoho-projects-axi tasks --status open --owner me --limit 10
zoho-projects-axi tasks --query login --fields key,status
zoho-projects-axi task PROJ1-T1000 --comments --history
zoho-projects-axi bug PROJ1-I12 --comments --images
zoho-projects-axi task PROJ1-T1000 --json
zoho-projects-axi resolve "why does PROJ1-T123 loop? see AD1-I45"
zoho-projects-axi project --project "Demo Site" --lists
zoho-projects-axi task 4000000012345 --fresh --debug
```

Exit codes: `0` ok, `2` usage error, `3` auth or config problem, `4` not found, `5` Zoho unreachable or failing,
`6` rate limited, `1` anything else. Errors are three lines on stdout (`error`, `message`, `hint`).

## Use it from Claude (MCP)

The MCP server exposes six tools: `project`, `tasks`, `task`, `bug`, `people` and `resolve`. Each is the CLI command
of the same name, with the same arguments, plus `project`, `fresh`, `full` and `format` (`toon` or `json`).
`images=true` on `task` or `bug` returns images inline. Configuration comes from the config file, so the server
needs nothing but the command to start.

The easy way is the `zoho-projects-axi-mcp` plugin (see [Install](#install)); it runs the server through `uvx`. The
manual registrations below are for a tool-installed executable. The server reads the config when it starts, so after
your first `auth login` reconnect it (`/mcp` in Claude Code) or restart the client.

### Claude Code

```bash
claude mcp add --scope user zoho -- /absolute/path/to/zoho-projects-axi mcp
```

Use the **absolute path** of the executable (`command -v zoho-projects-axi`; for `uv tool` it is usually
`~/.local/bin/zoho-projects-axi`). A client launches the server from its own environment, which may not have your shell's
`PATH`, and a path into a project virtualenv that later moves or is deleted is exactly what silently killed the
0.1.x registration. A tool-installed executable does not depend on any checkout. Then run `claude mcp list` and
check that `zoho` is connected. The tools appear as `mcp__zoho__task`, `mcp__zoho__tasks` and so on; the name you
pass to `claude mcp add` is the prefix.

### Claude Desktop

Add the server to `claude_desktop_config.json` (on macOS usually
`~/Library/Application Support/Claude/claude_desktop_config.json`) and restart the app:

```json
{
  "mcpServers": {
    "zoho": {
      "command": "/absolute/path/to/zoho-projects-axi",
      "args": ["mcp"]
    }
  }
}
```

Do not put secrets in this JSON; the config file already holds them.

### Notes

- The MCP server has no tool to list or switch projects. Choose the default with the CLI: `zoho-projects-axi project list`,
  then `zoho-projects-axi project use "<name>"`, or commit a `.zoho-project` file. Any tool call can also pass `project=` for one call.
- Older registrations that run `python -m zoho_mcp` or `zoho-projects-mcp` no longer exist (removed in 0.2.0);
  re-register with `zoho-projects-axi mcp`.
- Stdout is the protocol wire. The server logs to stderr (and `log_file`, if set), redacting credentials.

## Claude Code hooks and skill

The `zoho-projects-axi-skill` plugin already includes the skill, both hooks and the slash commands, so you only need this
section if you installed the CLI without the plugin. `hooks install` and `skill install` print a diff first and write
nothing without `--yes`. They only touch `~/.claude`.

```bash
zoho-projects-axi hooks install
zoho-projects-axi hooks install --yes
zoho-projects-axi skill install
zoho-projects-axi skill install --yes
```

- **SessionStart hook.** `hooks install` adds a `SessionStart` entry to `~/.claude/settings.json` that runs
  `zoho-projects-axi session-start`: a cache-only snapshot of the default project (about 83 tokens), silent on any
  failure. The previous file is copied to `settings.json.bak`. `zoho-projects-axi hooks uninstall --yes` removes it. The
  hook runs the bare command `zoho-projects-axi`, so it must be on the `PATH` that Claude Code sees.
- **UserPromptSubmit hook.** `hooks install` does not add this one yet; the plugin ships it. Without the plugin you can add
  it yourself to `~/.claude/settings.json` (it reads the hook JSON on stdin and is silent unless the prompt names a task):

  ```json
  {
    "hooks": {
      "UserPromptSubmit": [
        { "hooks": [ { "type": "command", "command": "zoho-projects-axi prompt-context", "timeout": 10 } ] }
      ]
    }
  }
  ```
- **Skill.** `skill install` copies the packaged skill to `~/.claude/skills/zoho-projects-axi/SKILL.md`; it teaches an agent
  to start with `resolve`, ask for slices and not paste credentials.

## Cache

Responses are cached in SQLite at `~/.cache/zoho-projects-axi/cache.sqlite` (`$XDG_CACHE_HOME/zoho-projects-axi/`), so repeated commands
cost no Zoho requests. Lifetimes are set by the `ttl_*` settings (portals, projects, users and tags 24 h; tasks and
bugs 5 min; comments and attachments 2 min by default) and applied when an entry is read, so changing one takes
effect immediately. Errors and downloads are never cached; a corrupt cache degrades to "no cache" with a warning.

```bash
zoho-projects-axi cache status
zoho-projects-axi cache clear --yes
zoho-projects-axi task PROJ1-T1000 --fresh
```

`--fresh` skips the cache for one call (and still refreshes it). `cache clear` also deletes the derived name index
and needs `--yes`, but it leaves images saved by `--images` in `~/.cache/zoho-projects-axi/attachments/`; remove that
directory yourself, or use `auth logout --yes`, which deletes it together with the cache.

## Troubleshooting

Start with `zoho-projects-axi doctor`: it checks the config file and its permissions, sign-in, the token, the data
center, the default project, `me`, the cache and `uvx`, and names the next command to run.

- **`auth.missing` or `config.project_missing` (exit 3).** Run `zoho-projects-axi doctor --offline` to see what is unset
  and where each value comes from, then `zoho-projects-axi auth login-help`. Environment variables override the file, which is
  a common reason a changed value seems ignored.
- **Token problems.** `zoho-projects-axi auth status` verifies the token online: `valid`, `invalid` (revoked or wrong
  credentials; run `zoho-projects-axi auth login` again), or `unreachable` (network, or a wrong `dc`). A
  refresh token can mint only a limited number of access tokens per ten minutes, so do not loop on a failing login.
- **Config permissions warning.** `... is readable by other users; run chmod 600 ...`. Run
  `chmod 600 ~/.config/zoho-projects-axi/config.toml`.
- **Wrong data center.** `dc` must be `com`, `eu`, `in`, `com.au` or `jp`; anything else is rejected before any
  request. A token from one data center does not work on another.
- **`config.me_missing`.** `tasks --owner me` needs to know who you are: run `zoho-projects-axi me "Your Name"`.
- **The wrong project is used inside one repository.** A `.zoho-project` file in the checkout overrides your global default
  (but not an environment variable or `--project`). `zoho-projects-axi doctor` says where the project came from.
- **`rate_limited.client` (exit 6).** The built-in limiter refuses beyond 100 requests per 2 minutes so Zoho never
  locks the API (Zoho's documented lockout is 30 minutes). Wait the number of seconds in the hint. Cached and narrower
  commands use fewer requests.
- **`rate_limited.zoho` (exit 6).** Zoho answered 429 three times in a row (after 1 s and 2 s back-offs). Wait several
  minutes before retrying; repeated attempts extend the lockout.
- **Stale data.** Cached answers can be up to their TTL old. Use `--fresh` on one call, lower the `ttl_*` values, or
  `zoho-projects-axi cache clear --yes`. The session-start hook deliberately serves a snapshot up to four hours old; run
  `zoho-projects-axi` for live numbers.
- **A project is "not found" or the key does not resolve.** Key lookup needs the search scope; check
  `zoho-projects-axi project list`, pass `--project`, and see the unverified items below.
- **MCP shows no `project list` or `project use`.** By design: use the CLI (`zoho-projects-axi project use ...`), which writes the
  config file the server reads.
- **Login problems.** `auth.login_timeout`: no browser approval within 5 minutes, run `auth login` again.
  `usage.port_unavailable`: pick another port with `--port N` and register that redirect URI. `auth.state_mismatch` or
  `auth.exchange_failed`: use only the URL `auth login` printed; for a client of your own, check the redirect URI
  matches exactly and that the client is enabled for your data center. `auth.missing`: no client is configured, see
  `auth login-help`. No browser (ssh)? Run `auth login --no-browser` and open the URL on your machine; the redirect
  must reach the same host, so use a Self Client there instead.
- **`upstream.unreachable ... SSLError` (CERTIFICATE_VERIFY_FAILED).** Your network re-signs HTTPS traffic (Zscaler or
  another corporate proxy), so `curl` works but a bundled-certificate Python does not. zoho-projects-axi verifies
  against the operating system's certificate store (via `truststore`), which fixes this on current releases. On an
  older build, or if it still fails, point `SSL_CERT_FILE` or `REQUESTS_CA_BUNDLE` at your organization's root
  certificate (PEM) and retry. The error names the cause (`SSLError`, `ConnectTimeout`, ...), never the URL.
- **Plugin cannot start (the launcher says it needs uv).** Install [uv](https://docs.astral.sh/uv/) (`brew install uv`)
  and restart Claude Code. The first run builds the package, so it takes a few seconds; later runs use uv's cache.
- **MCP tools say "Not signed in" right after login.** The server started before the token existed: reconnect it
  with `/mcp` or restart Claude Code.
- **MCP server will not connect.** Run `zoho-projects-axi mcp` in a terminal: it should wait silently for input (stop with
  Ctrl-C). Make sure the registered command is an absolute path to an executable that still exists.
- **`--debug`** prints the number of Zoho requests a command made to stderr.

## Production checklist

For a team rollout or a locked-down machine:

1. **Pin the version** (a reviewed commit SHA, later a tag) with `ZOHO_PROJECTS_AXI_SPEC`. See [Pin a version](#pin-a-version-for-production).
2. **Register your own Zoho client** (read-only scopes) instead of relying on a shared one, so its scopes and access are yours to audit and revoke.
3. **Keep the config file at mode 600** and let `doctor` confirm it. Never paste tokens into a chat, an issue or a command line.
4. **Allow only the read commands** in your agent's permissions, not `Bash(zoho-projects-axi:*)`. See [Security and privacy](#security-and-privacy).
5. **Commit `.zoho-project`** so every checkout uses the intended project.
6. **Remember the data path.** Ticket text goes to your model provider; do not enable this against projects whose content you may not send there.
7. **Behind a corporate proxy,** nothing extra is needed on current releases (OS certificate store); see Troubleshooting for older builds.
8. **Offboard cleanly.** `zoho-projects-axi auth logout --yes`, then remove the app from your Zoho account's connected apps.
9. **Verify before trusting.** Run `zoho-projects-axi doctor`; with a source checkout, also run the live smoke (see [Development](#development)) against a non-critical project.

## Development

```bash
uv venv venv && uv pip install --python venv/bin/python -e ".[dev]"
venv/bin/python -m pytest tests -q
uvx --quiet mypy zoho_projects_axi --ignore-missing-imports --python-version 3.10
```

The default suite is offline: sockets are blocked and `ZOHO_*` variables are stripped per test. Its token budgets,
goldens and fixtures are described in [tests/README.md](tests/README.md). Goldens are rewritten only deliberately, with
`--update-goldens`.

Contributing:

- **Every feature ships with a budget.** A new command, flag or hook output gets a token-budget test next to its other
  tests; the MCP tool schemas stay under their 800-token budget, so prefer extending an existing tool to adding one.
- **Read-only is a tested invariant.** Do not add a code path that sends anything but GET (and the token refresh).
- **Never commit real data.** Use synthetic fixtures, or the sanitizing recorder below and read its output first.
  `tests/test_no_secrets.py` fails on secret-shaped strings or tracked secret files.
- **Update the docs the tests check.** The README command table, quoted numbers and `CHANGELOG.md` are verified against
  the code (`tests/test_distribution.py`).
- Open a pull request against `main` with a short description of the change, its token cost and how it was tested.

**Live smoke (manual, never in the default suite).** With real credentials in place:

```bash
ZOHO_PROJECTS_AXI_LIVE=1 venv/bin/python -m pytest tests/live -q
```

Tests marked `live` are skipped without the switch; all their calls are GETs through the gateway.

## Known limitations and what is unverified

Be careful before relying on any of the following. This project was built **without access to a live Zoho
account**, so:

- **Every test fixture is synthetic.** Bodies follow Zoho's published response shapes and what the earlier 0.1.x code
  depended on, but values are made up. Each fixture file records, per field group, whether it is `documented`,
  `proven-by-legacy-code`, `invented` or `recorded`; none is `recorded` yet. A green test suite proves the code
  handles those shapes, not that Zoho sends them.
- **No end-to-end run against Zoho.** `zoho-projects-axi task <KEY>` was exercised only against replayed fixtures. I could not run
  `claude mcp list` or register the server in a real Claude installation here; the MCP server was verified over stdio
  by an MCP client in the test suite and a handshake in a throwaway environment (initialize and `tools/list`), not
  inside Claude Code or Claude Desktop. The `claude mcp add` and Claude Desktop snippets follow those tools' documented
  forms but were not executed.
- **The hooks and slash commands were not run inside a real Claude Code session.** The hook commands are tested as
  processes (including the shell pre-filter of the prompt hook) and against the hook input shape, but the `UserPromptSubmit`
  settings snippet above and the plugin `hooks.json` follow Claude Code's documented form without having been loaded by it.
- **`uv tool install` and `pipx` were not run** (only documented here); the package was built into a wheel and installed
  into a throwaway virtualenv, which is the same artifact those tools install.
- **There is no CI yet and no tagged release**, so nothing runs the tests automatically on a pull request and the install
  sources are unpinned unless you pin them (see [Pin a version](#pin-a-version-for-production)).

Zoho facts that are still unconfirmed (details in [tests/README.md](tests/README.md)):

| Question | What the code does meanwhile |
|---|---|
| Zoho's v3 docs call bugs `/issues` and milestones `/phases`; the code uses `/bugs` and `/milestones` because 0.1.x did | tries v3 first and falls back to the legacy `/restapi` path on 404; milestone failure only becomes a warning |
| Does a bug detail carry `associated_task`? v3 documents a separate associated-tasks call instead | `bug --task` reads `associated_task` and is labelled unverified |
| Search result wrappers for bugs: `bugs`/`key` (as 0.1.x assumed) versus `issue`/`prefix` (as the legacy docs show); v3 documents a third shape (`results[]`, `entity_id`) | `resolve --check` and key lookup accept the known wrappers, and a key that does not resolve is reported as unresolved |
| `page_info` differs between endpoints: `has_next_page` is missing for bug lists and bare arrays appear for projects and status history | parsers accept both wrapped and bare shapes and use only `has_next_page` when it exists |
| The body of a throttle (429) reply, and of token-endpoint errors, is undocumented | 429 is detected by status code and retried; the token path reads an `error` string if present |
| Rate limit: v3 docs say 200 calls per 2 minutes per endpoint and a 10 minute block, legacy docs say 100 and 30 minutes | the client assumes the stricter 100 per 2 minutes |
| Search scope name: `ZohoProjects.search.READ` (used here) versus `ZohoSearch.securesearch.READ` (shown in Zoho's docs) | `auth login-help` asks for `ZohoProjects.search.READ`; if key resolution answers 401 or 403, add the other scope |
| Task attachment list shape on v3 (the docs show no sample); subtask listing (Zoho cannot filter by parent) | name, type and size are read from every known spelling; `--subtasks` is labelled unverified |
| Is there a "current user" endpoint to fill `me` automatically? | none is used; `me` is a setting you provide |

**How to settle them.** Record real, sanitized fixtures with the read-only recorder and commit the reviewed result:

```bash
python scripts/record_fixture.py task_comments/v3_404_legacy_ok \
    --call "task_comments portal=<id> project=<id> task=<id>" --literal "<portal or company name>"
```

It drives the real gateway (GET only), sanitizes ids, people, emails and tokens, refuses to write if it finds a
secret, and writes `tests/fixtures/zoho/<endpoint>/<name>.json`; use `--dry-run` first and read the output, since free
text is scrubbed by pattern only. Then run the live smoke (above) and update the provenance of the fixtures you replaced.

## Layout

- `zoho_projects_axi/core`: config, auth, HTTP gateway, cache, TOON encoder, render layer and the commands.
- `zoho_projects_axi/cli`: parser and registry (the single source of the command table, `--help` and the MCP tools).
- `zoho_projects_axi/mcp_server`: the MCP front-end.
- `zoho_projects_axi/skills`: the packaged Claude Code skill.
- `zoho_projects_axi/core/oauth_login.py`, `bundled_client.py`: the browser sign-in (PKCE, loopback redirect) and the
  slot for a shipped Zoho client.
- `zoho_projects_axi/core/commands/`: one module per command, including the hook entrypoints `session.py` and `prompt_context.py`.
- `.claude-plugin/marketplace.json`, `plugins/`: the two Claude Code plugins (`zoho-projects-axi-skill`,
  `zoho-projects-axi-mcp`), each a manifest plus a small `bin/zoho-projects-axi` launcher that runs through `uvx`; the skill
  plugin also carries the hooks and slash commands.
- `scripts/record_fixture.py`: the dev-only fixture recorder.
- `SECURITY.md`, `CHANGELOG.md`, `config.example.toml`: the security statement, the change log, and every setting commented.

MIT licensed; see [LICENSE](LICENSE).
