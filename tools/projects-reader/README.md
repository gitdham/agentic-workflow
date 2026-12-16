# projects-reader

A read-only command that reads the workspace's project data and prints one JSON document. No server, no dependencies, plain Node ESM (Node 22 or newer). The project data server (`tools/projects-server`) serves this same document over HTTP; omboard and the OpenBot dashboard cards get it from there.

```
node tools/projects-reader/cli.js [--root <dir>] [--now <ISO time>]
```

- `--root` is the workspace folder (default: the repository that holds this tool).
- `--now` fixes "now" for the agent age rules (default: the current time). Tests use it.
- Exit code 0 prints the JSON on stdout. A bad option or an unreadable `--now` exits 1 with a message on stderr.
- It never writes. It reads `PROJECTS.md`, `decisions/<product>.md`, `products/<product>/docs/decisions.md` and `.omboard/agents.jsonl` under the root.
- PROJECTS.md stays the single source and its format is unchanged. The column rules are the omboard rules, first match wins: a Needs you text that is not "nothing" goes to `needs_review`; here empty text, upper or lower case (`Nothing`) and `nothing.` with a final dot all count as nothing, and any other text (including `nothing yet`) is a question; then an open decision ask, then a waiting phrase in Now, goes to `needs_review`; `[active]` goes to `in_progress`; a done word in the first clause of Now goes to `done`; everything else is `backlog`.

## Top-level keys

The document has exactly these keys, in this order.

| Key | Type | Meaning |
|---|---|---|
| `version` | number | Document format version. Now `1`. Any incompatible change raises it: removing or renaming a field, changing a field's type or meaning, changing how an id is built, or changing a placement rule. Adding a new field does not. |
| `projects` | array | One entry per `##` product section, in file order. |
| `cards` | array | Every card, in board order (column by column). |
| `columns` | object | Item ids per column. |
| `needs` | array | What waits for the owner: cards in `needs_review` and open decision questions. |
| `agents` | array | Agents from `.omboard/agents.jsonl` that are not on a Done card. |
| `warnings` | array | Lines the reader could not read exactly. |

## `projects[]`

| Field | Type | Meaning |
|---|---|---|
| `name` | string | The `##` heading, for example `omboard`. |
| `description` | string | The text of the `Product:` line without the `[unconfirmed]` mark; empty if none. |
| `descriptionUnconfirmed` | boolean | The `Product:` line ended with `[unconfirmed]`. |
| `line` | number | 1-based line of the heading in PROJECTS.md. |
| `cardIds` | string[] | Ids of its cards, in file order. |

## `cards[]`

| Field | Type | Meaning |
|---|---|---|
| `id` | string | `card:<product>/<project>`; the same id omboard uses. |
| `product` | string | Product part of the card title. |
| `project` | string | Project part of the card title. |
| `title` | string | `<product> / <project>`. |
| `status` | string or null | `active`, `parked`, any other bracket text as written, or null when there is none. |
| `column` | string | `backlog`, `in_progress`, `needs_review` or `done`. A resting (parked, not waiting, not done) card is in `backlog`. |
| `reason` | string | Why the rule put it there, for example `Needs your answer`. |
| `goal`, `why`, `doneWhen` | string | The card lines, `[unconfirmed]` mark removed. |
| `now` | string | The text of the Now line before `· Needs you:`. |
| `needsYou` | string | The text after `· Needs you:`; empty if the part is missing. |
| `updated` | string or null | The `Updated:` value as written. |
| `updatedAt` | string or null | Change day `YYYY-MM-DD`: the Updated line, else the newest agent day, else the newest date in Now. |
| `updatedFrom` | string | `updated`, `agent`, `now` or `file`: where `updatedAt` came from. |
| `machine` | string | `Work PC` when Now names work-pc, else `Laptop`. |
| `review` | object or null | For a card in `needs_review`: `needsYou` (string or null), `needsYouBodies` (string[]), `asks` (`{heading, bodies[]}`), `preview` (`{kind, text}` or null) and `moreAsks` (number), for a frontend that shows the ask. null for other cards. |
| `line` | number or null | 1-based line of the card heading. |
| `unconfirmed` | object | Booleans `goal`, `why`, `doneWhen`, `now`, `needsYou`: the line ended with `[unconfirmed]`. |

## `columns`

