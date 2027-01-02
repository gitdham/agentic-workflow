# Products and project cards

Warefac is the source of truth for project and backlog cards and their history. Read the current board with `warefac board` or `GET /api/v1/board`. Direct card writes use the Warefac server version now deployed to dalang-vps.

## Products and projects

- A **product** is one folder under `products/`; it is a self-contained application, installation, or repository.
- A **project** is one change inside a product, such as a feature, bug fix, or improvement. Each project has one card. A small single-purpose product gets one card for its current work.
- Use the exact card title `<product> / <project>` and the same text as the first line of each planner brief. omboard uses that name to link the card.

## Card fields

Cards keep these meanings:

- `Goal`: Main's plain restated outcome summary (the What from project start), taken from the owner's chat.
- `Why`: why the change matters.
- `Done when`: one checkable line.
- `Now`: the current state of the work.
- `Needs you`: `nothing` or one question or instruction for the user.
- `status`: the card's active or parked state.
- `Priority`: optional `P1`, `P2`, or `P3`, set only by the owner (`## Active limit`).

Who decides card content, and when the owner is asked, is in `## Editing cards`.

Writes use the saved CLI key. Run `warefac auth` only on a machine with no key:

    warefac auth

Use these supported commands from the workspace root:

    warefac card create <project|backlog> --title <title> [--source <name>] [--goal <text>] [--why <text>] [--done-when <text>] [--now <text>] [--needs-you <text>] [--status <text>] [--priority <P1|P2|P3|none>]
    warefac card update <card-id> [--goal <text>] [--why <text>] [--done-when <text>] [--now <text>] [--needs-you <text>] [--status <text>] [--updated <text>] [--priority <P1|P2|P3|none>]
    warefac card move <card-id> --column <backlog|in_progress|needs_review|done> [--needs-you <text>]

If the board refuses `--priority`, go on without it and tell the owner that it needs the Warefac 2.2.0 deploy; after that deploy, run `warefac update`.

Warefac returns IDs in the form `card@<source>/<title>`. Treat the `card@` prefix as reserved: do not start a title with it. Warefac rejects titles in the full-ID form. Cards cannot be renamed; `card update` has no title option. Use the exact returned ID for later updates and moves. Legacy numeric IDs remain supported.

Moving a card to `needs_review` also requires `--needs-you <text>`.

## Starting a project

1. The user tells Main the idea, or Main picks up a ready backlog card (`## Active limit`).
2. Main derives plain `Goal`, `Why`, and `Done when` fields from the owner's chat. There is no wording sign-off and no separate "ok". Main shows the three lines in the reply. For a ready backlog card, Main derives only the blank fields (`## Active limit`).
3. In one step, Main opens the project room, named exactly as the card, with Planner as lead and Main not a member. It also has the card created in, or moved to, `in_progress`.
4. A new product or repository is a direction fork: ask the owner first.
5. A backlog item is a Warefac card. Main reports backlog cards at session start.

## Active limit

- A backlog card is ready when `Goal` is filled and `Needs you` holds no open owner question (blank or `nothing`). A blank `Why` or `Done when` does not hold it back. A card whose `Now` names a pull request it waits for is not ready until that pull request is merged or closed. Main starts ready cards at session start and whenever a slot frees, without asking.
- Main starts ready backlog cards by priority: `P1`, then `P2`, then `P3`, then cards with no priority. Within the same priority, it follows board order, the order in which `warefac board` lists them.
- Priority does not make a card ready, does not stop or park running work, and does not raise the five-card limit. A card whose area overlaps another open card in its repository still waits (`docs/worktrees.md`); Main then takes the next card in this order.
- The owner sets priority. No agent invents one, and no card takes it from another card; an agent writes a priority only when the owner states it.
- When Main starts a ready card, it derives plain `Why` and `Done when` from `Goal` for the blank fields only. Filled values stay as they are. Main has the derived values written with `warefac card update` as part of moving the card to `in_progress` (`card move` cannot set these fields). Main shows the `Goal`, `Why`, and `Done when` lines in its reply.
- At most five cards are in `in_progress` across the workspace. `needs_review` does not count.
- When all five slots are full, new work waits in `backlog`. Main asks which card to park only if the owner wants a sixth started now.
- A parked card is paused and gets no agent work. Its held question stays in `Needs you` and is surfaced when the card resumes.
- Each card changes a repository in its own worktree; only one writer owns a working tree at a time. Planner's disjoint-area check decides whether a card waits (`docs/worktrees.md`, R1 and R2). Another writer in the repository is not a reason to wait.
- Uncommitted work under review stays intact; see `docs/worktrees.md`, R1 item 4.

## Card lifecycle

