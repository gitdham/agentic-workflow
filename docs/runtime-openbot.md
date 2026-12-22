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

- Each active card has its own project channel in OpenBot, named exactly as the card (`<product> / <project>`), isolated, with Planner as lead and Worker, Sonic, Reviewer, Creative and Main as members.
- Main creates the channel when the card is created, and all work for that card runs there, so concurrent projects never share one chat.
- Briefs and reports for a card go through that card's channel. Do not send them to an agent by direct message instead.
- If an agent cannot take work from the channel, stop and tell the owner. Do not fall back to a direct message.
- When the card is parked as done, Main archives the channel after checking that no agent in it still works. Archiving is the removal OpenBot allows.
- Before parking, read `list_agents` and the channel for agents that still work on the card.

## Warefac cards

Use the direct Warefac CLI for approved project and backlog card work, as described in `docs/projects.md`. An assigned worker runs `warefac auth`, then the exact approved `warefac card create`, `warefac card update`, or `warefac card move` command. Do not use local files as another card or backlog store.

Agents report their own working status with `warefac agent status` and `warefac agent clear`, behind the gate in `## Agent status` in `docs/projects.md`.

## Other rules

## Temporary development files

- Scratch scripts, screenshots, and temporary outputs may live only in `tmp/` directly inside an agent's working directory or in `Shared/tmp/`.
- The owning agent removes its temporary files when the task ends and before reporting. Screenshots kept for an open review stay in place until the review is answered.
- Never-touch items include `AGENTS.md`, `.agents/` (including skills), `.claude/`, `.memory/`, configuration and credential files, OpenBot internal state, user data, and anything outside the allowed `tmp/` locations.
- Cleanup is manual and belongs to the agent that owns the files. Automated checks only report old files; they never delete or modify anything.

- Main decides card content. An assigned worker makes only the approved direct CLI changes; only the owner may approve changes to `Goal`, `Why`, or `Done when`.
- `docs/model-roles.md` is omp-only; skip it.

## Team blueprint

- See [openbot/README.md](../openbot/README.md) (`openbot/team.json`) for the portable 6-agent OpenBot team configuration, sanitized `AGENTS.md` templates, skills, and new-machine setup steps.
