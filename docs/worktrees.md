# Card worktrees and closing a card

Several cards may change one repository at the same time. Each card works in its own Git worktree on its own branch. In a GitHub repository, a card's finished work is pushed and gets a pull request before the card moves to `needs_review` (R5), so the owner reviews the result and the pull request together. The owner's close then checks that pull request and cleans up. In a repository with no GitHub remote, the close lands the branch locally on the integration branch (R4). A stacked card in a GitHub repository is the exception: nothing is pushed, and its close stops (R5). This page is the only source for these rules; other files link here.

## Terms

- **Main checkout**: the repository's normal folder (`products/<repo>`, or the workspace root for `workspace-setup`).
- **Integration branch**: the branch the main checkout has checked out when the card starts. Planner records its name and SHA in the contract.
- **Remote**: `origin`, unless the repository's `AGENTS.md` names another.
- **Base branch**: in a GitHub repository, the remote branch that the main checkout's branch tracks; if it tracks none, the remote's default branch. The repository's `AGENTS.md` may name another. Written `<remote>/<base>`. `<base>` always means this recorded branch.
- **Card worktree**: `worktrees/<repo>/<slug>` under the workspace root, on branch `card/<slug>`. Use `workspace` as `<repo>` for the root repository. Keep `<slug>` short, to stay clear of Windows path limits. The folder is outside `products/`, so product listings and repository locks do not cover it.
- **Landing**: moving a closed card's commits onto the integration branch.
- **Push brief**: the Planner brief that orders a worker to push the card branch and open or update its pull request (R5).
- **Reviewed commit**: the commit of `card/<slug>` that the owner reviews. Planner records its SHA at each move to `needs_review`.
- **Close request**: what Main sends when the owner closes a card: a pull request close (R5) or a landing (R4).

## Which close applies

| The repository's remote | Close type |
|---|---|
| on github.com | pull request (R5) |
| none | local landing (R4) |
| not on github.com | local landing (R4) and no push: no GitHub pull request is possible there |

If the repository has remotes but none is the remote defined above, Planner returns `BLOCKED`. The contract records the close type and, for a pull request close, the remote name and the base branch. With no permission to push to the remote, the result is `BLOCKED`: never fork, change remotes, or change repository settings to get around it.

## R1 Isolation

1. A new card that changes a repository works in its own worktree. One card per worktree, one branch per worktree. In a GitHub repository the worktree starts from `<remote>/<base>` after `git fetch <remote>`, never from a local branch, and the recorded base SHA is that remote commit. The only exception is a stacked card (item 5). In other repositories it starts from the integration branch's current commit.
2. The single-writer rule applies per working tree. Two cards may write in the same repository at the same time only in different worktrees. The main checkout is for landing and for the update after a merge (R6).
3. These work in the main checkout instead, still one writer at a time and never during a landing: a short-path trivial edit; a card that cannot work in a worktree, with the reason in its contract; and a card that started in a main checkout before this rule arrived, which finishes there. In a local-landing repository, work already committed on the integration branch needs no landing. In a GitHub repository, such work still goes into a pull request (R5 step 2).
4. Never move, stash, reset, or commit another card's uncommitted work in the main checkout. It does not stop a new card from starting in a worktree.
5. A card worktree starts from commits only. A card that needs another card's unlanded work waits until that work lands. In a GitHub repository, local commits that are not on the remote stay where they are: never carry them into a card, push them, or reset them. A card that needs them, or needs another card's unmerged pull request, gets `BLOCKED` from Planner, naming what is missing. The owner can approve pushing the base branch, or merge the pull request. A dependent stack is allowed only under `docs/stacked-prs.md`, which says where its worktree starts. A **stacked card** is one that is built on another card's unmerged branch, or that splits its own work into dependent pull requests; Planner records it in the contract.
6. Never use `git stash` in a repository with card worktrees: all its worktrees share one stash list.
7. A nested product is its own repository. A root-repository worktree does not contain `products/`, `plans/`, `LOCAL.md`, or other ignored files; read those from the workspace root. Rules for agents are in force only once they are in the main checkout (R4, or R6 item 3).
8. Every brief names the working tree to use. For ordinary work that is one tree: the card worktree, or the main checkout for an exception in item 3. A landing brief names two: the card worktree for the rebase and checks, and the main checkout for the merge. A push brief and a pull request close brief name only the card worktree. An agent uses no other tree.

