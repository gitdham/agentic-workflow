# workspace-setup decisions

## Waiting for you

## Defaults taken
- context-audit: the root repository enables its pre-commit hook with `git config core.hooksPath .githooks`, so `python checks/run.py` runs before every root commit. Undo: `git config --unset core.hooksPath`.

## Dashboard decisions (2026-12-09)

1. The page does not change cards. It prepares a message; Main decides; a worker writes.
2. Open asks live under `## Waiting for you` in each product decision file. Workspace-wide asks live in `decisions/workspace-setup.md`.
3. A worker writes that section, batched once per Main turn. Main still edits no files.
4. Four states — Working on it, Waiting for you, Resting, Finished — replace active and parked only after the mocks are judged. "Waiting for you" does not count toward the limit of 3. Not implemented now.
5. The home screen is chosen from the mocks; the creative guess is D.
6. The page has a few lines of script only for the copy button.
7. The page does not run all the time. Main starts it when it sends the link.
8. No direct "Send to Main" button for now. Revisit if paste is too clumsy.
9. A view of the work PC comes later, read-only and opt-in.
10. The workspace does not adopt Backlog.md or a similar tool.

## omp session storage (2026-12-13)

The user approved this storage policy for omp session files on 2026-12-13.

1. Daily compression is on: `gc.autoCompress` is set in omp. This was done on
   2026-12-13 and freed about 1.2 GB on disk. Undo it with
   `omp config set gc.autoCompress false` and then `compact /u`.
2. The blob sweep runs monthly, and its preview is read first. The first run
   deleted 30 unused images (3 MB).
3. Sessions stay unchanged for 90 days. After that they are zipped by month into
   `~/omp-session-archive`, with an index at `~/omp-session-archive/index.jsonl`.
   The tool is now in `tools/omp-hygiene/`; usage is in
   `tools/omp-hygiene/README.md`.
4. Archives are deleted only with the user's explicit word. The tool has no
   delete command.
5. The user approved a scheduled task for the monthly runs on 2026-12-13. Its
   name is `omp-hygiene-monthly`. It runs on day 1 of every month at 04:00 and
   catches up after a missed start. It runs `monthly --apply` as the current
   user without admin rights. Remove it with
   `schtasks /delete /tn omp-hygiene-monthly /f`. The user also decided on
   2026-12-13 that `strip` is never used.

## Status notes
- context-audit (closed 2026-12-08): pre-registered three blinded conditions — full agent text, domain docs only, and a minimal root — each run three times on two card tasks with one cheap executor.
- Scorecard out of 20: full 12, domain-only 12, minimal root 12; both prune layers failed (protocol A−B = 0, domain B−C = 0), so neither text layer earned its context in that experiment.
- Kept: `checks/` and the pre-commit hook that runs `python checks/run.py`. Removed: nothing net; the 300-line prune of protocol docs was reverted.
- The user reverted that prune on 2026-12-08 because the experiment covered only card tasks, used one cheap executor, and did not test Main's role.
- The user set the active-project limit to 3 on 2026-12-08 (was 2).
- The user approved the WSL ban bullet in .omp/RULES.md on 2026-12-08 after agents started WSL (CardKeeper ran `rtk proxy bash -c`); the user will switch off the `bash.exe` app execution alias himself.
- The user discontinued led-installation on 2026-12-08 and approved deleting plans/led-installation without promoting its held decisions; no copy exists elsewhere, so they are not recoverable. The products/led-installation repository stays untouched.
- 2026-12-09: the user accepted the Sounding basics rewrite; the Sounding-bound plan folders were promoted into products/sounding docs/decisions.md (2c67ee4) and deleted; branch rewrite/basics was pushed to origin without a pull request or merge; the temp folders plans/echocraft-verify and plans/sounding-eq-mock were deleted.
- 2026-12-09: the user chose a light plain-English rule for user-facing text (in the style of ASD-STE100, not the full standard); agent-to-agent text is unchanged and no sentence-length check was adopted.
- 2026-12-10: the user discontinued the multi-node project; plans/multi-node-pilot and plans/multi-node-workspace were deleted; the unmerged root branch setup/multi-node, the worktree workspace-multinode, and the leftovers on work-pc and the VPS were not touched, pending his decision (the branch and worktree were later removed, see below).
- 2026-12-10: the user removed the local root branch setup/multi-node (tip 66a9f9328f6edad87683ea416c5e512bed4bd8b1, last commit 2026-12-02) and its worktree workspace-multinode; the branch held docs/machines.md, tools/machines/ and 9 test files. It is recoverable only through `git reflog` or the tip hash until Git cleans unreachable commits (about 30-90 days by default).
- 2026-12-11: the user decided that Main reads his project-board backlog at every session start and tells him which items are Ready for Main; the rule is in `docs/orchestrator.md`. No check script was added, because the backlog is his own optional data.
- 2026-12-12: the user renamed the product project-board to omboard (folder products/omboard, package, service, cards, and the backlog path in docs/orchestrator.md) because he chose omboard as the board's name before its first GitHub push; no remote was added.
- 2026-12-12: omboard has a GitHub backup at git@github.com:gitdham/omboard.git (main only, private by the user's choice); the root repo is not pushed.
- 2026-12-12: the user asked to close four gaps between the rules and omboard: planner briefs name their card on the first line, `docs/projects.md` lists the words omboard reads, real asks moved under `## Waiting for you` in the product decision files, and Main has a worker check at session start whether omboard runs and tells the user.
- 2026-12-12: the omboard GitHub backup history was rewritten (file contents only: personal paths and addresses removed; author unchanged) and force-pushed once with the user's approval; the backup bundle of the old history was deleted at the user's request on 2026-12-12.
- 2026-12-12: a read-only personal-data scan of the pushed repos (root, sounding, echocraft-web, synthwave-flight, conservana-workspace) found one real secret, in conservana-workspace; the user deferred it (see decisions/conservana-workspace.md). He chose tree cleanups only, with no history rewrite, the GitHub no-reply address for new commits, and treating all repos as possibly public.
- 2026-12-12: Main checks `proc://` for an agent still working on a card before parking it as done, then parks the card, deletes its plan folder, and stops its agents in one step; each card edit uses a fresh worker, because omboard links an agent to a card by the card name in its first task.
- 2026-12-13: the user chose option 3 for card order on omboard: sort by the card's `Updated:` date, else the newest linked agent activity, else the date in its Now line, else file order; cards get one line `Updated: YYYY-MM-DD` after `Now:`, set by the worker that edits the card, and the `cards` check requires it.
