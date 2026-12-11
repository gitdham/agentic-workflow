# Decisions: conservana-workspace / presence-session-modal

The product repo has no `docs/decisions.md` and its AGENTS.md forbids unrequested doc files, so defaults for this project are kept here.

## Waiting for you

- 2026-12-12 · A Google OAuth client secret (format GOCS…, 35 characters) is in dev-sentry/conservana-workspace, file .docs/reports/audit-risks-2026-04-22.md lines 557 and 596, first in commit db278b1, on about 40 pushed branches. It must be rotated in the Google Cloud console; removing it from Git does not undo the push. The user chose to keep the team repo untouched for now. Answer: (a) rotated, (b) rotate later, (c) other

## Defaults taken
- Stale-session chooser (End now / earlier time / skip) stays in the card; only its "End it now" path opens the End modal. Reason: it is a choice about an old session, not one of the three registering actions; cheap to move later.
- Modal is a centered dialog on md+ and a full-width bottom-anchored sheet on small screens, reusing `x-modals.backdrop` + `x-trap.noscroll`.
- Closing is blocked while a save is in flight.
- On small screens the sheet is a full-width bottom sheet; with the camera block it reaches full height (390x844 observed).

User accepted the modal look (a) on 2026-12-07; decision file stays in plans/ because the product's AGENTS.md forbids new docs; real-phone photo save is a pending user review.
