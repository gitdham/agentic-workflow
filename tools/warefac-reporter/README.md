# warefac-reporter

Sends what changed in this workspace to the warefac monitor (`products/warefac`, its own repo). Node built-ins only.

## Set up once

From the workspace folder, give the workspace its key:

    rtk proxy node products/warefac/src/add-source.js --name workspace --key-file tools/warefac-reporter/data/key

## Report

    rtk proxy node tools/warefac-reporter/report.js

It reads `PROJECTS.md` (through `tools/projects-reader`) and `.omboard/agents.jsonl`, and sends only what changed since the last run. It always exits 0. If the monitor is off, the events wait and go out on a later run.

Options: `--url` or `WAREFAC_URL` (default `http://127.0.0.1:4630`), `--root`, `--data`.

`data/` is git-ignored: `key`, and `state.json` (last sent state and the outbox). Delete `state.json` to send everything again, for example after the monitor's database was deleted.

## Tests

    rtk proxy node --test tools/warefac-reporter/test/report.test.js

They need the monitor in `products/warefac` (or `WAREFAC_DIR`) and use ports 4635 to 4638.
