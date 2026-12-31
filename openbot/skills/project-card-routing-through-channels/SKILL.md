---
name: Project card routing through channels
description: Routes briefs and reports for a project card through that card's
  isolated project channel instead of direct messages to agents. Use when
  orchestrating agents on any card, before sending a brief or reading a report,
  when creating or syncing a card's channel and board card, when Planner
  returns a checkpoint, when a channel
  pauses at the automatic assignment limit, or when an agent cannot take work
  from it.
---

## Procedure

1. **Identify the card.** Use the exact card name from Warefac (`warefac board` or `GET /api/v1/board`) in the form `<product> / <project>`. Do not guess or shorten it.
   - Why: channels are keyed to the exact card name, so a near-match routes work to the wrong place.

2. **Confirm the card's channel exists before routing.** Check the board or the channel list for `<product> / <project>`.
   - If it exists, continue to step 3.
   - If it does not exist, create it for the card with short, role-only channel instructions, then continue.
   - Leave Main off the member list when creating an isolated project channel, because assigning Main inside the channel wakes an isolated copy that lacks main-chat context and opens expiring channel prompts.
   - Instruct Planner to return only real escalations to the main chat and handle routine card wording, board updates, and reversible choices without waiting for the user, because routine verification stops turn the user into a bottleneck.
   - Create the corresponding Warefac board card immediately when starting a new project channel, because opening a channel does not add the active project to the live board automatically.
   - Write the Warefac card's `Goal` field as Main's plain restated outcome summary (the `What` from the project start brief) instead of copying the user's raw chat message word for word, because the clean summary matches the card's `Why` and `Done when` fields. Derive all three from the user's chat without asking for wording sign-off, and have the card in `in_progress` in the same step.
   - Start ready backlog cards automatically without asking, by priority (`P1`, `P2`, `P3`, then none; then board order), per `## Active limit` in `docs/projects.md`; at most three cards are `in_progress`. Treat a Warefac backlog card as ready as soon as `Goal` is filled, there is no open question in `Needs you`, and `Now` names no still-open pull request it waits for; then derive any missing `Why` and `Done when` fields from the `Goal` intent instead of waiting for the user to fill them in, because quick backlog cards often capture only the goal. Have them written with `warefac card update` along with the move, and show all three lines.
   - Do not put technical plans, test structure, or check steps in channel instructions, because Planner owns all planning inside the project channel.
   - Why: a brief sent without a channel lands outside the card's isolated history, and the work cannot be traced back to it.

3. **Put the brief into the card's channel, not a direct message.** Line 1 is the card name. Include only the desired outcome, affected repositories, the cards already open in each repository (`docs/worktrees.md`, R2), base commits, safety constraints, `Done when` criteria, and any user-named profile.
   - On visual or concept redesign cards, route the concept plan to Creative as the lead before Planner turns it into build steps and checks, rather than having Planner build first and only ask Creative to review, because Creative owns the concept direction before implementation starts.
   - Do not include technical plans, test structure, or check steps in the brief, because Planner owns all planning inside the project channel.
   - Why: the channel keeps one card's work isolated from other cards and gives later readers one place to look.

4. **Read reports from the same channel.** Take each agent's verdict and evidence from the channel thread, not from a side message.
   - Why: the card's record must hold every report, or the verdict cannot be audited later.

5. **Resume a returned checkpoint at once.** This is the normal path before OpenBot's handoff limit. When Planner returns `CHECKPOINT`, send it a new request in the same channel, in the same turn, without asking the user. It is not a verdict or a review. Do not resume a card the user stopped or parked; hard gates and the loop guard still apply. Follow `## Checkpoint before the handoff limit` in `docs/runtime-openbot.md`.
   - Why: a new request gets a fresh handoff budget, so the card does not stall.

6. **Fallback: resume immediately when a teammate mistakes an automatic channel pause for a manual stop.** When a channel pauses at OpenBot's automatic assignment limit and a teammate mistakes it for a manual stop, resume them in the channel immediately instead of waiting to ask the user for go-ahead.
   - Why: the pause is an automatic handoff cap rather than a user stop, so waiting stalls unfinished work unnecessarily.

