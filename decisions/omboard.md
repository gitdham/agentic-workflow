# omboard decisions

The product folder products/omboard does not exist yet, and the project is research only.

## Waiting for you
None.

## Defaults taken
- openbot-integration: research only; no install; the user approved a read-only clone of the private omboard repository on 2026-12-16.
- openbot-integration: omboard builds with esbuild under Node (no Bun); the omp panels (Usage, Storage, Live agents) are hidden unless --omp or OMBOARD_OMP=1.
- openbot-integration: Live agents panel reads a workspace status file (.omboard/agents.jsonl) written by Workers; user chose option B on 2026-12-16.

Options considered for the Live agents panel (Q1):

| Option | Effort | Risk |
|---|---|---|
| A. Read OpenBot app's internal data | 1-3 d | high: undocumented, secrets nearby, breaks on update |
| B. Workspace status file: Workers append one JSON line per dispatch/verdict (.omboard/agents.jsonl: ts, card, agent, state, step); omboard reads it via a new source | ~1 d omboard + 1 rule in docs | low; shows only what Workers log, not live typing |
| C. Ask OpenBot for a local status API (feedback) | 0.5 d to file | waits on vendor |
| D. Keep panel hidden | 0 | none |

## Status notes
- 2026-12-16: project started on the user's word.
- 2026-12-16: research accepted (omboard core reads PROJECTS.md and decisions files and works with OpenBot; Live agents, Usage and Storage panels need omp; page build needs Bun). The finding was kept in plans/omboard-openbot-research/finding.md; that folder is deleted, and this file holds the outcome.
