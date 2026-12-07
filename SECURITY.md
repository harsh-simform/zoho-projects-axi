# Security

## Reporting a problem

Please use GitHub's **Report a vulnerability** button on this repository's Security tab (a private advisory), not a
public issue. Include the version, what you did and what you saw; do not paste real tokens.

## What this tool does and does not do

These are properties the test suite checks, not promises about Zoho:

- **Read-only.** The HTTP transport sends only GET requests, plus the OAuth token refresh. There is no code path that
  creates or changes anything in Zoho. Sign-in requests read scopes only.
- **Secrets stay in one file.** The refresh token (and client secret, if you registered your own client) live in
  `~/.config/zoho-projects-axi/config.toml`, written atomically with mode 600; a looser mode produces a warning
  (`zoho-projects-axi doctor` flags it). Environment variables `ZOHO_PROJECTS_AXI_*` override the file.
- **Secrets are not printed.** `doctor` and `auth status` report where a setting came from, never its value; the MCP
  server's log output redacts credentials; and a response that happens to contain a known credential is never written
  to the cache.
- **Local data.** Cached Zoho responses and downloaded attachments live under `~/.cache/zoho-projects-axi/`
  (directory mode 700, database mode 600). `zoho-projects-axi auth logout --yes` removes the refresh token from the
  config file and deletes all of it. It cannot revoke the token at Zoho: do that in your Zoho account's connected apps.
- **A repository can pick a project, nothing else.** `.zoho-project` (ids only, safe to commit) selects which of *your*
  projects a checkout uses. It is read as untrusted input: digits only, 512 bytes, no symlinks, searched upward only to
  the enclosing git checkout (or, outside one, your home directory, which it never reads), and it cannot set a data
  center, credential or URL.
- **Text from tickets is data.** Ticket titles and comments are shown to the AI agent as tool output. A ticket written by
  someone else can contain instructions aimed at the agent; treat what it says like any other untrusted input.

## Before you publish a fork or a release

- Keep `bundled_client.py`'s `CLIENT_ID` / `CLIENT_SECRET` empty unless the client is registered for this purpose: a secret
  shipped inside a distributed package is public to everyone who installs it.
- Pin the plugin shim's `ZOHO_PROJECTS_AXI_SPEC` to a release tag. An unpinned git source runs whatever is on the default
  branch the next time anyone starts the plugin.
- `tests/test_no_secrets.py` fails if a secret-shaped string or a typical secret file is tracked.
