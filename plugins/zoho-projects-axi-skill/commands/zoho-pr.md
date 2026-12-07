---
description: Draft a PR from the Zoho task in the branch name
allowed-tools: Bash(zoho-projects-axi task:*), Bash(git branch:*), Bash(git log:*)
---

1. Read the task key (like `PROJ1-T123`) from `git branch --show-current`. If there is none, ask the user for it.
2. Run `zoho-projects-axi task KEY` and `git log --oneline origin/HEAD..HEAD`.
3. Print a draft only: title `KEY: <task title>`; body with a 1-3 bullet summary from the commits, a `Zoho: KEY` line and a test-plan checklist.
   Do not open the PR unless the user asks.
