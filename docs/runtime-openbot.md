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
| board card linking | omboard cannot read OpenBot agents; its Live agents panel reads the status file (see `## Agent status file`) |
| the service runner | no equivalent yet: a Worker starts a service with `rtk proxy npm start` |

## Project room

- Each active card has its own project channel in OpenBot, named exactly as the card (`<product> / <project>`), isolated, with Planner as lead and Worker, Sonic, Reviewer, Creative and Main as members.
- Main creates the channel when the card is created, and all work for that card runs there, so concurrent projects never share one chat.
- Briefs and reports for a card go through that card's channel. Do not send them to an agent by direct message instead.
- If an agent cannot take work from the channel, stop and tell the owner. Do not fall back to a direct message.
- When the card is parked as done, Main archives the channel after checking that no agent in it still works. Archiving is the removal OpenBot allows.
- Before parking, read `list_agents` and the channel for agents that still work on the card.

## Agent status file

omboard's Live agents panel shows which agent works on which card from one file, `.omboard/agents.jsonl` in the workspace root. The root `.gitignore` ignores it (`/.omboard/`). omboard reads it only when it runs without omp panels (the default); a missing file means no agents.

Format: one JSON object per line, UTF-8, appended only:

    {"ts":"2026-12-16T10:00:00Z","card":"omboard / openbot-integration","agent":"Worker","state":"sent|working|verdict|done","step":"<= 100 chars"}

- `card` is the card name exactly as in `PROJECTS.md` (`<product> / <project>`); `agent` is the profile name; `state` is one of `sent`, `working`, `verdict`, `done`; `step` is a short phrase of at most 100 characters.
- Forbidden in a line: message or brief text, secrets, session ids, and paths outside the workspace.
- Who writes: only a Worker, never Main or Planner (only a Worker edits files).
  - A Worker appends `working` when it starts a brief, and `verdict` (its SIGNAL as `step`) when it reports.
  - Brief rule: when Main or Planner sends a brief, they add a `# Status lines` section with the `sent` line (for the brief being sent) and the `done` line (for the previous finished brief, ACCEPT or REJECT as `step`). The Worker that receives the brief appends those lines to `.omboard/agents.jsonl` together with its own `working` and `verdict` lines. Every line uses the format above (`ts`, `card`, `agent`, `state`, `step` of at most 100 characters) and holds no message text, secrets, or paths outside the workspace.
- Cost: 0 extra Worker turns; the lines are written inside turns the Worker already runs.
- At the end of each brief the Worker runs `rtk proxy node tools/warefac-reporter/report.js` (reports to the warefac monitor); a failure never blocks the brief.
- One agent per (agent, card) is shown, and the newest line wins; a bad line is skipped.

## Other rules

## Temporary development files

- Scratch scripts, screenshots, and temporary outputs may live only in `tmp/` directly inside an agent's working directory or in `Shared/tmp/`.
- The owning agent removes its temporary files when the task ends and before reporting. Screenshots kept for an open review stay in place until the review is answered.
- Never-touch items include `AGENTS.md`, `.agents/` (including skills), `.claude/`, `.memory/`, configuration and credential files, OpenBot internal state, user data, and anything outside the allowed `tmp/` locations.
- Cleanup is manual and belongs to the agent that owns the files. Automated checks only report old files; they never delete or modify anything.

- Only Worker edits files such as `PROJECTS.md`, and only on Main's order.
- `docs/model-roles.md` is omp-only; skip it.
