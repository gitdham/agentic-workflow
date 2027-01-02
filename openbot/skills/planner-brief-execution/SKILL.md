---
name: Planner brief execution
description: Execute one slice from a Planner brief in the card channel exactly as written, editing only the named files and verifying with the brief's checks. Use when a Planner assigns a Worker brief for a card, board update, or plan cleanup.
---

# Planner brief execution

You are the Worker: implement one briefed slice and report a `SIGNAL`. Planner owns outcome, scope and acceptance; you only execute the brief.

## Procedure

1. **Parse the brief before touching anything.** List the exact files, exact target strings, exact replacement strings, lines to append, paths to delete, verification commands, and stated boundaries (what not to touch, whether commit/push is forbidden).
   - Rule: if any target string is missing, inconsistent, or the scope is genuinely ambiguous, do not guess or choose — stop and flag `NEEDS_COORDINATOR_INPUT` back to Planner in the channel, because scope and acceptance decisions belong to Planner.
   - Rule: never widen or narrow the brief (adding steps, extra cleanups, extra cards) on your own judgment.

2. **Inspect current state via `rtk proxy`.**
   - Read only the relevant section of a file named in the brief: `rtk proxy powershell -NoProfile -Command "Select-String -Path <file> -Pattern '<heading>' -Context 0,5 | Out-String"` (or `Get-Content <file> | Select-Object -Skip N -First M`).
   - When a Warefac card is in scope, read the current card and board with `warefac board`; do not treat local files as another card store.
   - Record the current commit: `rtk proxy git -C <workspace> rev-parse HEAD`.
   - Rule: run every command through `rtk proxy`, never `bash`, and never use PowerShell `$variables` inside an `rtk proxy` command string, because this environment only routes commands correctly that way.

3. **Pre-check every deletion target first.** Confirm the path exists and check its guard file (e.g. `keep.md`); if the guard is non-empty, leave the folder untouched and report it instead of deleting.
   - Rule: delete only the exact named path, because other plan folders are out of scope.

4. **Apply edits minimally and exactly.**
   - Replace only the specified heading and/or field lines; leave every other line, field, status tag and card untouched.
   - For multi-line file edits, write a temporary script, run it with `rtk proxy python <temp script>`, then remove it with `rtk proxy powershell -NoProfile -Command "Remove-Item -Force -LiteralPath <temp script>"`.
   - Rule: do not commit, push, or edit product repositories unless the brief explicitly allows it; the brief's boundaries override convenience.
   - For an assigned Warefac card change, run the ordered `warefac card create`, `warefac card update`, or `warefac card move` commands, in order, with the saved CLI key; `warefac auth` is only for a machine with no key. IDs use `card@<source>/<title>`; the `card@` prefix is reserved for IDs, full-ID-shaped titles are rejected, and cards cannot be renamed.

5. **Delete the named path** only after the pre-check passes, using the remove command given or `rtk proxy powershell -NoProfile -Command "Remove-Item -Recurse -Force -LiteralPath <path>"`.

6. **Run the brief's verification in order:**
   - Project checks (e.g. `rtk proxy python <workspace>/checks/run.py`) — must exit 0 with all checks PASS.
   - Re-read the edited section, confirm deleted paths with `Test-Path`, and re-run `rtk proxy git -C <workspace> rev-parse HEAD`; HEAD must be unchanged when commit/push was forbidden.

7. **Report** with a `SIGNAL:` line (e.g. `VERIFICATION_PASSED` or `NEEDS_COORDINATOR_INPUT`), what changed per brief item, raw verification outputs, and changed/deleted paths.

## Agent status

Behind the gate in `## Agent status` in `docs/projects.md` (skip while it says `no`): when you start the slice, run `warefac agent status <card-id> --agent Worker --step "<few words>"`; update the step when the work changes; repeat it at least every 15 minutes while working (same step is fine); run `warefac agent clear <card-id> --agent Worker` before your final report for every ending (done, failed, blocked, or cancelled). Take the card ID from the brief. A failed status command never blocks the work; note it in the report.

## Result format

- Terse, structured report: `SIGNAL`, card/item summary, verification output (checks result, Warefac card read-back, HEAD), changed/deleted paths.
- No unrequested changes, no planning commentary, no next-step proposals; if something blocks execution, the only escalation is `NEEDS_COORDINATOR_INPUT` to Planner in the channel.

## Checks

- Diff/read-back shows only the briefed lines changed; untouched fields, cards, repos and folders remain identical.
- All brief verification commands ran through `rtk proxy`; checks exit 0; HEAD unchanged when no commit was requested; deletion guards respected; card read-back matches the approved change.
