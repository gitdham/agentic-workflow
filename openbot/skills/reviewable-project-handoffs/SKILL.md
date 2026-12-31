---
name: Reviewable project handoffs
description: Prepare and deliver reviewable project handoffs when a task moves
  to Needs Review. Use this whenever a Planner or Worker completes a project or
  release so the user receives concrete, ready-to-inspect deliverables instead
  of a bare notice.
---

## The rule

Nothing shown to the user for review contains a code diff: no patch, no `git diff` or `git show` output, no before/after listing of code or changed lines, and no link or file that is only a diff. Say in plain words what was true before, what is true now, and what that means for the user. The full rule is in `## Reviewable at handoff` in `docs/review-flow.md`.

## Procedure

1. **Audit the handoff before messaging the user.**
   - Check the completion report for what `## Reviewable at handoff` in `docs/review-flow.md` accepts. A visual, UI, or web change needs one or more verified visual artifacts: fresh screenshots of the final state, a saved recording, or a live or local preview URL that answers at handoff. Any other change needs a plain-words explanation, plus non-code proof of behavior where it applies. A mixed change needs both.
   - Never send a bare Needs Review notice, because the user must be able to judge the finished work directly before deciding.

2. **Select and delegate the right deliverable to an available Worker.**
   - Never capture screenshots, copy files, or start servers yourself, because Main only orchestrates and delegates execution.
   - **UI or visual changes (local or live):** Require one or more of: fresh screenshots of the final state staged where Main can attach them, a saved recording, or a live or local preview URL that answers at handoff. An `experience` review of something visible also needs a recording or image. When screenshots are used, cover the relevant viewports (e.g., desktop and mobile). If they sit in an agent-private directory, delegate to a Worker to copy them into a shared temp folder and verify matching file sizes and SHA-256 hashes.
   - **When an isolated preview is needed (e.g., no live or local preview shows the final state):** Delegate to a Worker to build and serve an isolated temporary copy (e.g., from a clean `git archive` in a temp directory on a separate port) and verify it responds with `HTTP 200`. Do not disturb existing preview ports or modify repository files, because parallel work and existing previews must stay isolated. An existing live or local URL that answers and shows the final state is enough.
   - **Non-visual, documentation, or config changes:** Include the plain-words explanation. Add non-code proof of behavior where it applies: a live URL, a command with its real output, or live behavior. For docs or rules, name what changed and where it is in force. Quote final wording briefly only when the wording itself is what the user judges. `experience` work that is not visible (sound, feel, a physical device) also needs a recording when one can be made; when none can, give the reason and the exact steps to try it.

3. **Deliver the review packet to the user.**
   - Use the format in `## Review in chat` in `docs/review-flow.md`: one judgement per review, written in English.
   - Say in plain words what changed, as the rule above requires.
   - In a GitHub repository, give the pull request URL and say what closing does. When none is open (a deploy, or a stacked card), say why, per item 5 of `## Reviewable at handoff` in `docs/review-flow.md`. The push itself follows `docs/worktrees.md`, R5.
   - For a visible change, attach staged screenshots or recordings directly to your response using `attach_files_to_response`, or provide the live/local preview URL prominently. For an `experience` review of something visible, a preview URL alone is not enough.
   - For any other change, show the real command output, live URL, or live behavior where it applies. For docs, rules, and other changes with no behavior to run, the checked plain-words explanation is enough; say where the change is in force.
   - Keep each handoff concise and actionable: list what to inspect (viewports, routes, interactions, or the changed rule or document), note any untested areas, and ask one question whose answers give the exact decision options (e.g., close, push/deploy, or request changes).
   - Leave measurements, check counts, and history out of the review; they belong in the final report. Command output that is the proof stays in the review.
   - If a temporary staging folder or preview server exists, note that it is isolated and will be cleaned up once the user decides.

4. **Clean up after the user decides.**
   - Once the card is `done` (a pull request close stops a server in the card worktree itself, only when the close may clean up, per `docs/worktrees.md`, R5 `### Close`; a close that ends `REJECT` or `BLOCKED` leaves it running), delegate cleanup to a Worker: remove temporary screenshot folders, stop any temporary preview server by PID, and delete its temp directory.
   - Verify the Worker reports that no temporary files remain and no repository files were touched.

## Expected Output & Verification

- **What the user expects:** Every Needs Review update arrives ready to judge immediately—with a plain-words explanation, the visual artifacts for a visible change (screenshots, a recording, or a preview URL), and real behavior proof where it applies—and clear next-step options. It never contains a code diff.
- **Pre-send checklist:**
  - A visible change has a screenshot, a recording, or a preview URL (an `experience` review needs a recording or image). Any other change has a plain-words explanation, plus real proof where it applies (never a bare status update).
  - The message contains no code diff and says what was true before, what is true now, and what that means for the user.
  - A Worker opened or requested each artifact after the last change, and it shows the final state; an explanation still matches the final files, and a command still gives its output. Copied screenshots have matching sizes and hashes. A preview built for this handoff has its PID and port recorded, with `git status` clean of its changes and existing ports untouched.
  - The message states what to check, any gaps not tested, and the decisions available to the user.
