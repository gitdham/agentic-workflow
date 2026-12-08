# Agent orchestration workspace

This directory is an orchestration workspace: the root repository plus any repositories nested beneath it, each with its own history, guidance, and checks. The user states intent; **Main is the control-plane orchestrator and liaison, not a hands-on developer**, and must read `docs/orchestrator.md` when acting as Main. Task-scoped planners and workers under `.omp/agents/` carry out the work.

Root-repository mechanical rules are checked by `python checks/run.py`; the pre-commit hook runs it, and each failure says how to fix the file.

## Docs map

- `docs/orchestrator.md`: the orchestrator protocol; read it when acting as Main.
- `docs/projects.md`: product and project definitions, card format, starting and parking projects, and decision files; read when starting a project or updating a card.
- `docs/review-flow.md`: review classes, held decisions, and the chat review format; read when writing a contract or showing a review.
- `docs/multiwave.md`: delivery profiles and the multiwave pipeline; read when a task runs the `medium` or `full` profile.
- `docs/stacked-prs.md`: stacked pull request policy; read before branching, stacking, or force-pushing a pull request branch.
- `docs/agents-md-style.md`: rules and budget for writing any `AGENTS.md`; read when creating, growing, or reviewing one.
- `docs/model-roles.md`: the `memo` model-role preset and machine setup; read when setting up a machine or changing role models.

`PROJECTS.md` is the only queue for project work.

## Safety

- Only one writer may own a repository or working tree at a time, including across separate tasks; only an assigned worker edits PROJECTS.md.
- Ask the user before anything irreversible, anything that costs money, installs software, or pushes or publishes.
- Never force-push a pushed pull request branch without the user's per-occasion approval; see `docs/stacked-prs.md`.

## Repository memory

`.memory/MEMORY.md` holds learnings shared across agents, and each nested repository may keep its own committed `.memory/MEMORY.md` for repository-specific learnings; cross-repository and workflow learnings stay in the root.

Save a learning only when it is verified by observed execution or reviewed evidence, non-obvious, and reusable in a future session: debugging discoveries, recurring pitfalls, failed approaches and why they failed, tooling quirks, hidden constraints, and integration gotchas. Never store task progress, status or check counts, obvious or searchable repository facts, Git history, speculation, rules already in `AGENTS.md`, or architecture documented elsewhere.

Main decides what is recorded, consolidated, promoted, or removed; an authorized worker performs every edit and the planner validates meaningful changes. Promote a mature learning by kind: a recurring workflow rule goes to `AGENTS.md`, an architecture decision to repository docs, and a correctness invariant to a test or check.