Create in a GitHub repository, for the root repository (run from the workspace root):

    git fetch <remote>
    git worktree add --no-track -b card/<slug> worktrees/workspace/<slug> <remote>/<base>

Create in a GitHub repository, for a product (run inside `products/<repo>`):

    git fetch <remote>
    git worktree add --no-track -b card/<slug> ../../worktrees/<repo>/<slug> <remote>/<base>

`--no-track` keeps the card branch from tracking the base. The recorded base SHA is `git rev-parse <remote>/<base>`.

Create in a local-landing repository, for the root repository (run from the workspace root, on the integration branch):

    git worktree add -b card/<slug> worktrees/workspace/<slug> <integration-branch>

Create in a local-landing repository, for a product (run inside `products/<repo>`, on the integration branch):

    git worktree add -b card/<slug> ../../worktrees/<repo>/<slug> <integration-branch>

## R2 Disjoint-area check

1. Main starts cards one at a time. Each start brief lists the cards already open in that repository (`in_progress`, `needs_review`, or parked with work that is not yet landed or in a pull request). A card waits only for the cards on its own list, never for one that started later.
2. Before the first change, Planner writes the card's area (files, folders, shared interfaces) in the card's `Now` field. Then it compares the area with every card on its list, using their `Now` area and their real changes: the branch against the commit it started from, plus uncommitted files, including those in the main checkout. If a listed card is being worked on now and started under these rules but has no area in `Now` yet, the new card waits for that area before it compares. For a listed card that is parked, in `needs_review`, or started before these rules, and that has no area in `Now`, the new card compares with that card's `Goal` and its real changes instead.
3. In a GitHub repository, also compare with every open card pull request there (read with `gh pr list`), whether its card is `done` or still open. A listed card with an open pull request counts once, under this item. On overlap, the new card waits until that pull request is merged or closed: its `Now` names the pull request, and Main does not restart it before then.
4. No overlap: the card starts. Overlap: the card waits. Planner returns `BLOCKED`, naming the other card and the shared area. Main puts the card back in `backlog` and starts the next ready card.
5. A change that touches everything overlaps with every card and runs alone in the repository: dependency upgrades, repository-wide formatting or renames, data migrations, and changes to an interface that other open cards use.
6. Small additive edits to a common file (docs index, changelog, `.memory/MEMORY.md`) are not an overlap. The close resolves them.
7. If the area grows during the work, Planner updates it and compares again before the new files change. When areas grow into each other, the card that started later stops before it touches the shared files.
8. Every later `Now` update keeps the area until the card's close ends.

## R3 Windows and ports

1. Each worktree installs its own dependencies. Never link or junction `node_modules` or any other folder from a different checkout: deleting the worktree can delete the target's files.
2. Ignored files such as `.env` are not in a new worktree. Copy only what the card needs, never commit it, never print its values. Local databases and data folders are separate per card.
3. Each server gets a free port, checked just before start, with the tool's fail-if-taken option when it has one. Never take the repository's default port, omboard's 4611, or another card's port. The report records port, PID, and start folder.
4. A server whose working folder is in a worktree locks that folder on Windows. Start a server that must outlive the work from a folder that stays. If it must run inside the worktree, stop it before removal: for a local landing, before the landing (R4 item 4); for a pull request close, only when the close may clean up (R5 `### Close`), so a close that ends `REJECT` or `BLOCKED` leaves it running.
5. Stop only a process this card started, by its recorded PID, after confirming that the PID is still that process. Never stop processes by name.
6. Remove a worktree with `git worktree remove` and no `--force`. Before that, check that nothing is uncommitted and that ignored files hold nothing worth keeping. If Windows says the folder is in use, stop this card's own server and retry once. If it still fails, report the folder and the branch. On Windows a failed removal can already have emptied the folder and unregistered the worktree, so `git worktree list` no longer shows it and `git worktree remove` cannot retry it. Once the process that holds the folder is stopped (item 5), remove that leftover with `Remove-Item <path>` (no `-Recurse`, so it refuses a folder that is not empty), only after you confirm that the path is under `worktrees/`, is not in `git worktree list`, and is empty. If it is not empty, report it and do not delete it. Never delete a registered worktree folder by hand to get around a failure. Delete the branch only after the folder is gone.

