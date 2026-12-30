---
name: Reviewable project handoffs
description: Prepare and deliver reviewable project handoffs when a task moves
  to Needs Review. Use this whenever a Planner or Worker completes a project or
  release so the user receives concrete, ready-to-inspect deliverables instead
  of a text-only notice.
---

## The rule

Nothing shown to the user for review contains a code diff: no patch, no `git diff` or `git show` output, no before/after listing of code or changed lines, and no link or file that is only a diff. Say in plain words what was true before, what is true now, and what that means for the user. The full rule is in `## Reviewable at handoff` in `docs/review-flow.md`.

## Procedure

1. **Audit the handoff before messaging the user.**
   - Check the completion report for a concrete, ready-to-inspect deliverable: screenshots, a live or local preview URL, a recording, real command output, or, for a change with no behavior to run, a plain-words explanation that a Worker checked against the final files.
   - Never send a bare Needs Review notice, because the user must be able to judge the finished work directly before deciding.

2. **Select and delegate the right deliverable to an available Worker.**
   - Never capture screenshots, copy files, or start servers yourself, because Main only orchestrates and delegates execution.
   - **UI or visual changes (local or live):** Require verified screenshots across relevant viewports (e.g., desktop and mobile). If screenshots sit in an agent-private directory, delegate to a Worker to copy them into a shared temp folder and verify matching file sizes and SHA-256 hashes.
   - **Interactive web changes (or when an existing preview port runs an older build):** Delegate to a Worker to build and serve an isolated temporary copy (e.g., from a clean `git archive` in a temp directory on a separate port) and verify it responds with `HTTP 200`. Do not disturb existing preview ports or modify repository files, because parallel work and existing previews must stay isolated.
   - **Non-visual, documentation, or config changes:** Include the plain-words explanation. Add non-code proof of behavior where it applies: a live URL, a command with its real output, or live behavior. For docs or rules, name what changed and where it is in force. Quote final wording briefly only when the wording itself is what the user judges.

3. **Deliver the review packet to the user.**
   - Use the format in `## Review in chat` in `docs/review-flow.md`: one judgement per review, written in English.
   - Say in plain words what changed, as the rule above requires.
   - Attach staged screenshots or recordings directly to your response using `attach_files_to_response`, or provide the live/local preview URL prominently. For an `experience` review of something visible, a preview URL alone is not enough.
   - Keep each handoff concise and actionable: list what to inspect (viewports, routes, or interactions), note any untested areas, and ask one question whose answers give the exact decision options (e.g., close, push/deploy, or request changes).
   - Leave measurements, check counts, and history out of the review; they belong in the final report. Command output that is the proof stays in the review.
   - Note that any temporary staging folder or preview server is isolated and will be cleaned up once the user decides.

4. **Clean up after the user decides.**
   - Once the user approves, closes, or moves the project forward, delegate cleanup to a Worker: remove temporary screenshot folders, stop any temporary preview server by PID, and delete its temp directory.
   - Verify the Worker reports that no temporary files remain and no repository files were touched.

## Expected Output & Verification

- **What the user expects:** Every Needs Review update arrives ready to judge immediately—with a plain-words explanation, plus attached screenshots, a working preview URL, or real behavior proof where they apply—and clear next-step options. It never contains a code diff.
- **Pre-send checklist:**
  - A concrete deliverable is given: an attachment, a link, real output, or a checked plain-words explanation (never a bare status update).
  - The message contains no code diff and says what was true before, what is true now, and what that means for the user.
  - The Worker verified the deliverable (matching hashes/sizes for staged files, `HTTP 200` and PID/port recorded for local previews, clean `git status`, and existing ports untouched).
  - The message states what to check, any gaps not tested, and the decisions available to the user.
