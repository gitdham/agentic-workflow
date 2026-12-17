# Product groups and project cards

`PROJECTS.md` at the workspace root keeps the user's goal visible from the idea to the review. It is Git-ignored and untracked. Write it in English.

## Products and projects

- A **product** is one folder under `products/`; it is a self-contained application, installation, or repository, for example `orchid-workspace`, a large Laravel application. A product is not a project: it holds zero or more projects.
- A **project** is one change inside a product, such as a feature, a bug fix, or an improvement, with its own goal. Each project has one card. A small single-purpose product gets one project card for its current work.

`PROJECTS.md` groups project cards under products.

## Format

    # Projects

    ## <product>
    Product: <one line saying what the product is>

    ### <product> / <project>   [active | parked]
    Goal: <user's words, 1 line>
    Why: <1 line>
    Done when: <1 checkable line>
    Now: <where it is> · Needs you: <nothing | one question>
    Updated: <YYYY-MM-DD>

- `Product:` says what the product is; mark it `[unconfirmed]` when inferred rather than quoted from a user-written brief.
- `Goal` uses the user's words; do not paraphrase them.
- `Done when` is one checkable line.
- `Now` states where the project is.
- `Updated` is the local date of the last card edit, as one ISO date with no time.

omboard sorts the cards of each column by `Updated`, newest first, and shows its age on the card; a card without `Updated` falls back to its agent's day, then to the date in `Now`.

`python checks/run.py` validates this format.

## Starting a project

1. The user tells Main the idea.
2. If the idea is a clear change inside an existing product (and within the active limit), Main does not wait for "ok": a worker adds the project card under that product, Main starts the planner in the card's project room, and Main shows What, Why, and Done when in the reply so the user can still correct anything.
3. Ask first only before creating a new product folder or repository, hitting the fourth active project limit, resolving an ambiguous scope, or taking an irreversible, paid, install, push, or publish action.

A project idea can also come from the user's backlog on omboard: an item he marks Ready for Main. Main reports it at session start per `## 1. Understand intent and discover repositories` in `docs/orchestrator.md`, then follows the steps above. A backlog item is not a card, and the board never writes `PROJECTS.md`.

A new product folder or repository still needs the user's agreement before creation.

## Active limit

At most three project cards are active across the whole workspace, not three active products. For a fourth idea, Main asks the user which active project to park before any work starts. A parked card stays in `PROJECTS.md`; it gets no agent work, and its open questions live in `## Waiting for you` in the product's decision file.

## Editing cards

- Only an assigned worker edits `PROJECTS.md`; Main decides the content; keep one writer at a time.
- Agents never rewrite `Goal`, `Why`, or `Done when`. Propose the change to the user; after the user confirms it, a worker applies it.
- After each verdict, Main has a worker update `Now` and `Needs you`.
- The worker that edits a card's `Goal`, `Why`, `Done when`, `Now`, or status sets its `Updated` line to today's local date, as one ISO date with no time, for example `Updated: 2026-12-13`.
- Write cards and review packets in plain English per `## 5. Report to the user` in `docs/orchestrator.md`.

## How omboard sorts cards

omboard, the workspace board in `products/omboard`, puts each card in one column. It reads the card's status, `Now`, and `Needs you`, and the open asks in the product's decision file. The first rule that matches wins:

1. `Needs you` is not `nothing` (an empty value also counts as nothing): Needs review.
2. The decision file has an open ask for the project: Needs review. An open ask is an item under `## Waiting for you` (or the old name `## Waiting for review`) that starts with the project name and is not marked `(on hold)`. omboard does not read `## Open questions`. An ask that does not start with a project name becomes its own question card in Needs review.
3. `Now` contains one of these phrases, in any letter case: `waiting for you`, `waits for you`, `waiting for the user`, `waits for the user`, `ready for you`, `in review`, `unreviewed`, `not yet confirmed`, `still to try`, `ready to review`: Needs review.
4. The card is `[active]`: In progress.
5. The first clause of `Now`, the text before the first `;`, `:`, or `(`, contains one of these whole words: `done`, `accepted`, `closed`, `retired`, `frozen`, `dropped`: Done.
6. Anything else: Resting, folded in the Backlog column.

Workers use these words on purpose when they write a `Now` line. Use a waiting phrase only when the user must act. Put a done word in the first clause only when the project is finished; "not done" there still counts as done. omboard links a live agent to a card only through the card name on the first line of its planner's brief; see `## 2. Record base SHAs and hand off` in `docs/orchestrator.md`.

## Session start

Main reads `PROJECTS.md` at session start and shows, for each active project, its product, goal, status, and what needs the user, at most five lines each.

## Plans are temporary

`plans/<task>/` holds work in progress only; it never holds truth. When a plan becomes code, tests, or docs, those files are the truth.

Product docs and code never reference `plans/` paths, because plans are local and temporary; point to the repo's own docs instead.

Before a task folder is deleted, anything worth keeping moves out: behaviour into code and tests, decisions into the product's decision file, and goals and status into the card. The planner's last step of a task is to list what must move; a worker moves it and deletes `plans/<task>/` after the user answered the task's review, when it has one. Screenshots or recordings for an open review stay until the review is answered or the project is closed.

A folder that must stay longer needs a non-empty `keep.md` in it saying why. `python checks/run.py` lists leftover folders as a warning only.

## Decision files

A product's decisions live in `docs/decisions.md` in that product's own repository, and its repository-specific memory in `.memory/MEMORY.md` there. The root `decisions/` folder holds only workspace-wide files (for example `decisions/workspace-setup.md`) and files for a product that has no repository yet; when that product gets a repository, its file moves there. A product's decision file holds its open asks, defaults taken, and reviews not yet answered. Use these sections as needed: `## Waiting for you`, `## Defaults taken`, `## Status notes`.

Every product's decision file keeps a `## Waiting for you` section. Write one line per ask: the date, the project, the question in plain English, the answers (a/b/c), and the picture path if there is one. A worker writes asks that exist only in chat there, batched once per Main turn; Main still edits no files. The worker that updates the card after each result removes answered lines. An ask older than about two weeks gets the question "This question is old. Ask again or drop?". An ask put on hold on purpose is marked `(on hold)`, so the page can tell it from an open ask. Workspace-wide asks go to `decisions/workspace-setup.md`.

When an item belongs to one project, prefix it with the project name. For an active project, one held question at a time moves to that project's card `Needs you` line; the rest wait in `## Waiting for you`. Parked projects keep every question there.