Remove, for the root repository (run from the workspace root):

    git worktree remove worktrees/workspace/<slug>

Remove, for a product (run inside `products/<repo>`):

    git worktree remove ../../worktrees/<repo>/<slug>

Remove the empty `worktrees/<repo>` and `worktrees` folders only if you created them and nothing else is in them.

## R4 Merge queue

For local-landing repositories only.

1. The owner closing a card approves its local landing. It never approves a push or deploy.
2. The queue is per repository, in the order the owner closed the cards. Main holds it: it sends one landing request at a time per repository, and sends the next only when the previous one has ended. A waiting card stays in `needs_review`, and its `Now` says that it is approved and waits to land. Different repositories may land at the same time.
3. Main sends the landing request to Planner in the card's own project room. Planner briefs one Worker. The brief names the repository's main checkout, the worktree, the card branch, the integration branch, and the full check commands. The landing runs in the worktree (rebase, checks) and in the main checkout (merge).
4. Before the landing: no agent works on the card, everything is committed, no preview server runs inside the card worktree, and the main checkout is on the integration branch with no writer and no unfinished merge or rebase.
5. Steps, in order:
   - (a) Record both branch tips: `git rev-parse <integration-branch>` and `git rev-parse card/<slug>`.
   - (b) In the worktree, rebase the card branch onto the integration branch: `git rebase <integration-branch>`.
   - (c) In the worktree, reinstall dependencies if the lockfile changed, then run the repository's full checks on the rebased result.
   - (d) If the integration branch moved since (a), go back to (a): `git rev-parse <integration-branch>` again.
   - (e) In the main checkout: `git merge --ff-only card/<slug>`.
   - (f) Confirm that the integration branch is at the tested commit: `git rev-parse <integration-branch>` equals `git rev-parse card/<slug>`.
6. Checks that passed before the rebase do not count. Nothing lands untested.
7. A rebase conflict: Worker may resolve it only when both sides' reviewed behavior is kept; otherwise it runs `git rebase --abort` and the request ends with `REJECT` (item 8). After a resolution, the full checks run. If the resolution changed what the owner reviewed, do not run the merge step: the request ends with `REJECT`, the integration branch is unchanged, and the card leaves the queue. Planner prepares fresh artifacts and the card returns to `needs_review`. It joins the end of the queue only after the owner closes it again.
8. A failed check, or an aborted rebase: the integration branch is unchanged, the request ends with `REJECT`, the card goes back to `in_progress` for a correction and leaves the queue, and the next card lands. After the fix, a card whose reviewed result is unchanged rejoins the end of the queue without a second owner approval. If the reviewed result changed, it goes through `needs_review` again. If all three slots are full, the correction waits for a free slot.
9. If `--ff-only` refuses, never use stash, reset, force, or a merge commit. A moved branch goes back to (a). An uncommitted file in the way, or any other blocker, ends the request with `BLOCKED`: the card keeps its place and the next card in the queue may land. Planner reports which card or agent owns the blocker. Main sends the request again when the one who owns the blocker has cleared it. A blocker that stops every landing in the repository (a writer or an unfinished merge in the main checkout) holds the whole queue; Main does not send the next request until it is cleared.
10. After the landing: remove the worktree (R3 item 6), then delete the branch with `git branch -d card/<slug>` (never `-D`). If the folder cannot be removed, the landing still counts: the request ends with `ACCEPT`, and the report names the folder and the branch that stay. Main has a worker retry the removal later, and the branch is deleted only after the folder is removed. Then the card moves to `done` and the project room is archived.
11. The owner drops a card without landing it: keep its branch. Deleting unlanded commits is an unrecoverable deletion and needs the owner. Remove its worktree only when nothing in it is uncommitted. In a GitHub repository, nobody merges a dropped card's open pull request: it stays open until the owner says to close it. Main tells the owner that it is open and asks; on the owner's word a worker closes it.
12. This queue does not apply to a GitHub repository: its cards close by pull request (R5), and dependent stacks keep `docs/stacked-prs.md`. Never rebase a branch that is already pushed.
13. A card needs no close request and may move to `done` on the owner's close when it changed no repository, the owner dropped it (item 11), or its work is already delivered without a pull request of its own: on the integration branch in a local-landing repository, or on the remote base branch in a GitHub repository. A card with its own pull request, open or merged, always gets the close request, unless it is dropped: the close checks the pull request and cleans up (R5). Every other card is `done` only after it has landed, or its pull request close ended with `ACCEPT`.

