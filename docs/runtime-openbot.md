# Runtime: OpenBot

Read this when you have OpenBot tools. The core docs use neutral words; this page maps each to OpenBot. On a clash, this file wins only for OpenBot.

| Neutral term | In OpenBot |
|---|---|
| the agent list | `list_agents` |
| the project room | one isolated OpenBot channel per active card (see below) |
| the planner protocol | the Planner agent profile |
| start an agent | `send_message` to that agent |
| stop an agent | `interrupt_agent` |
| run a shell command | through `rtk proxy`, never bash (it starts WSL) |
| board card linking | omboard reads Warefac card data from `/api/v1/board` |
| the service runner | no equivalent yet: a Worker starts a service with `rtk proxy npm start` |

## Project room

- Each active card has its own project channel in OpenBot, named exactly as the card (`<product> / <project>`), isolated, with Planner as lead and Worker, Sonic, Reviewer and Creative as members. Main is not a member.
- Main creates the channel when the card starts, and all work for that card runs there, so concurrent projects never share one chat.
- Briefs and reports for a card go through that card's channel. Do not send them to an agent by direct message instead.
- If an agent cannot take work from the channel, stop and tell the owner. Do not fall back to a direct message.
- Accepted work moves the card to `needs_review` and the channel stays open. When the owner iterates, the card goes back to `in_progress` in the same channel.
- When the owner closes the card, read `list_agents` and the channel for agents that still work on it. Then decide: if R4 item 13 of `docs/worktrees.md` says the card needs no close request, skip it and move the card to `done`; otherwise send the close request in the same channel (R5 in a GitHub repository, else R4), wait for `ACCEPT`, then move the card to `done`. In a GitHub repository the close checks the already open pull request and cleans up (R5 lists the exceptions). In both cases archive the channel without a second confirmation; if OpenBot blocks archiving in that turn, archive on the next owner message. Archiving is the removal OpenBot allows.

## Resource locks

`resources` is an optional list of locks on `channel_assign`, such as `workspace:<absolute path>`. Tasks whose locked paths overlap wait for each other, so a lock on a parent folder blocks everything below it.

- Planner never locks the workspace root, `products/`, or any other folder that contains `products/`. This applies to every card, `workspace-setup` cards included.
- Root-checkout work (an exception card, `docs/worktrees.md` R1 item 3): lock only the specific non-product folders the task changes (for example `docs` or `openbot`), or omit `resources` when Main already enforces one writer per working tree. If the task changes files directly in the root, omit it: there is no narrower folder to lock.
- Card work in a worktree, root repository or product: lock only that card's own worktree folder. A push brief and a pull request close lock only the card worktree. A landing locks the repository's main checkout and the card worktree; a root-repository landing omits the main-checkout lock.
- Never lock `worktrees/` or `worktrees/<repo>`: they cover other cards. See `docs/worktrees.md`.
- Omitting a lock does not relax the single-writer rule.

## Checkpoint before the handoff limit

OpenBot pauses a channel after a number of handoffs for one request, 8 by default. Planner ends its request cleanly before that, and Main opens the next one at once. This section is the full protocol.

**Count.** A handoff is one task assigned to a member inside the current channel request. Every assignment counts: Worker, Sonic, Reviewer, Creative, corrections, verify-only briefs, and each agent of a parallel wave. The count starts at 0 with each new request from Main.

**Back.** A task is back when it has completed, failed, been cancelled, or been confirmed stopped, and that state is recorded. A task that is back without a result is unfinished: it never counts as a pass, as progress, or as a finished batch, and a gate that needs its result stays open.

**When Planner stops.**

- Once 5 handoffs are used, Planner returns `CHECKPOINT` at the next safe stage boundary, normally at 5 or 6.
- Before a new stage or parallel wave, it checks that the whole stage fits in 7 handoffs. If not, it checkpoints first. This check does not apply to a wave of more than 7 assignments.
- It never uses the 8th handoff. After the 7th handoff, it assigns nothing more in that request. If no remaining work needs a handoff, it returns its verdict (or `HANDOFF`, `BLOCKED`, or an escalation when that applies). Otherwise it returns `CHECKPOINT`.
- Planner returns anything (`CHECKPOINT`, verdict, `HANDOFF`, `BLOCKED`, or escalation) only after every assigned task is back. This also applies at 7 handoffs: the 7th task being back alone is not enough. The one exception is a stop that cannot be confirmed (see **Hanging task**).
- Exception to the early checkpoint: if all remaining work up to the verdict fits within the 7 handoffs of this request, Planner finishes and returns the verdict.
- A wave of more than 7 assignments runs in batches with a checkpoint between them. Each batch is checked instead of the whole wave: it has at most 7 assignments and starts only if it fits in the handoffs left up to 7. A fresh request always starts the first open batch. A checkpoint inside a split wave names the finished batches, the total, and the next batch. The wave's gate is judged only when every batch is back.

