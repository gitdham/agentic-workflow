# Legacy bridge inventory

Pre-removal path inventory from workspace commit `7b48e403f603a72403b07d2f37ee5ca57024bade`. Paths only; no local file contents were copied.

## Tracked files under `tools/warefac-reporter/`

- `tools/warefac-reporter/.gitignore` — retained to keep local protected data ignored.
- `tools/warefac-reporter/README.md` — bridge instructions; remove.
- `tools/warefac-reporter/report.js` — bridge and outbox sender; remove.
- `tools/warefac-reporter/seed/projects-page-concept.json` — bridge seed; remove.
- `tools/warefac-reporter/test/report.test.js` — bridge tests; remove.

## Ignored local data retained

- `tools/warefac-reporter/data/key.old` — credential file; retained without reading.
- `tools/warefac-reporter/data/state.json` — outbox state that may contain unsent reports; retained without reading.
- `.omboard/agents.jsonl` — untracked agent activity input that may contain unsent events; retained without reading.
- `products/omboard/data/backlog.json` — nested-repository data referenced by the bridge; retained outside this workspace cleanup.

## Tracked bridge references

- `AGENTS.md`
- `docs/orchestrator.md`
- `docs/projects.md`
- `docs/runtime-openbot.md`
- `openbot/agents/main/AGENTS.md`
- `openbot/agents/worker/AGENTS.md`
- `openbot/skills/planner-brief-execution/SKILL.md`
- `tools/warefac-reporter/README.md`
- `tools/warefac-reporter/report.js`
- `tools/warefac-reporter/test/report.test.js`

No tracked paths under `checks/` or `.githooks/` referenced the bridge at inventory time. `checks/` will be updated to verify the direct CLI workflow.