A close request (R4 or R5) ends with one result:

- `ACCEPT`: it landed, or its pull request is verified (open or merged) and the card is cleaned up; the report names the commit or the pull request URL.
- `REJECT`: it did not; the report gives the reason. The card leaves the queue (items 7 and 8).
- `BLOCKED`: it did not and waits; the report says on what. A queued card keeps its place (item 9).

`ACCEPT` has two meanings. `ACCEPT` for finished work leads to `needs_review`. `ACCEPT` for a close request goes to Main and never moves the card to `needs_review`; Main has the card moved to `done`.

## R5 Pull request

For GitHub repositories.

### Standing approval

Exactly two outside actions need no word from the owner: pushing a card's own branch `card/<slug>`, and opening its one ready pull request against `<base>`. Keeping that pull request's title and body true is part of it.

All of these must hold:

- The remote is on github.com, and the card is not stacked (R1 item 5).
- The work is committed.
- The full checks passed on the exact commit to be pushed.
- Reviewer passed, when the contract asks for one.
- No fixable issue in the card's scope is open.
- The review artifacts are ready.
- No deploy starts, or the owner approved it (`### Deploy check` item 4).

These still need the owner's explicit approval: a merge, auto-merge, a deploy, a force push (also `--force-with-lease`), a push to the base branch, a push of any other branch or tag, and any push for a stacked card.

Only a worker pushes for a card, and only on a Planner brief that orders it: a push brief, or a close brief in the cases under `### Close`. Main, Planner, Sonic, Reviewer, and Creative never push.

### Open the pull request

The order is: finished and accepted work, then push and pull request, then verify the pull request, then read its checks, then a last check that the review artifacts still match the final commit, then the move to `needs_review`.

Planner sends the push brief. It names the card worktree, the card branch, the remote, the base branch, whether the card is stacked, the full check commands, and any deploy the owner approved (`### Deploy check` item 4). It uses only the card worktree, so it needs no main-checkout lock and no queue.

1. Before: no other agent writes in the card worktree, everything is committed, and `gh auth status` passes. Then, before any change or push, read `gh pr list --repo <owner>/<repo> --head card/<slug> --state all --json url,state,baseRefName`. The result is `BLOCKED` when the card is stacked, as its contract records (this comes first, before step 3 can change or drop any commit); when a pull request there is merged or closed; or when the open one has a base other than `<base>`: never adopt or change that base. An open pull request against `<base>` is this card's pull request.
2. Before the first push only, work committed on the local base branch (R1 item 3) that `card/<slug>` does not hold yet is moved there: create the card worktree from `<remote>/<base>` (R1) if there is none, and `git cherry-pick` only this card's missing commits; leave the local base branch unchanged. A later push uses the card worktree and branch as they are (R6 item 2). Before every push, run `git fetch <remote>` and `git log --oneline <remote>/<base>..card/<slug>`. Every listed commit must belong to this card.
3. Before the first push only (after it, a foreign commit in the list is `BLOCKED`), take the one case that applies. If the card's work cannot stand without the foreign commits: `BLOCKED`.
   - Foreign commits, all below this card's commits: only `git rebase --onto <remote>/<base> <last-foreign-commit> card/<slug>`.
   - Foreign commits between or above this card's commits: only the rebuild below. A merge commit among this card's commits makes it `BLOCKED`.
   - No foreign commits and `<base>` moved: only `git rebase <remote>/<base>`.

   After any of them, run the `git log` of step 2 again and go on only when every listed commit belongs to this card. Rebuild in the card worktree. First pick the backup name `keep/<slug>-<n>`: the lowest number for which `git branch --list keep/<slug>-<n>` prints nothing. Then, with this card's commits oldest first:

       git switch --detach <remote>/<base>
       git cherry-pick <commit> <commit>
       git branch -m card/<slug> keep/<slug>-<n>
       git switch -c card/<slug>

   To abort on a conflict, run `git cherry-pick --abort` and `git switch card/<slug>`: the branch is as before and no backup is made. `keep/<slug>-<n>` holds the commits from before the rebuild; name it in the report and leave every `keep/` branch.
