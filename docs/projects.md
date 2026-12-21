# Products and project cards

Warefac is the source of truth for project cards, their history, and live agent activity. Read the current board with `warefac board` or `GET /api/v1/board`. The workspace reporter sends events to Warefac and keeps unsent events in its local outbox when the monitor is unavailable.

## Products and projects

- A **product** is one folder under `products/`; it is a self-contained application, installation, or repository.
- A **project** is one change inside a product, such as a feature, bug fix, or improvement. Each project has one card. A small single-purpose product gets one card for its current work.
- Use the exact card name `<product> / <project>` in Warefac events and as the first line of each planner brief. omboard uses that name to link the card and its live agents.

## Card fields and events

Cards keep these meanings:

- `Goal`: the user's words, without paraphrase.
- `Why`: why the change matters.
- `Done when`: one checkable line.
- `Now`: the current state of the work.
- `Needs you`: `nothing` or one question or instruction for the user.
- `status`: the card's active or parked state.

Only Main decides or changes card content. A worker sends Main's approved card changes with the Warefac reporter. Never rewrite `Goal`, `Why`, or `Done when` without the owner's agreement. Agents report status, needs, decisions, results, and their own activity as explicit events.

Run the reporter from the workspace root. Each `--event` value is JSON with `project`, `type`, and `data`; it may also include `id` and `at`:

    rtk proxy node tools/warefac-reporter/report.js --event '{"project":"alpha / one","type":"status.changed","data":{"status":"active"}}'

Use `project.created` or `project.changed` for approved card fields, `status.changed` for status, `needs.changed` for `Needs you`, `decision.recorded` for a decision, and `result.recorded` for a result. Use `agent.activity` for live per-card agent status. Its `data` contains `agent`, `state` (`sent`, `working`, `verdict`, or `done`), and a short `step`.

The reporter also accepts `--seed projects-page-concept.json`. It sends the preserved Echocraft active card as `project.created`. Use this to restore that card if needed; do not copy its fields into another store.

## Starting a project

1. The user tells Main the idea, or marks an omboard backlog item Ready for Main.
2. Main agrees the card's `Goal`, `Why`, and `Done when` with the user. For a clear change in an existing product, Main does not wait for a separate “ok”; an assigned worker sends the approved `project.created` event and Main starts the planner.
3. Ask first before creating a new product folder or repository, starting a fourth active project, resolving an unclear scope, or taking an irreversible, paid, install, push, or publish action.
4. A backlog item is not a card. Main reports Ready items at session start. After a card is created, a worker links the backlog item with `node bin/backlog.js link <id> "<product> / <project>"` in the board repository or worktree. The backlog remains omboard's own data.

## Active limit

Keep at most three active cards across the workspace. Before a fourth starts, Main asks the user which active card to park. A parked card gets no agent work. Main records any held question through `needs.changed` and surfaces it when the card resumes.

After each verdict, Main decides the approved `Now`, `Needs you`, status, decision, or result updates. An assigned worker sends those events through the reporter. One writer owns each repository or working tree at a time.

## Session start

At session start, Main reads `warefac board` and shows each active card's product, goal, status, and user need, up to five lines each. On a fourth active card, Main asks which one to park before more work starts.

`plans/<task>/` holds work in progress only; it is not the source of truth. Before deleting a task folder, move lasting behavior into code and tests, decisions into an appropriate event, and approved status into Warefac. The planner lists what must move; the assigned worker sends the events and removes the task folder after the review is answered, when it has one. Keep review screenshots or recordings until the review is answered or the project closes.

## Plans are temporary

A folder that must stay longer needs a non-empty `keep.md` explaining why. `python checks/run.py` lists old plan folders as a warning only.

## Editing cards

Only Main decides the card's content. An assigned worker sends Main's approved card changes through the reporter. Agents must not rewrite `Goal`, `Why`, or `Done when` without the owner's agreement.
