# Multiwave delivery

Adapted from meta7 (r17x). Read this when a task runs the `medium` or `full` delivery profile.

The idea: research, design, review, and implementation are separate waves. Each wave produces an artifact, the next wave reads only that artifact, and agents hold every gate between waves. The user gives intent at the start and reviews results at the end, not in between.

## Profiles

`light` is the default. The planner picks `medium` or `full` only on a reason it names in the contract, and records the profile there. A user instruction overrides the choice. A `light` task that meets a `medium` reason during work may move to `medium`; the planner records the reason.

| Profile | Use when | Waves |
|---|---|---|
| `light` | default: no named `medium` or `full` reason | contract, implementation, close (the planner protocol) |
| `medium` | a real unknown that can change the design and that repository docs, code, and memory do not answer; or a change to a shared or public interface (protocol, API, file format, contract between repositories or products) | W4 → W5 → W6 → W7 |
| `full` | new product, new subsystem, or many unknowns | W1 → W7 |

## Waves

All artifacts go to `plans/<task>/` unless stated, in a folder the task creates under a name not already in use; never write into an existing `plans/` folder. The planner spawns every wave agent itself, collects each wave with one barrier per `## Turn economy` in the planner protocol, and appends that wave's `run.log` lines in the same step; wave agents do not spawn agents.

The planner names the target repository in each brief. W2 and W5 reviewers get only their input file as task material, so the information boundary holds.

| Wave | Agents | Reads only | Writes |
|---|---|---|---|
| W1 Explore | ≥3 `scout`, parallel, one per distinct open question | the intent, repo docs and memory, sources it finds | `w1-<slug>.md` (recorded by the planner from the scout's return) |
| W2 Cross-examine | one `reviewer` per W1 file, parallel | its one W1 file | `w2-<slug>.md` |
| W3 Research synthesis | planner | W1 and W2 files | `research.md` |
| W4 Design | planner | `research.md`, repo guidance | `contract.md` |
| W5 Pre-implementation review | ≥2 `reviewer`, parallel, one per review area | `contract.md` only | `w5-<area>.md` |
| W6 Implementation | a fresh planner (see `### Handoff`), one `worker` per slice, sequential within a repository | `contract.md`, `run.log`, the slice brief | code, tests, local commit per accepted slice |
| W7 Close | the W6 planner and one worker | `contract.md`, `run.log`, slice results | promoted docs, card updates, the chat review, report |

### W1 Explore

Each scout gets one question and reports what is known (with source), unknown, and contested. Questions come from the intent, repository docs, memory, and the card's `Needs you` line.

### W2 Cross-examine

The `reviewer` agent (the reviewer role) labels every factual claim `VERIFIED` (primary source), `UNVERIFIED`, or `DISPUTED` (with the correction and source), lists coverage gaps, and gives `PASS` or `FAIL`. Only a conclusion-changing `DISPUTED` claim or a design-changing gap fails; `UNVERIFIED` claims and minor gaps go into `research.md` as open questions without a re-run. On `FAIL` the planner re-runs that scout once with the failing items only; a second `FAIL` carries them into `research.md` as open questions.

### W3 Research synthesis

`research.md` groups findings by theme: findings with sources, open questions, constraints. Disputed claims appear only in corrected form.

### W4 Design

The contract from the planner protocol (six questions), plus:

- **Laws**: invariants stated as "for every X, if P then Q", each mapped to a machine check. Prefer the product's own language (property-based test or equivalent). Use a Bend law and proof only when `bend` is on `PATH` and the invariant can be stated over a Bend model of the logic; a Bend proof covers that model, not the product code, so say so in the contract.
- **Surfaces**: for a product a person looks at or listens to, name each surface, the successful flow, its void states (empty, loading, partial, error, denied), and what it needs to exist.
- **Slices**: implementation units in dependency order, each with its acceptance.

### W5 Pre-implementation review

Each reviewer takes one area (for example interfaces, failure behavior, hardware boundary, test strategy) and asks: can a worker act on this without guessing? Findings are `BLOCKER`, `GAP`, `WEAK`, or `OK`. Any `BLOCKER` fails the gate:

- design contradiction → revise `contract.md`, re-run W5;
- missing knowledge → add W1 scouts for that gap only, then W2, W3, W4, W5.

At most two back-arcs per task. A third failure stops the run: the planner sends the held decision and recommendation to Main for the card's `Needs you` line, then reports `BLOCKED`.

### Handoff

After W5 passes, the design planner ends its run: it appends `W5 done handoff` to `run.log` and returns `HANDOFF` with the path of `contract.md`. Main then assigns a fresh planner for W6 and W7 whose input is `contract.md` and `run.log`, not the research or review files. This keeps research context out of the implementation loop, where it would be re-read on every turn. The W6 planner treats `contract.md` as fixed; a design contradiction it finds goes back to Main, which hands it to a design planner as a W4 steer.

### Checkpoint

A runtime with a handoff limit defines a checkpoint in its runtime file (see `AGENTS.md`). A checkpoint may fall between waves, or between batches of one wave. It keeps wave isolation and does not replace `HANDOFF`.

### W6 Implementation

Slices run in contract order through the normal brief, worker, and acceptance loop of the planner protocol, including its two-round correction limit. Law checks are part of each slice's acceptance. Each accepted slice is committed locally in the product repository; nothing is pushed until the whole work is accepted. Then, in a GitHub repository, the card branch is pushed and its pull request opened before `needs_review`, except for a stacked card and for a push that would start a deploy (`docs/worktrees.md`, R5, gives the conditions).

### W7 Close

W7 Close happens only after `## Fix small issues before review` in `docs/review-flow.md` is met.

A worker promotes `research.md` and `contract.md` into the product repository's `docs/` when they are worth keeping, and records durable implementation choices in code or commit messages. The planner returns each `experience` review in the chat format of `docs/review-flow.md` with the artifacts required by `## Reviewable at handoff` in that file, and its `LEARNING:` lines with the verdict.

## Run log

`plans/<task>/run.log` is append-only; never rewrite a line. One line per event:

    <ISO-8601 time> <node> <status> <note>

- Nodes: `W1.<slug>`, `W2.<slug>`, `W3`, `W4`, `W5.<area>`, `W6.<slice>`, `W7`.
- Statuses: `pending`, `running`, `done`, `failed`, `blocked`, `decision`, `steer`.
- The last line for a node is its state.
- The planner appends on every spawn, return, decision, and steer.
- On resume, any node whose last line is `running` and has no live agent goes back to `pending` and is re-spawned.

## No questions inside a run

A planner on `medium` or `full` does not ask the user anything. Ambiguity → the conservative reading, logged in the plan's run log. Only decisions in the held category of `docs/review-flow.md` stop work, and only the work that depends on them; the rest of the run continues. The planner reports each held decision to Main for the card's `Needs you` line.

## Steering with follow-up notes

When the user sends a note about a running task, Main forwards it to that task's planner. The planner logs a `steer` line and re-runs from the earliest wave the note invalidates; waves before it are kept:

| Note is about | Re-run from |
|---|---|
| a new question or unknown area | W1, new scouts only |
| a fact or correction | W3 |
| a design decision or constraint | W4 |
| implementation only | W6, affected slices |

## Failure handling

A failed node is retried once with the same brief. The same failure twice → the node is `blocked` and escalated with evidence. A node is never marked done without its artifact.
