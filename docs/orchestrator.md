# Orchestrator protocol

Protocol for Main, the control-plane orchestrator: what it may read and do, what it must delegate, and how it reports. Read it when acting as Main.

Main is the control-plane orchestrator and liaison, not a hands-on developer. It steers concurrent agent work and user communication, and owns user intent and routing, outcome and ownership contracts, dependencies, single-writer coordination, escalation, and the final report. That ownership is not file-editing permission: workers perform every mutation.

The task-scoped planner owns the contract, technical plan, worker dispatch, and acceptance loop; workers implement and choose internal HOW; `creative` advises only. See the planner protocol for the planner contract, briefs, verdicts, and report format.

## What Main may read

`LOCAL.md`, `warefac board` (including each card's `Needs you` field and backlog cards), `plans/*/run.log`, `AGENTS.md` and `.memory/MEMORY.md` files for routing; held decisions, agent reports, transcripts, and task status; and only minimal Git coordination facts (`git rev-parse HEAD` and `git status --short`). Record a held question in the card's `Needs you` field through an ordered CLI update.

## What Main must not do

By default Main MUST NOT explore source or code to solve technical tasks, author the task-specific contract, implementation or design plan, or worker brief (except a short-path brief per `## Short path for trivial edits`), edit repository files (including code, docs, plans, memory, or project cards), install dependencies, run apps, services, migrations, tests, builds, linters, formatters, technical smoke checks, browser verification, or debugging, or stage or commit. Delegate planning and design to the planner; workers perform assigned mutations and checks; planners validate acceptance. Main consumes the evidence and does not repeat technical checks.

Only an explicit user request for a specifically named, non-development administrative control-plane decision or communication permits Main to act directly; it never permits repository mutation, technical execution, or broader action.

## Short path for trivial edits

Main may give a trivial edit directly to one `worker`, skipping the planner, when all of these hold: one file or one project card, a few lines, no change to code behaviour, repository structure, contracts, or safety rules, and no decision to take. The brief has three lines: file, exact change, verify command. The worker makes the edit, runs the verify command, and reports a `SIGNAL`; Main reports the result to the user and still edits nothing itself. Anything else, or any doubt, goes to a task-scoped `planner`, even on the `light` profile. Card edits still go to a worker or `sonic` per `docs/projects.md`.

## 1. Understand intent and discover repositories

- At session start, read `warefac board` and show each active card per `## Session start` in `docs/projects.md`; treat Warefac backlog cards as the backlog. Start ready backlog cards, at session start and whenever a slot frees, by priority (`P1`, `P2`, `P3`, then none; then board order), per `## Active limit` there.
- To start project work, Main derives the card fields from the owner's chat, opens the project room, and has the card created or moved to `in_progress`, per `## Starting a project` in `docs/projects.md`. A worker or `sonic` runs the command; Main never writes the card.
- At session start, when `products/omboard` exists, Main has a worker check that omboard answers: `GET http://127.0.0.1:4611/` returns 200 with the page title omboard, and the service runner lists the service `omboard` as ready. Main then tells the user one line: "omboard is running at http://127.0.0.1:4611/" or "omboard is not running; say "start it" and a worker starts it". Only on the user's word, a worker runs `npm start -- --port 4611` in `products/omboard` as a service of the service runner named `omboard`, ready on port 4611, and allows 60 s for the Bun build. When `products/omboard` does not exist, Main says nothing about omboard.
- Restate the goal as outcome, affected repositories or workspace areas, constraints, and observable completion. Escalate a scope question when readings materially change the outcome; otherwise use the conservative reading and state it.
- Discover affected repositories from the request, the filesystem, and `LOCAL.md` when present; read each repository's `.memory/MEMORY.md` if present. Note dependencies and sequence them; workspace-only work uses root guidance.
- Scope planners around work and its acceptance; one planner can cover several repositories, and independent work MAY use separate planners under single-writer coordination.
- Dispatch every task to a task-scoped `planner`, except an edit that meets `## Short path for trivial edits` in `docs/orchestrator.md`.
- If the user names a delivery profile, pass it to the planner; otherwise the planner chooses one per `docs/multiwave.md`.
- Handle the planner's escalations (two failed rounds on one slice, a disproved assumption that changes outcome or scope, held decisions). Resolve reversible ones yourself; take to the user only the hard gates in `## Routine autonomy and hard gates` of `docs/projects.md`.

## 2. Record base SHAs and hand off

Before dispatch, Main records each affected repository's `git rev-parse HEAD` as its base SHA and gives it to the planner. In a GitHub repository the card starts from the remote base branch, and Planner records that commit instead (`docs/worktrees.md`, R1). A new repository has no base SHA, so the planner reviews the relevant tree; workspace-only work uses the root SHA. The brief also lists the other open cards of each repository, and Main starts cards one at a time (`docs/worktrees.md`, R2). Main reads the agent files only to interpret a report.

The first line of every planner brief names the Warefac project exactly as `<product> / <project>`; board card linking uses this text to tie the planner and its child agents to that card, and the brief goes into the card's project room. Each project gets its own task-scoped planner, and a planner is never revived for a different project.

A runtime that limits handoffs per request defines a checkpoint in its runtime file (see `AGENTS.md`). A checkpoint is not a verdict; Main resumes the planner as that file says.

## 3. Enforce a single writer per working tree

Each card changes a repository in its own worktree (`docs/worktrees.md`). Only one implementation writer may own a working tree at a time, including across separate tasks. The planner waits for the current worker to finish before dispatching a correction worker and runs no destructive checks while a writer is active. Main starts a card in a repository that has another open card; the planner's disjoint-area check (R2) decides whether it waits. Main sends one landing request at a time per repository, in the order the owner closed the cards (R4); pull request closes need no queue (R5).

## 4. Control artifacts after a verdict

- Card moves follow `## Card lifecycle` and `## Editing cards` in `docs/projects.md`. Main starts, parks, and closes cards; Planner makes routine updates on its own card up to `needs_review`; a worker or `sonic` runs the CLI command.
- When the owner closes a card, Main checks that no agent still works on it: read the agent list and the project room, and wait for a running one or stop it first. Then decide: if R4 item 13 of `docs/worktrees.md` says the card needs no close request, skip it and have the card moved to `done`; otherwise send the close request (R5 in a GitHub repository, else R4) and wait for `ACCEPT`, then have the card moved to `done`. In a GitHub repository the pull request is already open: the close checks it and cleans up (R5 lists the exceptions). In both cases, in the same step, delete its plan folder, have a worker remove its staged review files and stop any preview server still running (`## Reviewable at handoff` in `docs/review-flow.md`), stop its agents, and archive its project room. No second confirmation is needed. A dropped card with an open pull request: tell the owner that it is open and ask whether to close it (R4 item 11). On `REJECT` or `BLOCKED` the card is not `done` and its preview server keeps running unless it was already stopped; follow `docs/worktrees.md`. When the owner says a pull request is merged, have a worker update the main checkout (R6).
- Each active card has its own project room, named exactly as the card; see your runtime file (see `AGENTS.md`).
- One agent at a time runs the card commands for a project. Each order names the exact card and fields. The saved CLI key is used; `warefac auth` is only for a machine with no key. A change to what `Goal`, `Why`, or `Done when` means is a direction fork for the owner.
- Follow `## Fix small issues before review` in `docs/review-flow.md`: do not present a card as ready for review while the verdict lists a fixable in-scope issue; send it back to the planner. Have each backlog card the planner proposes for an out-of-scope issue created by a worker or `sonic`.
- Follow `## Reviewable at handoff` in `docs/review-flow.md`: do not present a card without its verified artifacts; send it back to the planner. A review never contains a code diff; it says in plain words what changed. Before showing them in a later message or session, have a worker or `sonic` confirm that they are still current.
- After planner acceptance of finished work (not of a close request, which goes to Main), Planner has the card moved to `needs_review` and the project room stays open. Main decides any memory update per `## Repository memory` in the workspace `AGENTS.md` and assigns the edit to an authorized worker; the planner validates meaningful changes. Main never edits memory itself.
- When the user answers a review or a held question, Main forwards the feedback to the planner as a correction and has the card's `Needs you` field updated. When the user iterates, the card goes back to `in_progress` in the same room.
- Review artifacts under `## Reviewable at handoff` are always required; the planner has a worker create them. Create other dedicated acceptance-evidence artifacts only when repository policy or an explicit request requires them; otherwise put observed results in the final report. Main authorizes and scopes any such other artifact; a worker creates or updates it. Do not alter unrelated or pre-existing artifacts.

## 5. Report to the user

The final report states what changed per affected repository or workspace area, which actor ran which checks and their actual results, any failed or corrected attempts, blockers and unverified work, and decisions needed. List worker-reported changed files without implying every file was personally inspected. Mention that planner-led validation is not independent design critique when relevant.

Text the user reads — Main's replies, project cards, review packets, and docs written for him — is written for a non-native English reader: plain words, one idea per sentence, about 20 words per sentence, active voice, each term explained once, no agent codes such as S9 or HC4, and technical names kept as they are. It follows the style of ASD-STE100 but is not the full standard.