4. Reinstall dependencies if the lockfile changed, then run the full checks on the exact commit that will be pushed. Worker may resolve a rebase or cherry-pick conflict only when the accepted behavior of both sides is kept; otherwise it aborts. An aborted rebase or a failed check: push nothing, and the card stays in `in_progress` for a correction. If a rebase or a resolution changed the accepted behavior, the affected acceptance (and Reviewer, when used) runs again before the push.
5. Before every push, do both checks.
   - **Deploy.** Run `### Deploy check` below.
   - **Content.** Confirm that the commits to be pushed hold no secrets, private data, or ignored local files. The owner has not seen them yet.
6. Push one explicit refspec, with no force, no tags, and no `--all`: `git push --no-follow-tags -u <remote> card/<slug>:refs/heads/card/<slug>`. A refused push is `BLOCKED`.
7. If a pull request is already open for the branch, use it, so a retry is safe: never open a second one or change its base. Correct its title and body if they are no longer true. Otherwise open a ready (not draft) one: `gh pr create --repo <owner>/<repo> --base <base> --head card/<slug> --title "<title>" --body-file <file>`. The body says in plain words what changed, why, and which checks ran. It holds no secrets, private data, or local paths, because the repository may be public. Never use `gh pr merge` or auto-merge.
8. Verify with `gh pr view card/<slug> --repo <owner>/<repo> --json url,state,isDraft,baseRefName,headRefName,headRefOid,commits`: open and ready, base `<base>`, the right head, the head commit equals the tested commit, and only this card's commits.
9. Read the pull request's checks. First decide from the workflow files (step 1 of `### Deploy check`) whether a check is expected for this pull request: their events, branch filters, and path filters, for both the push and the pull request. Then run `gh pr checks card/<slug> --repo <owner>/<repo>`, and read every check that shows, also one that no workflow file explains. None expected and none shows: the step is done, although the command may then exit non-zero, so read its output, not only the exit code. An expected check that is missing, any check that is still running (expected or not), or none showing while it is unclear whether one is expected: look again for at most 30 minutes in total after the push; `--watch` must not run past that limit. A check that is still running then, whether a workflow predicted it or not, or still missing, or whose expectation is still unclear, is not confirmed: report it as not confirmed, never as passed. Before review the card may still move to `needs_review`, and `Needs you` names the unconfirmed check. A failure that the card caused is an in-scope issue: fix it with a new commit, run the gates again, and push normally (steps 1 to 9). A failure that the card did not cause follows the allowed reasons in `## Fix small issues before review` in `docs/review-flow.md`, and the report names it. In a close, `### Close` decides what a failed or unconfirmed check does.
10. Clean up nothing here. The worktree, the local branch, the plan folder, and the review artifacts stay for the review. The pull request URL goes in Planner's report, the chat review, and the card's `Needs you`, which also says what closing will do.

### Deploy check

1. Read the workflow files in the commit to be pushed and on the base branch, plus any deploy setup that the repository's files or `AGENTS.md` name.
2. Cover both events: the push of the branch, and a pull request opened or updated. A preview deploy is a deploy. If it is unclear, treat it as a deploy.
3. If a deploy would start: push nothing and open nothing. The card may still move to `needs_review` with its other artifacts. `Needs you` says that no pull request is open (or that the open one does not hold the newest commits), why, and asks for approval of that push together with the deploy it starts. A plain close does not approve a deploy. When the owner approves both, Planner sends a push brief.
4. After the owner explicitly approves a deploy, this check no longer stops the one push and pull request that start it. The brief, a push brief or a close brief, records the approval and names the deploy. It covers only that deploy: another one stops as in item 3, and every other condition and step still applies.

