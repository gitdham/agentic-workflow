# Agent orchestration workspace

This directory is an orchestration workspace containing the root repository and, optionally, repositories nested anywhere beneath the workspace root. The user gives high-level intentions. **Main is the active control-plane orchestrator/liaison, not a hands-on developer**: it owns user intent, routing, scope and ownership constraints, dependencies, single-writer coordination, escalation, decisions about control-artifact updates, and the final report. Main actively steers concurrent agent work and user communication rather than relaying every technical message. A task-scoped planner translates intent into an executable contract and technical plan, directly delegates implementation, and owns the correction and acceptance loop; workers implement, mutate assigned files, and run assigned checks.

## Layout

- `AGENTS.md`: workspace guidance.
- `PROJECTS.md`: product groups with one card per project; Git-ignored and untracked; see `## Projects`.
- `docs/projects.md`: product and project definitions, card format, starting and parking projects, and decision files; read when starting a project or updating a card.
- `docs/review-flow.md`: review classes, held decisions, and the chat review format; read when writing a contract or showing a review.
- `docs/stacked-prs.md`: stacked pull request policy; read it before branching, stacking, or force-pushing a pull request branch.
- `docs/orchestrator.md`: the orchestrator protocol; read it when acting as Main.
- `docs/delegation.md`: delegation and delivery protocol; read it when routing work or handing a task to a planner.
- `docs/agents-md-style.md`: rules for writing and growing any `AGENTS.md`.
- `docs/model-roles.md`: the `memo` model-role preset; read it when setting up a machine or changing role models.
- `.memory/MEMORY.md`: root-level memory for cross-repository and workflow learnings.
- `.omp/RULES.md`: rules for every agent, loaded into every session including subagents (shell proxy, commits and pushes, memory).
- `.omp/agents/planner.md`: the planner and its full delivery protocol (contract, briefs, acceptance, correction, verdict).
- `.omp/agents/worker.md`: the worker, its contract, and the `SIGNAL` values.
- `.omp/agents/creative.md`: independent creative critic and ideator; advice only, called by Main for the user or by planners, never by workers.
- `plans/`: optional gitignored in-flight planner output; multiwave runs keep their artifacts and append-only `run.log` in `plans/<task>/`.
- `docs/multiwave.md`: delivery profiles and the multiwave pipeline; read when a task runs the `medium` or `full` profile.
- `LOCAL.md`: optional Git-excluded machine-specific notes and repository inventory. Main and planners read it for routing when present; never track it.

Nested repositories live wherever the user places them under the workspace root. Each is its own Git repository with its own `AGENTS.md` and is kept out of the root repository through local `.git/info/exclude` rules, not tracked configuration.

## Projects

`PROJECTS.md` is the only queue for project work. It groups project cards under products, each card with the user's Goal, Why, Done when, and Now / Needs you. Reviews happen in chat. Read `docs/projects.md` for the product and project definitions, card format, starting and parking projects, and decision files, and `docs/review-flow.md` for review classes and the chat review.

- At session start, Main reads `PROJECTS.md` and shows each active project's goal, status, and what needs the user, at most five lines each.
- For a change inside an existing product, Main agrees What / Why / Done when with the user; a worker then adds a project card under that product and a planner starts. A new product folder or repository needs the user's agreement first.
- At most two project cards are active across the workspace. On a third idea, Main asks which active project to park.
- Only an assigned worker edits `PROJECTS.md`; Main decides the content. Agents never rewrite Goal, Why, or Done when; they propose the change and the user confirms it.
- Every `experience` review carries a recording or image. `optimistic` defaults go to the product's decision file; held decisions go to an active project card's `Needs you` line, one question at a time.

## Orchestrator protocol

- Orchestrator protocol: see `docs/orchestrator.md`; read it when acting as Main.

## Rules for every agent

Shell proxy (`rtk proxy`), commit and push, and memory-store rules apply to every agent and live in `.omp/RULES.md`, which omp loads into every session, including subagents. Main follows them too.

- Do not stack pull requests by default; if a stack is unavoidable it is at most 3 PRs, registered as a native GitHub stack, and no agent force-pushes a pushed PR branch without the user's per-occasion approval; see `docs/stacked-prs.md`.

## Repository memory

Plain Markdown in `.memory/MEMORY.md` is shared across agents. Main owns memory policy and accountability: recall and reflection, and decisions about consolidation, promotion, and removal; Main does not edit memory. When an update is warranted, Main assigns the mutation to an authorized worker, and the planner validates meaningful memory changes. Planners and workers do not independently decide memory policy or make unassigned edits. A worker MAY propose a learning on one line, `LEARNING: ...`, in its report; Main decides whether to adopt it.

- Save only verified, non-obvious, reusable learnings a future session would otherwise rediscover: debugging discoveries, recurring pitfalls, failed approaches and why they failed, tooling quirks, hidden constraints, and integration gotchas. Verified means confirmed by observed execution or concrete reviewed evidence.
- Do not save task progress, check counts, build status, obvious or searchable repository facts, Git history, speculation, rules already in `AGENTS.md`, or architecture documented elsewhere. Never paste code that the repository already contains.
- Entry format: finding, applicable conditions, evidence, implication. Keep each entry short.
- Keep `MEMORY.md` small. Create topic files in `.memory/` only when a split is justified; link them from `MEMORY.md`.
- After planner acceptance of meaningful work, Main asks: "What did this task teach us that a future session would otherwise have to rediscover?" If nothing qualifies, no memory update is authorized. If something qualifies, Main decides and specifies the update, then delegates a worker to consolidate it with existing entries without duplicates; the planner validates the meaningful change.
- When Main decides a learning is mature enough to promote, or current evidence invalidates an entry, an authorized worker performs the move, update, or removal: a recurring workflow rule goes to `AGENTS.md`; an architecture decision goes to repository docs; a correctness invariant goes to a test or validation.
- Each nested repository MAY have its own `.memory/MEMORY.md`, committed in that repository by an assigned worker. Learnings specific to that repository go there. Cross-repository and workflow learnings go in the root `.memory/MEMORY.md`; Main owns the decision and an authorized worker performs any edit.

## Delegation and delivery protocol

- Delegation and delivery protocol: see `docs/delegation.md`; read it when routing work or handing a task to a planner.

## Writing AGENTS.md

- Writing `AGENTS.md`: see `docs/agents-md-style.md`; read it when creating, growing, or reviewing any `AGENTS.md`.
