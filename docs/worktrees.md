# Card worktrees and the landing queue

Several cards may change one repository at the same time. Each card works in its own Git worktree on its own branch. When the owner closes a card, its branch lands on the integration branch, one landing at a time per repository. This page is the only source for these rules; other files link here.

## Terms

- **Main checkout**: the repository's normal folder (`products/<repo>`, or the workspace root for `workspace-setup`).
- **Integration branch**: the branch the main checkout has checked out when the card starts. Planner records its name and SHA in the contract.
- **Card worktree**: `worktrees/<repo>/<slug>` under the workspace root, on branch `card/<slug>`. Use `workspace` as `<repo>` for the root repository. Keep `<slug>` short, to stay clear of Windows path limits. The folder is outside `products/`, so product listings and repository locks do not cover it.
- **Landing**: moving a closed card's commits onto the integration branch.

## R1 Isolation

1. A new card that changes a repository works in its own worktree, created from the integration branch's current commit. One card per worktree, one branch per worktree.
2. The single-writer rule applies per working tree. Two cards may write in the same repository at the same time only in different worktrees. The main checkout is for landing.
3. These work in the main checkout instead, still one writer at a time and never during a landing: a short-path trivial edit; a card that cannot work in a worktree, with the reason in its contract; and a card that started in a main checkout before this rule arrived, which finishes there. Work already committed on the integration branch needs no landing.
4. Never move, stash, reset, or commit another card's uncommitted work in the main checkout. It does not stop a new card from starting in a worktree.
5. A card worktree starts from commits only. A card that needs another card's unlanded work waits until that work lands.
6. Never use `git stash` in a repository with card worktrees: all its worktrees share one stash list.
7. A nested product is its own repository. A root-repository worktree does not contain `products/`, `plans/`, `LOCAL.md`, or other ignored files; read those from the workspace root. Rules for agents are in force only once they land in the main checkout.
8. Every brief names the working tree to use. For ordinary work that is one tree: the card worktree, or the main checkout for an exception in item 3. A landing brief names two: the card worktree for the rebase and checks, and the main checkout for the merge. An agent uses no other tree.

Create, for the root repository (run from the workspace root, on the integration branch):

    git worktree add -b card/<slug> worktrees/workspace/<slug> <integration-branch>

Create, for a product (run inside `products/<repo>`, on the integration branch):

    git worktree add -b card/<slug> ../../worktrees/<repo>/<slug> <integration-branch>

## R2 Disjoint-area check

1. Main starts cards one at a time. Each start brief lists the cards already open in that repository (`in_progress`, `needs_review`, or parked with unlanded work). A card waits only for the cards on its own list, never for one that started later.
2. Before the first change, Planner writes the card's area (files, folders, shared interfaces) in the card's `Now` field. Then it compares the area with every card on its list, using their `Now` area and their real changes: the branch against the integration branch, plus uncommitted files, including those in the main checkout. If a listed card is being worked on now and started under these rules but has no area in `Now` yet, the new card waits for that area before it compares. For a listed card that is parked, in `needs_review`, or started before these rules, and that has no area in `Now`, the new card compares with that card's `Goal` and its real changes instead.
3. No overlap: the card starts. Overlap: the card waits. Planner returns `BLOCKED`, naming the other card and the shared area. Main puts the card back in `backlog` and starts the next ready card.
4. A change that touches everything overlaps with every card and runs alone in the repository: dependency upgrades, repository-wide formatting or renames, data migrations, and changes to an interface that other open cards use.
5. Small additive edits to a common file (docs index, changelog, `.memory/MEMORY.md`) are not an overlap. The landing resolves them.
6. If the area grows during the work, Planner updates it and compares again before the new files change. When areas grow into each other, the card that started later stops before it touches the shared files.
7. Every later `Now` update keeps the area until the card lands.

## R3 Windows and ports

