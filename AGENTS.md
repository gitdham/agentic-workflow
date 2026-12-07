# Agent orchestration workspace

This directory is an orchestration workspace: the root repository plus any repositories nested beneath it, each with its own history, guidance, and checks.

Root-repository mechanical rules are checked by `python checks/run.py`; the pre-commit hook runs it, and each failure says how to fix the file.

## Docs map

- `docs/stacked-prs.md`: stacked pull request policy; read before branching, stacking, or force-pushing a pull request branch.
- `docs/agents-md-style.md`: rules and budget for writing any `AGENTS.md`; read when creating, growing, or reviewing one.

## Safety

- Only one writer may own a repository or working tree at a time, including across separate tasks; only an assigned worker edits PROJECTS.md.
- Ask the user before anything irreversible, anything that costs money, installs software, or pushes or publishes.
- Never force-push a pushed pull request branch without the user's per-occasion approval; see `docs/stacked-prs.md`.
