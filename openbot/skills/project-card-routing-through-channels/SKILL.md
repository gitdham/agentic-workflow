---
name: Project card routing through channels
description: Routes briefs and reports for a project card through that card's isolated project channel instead of direct messages to agents. Use when orchestrating agents on any card, before sending a brief or reading a report, when a card's channel is missing or paused at the automatic assignment limit, or when an agent cannot take work from it.
---

## Procedure

1. **Identify the card.** Use the exact card name from Warefac (`warefac board` or `GET /api/v1/board`) in the form `<product> / <project>`. Do not guess or shorten it.
   - Why: channels are keyed to the exact card name, so a near-match routes work to the wrong place.

2. **Confirm the card's channel exists before routing.** Check the board or the channel list for `<product> / <project>`.
   - If it exists, continue to step 3.
   - If it does not exist, create it for the card with short, role-only channel instructions, then continue.
   - Do not put technical plans, test structure, or check steps in channel instructions, because Planner owns all planning inside the project channel.
   - Why: a brief sent without a channel lands outside the card's isolated history, and the work cannot be traced back to it.

3. **Put the brief into the card's channel, not a direct message.** Line 1 is the card name. Include only the desired outcome, affected repositories, base commits, safety constraints, `Done when` criteria, and any user-named profile.
   - On visual or concept redesign cards, route the concept plan to Creative as the lead before Planner turns it into build steps and checks, rather than having Planner build first and only ask Creative to review, because Creative owns the concept direction before implementation starts.
   - Do not include technical plans, test structure, or check steps in the brief, because Planner owns all planning inside the project channel.
   - Why: the channel keeps one card's work isolated from other cards and gives later readers one place to look.

4. **Read reports from the same channel.** Take each agent's verdict and evidence from the channel thread, not from a side message.
   - Why: the card's record must hold every report, or the verdict cannot be audited later.

5. **Resume immediately when a teammate mistakes an automatic channel pause for a manual stop.** When a channel pauses at OpenBot's automatic assignment limit and a teammate mistakes it for a manual stop, resume them in the channel immediately instead of waiting to ask the user for go-ahead.
   - Why: the pause is an automatic handoff cap rather than a user stop, so waiting stalls unfinished work unnecessarily.

6. **If an agent cannot take work from a channel, stop and tell the user.** Do not fall back to a direct message. State which agent cannot post or read there and what you need from the user.
   - Why: a silent fallback breaks isolation, and the user decides whether to change the setup.

7. **Test the channel route on a small task first.** Send one small brief through the channel and confirm the reply arrives there before routing larger work.
   - Why: it exposes a broken route cheaply, before a major card depends on it.

8. **Close the channel when the card finishes.** Archive it after the card is marked done, and only after the user confirms.
   - Why: an open channel on a finished card invites stray work and clutters the board.

## Pitfalls

- Do not send briefs directly to agents as a shortcut, even when it seems faster. It bypasses the card's isolation.
- Do not assume older work has a channel. Check first, because work created before this rule may have none.
- Do not treat a missing channel as a reason to skip routing. Create it, or ask the user.
- Do not claim work happened in a channel unless the reply is visible in that channel.

## Output the user expects

- Say which card and channel each brief went to.
- Say whether each agent read and replied in the channel.
- If a route failed, name the agent, the channel, and the blocker, and ask the user how to proceed.

## How to check

- Every brief and report for the card appears in that card's channel.
- Channel instructions are short and role-only, and Planner briefs contain only the card name, desired outcome, affected repositories, base commits, safety constraints, `Done when` criteria, and any user-named profile—with no technical plans, test structure, or check steps.
- On visual or concept redesign cards, Creative led the concept plan before Planner turned it into build steps and checks.
- Any teammate who mistook an automatic channel-limit pause for a manual stop was resumed in the channel immediately without waiting for user go-ahead.
- No brief for that card went to an agent by direct message.
- The channel exists before the first brief and is archived after the card is done with the user's confirmation.