- **Start:** the project room opens and the card is `in_progress` (`## Starting a project`).
- **Accepted:** only after `## Fix small issues before review` and `## Reviewable at handoff` in `docs/review-flow.md` are met, Planner has the card moved to `needs_review` with a plain-English `Needs you` that explains the change and holds no code diff; it also says what closing the card will do. In a GitHub repository, a worker first pushes the card branch and opens its pull request, and `Needs you` holds its URL (`docs/worktrees.md`, R5; no pull request for a stacked card, or when the push would start a deploy). Agent statuses of finished or stopped agents on the card are cleared (never a still-working agent's row). The project room stays open.
- **Owner closes:** in a GitHub repository, the close checks the card's pull request and cleans up; it merges and deploys nothing. It pushes only for a card that reached `needs_review` before the standing approval, or with the owner's explicit approval of a deploy. Closing a stacked card there stops before any push and needs separate handling (`docs/worktrees.md`, R5). In a repository with no GitHub remote the close approves the local landing (`docs/worktrees.md`). Main checks that no agent still works on the card and sends the close request (R5 or R4); a card that needs none skips it (R4 item 13). After `ACCEPT`, or when skipped, Main has the card moved to `done` and archives the project room without a second confirmation. If the runtime blocks archiving in that turn, Main archives on the next owner message. A card whose close fails is not `done`.
- **Owner iterates:** the card goes back to `in_progress` and work continues in the same open room. An open pull request gets the new commits before the next `needs_review` (`docs/worktrees.md`, R6).
- Only the owner's decision moves a card to `done`, and only after the card has landed, or its pull request close ended with `ACCEPT`, or it needs no close request (`docs/worktrees.md`, R4 item 13).

## Routine autonomy and hard gates

Pipeline work pauses for the owner only at these hard gates:

1. A push or deploy the owner has not approved. The standing approval for a card's own branch and its pull request counts as approved (`docs/worktrees.md`, R5). A card close approves only what `## Card lifecycle` says.
2. An unrecoverable deletion or a key revocation.
3. A real product or design direction fork. A new product or repository is one.

Everything else runs without asking:

- Take obvious, reversible choices and report them.
- Planner sends a narrow bug fix from a Reviewer finding, of any severity, inside the card's scope, straight to Worker. Reviewer stays read-only. See `## Fix small issues before review` in `docs/review-flow.md`.

Outside the pipeline, spending money and installing software on the machine still need the owner's approval. Repository-local dependency installs are routine.

## Session start

At session start, Main reads `warefac board` and shows each active card's product, goal, status, and user need, up to five lines each. Then Main starts ready backlog cards per `## Active limit`. Each `needs_review` card is shown with its artifacts in the same message, outside the five-line limit, after a worker or `sonic` confirms that they are still current. If any is missing, broken, stale, or gone, Main does not present the card until Planner has it regenerated, per `## Reviewable at handoff` in `docs/review-flow.md`.

`plans/<task>/` holds work in progress only; it is not the source of truth. Before deleting a task folder, move lasting behavior into code and tests, durable choices into code or commit messages, verified reusable learnings into the right `.memory/MEMORY.md` through Main's memory process, and card state into Warefac. The planner lists what must move; a worker applies the card changes with the CLI and removes the task folder after the review is answered, when it has one. For how long review artifacts stay, see `## Reviewable at handoff` in `docs/review-flow.md`.

## Plans are temporary

A folder that must stay longer needs a non-empty `keep.md` explaining why. `python checks/run.py` lists old plan folders as a warning only.

## Editing cards

Card tracking is pre-approved. Main derives `Goal`, `Why`, and `Done when` from the owner's chat, with no wording sign-off. Planner decides routine updates on its own card: `Now`, `Needs you`, `status`, and column moves up to `needs_review`. Main starts, parks, and closes cards. Worker or Sonic runs the `warefac card` command that Main or Planner orders. Filling a blank `Why` or `Done when` from `Goal` (`## Active limit`) is not a change of meaning and needs no owner sign-off. Only a change to what a filled `Goal`, `Why`, or `Done when` means goes to the owner, as a direction fork. The direct write commands use the Warefac server version now deployed to dalang-vps.

## Agent status

Agent status shows on the Warefac board who is working on which card. It is not card content, so it needs no order from Main or Planner and never replaces a card field.

Agent status live on `dalang-vps`: yes

Main changes that line to `yes` after the Warefac server on `dalang-vps` is deployed with version 2.1.0 or later. Until then that server does not support these commands.

Commands (they use the saved CLI key from `warefac auth`; `warefac agent --help` prints both):

    warefac agent status <card-id> --agent <name> [--state <working|done>] [--step <text>]
    warefac agent clear <card-id> --agent <name>

- `status` replaces that agent's state and step on that card. `--state` defaults to `working`; without `--step` the step is empty (200 characters at most).
- `clear` removes that agent from the card. If it had no status, the command says there was nothing to clear.
- `<card-id>` takes every form that `card update` takes. One agent may have status on several cards; a status on one card does not clear another.
- Agents use `working` and `clear`. `done` is optional and not part of the workflow.

Rules:

- **Gate:** run the commands against the live board only when the line above says `yes` and `warefac agent --help` exits `0` with `warefac agent status` in its output (CLI 2.1.0 or later). Main changes the line after deployment. Otherwise skip status.
- **Name:** `--agent` is exactly `Planner`, `Worker`, `Sonic`, `Reviewer` or `Creative`.
- **Card ID:** every Planner brief gives the card ID. Without one, find the card by its exact title with `warefac board --api --json`. With no match or several matches, skip status. Never create a card for it.
- **Who reports:** every agent—`Planner`, `Worker`, `Sonic`, `Reviewer` and `Creative`—reports for itself. For `Reviewer` and `Creative`, this is the only permitted state change outside a temporary directory.
- **Start and repeat:** set `working` when work on a card starts, update the step when the work changes, and repeat `warefac agent status` at least every 15 minutes while working (repeating the same step is fine; the board shows `Quiet` 30 minutes after the last report).
- **Long commands:** never sit on one command that can outlast the 15-minute repeat: run it in the background with a time limit, and refresh your status while checking it. Check the job itself at least every 15 minutes.
- **Waiting:** an agent that ends its turn to wait for another agent clears its own row, and sets it again when it resumes.
- **Ending:** clear your row with `warefac agent clear` before the final report for every ending: done, failed, blocked, or cancelled.
- **Stopped agents:** when an agent is confirmed stopped and could not clear its own row, Planner has that row cleared at once; before a checkpoint or verdict, Planner checks and clears any remaining rows left by finished or stopped agents as a fallback. Never clear the row of an agent that is still working.
- **Step:** a few plain words. No secrets, no private data.
- **Failure:** a failed status command never blocks the work. Note it and go on.
- **No extras:** no local status files and no bridge scripts.