### When the push or pull request fails

A refused push, a failed login, a foreign commit after the first push, a wrong base, or a pull request that is already merged or closed: the result is `BLOCKED`, the card stays in `in_progress`, and the report says what is missing. Never fork, change remotes, or change repository settings.

If the push worked but the pull request did not open, the result is `BLOCKED`, and the report names the tested commit. A retry first runs `git fetch --prune <remote>` and the query of step 1. It goes to step 7 only when `git rev-parse <remote>/card/<slug>` and `git rev-parse card/<slug>` both equal the tested commit and the query shows no pull request, or an open one with base `<base>`. Any difference: `BLOCKED`, push nothing, open nothing. Right before it opens the pull request, it runs `### Deploy check` again for the pull request event: if that would start a deploy that is not approved, or it is unclear, open nothing and follow item 3 of that check.

### Close

The owner's close approves no merge and no deploy. Main sends one close request to Planner in the card's project room. Planner briefs one Worker. The brief names what a push brief names, plus the reviewed commit, any deploy the owner approved, and the owner's word to close with an unconfirmed check, when given. It uses only the card worktree.

Before: no agent works on the card. Worker first runs the `gh pr list` query of step 1, and only when it shows a pull request, the `gh pr view` command of step 8. An empty result is not an error: it leads to the row for a card with no pull request that applies. Worker then takes that one row. For this first read, the table decides the result, not those steps.

| Pull request | The close does |
|---|---|
| open and ready, base `<base>`, head equals the reviewed commit, only this card's commits | pushes nothing; reads the checks (step 9), also when an earlier close ended with `REJECT` or `BLOCKED`; then cleans up; `ACCEPT` |
| already merged by the owner, merged head equals the reviewed commit | cleans up; `ACCEPT`; then the main checkout update (R6 item 3) |
| closed without a merge | `BLOCKED`: Main asks the owner if the card is dropped (R4 item 11); never reopen it |
| open and ready, base `<base>`, only this card's commits, head older than the reviewed commit because a deploy held the last push | only with the owner's explicit approval of that deploy: run steps 1 to 9 (a normal push), then clean up; `ACCEPT`. Otherwise `BLOCKED` |
| any other different head, wrong base, draft, or a commit of another card | `BLOCKED`; change nothing |
| none, because the card reached `needs_review` before the standing approval | the close approves the push and the pull request: run steps 1 to 9, then clean up; `ACCEPT` |
| none, because of a deploy | only with the owner's explicit approval of that deploy: run steps 1 to 9, then clean up; `ACCEPT`. Otherwise `BLOCKED` |
| stacked card | `BLOCKED` before any push: it needs separate handling that this page does not define, and Main asks the owner |

For a card that reached `needs_review` before the standing approval: if its text promised something else (for example "does not push"), correct the text and show it to the owner before a close counts as this approval. In every row that pushes, if the full checks fail before the push, or the reviewed result changes, the request ends with `REJECT` and nothing is pushed.

In every row that reads the pull request's checks, they are read before any cleanup, and the result replaces the row's `ACCEPT` as follows:

- A check that the card broke failed: `REJECT`. Nothing is cleaned up, the pull request stays open, and the card returns to `in_progress` and is fixed under R6 item 2. The close worker does not fix it inside the close, although step 9 says to fix it when run from a push brief.
- A check is not confirmed (step 9): `BLOCKED`. Nothing is cleaned up and the pull request stays open. Only the owner's explicit word to close anyway gets past a check that stays unconfirmed; it never covers a failed check.
- A failure that the card did not cause: the allowed reasons of step 9 apply, and the report names it.

A close that pushes nothing does not wait past 30 minutes after the last push: after that, it reads the checks once.