1. Each worktree installs its own dependencies. Never link or junction `node_modules` or any other folder from a different checkout: deleting the worktree can delete the target's files.
2. Ignored files such as `.env` are not in a new worktree. Copy only what the card needs, never commit it, never print its values. Local databases and data folders are separate per card.
3. Each server gets a free port, checked just before start, with the tool's fail-if-taken option when it has one. Never take the repository's default port, omboard's 4611, or another card's port. The report records port, PID, and start folder.
4. A server whose working folder is in a worktree locks that folder on Windows. Start a server that must outlive the work from a folder that stays. If it must run inside the worktree, stop it before the landing and before removal.
5. Stop only a process this card started, by its recorded PID, after confirming that the PID is still that process. Never stop processes by name.
6. Remove a worktree with `git worktree remove` and no `--force`. Before that, check that nothing is uncommitted and that ignored files hold nothing worth keeping. If Windows says the folder is in use, stop this card's own server and retry once. If it still fails, report the folder and the branch. On Windows a failed removal can already have emptied the folder and unregistered the worktree, so `git worktree list` no longer shows it and `git worktree remove` cannot retry it. Once the process that holds the folder is stopped (item 5), remove that leftover with `Remove-Item <path>` (no `-Recurse`, so it refuses a folder that is not empty), only after you confirm that the path is under `worktrees/`, is not in `git worktree list`, and is empty. If it is not empty, report it and do not delete it. Never delete a registered worktree folder by hand to get around a failure. Delete the branch only after the folder is gone.

Remove, for the root repository (run from the workspace root):

    git worktree remove worktrees/workspace/<slug>

Remove, for a product (run inside `products/<repo>`):

    git worktree remove ../../worktrees/<repo>/<slug>

Remove the empty `worktrees/<repo>` and `worktrees` folders only if you created them and nothing else is in them.

## R4 Merge queue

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
11. The owner drops a card without landing it: keep its branch. Deleting unlanded commits is an unrecoverable deletion and needs the owner. Remove its worktree only when nothing in it is uncommitted.
12. A repository that lands through pull requests keeps `docs/stacked-prs.md`; this queue does not apply to it. Never rebase a branch that is already pushed.
13. A card skips the queue and may move to `done` on the owner's close when it changed no repository, its work is already on the integration branch, its repository lands through pull requests, or the owner dropped it (item 11). Every other card is `done` only after it has landed.

A landing request ends with one result:

- `ACCEPT`: it landed; the report names the commit.
- `REJECT`: it did not land; the report gives the reason. The card leaves the queue (items 7 and 8).
- `BLOCKED`: it did not land and waits; the report says on what. The card keeps its place (item 9).

`ACCEPT` has two meanings. `ACCEPT` for finished work leads to `needs_review`. `ACCEPT` for a landing request reports the landed commit to Main and never moves the card to `needs_review`; Main has the card moved to `done`.

## Who does what

- **Main**: starts cards one at a time and lists the open cards of the repository in each start brief (R2); keeps the queue, sends one landing request at a time per repository, and handles `REJECT` and `BLOCKED` as R4 says; has a card moved to `done` only after it has landed, or when R4 item 13 applies.
- **Planner**: records the area and compares it (R2); puts the worktree path, branch, integration branch, and the working tree to use in every brief (two for a landing, R1 item 8); runs the landing request and returns `ACCEPT`, `REJECT`, or `BLOCKED` (R4). A landing `ACCEPT` goes to Main, not to `needs_review`.
- **Worker**: works only in the working tree the brief names; follows the port and server rules (R3); performs the landing (R4), using the worktree and the main checkout as R4 item 3 says.

## Locks (OpenBot)

- A card that works in a worktree locks only that worktree folder.
- A landing locks the repository's main checkout and the card worktree. A root-repository landing omits the main-checkout lock.
- A root folder such as `docs` or `openbot` is locked only for an exception card that works in the root main checkout (R1 item 3).
- Never lock the workspace root, `products/`, `worktrees/`, or `worktrees/<repo>`: they cover other cards.

See `## Resource locks` in `docs/runtime-openbot.md`.