An object with the arrays `backlog`, `in_progress`, `needs_review` and `done`. Each holds item ids in board order. A card id is in `cards`. A question id (`q:<product>:<n>`) is a decision-file ask that matches no card; it is only in `needs`. Question ids are positional: `<n>` is the ask's place in its decision file, so adding or removing an earlier ask changes it. Consumers must not store a question id as a lasting identity (card ids are stable while the card title is). Counts for a board are the array lengths.

## `needs[]`

One entry per `needs_review` item.

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Card id or question id. |
| `type` | string | `card` or `question`. |
| `product` | string or null | Product name. |
| `title` | string | `<product> / <project>` for a card, the ask heading for a question. |
| `ask` | string | The card's Needs you text, else its first open decision ask, else the reason. For a question, its heading. |
| `body` | string or null | Detail text under the ask when the decision file has some. |
| `source` | string | `needs_you` (the card line), `decision` (a decision file ask) or `status` (a waiting phrase in Now). |
| `updatedAt` | string or null | Change day `YYYY-MM-DD` of the card, or of the question (the first valid date in its ask). |
| `updatedFrom` | string | `updated`, `agent`, `now` or `file` for a card; `ask` or `file` for a question. |

## `agents[]`

Only agents whose card is not in `done`, and only agents the omboard age rules still show: a running agent for 24 hours, a finished one for 30 minutes. A line that names no known card is left out.

| Field | Type | Meaning |
|---|---|---|
| `cardId` | string | The card the agent works on. |
| `card` | string | `<product> / <project>`. |
| `column` | string | The card's column. |
| `agent` | string | The agent name from the status line. |
| `state` | string | `running` (last state `sent` or `working`), `quiet` (running, no line for over 30 minutes) or `finished` (`verdict` or `done`). |
| `step` | string or null | The step text, at most 100 characters. |
| `lastEventAt` | string | ISO time of its newest line. |

`.omboard/agents.jsonl` holds one JSON object per line: `{"ts":"<ISO time>","card":"<product> / <project>","agent":"<name>","state":"sent|working|verdict|done","step":"<text>"}`. The newest line per agent and card wins. Bad lines are skipped.

## `warnings[]`

A warning marks a line the reader could not read exactly. The card still goes where the strict rules put it; the warning only makes the problem visible.

| Field | Type | Meaning |
|---|---|---|
| `code` | string | See the table below. |
| `file` | string | `PROJECTS.md`, or `decisions` for a decision folder problem. |
| `line` | number | 1-based line; 0 when the whole file is the problem. |
| `text` | string | The offending text. |
| `reason` | string | A plain sentence saying what is wrong and what the reader did. |

| Code | When |
|---|---|
| `needs_you_not_exact` | Needs you starts like "nothing" (nothing, none, no, n/a, nil, or a lone dash `-` or `—`) but is not accepted as nothing (the accepted forms are empty text, `nothing` in any case, and `nothing.`), for example `nothing yet`. The card is in `needs_review`. |
| `empty_needs_you` | `· Needs you:` with no text. Treated as nothing. |
| `missing_needs_you` | The Now line has no `· Needs you:` part. Treated as nothing. |
| `missing_now` | The card has no Now line. |
| `unknown_status` | The heading has no `[active]` or `[parked]`, or a different word. The card does not count as active; the other placement rules (asks, waiting phrase, done word) still apply, and it is `backlog` only when none of them match. |
| `card_title` | The heading is not `product / project`. |
| `bad_updated` | `Updated:` is not a real `YYYY-MM-DD` date. |
| `unknown_line` | A line inside a card or product that is not a known field. It is ignored. |
| `projects_unreadable` | PROJECTS.md is missing or cannot be read. |
| `decisions_unreadable` | A decision folder or file cannot be read. |

## Tests

```
node --test tools/projects-reader/test/
```

The tests build fixtures in temp folders. `checks/run.py` checks only the workspace's mechanical rules and does not run Node tests, so these tests run on their own.

## Origin

`lib/parse.js` (with line numbers added), `lib/mapping.js`, `lib/decisions.js`, `lib/match.js` and the agent rules in `lib/agents.js` are the single copy of the reading rules, and their tests are in `test/`. The data server imports them from here. omboard keeps only a small card-name matcher of its own to link omp sessions to cards; it does not load this folder.
