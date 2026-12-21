# Products and project cards

Warefac is the source of truth for project and backlog cards and their history. Read the current board with `warefac board` or `GET /api/v1/board`. Direct card writes require the new Warefac server version, which is committed locally but not deployed yet.

## Products and projects

- A **product** is one folder under `products/`; it is a self-contained application, installation, or repository.
- A **project** is one change inside a product, such as a feature, bug fix, or improvement. Each project has one card. A small single-purpose product gets one card for its current work.
- Use the exact card title `<product> / <project>` and the same text as the first line of each planner brief. omboard uses that name to link the card.

## Card fields

Cards keep these meanings:

- `Goal`: the user's words, without paraphrase.
- `Why`: why the change matters.
- `Done when`: one checkable line.
- `Now`: the current state of the work.
- `Needs you`: `nothing` or one question or instruction for the user.
- `status`: the card's active or parked state.

Only Main decides or changes card content. An assigned worker runs Main's approved direct CLI command. Never rewrite `Goal`, `Why`, or `Done when` without the owner's agreement.

Authenticate before writing:

    warefac auth

Use these supported commands from the workspace root:

    warefac card create <project|backlog> --title <title> [--source <name>] [--goal <text>] [--why <text>] [--done-when <text>] [--now <text>] [--needs-you <text>] [--status <text>]
    warefac card update <card-id> [--goal <text>] [--why <text>] [--done-when <text>] [--now <text>] [--needs-you <text>] [--status <text>] [--updated <text>]
    warefac card move <card-id> --column <backlog|in_progress|needs_review|done> [--needs-you <text>]

Warefac returns IDs in the form `card@<source>/<title>`. Treat the `card@` prefix as reserved: do not start a title with it. Warefac rejects titles in the full-ID form. Cards cannot be renamed; `card update` has no title option. Use the exact returned ID for later updates and moves. Legacy numeric IDs remain supported.

Moving a card to `needs_review` also requires `--needs-you <text>`.

## Starting a project

1. The user tells Main the idea, or a Warefac backlog card is ready for project work.
2. Main and the user agree the card's `Goal`, `Why`, and `Done when` fields. For a clear change in an existing product, Main does not wait for a separate "ok"; an assigned worker runs the approved `warefac card create` command and Main starts the planner.
3. Ask first before creating a new product folder or repository, starting a fourth active project, resolving an unclear scope, or taking an irreversible, paid, install, push, or publish action.
4. A backlog item is a Warefac card. Main reports backlog cards at session start. When project work begins, an assigned worker updates or moves the existing card with the exact approved CLI command.

## Active limit

Keep at most three active cards across the workspace. Before a fourth starts, Main asks the user which active card to park. A parked card gets no agent work. Main records any held question in the card's `Needs you` field with an approved CLI update and surfaces it when the card resumes.

After each verdict, Main decides the approved `Now`, `Needs you`, or status updates. An assigned worker applies those card changes with the direct CLI. One writer owns each repository or working tree at a time.

## Session start

At session start, Main reads `warefac board` and shows each active card's product, goal, status, and user need, up to five lines each. On a fourth active card, Main asks which one to park before more work starts.

`plans/<task>/` holds work in progress only; it is not the source of truth. Before deleting a task folder, move lasting behavior into code and tests, decisions into the repository's decision record when one exists, and approved card state into Warefac. The planner lists what must move; the assigned worker applies approved card changes with the CLI and removes the task folder after the review is answered, when it has one. Keep review screenshots or recordings until the review is answered or the project closes.

## Plans are temporary

A folder that must stay longer needs a non-empty `keep.md` explaining why. `python checks/run.py` lists old plan folders as a warning only.

## Editing cards

Only Main decides the card's content. An assigned worker uses the direct CLI only for Main-approved card changes. Agents must not rewrite `Goal`, `Why`, or `Done when` without the owner's agreement. The direct write commands require the new Warefac server version, which is not deployed yet.
