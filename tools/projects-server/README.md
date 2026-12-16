# projects-server

A small local web server with one job: serve the project data from `PROJECTS.md`. omboard, the OpenBot dashboard and future apps are its frontends. It only reads. It never writes any file.

It uses `tools/projects-reader` for all reading rules (no copy). Node built-ins only, nothing to install.

## What the owner runs

Open a terminal in the workspace folder `C:\Users\xx\workspace` and run:

```
node tools/projects-server/server.js
```

Or, from inside `tools/projects-server`:

```
npm start
```

Leave that terminal open; press Ctrl+C to stop it. Nothing starts it automatically: no login start-up, no Windows service. It prints `projects-server listening on http://127.0.0.1:4620`.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `--port <n>` or `PROJECTS_SERVER_PORT` | `4620` | Port. The flag wins over the variable. Port 0 is refused. |
| `--root <dir>` | the workspace root | Folder that holds `PROJECTS.md`. |
| `PROJECTS_SERVER_ORIGINS` | empty | Comma list of exact browser origins allowed to call it, e.g. `http://localhost:5173`. |

## Safety

- Listens on `127.0.0.1` only, so nothing outside this computer can reach it.
- A request is refused with `421` unless its `Host` is `127.0.0.1:<port>` or `localhost:<port>`.
- No CORS headers by default, so a web page in a browser cannot read it. A page can read it only if its exact origin is in `PROJECTS_SERVER_ORIGINS`. The server then repeats that origin back in `Access-Control-Allow-Origin`. It never sends `*`; a `*` in the list is ignored.
- Frontends that run on the server side (omboard) need no CORS setting.

## API (v1)

Every response is JSON. Files are read again on every request, so edits to `PROJECTS.md`, decision files and status lines show on the next request. No restart needed.

| Request | Answer |
|---|---|
| `GET /api/v1/health` | `200` `{"ok": true, "version": 1}` |
| `GET /api/v1/board` | `200` the full reader document: `version`, `projects`, `cards`, `columns`, `needs`, `agents`, `warnings` |
| any other path | `404` `{"error": "Not found"}` |
| any method except `GET` on those paths | `405` with `Allow: GET` |
| wrong `Host` | `421` |
| the files cannot be read | `500` `{"error": "..."}` |

`/api/v1/board` is exactly what `node tools/projects-reader/cli.js` prints. The meaning of each field is in [`../projects-reader/README.md`](../projects-reader/README.md). `version` is the schema version; it changes only when that document changes in a breaking way, and then the path would move to `/api/v2/`.

Example:

```
curl http://127.0.0.1:4620/api/v1/health
```

## Frontends and start order

The server only serves data; apps that show it are frontends. Start the data server first, then a frontend:

| Frontend | How it uses the server |
|---|---|
| OpenBot dashboard cards (`tools/projects-reader/dashboard-cards.js`) | fetch `/api/v1/board` every 60 seconds; `PROJECTS_SERVER_URL` overrides the address. While the server is down each card says `Data server not running. Start it: node tools/projects-server/server.js (in C:\Users\xx\workspace)` (the Board chart card shows a one-row chart with that title) |
| omboard (`products/omboard`) | its own server fetches the board on every page request; `OMBOARD_DATA_URL` or `--data-url` overrides the address. While the server is down its page shows `Project data server is not running...` and keeps running |

## Tests

```
node --test tools/projects-server/test/
```

They use ports 4621 to 4624 and stop everything they start. `python checks/run.py` does not run them. They never touch 4611 or 4612. The cards tests use 4625 and 4626.
