# Warefac workflow follow-ups

Read-only inventory taken during the workspace workflow migration. These references are outside the slice's edit scope and remain for their owners to review.

## OpenBot agent instructions

- `C:\Users\xx\OpenBot\Servers\549a02a1-9c43-44a3-b18d-fb194011cea1\Agents\agent-3143cd22-fa4a-4781-af70-0a3766687427\AGENTS.md:26,50` — two instructions still refer to the former workspace card file.
- `C:\Users\xx\OpenBot\Servers\549a02a1-9c43-44a3-b18d-fb194011cea1\Agents\agent-54c8f827-1b34-4fc7-b695-1be8d7be83cb\AGENTS.md:27` — Worker guidance still mentions it.
- `C:\Users\xx\OpenBot\Servers\549a02a1-9c43-44a3-b18d-fb194011cea1\Agents\agent-b629fbea-dd02-46cf-ac40-858b9838c150\AGENTS.md:25,31,42,49` — Main guidance has four references to update.

## omboard

Inventory from `products/omboard`, with no edits made there:

- `AGENTS.md:15,16,19`; `README.md:42,57,89,123`; `docs/design.md:121,142` — project documentation and agent rules.
- `src/board-items.js:52`; `src/card-match.js:10`; `src/config.js:29,81,87`; `src/data-client.js:4` — implementation references.
- `test-support/data.js:37,84,90,106,111,114`; `test/backlog-api.test.js:51,631,634,640`; `test/backlog-snapshot.test.js:18`; `test/board-items.test.js:14,77`; `test/data-server.test.js:31` — fixtures and tests.
- `test/fixtures/board/PROJECTS.md:193,196` — board fixture content.
- `test/fixtures/sessions/-projects-workspace/2026-12-10T11-00-00-000Z_01a25000-0000-4000-8000-0000000000aa/`: `AbortedWorker.jsonl:4`; `FailedWorker.jsonl:4`; `FinishedWorker.jsonl:6`; `OldOrphan.jsonl:5`; `PlannerNested.jsonl:5`; `PlannerNested/PlannerNested.Child.jsonl:5`; `QuietWorker.jsonl:5`; `RestingRunner.jsonl:4`; `ResumedWorker.jsonl:8`; `RetryWorker.jsonl:5,10`; `RobustWorker.jsonl:5`; `RunningAfterResult.jsonl:5`; `RunningWorker.jsonl:5`; `StaleQuiet.jsonl:4`; `UnlinkedRunner.jsonl:5`; `changes.jsonl:1` — session fixtures use the retired file/path convention.
- `test/hygiene-boundary.test.js:63`; `test/omp-off.test.js:42,63`; `test/server.test.js:29,226,260`; `test/session-live.test.js:10,68,124,210`; `test/sessions.test.js:32`; `test/status-snapshot.test.js:35,46`; `test/usage.test.js:18` — remaining tests/docs reference it.
