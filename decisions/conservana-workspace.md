# Decisions: conservana-workspace / presence-session-modal

The product repo has no `docs/decisions.md` and its AGENTS.md forbids unrequested doc files, so defaults for this project are kept here.

## Waiting for you

- 2026-12-12 · A Google OAuth client secret (format GOCS…, 35 characters) is in dev-sentry/conservana-workspace, file .docs/reports/audit-risks-2026-04-22.md lines 557 and 596, first in commit db278b1, on about 40 pushed branches. It must be rotated in the Google Cloud console; removing it from Git does not undo the push. The user chose to keep the team repo untouched for now. Answer: (a) rotated, (b) rotate later, (c) other

## Defaults taken
- Stale-session chooser (End now / earlier time / skip) stays in the card; only its "End it now" path opens the End modal. Reason: it is a choice about an old session, not one of the three registering actions; cheap to move later.
- Modal is a centered dialog on md+ and a full-width bottom-anchored sheet on small screens, reusing `x-modals.backdrop` + `x-trap.noscroll`.
- Closing is blocked while a save is in flight.
- On small screens the sheet is a full-width bottom sheet; with the camera block it reaches full height (390x844 observed).
- presence-ui-ux: 2026-12-12 · The Session card shows no informational text about photos/location (user decision 2026-12-12; replaces the 2026-11-26 short informational text).
- presence-ui-ux: 2026-12-12 · The location mini map uses Leaflet 1.9.4 (BSD-2-Clause) with OpenStreetMap standard tiles, loaded only when the capture window opens; no address lookup (Nominatim).
- presence-ui-ux: 2026-12-12 · The shared modal backdrop now uses the dynamic viewport height (h-dvh) for every modal in the app; the PDF preview iframes keep their 100vh frame.
- presence-ui-ux: 2026-12-12 · A location-only failure no longer opens the 'save without photo/location' reasons; the photo saves without location as before.

## Status notes
- 2026-12-12: presence-ui-ux accepted by the user after three review rounds; the code stays local on feature/pr366-presence-session-modal in the pr366 worktree (not pushed: team repo); the removed info text replaces the 2026-11-26 card note.

User accepted the modal look (a) on 2026-12-07; decision file stays in plans/ because the product's AGENTS.md forbids new docs; real-phone photo save is a pending user review.
