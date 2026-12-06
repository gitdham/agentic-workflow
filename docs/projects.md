# Product groups and project cards

`PROJECTS.md` at the workspace root keeps the user's goal visible from the idea to the review. It is Git-ignored and untracked. Write it in English.

## Products and projects

- A **product** is one folder under `products/`; it is a self-contained application, installation, or repository, for example `conservana-workspace`, a large Laravel application. A product is not a project: it holds zero or more projects.
- A **project** is one change inside a product, such as a feature, a bug fix, or an improvement, with its own goal. Each project has one card. A small single-purpose product gets one project card for its current work.

`PROJECTS.md` groups project cards under products: one `##` heading per product, directly followed by exactly one `Product:` line, then 0..n `###` project cards.

## Format

    # Projects

    ## <product>
    Product: <one line saying what the product is>

    ### <product> / <project>   [active | parked]
    Goal: <user's words, 1 line>
    Why: <1 line>
    Done when: <1 checkable line>
    Now: <where it is> · Needs you: <nothing | one question>

- `Product:` says what the product is; mark it `[unconfirmed]` when inferred rather than quoted from a user-written brief.
- `<project>` is a short kebab-case name for the change.
- A card is exactly the five lines shown; `Needs you` stays on the `Now` line.
- `Goal` uses the user's words; do not paraphrase them.
- `Done when` is one checkable line.
- `Now` states where the project is. `Needs you` is `nothing` or exactly one question.

## Starting a project

1. The user tells Main the idea.
2. If the idea is a change inside an existing product, Main replies with three lines for that change: What, Why, and Done when.
3. The user says ok or corrects them.
4. A worker adds a project card under that product, and a planner starts.

A new product folder or repository still needs the user's agreement before creation.

## Active limit

At most two project cards are active across the whole workspace, not two active products. For a third idea, Main asks the user which active project to park before any work starts. A parked card stays in `PROJECTS.md`; it gets no agent work, and its open questions live in the product's decision file.

## Editing cards

- Only an assigned worker edits `PROJECTS.md`; Main decides the content; keep one writer at a time.
- Agents never rewrite `Goal`, `Why`, or `Done when`. Propose the change to the user; after the user confirms it, a worker applies it.
- After each verdict, Main has a worker update `Now` and `Needs you`.

## Session start

Main reads `PROJECTS.md` at session start and shows, for each active project, its product, goal, status, and what needs the user, at most five lines each.

## Decision files

Decision files stay per product: `docs/decisions.md` in the product's repository, or `plans/<name>/decisions.md` for work with no product folder, such as `plans/design-system/decisions.md`. A product's decision file holds its open questions, defaults taken, and reviews not yet answered. Use these sections as needed: `## Open questions`, `## Defaults taken`, `## Waiting for review`, `## Status notes`.

When an item belongs to one project, prefix it with the project name. For an active project, one held question at a time moves to that project's card `Needs you` line; the rest wait here. Parked projects keep every question here.