The close may clean up when its row leads to `ACCEPT`: after the pull request's checks are read in a row that reads them, and at once in the already merged row, which reads no checks because the merge was the owner's decision.

Clean up, in this order:

1. Only when the close may clean up, stop this card's preview servers (R3 item 5).
2. Remove the worktree (R3 item 6), then `git branch -d card/<slug>` (never `-D`; if Git refuses, the branch stays and the report names it).
3. Remove the staged review files and the plan folder.

The remote branch stays: the pull request needs it. A leftover does not undo the close (R4 item 10), and the report names it. `ACCEPT` reports the pull request URL. The card's `Now` gets that URL, the card moves to `done`, and the project room is archived. `done` does not mean "merged".

## R6 After the pull request is open

1. The owner merges. No agent merges unless the owner asks for that pull request.
2. For changes asked for, or a failing pull request check, read the pull request's state first.
   - Merged or closed: the follow-up is a new card on a new branch from the current `<remote>/<base>`; never push to the old branch.
   - Open: the card returns to `in_progress`, in the same room, worktree, and branch: for changes the owner asks for, on the owner's word; for a check that the card broke, with no word needed, also when the card is in `needs_review`. It is fixed and returns. Add new commits only: no rebase, no amend of pushed commits, no merge commit, no force push. Do not push in the middle of an iteration. When the new work is finished, every condition of the standing approval applies again. A normal push then updates the same pull request (R5 steps 1 to 9), and it is verified and its checks are read before the move to `needs_review`. A conflict that needs a rewritten branch follows `## Force pushes` in `docs/stacked-prs.md`.
   - Open, but the card was already closed: after `git fetch <remote>`, look for a leftover of a failed cleanup. A leftover worktree or local `card/<slug>` is reused only when it is clean and `git rev-parse card/<slug>` equals `git rev-parse <remote>/card/<slug>` (for a branch without a worktree: `git worktree add <worktree-path> card/<slug>`); otherwise it is `BLOCKED`. A leftover folder that Git no longer lists is removed first (R3 item 6). With no leftover branch, make the worktree from the pushed branch: `git worktree add --track -b card/<slug> <worktree-path> <remote>/card/<slug>`. Then work as in the bullet above; a card that was already closed returns only on the owner's word.
3. After the merge, a worker updates the main checkout with `git fetch <remote>` and `git merge --ff-only <remote>/<base>`, only when no writer is there and its branch tracks `<remote>/<base>`. Otherwise, or if Git refuses, report it: never stash, reset, force, or make a merge commit. Root rules are in force only after this step. Copies of agent instructions and skills outside the repository are synced after it, from the merged files.

## Who does what

- **Main**: starts cards one at a time and lists the open cards of the repository in each start brief (R2); sends the close request; for landings, keeps the queue and sends one at a time per repository; handles `REJECT` and `BLOCKED`; has a card moved to `done` only after an `ACCEPT`, or when R4 item 13 applies; has the main checkout updated after a merge (R6). Never pushes.
- **Planner**: records the close type and the area (R2) and compares it; puts the worktree path, branch, integration branch or remote and base branch, and the working tree to use in every brief (R1 item 8); after acceptance and before the move to `needs_review`, sends the push brief, checks the worker's evidence, and puts the pull request URL in the report and in `Needs you` (R5); runs the close request and returns `ACCEPT`, `REJECT`, or `BLOCKED` to Main.
- **Worker**: works only in the working tree the brief names; follows the port and server rules (R3); performs the landing (R4), the push and pull request on a push brief (R5), or the pull request close (R5).

## Locks (OpenBot)

- A card that works in a worktree locks only that worktree folder. So do a push brief and a pull request close.
- Only a landing locks the repository's main checkout and the card worktree. A root-repository landing omits the main-checkout lock.
- The update after a merge (R6) locks a product's main checkout; in the root repository it takes no lock.
- A root folder such as `docs` or `openbot` is locked only for an exception card that works in the root main checkout (R1 item 3).
- Never lock the workspace root, `products/`, `worktrees/`, or `worktrees/<repo>`: they cover other cards.

See `## Resource locks` in `docs/runtime-openbot.md`.