**Hanging task.** Planner cancels it, confirms that it stopped, and records it as unfinished. Then the normal return rules apply. A refused cancel counts as a stop that cannot be confirmed. If one or more stops cannot be confirmed, Planner returns only `BLOCKED` or an escalation that names every such task as possibly still running. It does not wait for those tasks, but every remaining task must be back. Nobody starts another writer until all of them are settled. "Nobody" includes Main. This rule wins where another rule in this section names a different return, or says to start or resume work.

A safe stage boundary means that every assigned task is back and no writer is active. Uncommitted work is allowed if the checkpoint lists it.

**What a checkpoint contains.**

- The card name.
- Stages done, with their evidence.
- The next stage and its first step.
- `HEAD`, commits made, and uncommitted files.
- Paths of the contract and `run.log`, when they exist.
- Failed rounds so far per slice, and back-arc counts.
- Open findings and unverified items.
- Handoffs used.

**Contents by profile.** This limits the evidence and findings in the list above.

- On `light`, the checkpoint writes out evidence and open findings.
- On `medium` and `full`, everything from W1 to W5 is carried only as wave and batch states, gate results (`PASS` or `FAIL`), failed-round and back-arc counts, and artifact paths. The findings stay in their files.
- On `medium` and `full`, evidence and findings on W6 slices and finished work may be written out.

**What it is not.** A checkpoint is not a verdict, `HANDOFF`, `BLOCKED`, or a review. The card stays `in_progress`, nothing goes to `needs_review`, and `Needs you` does not change. Planner returns a hard gate or an escalation as `BLOCKED` or as an escalation, and never hides it in a checkpoint.

**What Main does.** In the same turn, Main sends a new request to Planner in the same channel: the card name on line 1, then the checkpoint, then the instruction to continue with the next stage. It does not ask or wait for the owner, does not open a new channel, and does not change the outcome or acceptance. It may tell the owner in one line. It does not resume when the owner has stopped or parked the card.

**Nothing resets.** The contract, acceptance, failed-round counts, back-arc counts, open findings, and the single-writer rule carry over. A fresh budget never gives a slice more rounds.

**Loop guard.** Progress means that a stage or a batch finished for the first time since the previous checkpoint. Re-running a finished batch or stage is not progress. Two checkpoints in a row where the second shows no progress are an escalation, not a resume.

**Wave isolation.** On `medium` and `full`, the resumed Planner opens only the files its next step needs under the wave rules. It gives each reviewer only that reviewer's own input file. The W6 Planner still starts from `contract.md` and `run.log` only. `HANDOFF` after W5 still goes to a fresh planner. When a checkpoint and that `HANDOFF` fall together, Planner returns `HANDOFF`, which also starts a new request.

**Fallback.** If the channel still pauses automatically at the limit, Main resumes it at once. This never applies to a stop or a park by the owner.

## Warefac cards

Use the direct Warefac CLI for project and backlog card work, as described in `docs/projects.md`. A Worker or Sonic runs the ordered `warefac card create`, `warefac card update`, or `warefac card move` command with the saved CLI key; `warefac auth` is only for a machine with no key. Do not use local files as another card or backlog store.

Agents report their own working status with `warefac agent status` and `warefac agent clear`, behind the gate in `## Agent status` in `docs/projects.md`.

## Other rules

## Temporary development files

- Scratch scripts, screenshots, and temporary outputs may live only in `tmp/` directly inside an agent's working directory or in `Shared/tmp/`.
- The owning agent removes its temporary files when the task ends and before reporting. For review artifacts and preview servers, follow `## Reviewable at handoff` in `docs/review-flow.md`.
- Stage review images and recordings in `Shared/tmp/<subfolder>/`; OpenBot rejects attachments from the workspace.
- Never-touch items include `AGENTS.md`, `.agents/` (including skills), `.claude/`, `.memory/`, configuration and credential files, OpenBot internal state, user data, and anything outside the allowed `tmp/` locations.
- Cleanup is manual and belongs to the agent that owns the files; review artifacts are the exception above. Automated checks only report old files; they never delete or modify anything.

- Card ownership and hard gates follow `## Editing cards` and `## Routine autonomy and hard gates` in `docs/projects.md`.
- `docs/model-roles.md` is omp-only; skip it.

## Team blueprint

- See [openbot/README.md](../openbot/README.md) (`openbot/team.json`) for the portable 6-agent OpenBot team configuration, sanitized `AGENTS.md` templates, skills, and new-machine setup steps.
