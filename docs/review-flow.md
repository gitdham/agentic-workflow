# Review flow

Shared reference for Main and the planner: review classes, held decisions, and the chat review. Reviews happen in chat; no file queues work for the user.

## Choosing the review class

Every deliverable gets one class. Ask in order; the first "yes" decides.

1. Can an automated check prove the outcome (tests, measured metrics, diff of outputs)? → `machine`: no user action; one line in the final report.
2. Is the remaining question a choice that is cheap to undo and has a defensible recommendation? → `optimistic`: proceed on the default and record it in the product's decision file. It is not shown to the user unless the default changes the project's goal.
3. Does judging it need the user's senses, taste, or a physical device (feel, look, sound)? → `experience`: it gates on the user, and the planner MUST provide a recording or image with the review; if that is impossible, it says why or uses a `machine` check instead.

Use `experience` only for what automation cannot judge.

Split mixed deliverables. A new input control is `machine` for its mapping math and tests and `experience` only for how it feels in the hand; only the second part waits for the user.

## Held decisions

A decision is held, not taken as a default, when it is irreversible, costs money, installs software, pushes or publishes, changes a spec or the user's stated intent, or has no defensible default. Everything else is `optimistic`.

- An active project's card carries one held question at a time on its `Needs you` line; the rest wait in the product's decision file.
- A parked project keeps its held questions in the product's decision file.

Each product's decision file is `docs/decisions.md` in the product's repository, or `plans/<name>/decisions.md` when it has no product folder; see `## Decision files` in `docs/projects.md`.

## Review in chat

Main shows each review in chat, one judgement at a time:

    Product / project: <product> / <project>
    Goal: <1–2 lines from the card>
    Since last time: <1 line>
    Recording: <path or image>
    Question: <one>
    Answer: (a) ok  (b) <likely problem>  (c) other

- Every `experience` review carries a recording or image. If one is impossible, the planner says why in the review or uses a `machine` check instead.
- `optimistic` defaults are not shown; they live in the product's decision file unless they change the goal.
- One review asks for one judgement. If two things need judging, show two reviews.
- Write reviews in English.
- No measurements, check counts, or history in a review; those belong in the final report.
