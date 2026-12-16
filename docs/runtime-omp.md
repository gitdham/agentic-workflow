# Runtime: omp

Read this when you run in omp. The core docs use neutral words; this page maps each to omp. On a clash, this file wins only for omp.

| Neutral term | In omp |
|---|---|
| the agent list | `proc://`, the list of running agents and jobs |
| the project room | the planner's own session |
| the planner protocol | `.omp/agents/planner.md`; other roles are in `.omp/agents/*.md` |
| start an agent | spawn it from the planner session with the roles in `.omp/agents/*.md` |
| stop an agent | stop it from the planner session or `proc://` |
| run a shell command | through `rtk proxy`, never bash (see `.omp/RULES.md`) |
| board card linking | omboard links agents to a card by the card name on line 1 of the planner brief; child agents inherit it |
| the service runner | `o2ctl` (for example `o2ctl services list`) |

## Rules kept from the core docs

- Before a card is parked as done, check `proc://` for agents whose task names the card as `<product> / <project>`, and wait for a running one or stop it first.
- Each active card's work runs in its own planner session, so concurrent projects never share one.
- Model roles: `docs/model-roles.md` is omp-only setup.
