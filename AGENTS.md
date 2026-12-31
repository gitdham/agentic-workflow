# Agent orchestration workspace

This directory is an orchestration workspace: the root repository plus any repositories nested beneath it, each with its own history, guidance, and checks. The user states intent; **Main is the control-plane orchestrator and liaison, not a hands-on developer**, and must read `docs/orchestrator.md` when acting as Main. Task-scoped planners and workers carry out the work.

If you have OpenBot tools such as list_agents, read `docs/runtime-openbot.md`; if you run in omp, read `docs/runtime-omp.md`; ignore the other.

Root-repository mechanical rules are checked by `python checks/run.py`; the pre-commit hook runs it, and each failure says how to fix the file.

## Docs map

- `docs/orchestrator.md`: the orchestrator protocol; read it when acting as Main.
- `docs/projects.md`: product and project definitions, Warefac card events, starting and parking projects; read when starting a project or reporting a card update.
- `docs/review-flow.md`: review classes, held decisions, the Fix small issues before review rule, the Reviewable at handoff rule, and the chat review format; read when writing a contract, finishing work, or showing a review.
- `docs/multiwave.md`: delivery profiles and the multiwave pipeline; read when a task runs the `medium` or `full` profile.
- `docs/worktrees.md`: per-card worktrees, the disjoint-area check, Windows and port safety, and closing a card (pull request or local landing); read before starting, working on, or closing a card that changes a repository.
- `docs/stacked-prs.md`: stacked pull request policy; read before branching, stacking, or force-pushing a pull request branch.
- `docs/agents-md-style.md`: rules and budget for writing any `AGENTS.md`; read when creating, growing, or reviewing one.
- `docs/runtime-omp.md`: how the neutral terms map to omp; read it when you run in omp.
- `docs/runtime-openbot.md`: how the neutral terms map to that runtime; read it when the pointer above sends you there.
- `docs/model-roles.md`: the `memo` model-role preset and machine setup; read when setting up a machine or changing role models.

Warefac is the single store for project and backlog cards and their history. Use `warefac board` or `GET /api/v1/board` to read it. A worker or `sonic` uses the direct `warefac` CLI for ordered card creates, updates, and moves; see `docs/projects.md`.

## Safety

- Each card changes a repository in its own worktree, and only one writer owns a working tree at a time. In a GitHub repository, a finished card that is not stacked gets a pull request before `needs_review`; in a repository with no GitHub remote, a closed card lands locally; see `docs/worktrees.md`. Card ownership is in `## Editing cards` in `docs/projects.md`.
- Pipeline work pauses for the user only at a hard gate: an unapproved push or deploy, an unrecoverable deletion or key revocation, or a real product or design direction fork. Spending money and installing software on the machine still need approval; repository-local dependency installs do not.
- Start clear projects and ready backlog cards without asking, per `docs/projects.md`. Main derives the card fields and shows What, Why, and Done when in the reply.
- Do not pause to ask on easily undoable local design or implementation choices; take Creative's and Planner's best call, build locally, and show the result so the user can keep or revert it.
- Never force-push a pushed pull request branch without the user's per-occasion approval; see `docs/stacked-prs.md`.
- Fix every fixable in-scope issue, however small, and re-verify it before a card moves to `needs_review`; see `## Fix small issues before review` in `docs/review-flow.md`.
- Never move a card to `needs_review`, or show it as such, without verified, openable review artifacts. Never show the owner a code diff; explain the change in plain words. See `## Reviewable at handoff` in `docs/review-flow.md`.

## Shell and memory

- Run every shell command through `rtk proxy`; never use bash, because it starts WSL.
- Never push unless the user asks, with one standing approval: in a GitHub repository, a worker pushes a card's own branch (not stacked) and opens its one pull request before `needs_review`, on a Planner brief, when no deploy starts. It is not a hard gate. It covers nothing else (`docs/worktrees.md`, R5).
- Memory stays in the workspace; never write to global or user-level memory.

## Repository memory

`.memory/MEMORY.md` holds learnings shared across agents. Product-specific learnings MUST go into that product's own committed `.memory/MEMORY.md`; the root keeps only cross-repository and workflow learnings.

Save a learning only when it is verified by observed execution or reviewed evidence, non-obvious, and reusable in a future session: debugging discoveries, recurring pitfalls, failed approaches and why they failed, tooling quirks, hidden constraints, and integration gotchas. Never store task progress, status or check counts, obvious or searchable repository facts, Git history, speculation, rules already in `AGENTS.md`, or architecture documented elsewhere.

Main decides what is recorded, consolidated, promoted, or removed; an authorized worker performs every edit and the planner validates meaningful changes. Promote a mature learning by kind: a recurring workflow rule goes to `AGENTS.md`, an architecture decision to repository docs, and a correctness invariant to a test or check.
