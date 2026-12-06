# Project cards

`PROJECTS.md` at the workspace root keeps the user's goal visible from the idea to the review. It is Git-ignored and untracked. It holds one card per project, named by the project folder, for example `sounding`. Write cards in English.

## Card format

One card is exactly five lines:

    ## <project>   [active | parked]
    Goal: <user's words, 1 line>
    Why: <1 line>
    Done when: <1 checkable line>
    Now: <where it is> · Needs you: <nothing | one question>

- `Goal` uses the user's words; do not paraphrase them.
- `Done when` is one checkable line.
- `Now` states where the project is. `Needs you` is `nothing` or exactly one question.

## Starting a project

1. The user tells Main the idea.
2. Main replies with three lines: What, Why, and Done when. Keep this to about a minute.
3. The user says ok or corrects them.
4. A worker writes the card, and a planner starts.

Agents must not create a new product or repository without the user's agreement.

## Active limit

At most two projects are active. For a third idea, Main asks the user which active project to park before any work starts. A parked card stays in `PROJECTS.md`; it gets no agent work, and its open questions leave `Needs you` for its decision file.

## Editing cards

- Only an assigned worker edits `PROJECTS.md`; Main decides the content; keep one writer at a time.
- Agents never rewrite `Goal`, `Why`, or `Done when`. Propose the change to the user; after the user confirms it, a worker applies it.
- After each verdict, Main has a worker update `Now` and `Needs you`.

## Session start

Main reads `PROJECTS.md` at session start and shows, for each active project, its goal, its status, and what needs the user, at most five lines each.

## Decision files

Each project has one decision file: `docs/decisions.md` in the project's repository, or `plans/<project>/decisions.md` when the project has no repository. It holds the project's open questions, defaults taken, and reviews not yet answered. Use these sections as needed: `## Open questions`, `## Defaults taken`, `## Waiting for review`, `## Status notes`.

For an active project, one held question at a time moves to the card's `Needs you` line; the rest wait here. Parked projects keep every question here.
