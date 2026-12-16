# emfak decisions

The product repository (`products/emfak`) is local only for now. This text is kept in two identical files, `decisions/emfak.md` in the workspace and `docs/decisions.md` in the repository. Plan: plans/emfak-v1-register/contract.md (local, Git-ignored).

## Open questions
All are held decisions: they cost money, install software, publish, or change the spec. Only the user can answer. When the card needs one, it carries one question; the rest wait here.

1. v1-product-register / hosting. The user said later. No hosting is set up and nothing is paid. Options when the time comes: Cloudflare Pages (free account), the server that already runs echocraft-web (no new cost, ownership not checked), or a small paid server (about $4 to $7 a month). Recommendation: Cloudflare Pages.
2. v1-product-register / login. The user said later. No login is built. Until it exists, owner-only editing is not enforced in any browser page. Options: emailed one-time code (Cloudflare Access, free up to 50 users, not checked on the vendor page), one shared password, or no login. Recommendation: emailed one-time code.
3. v1-product-register / remote repository. The user will create the private GitHub repository and connect the remote. Agents never push and never create remotes or accounts.
4. v1-product-register / full product list. Who confirms the list of live products? Five folders were seeded from products/. conservana-workspace is named in the docs but has no folder there. Each PO must give the PO name and live link.
5. v1-product-register / mnw-pilot-scratch. It was seeded but looks like scratch work. Keep it in the register or remove it?
6. v1-product-register / web edit form. The user still wants one. It needs a login to enforce owner-only editing, so it waits for question 2. The trial with a non-IT team member is a later review.

## Answered questions

7. v1-product-register / review gate. The review of the build plan failed three times, so the rules stop the run before any code is built. Revision 5 of the plan fixes every finding, but no reviewer has read it yet. Options: (a) one more review pass of revision 5, limited to blocking problems; build if it passes. (b) Build now on revision 5 and skip another review. (c) Stop here. Recommendation: (a). It costs a few agent runs, no money and no installs. Answered 2026-12-11: the user first chose to stop, then chose (a).

## Defaults taken
- v1-product-register: the stack is a static Astro site with data as plain files in the repository (the user chose option B on 2026-12-11). The agent picks the smallest set of packages and installs them only inside products/emfak.
- v1-product-register: product has name, summary (up to 300 characters), PO, repo link, live link, plus an optional review note (up to 200 characters) for facts that need a person to confirm. Project has title, type (fix, improve, add), owner, status (planned, in progress, done). Cheap to change later.
- v1-product-register: a missing product fact is a visible gap, not a build failure. A wrong value is a build failure. The live link may be the word `none` meaning the product is not live.
- v1-product-register: only the PO may edit a product and its projects (user decision 2026-12-11). A product with no PO may be claimed by anyone, once, by setting its PO. The project owner is the person doing the work; it gives no edit right.
- v1-product-register: no login. Owner-only editing is a pure rule in code plus an advisory check on Git commit authors. It is not enforced in browsers or on pushes, because there is no login and no remote.
- v1-product-register: UI language is English, plain words (user decision 2026-12-11).
- v1-product-register: the delivery profile moved from full to medium on 2026-12-11. Reason: the stack is chosen, no research unknown is left, and the data files are a new file format that needs a design review before building.
- v1-product-register: no lint tool in the first slice. Checks are typecheck, tests, build and the data check.
- v1-product-register: seed names come from the Git remote repository name, or the folder name when there is no remote. Summaries are drafts copied from each README. PO and live link stay empty.

## Waiting for you
- v1-product-register: the look and wording of the list and detail pages, with screenshots. After that: the 5-minute test and the non-IT edit trial.

## Status notes
- 2026-12-11: the user answered the setup questions. Stack B (static site, data files). Hosting later. Private repository, to be created and connected by the user; agents create only a local repository. Login later. Edit rights: only the PO. UI in English, plain words. Seed from products/ as a draft.
- 2026-12-11: plan written in plans/emfak-v1-register/contract.md. Prices and limits named above come from secondary web summaries and are not checked on vendor pages.
- 2026-12-11: plan reviews failed three times (missing rules in the data format, write limits, and check output). Plan revision 5 in plans/emfak-v1-register/contract.md fixes them. No code, repository or install was made. Waiting for the user's answer to question 7.
- 2026-12-11: the user chose one more review of plan revision 5. The review passed with no blocking problem, so the build started in products/emfak. It is a local repository with no remote.
- 2026-12-11: two build steps are accepted after independent checks: the project skeleton, and the data rules with the two check commands. The list and detail pages were built next.
- 2026-12-11: the install showed four moderate security warnings. All come from one package that Astro uses while building. The automatic fix would move Astro back to an older major version, so nothing was changed.
- 2026-12-11: the register is accepted after independent checks (local commit d7be40a, not pushed). It holds five draft products. All five lack a PO and a live link, and two lack a repo link. The look and wording review is open. The 5-minute test and the non-IT edit trial have not been done.
- 2026-12-16: the user parked this project to make room for a new one.
