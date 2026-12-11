# Decisions: conservana-workspace / presence-session-modal

The product repo has no `docs/decisions.md` and its AGENTS.md forbids unrequested doc files, so defaults for this project are kept here.

## Waiting for you

## Defaults taken
- Stale-session chooser (End now / earlier time / skip) stays in the card; only its "End it now" path opens the End modal. Reason: it is a choice about an old session, not one of the three registering actions; cheap to move later.
- Modal is a centered dialog on md+ and a full-width bottom-anchored sheet on small screens, reusing `x-modals.backdrop` + `x-trap.noscroll`.
- Closing is blocked while a save is in flight.
- On small screens the sheet is a full-width bottom sheet; with the camera block it reaches full height (390x844 observed).

User accepted the modal look (a) on 2026-12-07; decision file stays in plans/ because the product's AGENTS.md forbids new docs; real-phone photo save is a pending user review.