7. **If an agent cannot take work from a channel, stop and tell the user.** Do not fall back to a direct message. State which agent cannot post or read there and what you need from the user.
   - Why: a silent fallback breaks isolation, and the user decides whether to change the setup.

8. **Test the channel route on a small task first.** Send one small brief through the channel and confirm the reply arrives there before routing larger work.
   - Why: it exposes a broken route cheaply, before a major card depends on it.

9. **Move finished work to Needs Review, then close or iterate based on the user's decision.** When a project finishes work, move its Warefac card to **Needs Review** only when `## Reviewable at handoff` in `docs/review-flow.md` is met, and leave the OpenBot project channel open so the user can review the result before deciding.
   - If the user chooses to close the project, check that no agent still works on it. Then decide: if R4 item 13 of `docs/worktrees.md` says the card needs no close request, skip it and move the card to **Done**; otherwise send Planner the close request in the same channel (`docs/worktrees.md`: a pull request in a GitHub repository, R5; else a local landing, one at a time per repository, R4), wait for `ACCEPT`, then move the card to **Done**. In a GitHub repository the pull request was opened before **Needs Review**: the close checks it and cleans up, with no merge and no deploy (R5 lists the exceptions). Once the card is **Done** in either case, archive the channel without a second confirmation. If OpenBot blocks archiving in that turn, archive it on the next user message. A dropped card with an open pull request: tell the user that it is open and ask whether to close it (`docs/worktrees.md`, R4 item 11). On `REJECT` or `BLOCKED` the card is not Done and its channel stays open; follow `docs/worktrees.md`. Only the user's decision moves a card to **Done**, and only after the card has landed, or its pull request close ended with `ACCEPT`, or it needs no close request (`docs/worktrees.md`, R4 item 13).
   - If the user chooses to iterate, move the card back to **In Progress** and continue in the same open channel.
   - When moving or updating a Warefac board card via CLI, pass the full card ID from `warefac board --api` (not the numeric ID), specify `--column <name>`, and include `--needs-you <text>` when moving to `needs_review`, because numeric IDs can fail lookup and `needs_review` requires a needs-you note.
   - Use the saved CLI key directly (or `--key-file` / `WAREFAC_CLI_KEY_FILE`). `warefac auth` is only for a machine with no key and requires a TTY.
   - Why: keeping the channel open in **Needs Review** lets the user inspect and iterate without recreating context, while archiving on **Done** prevents stray work and board clutter.

## Pitfalls

- Do not send briefs directly to agents as a shortcut, even when it seems faster. It bypasses the card's isolation.
- Do not assume older work has a channel. Check first, because work created before this rule may have none.
- Do not treat a missing channel as a reason to skip routing. Create it for the started card without asking.
- Do not claim work happened in a channel unless the reply is visible in that channel.

## Output the user expects

- Say which card and channel each brief went to.
- Say whether each agent read and replied in the channel.
- If a route failed, name the agent, the channel, and the blocker, and ask the user how to proceed.

## How to check

- Every brief and report for the card appears in that card's channel.
- Newly created isolated project channels omit Main from the member list, instruct Planner to return only real escalations to the main chat while handling routine card wording, board updates, and reversible choices autonomously, and have a corresponding Warefac board card created immediately with `Goal` written as Main's plain restated outcome summary rather than a raw copy of the user's chat message.
- Channel instructions are short and role-only, and Planner briefs contain only the card name, desired outcome, affected repositories, the cards already open in each repository, base commits, safety constraints, `Done when` criteria, and any user-named profile—with no technical plans, test structure, or check steps.
- On visual or concept redesign cards, Creative led the concept plan before Planner turned it into build steps and checks.
- Every returned `CHECKPOINT` was resumed in the same turn and channel with a new request, without asking the user and without showing it as a review, unless the user had stopped or parked the card, a hard gate applied, or the loop guard required an escalation.
- Any teammate who mistook an automatic channel-limit pause for a manual stop was resumed in the channel immediately without waiting for user go-ahead.
- No brief for that card went to an agent by direct message.
- The channel exists before the first brief, stays open while the finished card is in **Needs Review**, continues in place with the card back in **In Progress** if the user iterates, and is automatically archived only after the user chooses to close the project and the card moves to **Done**.
