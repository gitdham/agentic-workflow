# Review flow

Shared reference for all roles: review classes, held decisions, the Fix small issues before review rule, the Reviewable at handoff rule, and the chat review. Reviews happen in chat; no file queues work for the user.

## Choosing the review class

Every deliverable gets one class. Ask in order; the first "yes" decides.

1. Can an automated check prove the outcome (tests, measured metrics, diff of outputs)? → `machine`: no user action; one line in the final report, plus the artifacts that `## Reviewable at handoff` requires.
2. Is the remaining question a choice that is cheap to undo and has a defensible recommendation? → `optimistic`: proceed on the default and record durable implementation choices in code or a commit message. It is not shown to the user unless the default changes the project's goal; the deliverable still needs its artifacts (`## Reviewable at handoff`).
3. Does judging it need the user's senses, taste, or a physical device (feel, look, sound)? → `experience`: it gates on the user, and the planner MUST provide a recording or image with the review for visible work. For work that is not visible, the exception in `## Reviewable at handoff` applies.

Use `experience` only for what automation cannot judge.

Split mixed deliverables. A new input control is `machine` for its mapping math and tests and `experience` only for how it feels in the hand; only the second part waits for the user.

## Held decisions

A decision is held, not taken as a default, only at a hard gate (`## Routine autonomy and hard gates` in `docs/projects.md`): an unapproved push or deploy, an unrecoverable deletion or key revocation, or a real product or design direction fork, such as a change to what the user asked for. Spending money and installing software on the machine also still need approval. Everything else is `optimistic`.

- An active project's card carries its held question on its `Needs you` line. Keep other held questions in the project plan until they can be summarized on the card.
- A parked project keeps all its held questions there.

The line format, and who writes it: see `## Editing cards` in `docs/projects.md`.

## Fix small issues before review

A card moves to `needs_review` only when no fixable issue in its scope is open and it meets `## Reviewable at handoff`. This rule covers finished work; W2 research and W5 contract reviews keep their verdict rules in `docs/multiwave.md`.

In scope: the card's goal, the behavior or text the card changes, and anything the card's work broke, in whatever file it shows up. Out of scope: a pre-existing issue unrelated to all of these, even when it sits in a file the card touches. When it is unclear which applies, treat the issue as in scope.

1. Fix every real issue in the card's scope, whatever its severity and whoever finds it (Planner, Worker, Reviewer, Creative, or a check). This includes regressions the card's work caused and edge cases in the behavior it changed. "Minor", "low", or "non-blocking" is never a reason to leave one. An in-scope issue whose fix needs a file outside the brief's target does not become a note for that reason alone: Worker reports it, and Planner widens the slice or sends a new brief.
2. Re-verify each fix: re-run the checks it affects. For a Reviewer finding, also show evidence that the finding is gone.
3. An issue may stay, as a note with its reason, only when it is:
   - an external limit the team cannot fix;
   - a decision behind a hard gate (`## Routine autonomy and hard gates` in `docs/projects.md`); or
   - a pre-existing issue that is out of scope as defined above. Planner proposes a backlog card to Main.
4. Planner's report lists every issue left open. The card's `Needs you` never hands the owner a small bug the team can fix.
5. A taste preference or an idea for new scope is not an issue. It does not hold the card or widen it.
6. The two-failed-rounds limit still applies: an in-scope issue that is still not fixed goes to Main as an escalation. The card stays in `in_progress`; the issue does not become a note.

## Reviewable at handoff

A card moves to `needs_review`, and is shown to the owner, only when the owner can judge it at once from what chat shows. A text notice alone is never a handoff. Below, "artifact" means a visual artifact from item 1 or the explanation and proof from item 2.

**Nothing shown to the owner for review contains a code diff.** That means no patch, no `git diff` or `git show` output, no before/after listing of code or changed lines, and no link or file that is only a diff. This covers the chat review, the card's `Needs you`, attachments, and the review packet in Planner's report. Every review instead says in plain words what changed: what was true before, what is true now, and what that means for the owner. Such an explanation is not a "text notice alone". Agent-to-agent work is unchanged: Worker, Reviewer, and Planner may still use diffs and commits as evidence between themselves.

1. A visual, UI, or web change, whatever its review class, needs verified, ready-to-open visual artifacts: fresh screenshots of the final state staged where Main can attach them, a saved recording, or a live or local preview URL that answers at handoff. One or more of these. An `experience` review of something visible also needs a recording or image; a preview URL alone is not enough for it.
2. Any other change (CLI, backend, docs, rules, infrastructure) needs the plain-words explanation in the report itself. Where it applies, it also needs non-code proof of behavior: a live URL, a command with its real output, or live behavior. Diff output never counts as this proof. For docs, rules, and other changes with no behavior to run, the explanation, checked by a worker against the final files, is what the owner reviews. It says which rule or document changed and where it is in force. Quote final wording briefly only when the wording itself is what the owner judges, never as before/after lines. `experience` work that is not visible (sound, feel, a physical device) also needs a recording when one can be made. When none can, the review gives the reason, the exact steps for the owner to try it, and this explanation and proof. Visible work gets no such exception.
3. A mixed change needs both.
4. Verified means that a worker opened or requested each artifact after the last change, right before the move, and it shows the final state. Before Main shows an artifact in a later message or session, it has a worker or `sonic` confirm that it still opens and still shows the final state. For an explanation, that means it still matches the final files. For command output, the command still gives that output.
5. Planner's report and the card's `Needs you` say in plain words what changed, where the artifact is, and what to judge. In a GitHub repository, they also say this (`docs/worktrees.md`, R5):
   - Pull request open: its URL, and that closing checks it and cleans up, with no merge and no deploy.
   - No pull request because the push would start a deploy: that none is open, why, and a request to approve that push together with its deploy. A plain close does not approve it. The same applies when an open pull request cannot take the newest commits.
   - Stacked card: that none is open, and that closing it stops before any push and needs separate handling.
6. If an artifact is missing, broken, stale, or gone, the card does not move, and Main does not present it, also at session start. Planner has it fixed or regenerated first. If it cannot be produced, the card stays `in_progress` and goes to Main as an escalation. A text notice alone is never the fallback.
7. Artifacts, and any server behind a preview URL, stay until the owner answers or the card closes. A preview server that runs inside the card worktree stops before a local landing, or in a pull request close only when the close may clean up (`docs/worktrees.md`, R5 `### Close`), so a close that ends `REJECT` or `BLOCKED` leaves it running. Once the card is `done`, Main has a worker remove the staged files and stop the preview servers still running.

## Review in chat

Main shows each review in chat, one judgement at a time:

    Product / project: <product> / <project>
    Goal: <1–2 lines from the card>
    Since last time: <1 line>
    What changed: <plain words: before, now, what it means for you>
    Look at: <screenshot, recording, preview or live URL, command output, or the changed rule or document and where it is in force>
    Question: <one>
    Answer: (a) ok  (b) <likely problem>  (c) other

- Every review carries the artifacts from `## Reviewable at handoff`; an `experience` review carries a recording or image, except as that section allows for work that is not visible.
- A review never contains a code diff, as `## Reviewable at handoff` defines it.
- `optimistic` defaults are not shown; durable implementation choices belong in code or commit messages unless they change the goal.
- One review asks for one judgement. If two things need judging, show two reviews.
- Write reviews in English.
- No measurements, check counts, or history in a review; those belong in the final report. The before and now in `What changed` are not history. Command output that is the proof belongs in the review.
