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
| board card linking | does not work yet: omboard reads omp sessions only, so it cannot link OpenBot agents to a card |
| the service runner | no equivalent yet: a Worker starts a service with `rtk proxy npm start` |

## Project room

- Each active card has its own project channel in OpenBot, named exactly as the card (`<product> / <project>`), isolated, with Planner as lead and Worker, Sonic, Reviewer, Creative and Main as members.
- Main creates the channel when the card is created, and all work for that card runs there, so concurrent projects never share one chat.
- Send each planner brief into the channel of that card.
- When the card is parked as done, Main archives the channel after checking that no agent in it still works. Archiving is the removal OpenBot allows.
- Before parking, read `list_agents` and the channel for agents that still work on the card.

## Other rules

- Only Worker edits files such as `PROJECTS.md`, and only on Main's order.
- `docs/model-roles.md` is omp-only; skip it.
