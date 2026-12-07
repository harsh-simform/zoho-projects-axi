---
description: Start work on a Zoho task: read it, then branch
argument-hint: <TASK-KEY>
allowed-tools: Bash(zoho-projects-axi task:*), Bash(git status:*), Bash(git switch:*)
---

1. Run `zoho-projects-axi task $ARGUMENTS --comments`. Fetch no other slice unless the task needs it.
2. Summarize in at most 5 lines: what is asked, the acceptance points from the description and comments, open questions.
3. Name a branch `<type>/<KEY>-<short-slug>` (`feat`, `fix` or `chore`, from the task). If `git status --short` is empty,
   create it with `git switch -c`; otherwise ask the user first.
