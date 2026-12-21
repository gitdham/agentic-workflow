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
| board card linking | omboard reads Warefac's per-card `agent.activity` events from `/api/v1/board` |
| the service runner | no equivalent yet: a Worker starts a service with `rtk proxy npm start` |

## Project room

- Each active card has its own project channel in OpenBot, named exactly as the card (`<product> / <project>`), isolated, with Planner as lead and Worker, Sonic, Reviewer, Creative and Main as members.
- Main creates the channel when the card is created, and all work for that card runs there, so concurrent projects never share one chat.
- Briefs and reports for a card go through that card's channel. Do not send them to an agent by direct message instead.
- If an agent cannot take work from the channel, stop and tell the owner. Do not fall back to a direct message.
- When the card is parked as done, Main archives the channel after checking that no agent in it still works. Archiving is the removal OpenBot allows.
- Before parking, read `list_agents` and the channel for agents that still work on the card.

## Live agent status

Warefac is the source of truth for card activity. omboard's Live agents panel reads the per-card activity exposed by `GET /api/v1/board`; do not rely on a local status file as the board store.

When a brief is sent, started, completed, or receives a verdict, report an explicit `agent.activity` event through the workspace reporter:

    rtk proxy node tools/warefac-reporter/report.js --event '{"project":"omboard / openbot-integration","type":"agent.activity","data":{"agent":"Worker","state":"working","step":"implementing the brief"}}'

Use the exact `<product> / <project>` card name. `state` is `sent`, `working`, `verdict`, or `done`; keep `step` short and free of message text, secrets, session ids, or paths outside the workspace. The reporter queues the event if Warefac is offline, and sends it on a later run. It also supports importing unseen entries from `.omboard/agents.jsonl` for compatibility, but new activity should use the explicit event command.

## Other rules

## Temporary development files

- Scratch scripts, screenshots, and temporary outputs may live only in `tmp/` directly inside an agent's working directory or in `Shared/tmp/`.
- The owning agent removes its temporary files when the task ends and before reporting. Screenshots kept for an open review stay in place until the review is answered.
- Never-touch items include `AGENTS.md`, `.agents/` (including skills), `.claude/`, `.memory/`, configuration and credential files, OpenBot internal state, user data, and anything outside the allowed `tmp/` locations.
- Cleanup is manual and belongs to the agent that owns the files. Automated checks only report old files; they never delete or modify anything.

- Main decides card content. An assigned worker sends approved card changes through the Warefac reporter; only the owner may approve changes to `Goal`, `Why`, or `Done when`.
- `docs/model-roles.md` is omp-only; skip it.

## Team blueprint

- See [openbot/README.md](../openbot/README.md) (`openbot/team.json`) for the portable 6-agent OpenBot team configuration, sanitized `AGENTS.md` templates, skills, and new-machine setup steps.
