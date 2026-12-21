# warefac-reporter

Queues explicit workspace events for the Warefac monitor (`POST /api/v1/reports`). It does not read project cards from a local markdown file. The process always exits 0; if the monitor is offline, events stay in the local outbox for the next run.

## Report events

Pass one JSON event per `--event`. Event objects use the monitor schema: `project`, `type`, and `data`; optional `id` and `at` fields are preserved. Supported event types include `project.created`, `project.changed`, `status.changed`, `needs.changed`, `decision.recorded`, `result.recorded`, and `agent.activity`.

    rtk proxy node tools/warefac-reporter/report.js --event '{"project":"alpha / one","type":"status.changed","data":{"status":"active"}}'

To seed the preserved active card:

    rtk proxy node tools/warefac-reporter/report.js --seed projects-page-concept.json

The seed is sent as a `project.created` event from `tools/warefac-reporter/seed/`. `--event` and `--seed` may be repeated. Options: `--url` or `WAREFAC_URL` (default `https://warefac.dammweb.com`), `--root`, and `--data`. Set `WAREFAC_URL` to point at a local or isolated monitor during testing.

The retired PROJECTS.md workflow is not read. The reporter also reads `products/omboard/data/backlog.json` and creates a Warefac Backlog card for each unlinked item whose column is `backlog` and whose `card` is `null`. The stable project key is `warefac / backlog-<item id>` and the stable event id is `omboard-backlog:<item id>`, so reruns do not add another card. Linked items and items in other columns are skipped. `.omboard/agents.jsonl` is still read for unseen agent activity events. `data/` is git-ignored and holds outbox state. Its `key` file is optional and kept for legacy setups; never commit it or `state.json`.

## Set up once

    warefac auth

Run `warefac auth` once to save the CLI key. The reporter uses that same key for reports, so no separate reporter key or SSH setup is needed. It follows the CLI source order: `WAREFAC_CLI_KEY_FILE`, `WAREFAC_CLI_KEY`, then the OS default key file (`%APPDATA%\warefac\cli.key` on Windows; `$XDG_CONFIG_HOME/warefac/cli.key` or `~/.config/warefac/cli.key` elsewhere). The optional `tools/warefac-reporter/data/key` is only a fallback when neither CLI environment variable is configured and the default file is absent.

## Tests

    rtk proxy node --test tools/warefac-reporter/test/report.test.js

Tests use the local monitor in `products/warefac` (or `WAREFAC_DIR`) and ports 4635 to 4639.
