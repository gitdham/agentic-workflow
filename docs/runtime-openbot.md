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
- When the owner closes the card, read `list_agents` and the channel for agents that still work on it. Then move it to `done` and archive the channel without a second confirmation; if OpenBot blocks archiving in that turn, archive on the next owner message. Archiving is the removal OpenBot allows.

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
