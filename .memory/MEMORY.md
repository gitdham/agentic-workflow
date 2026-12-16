# Workspace memory

Learnings about this workspace's own setup: roles, rules, and how the agent runtime loads them. Machine-specific and product-specific learnings do not belong here. Format: finding, conditions, evidence, implication.

## Subagents get `.omp/RULES.md` but never `AGENTS.md`

- **Finding:** a subagent started from a session receives the workspace `.omp/RULES.md` and its own agent definition, and no `AGENTS.md`. `RULES.md` is read when a session starts, so a session opened before the file existed does not carry it.
- **Conditions:** omp subagents (`worker`, `scout`, `reviewer`) started from a session whose cwd is the workspace root.
- **Evidence:** in a session started before `RULES.md` existed, a `worker` reported no shell-proxy rule and no `AGENTS.md`; in a new session the same question returned the rule quoted from the generic-rules block.
- **Implication:** put anything every agent must follow in `.omp/RULES.md` and anything role-specific in that role's agent file; restart the session after editing `RULES.md`.

## `scout` has no shell

- **Finding:** `scout` agents cannot run commands, so a research question that needs an experiment is answered from reading and web sources only.
- **Conditions:** W1 of a multiwave run.
- **Evidence:** a run log recorded "scout had no shell; did not run tests" for two of three scouts, and the planner wrote a probe itself to fill the gap.
- **Implication:** route questions that need an experiment to an agent with a shell, not to a scout, so the planner does not do the research it later designs from.

## Bundled `reviewer` follows the brief, not the intended boundary

- **Finding:** the bundled `reviewer` is a code-review agent; used for document review, it also opened and probed source code when the brief did not forbid it.
- **Conditions:** W2 and W5 reviews whose brief says "read only <file>".
- **Evidence:** the W5 interfaces reviewer in a multiwave run reported a probe of the current source, which exposed a defect the contract alone could not show.
- **Implication:** state the intended read boundary explicitly in each reviewer brief, including whether probing existing code is allowed.

## Collect subagent fan-outs with the eval barrier, not repeated `wait`

- **Finding:** in an omp subagent the `wait` tool returns as each job settles, so collecting N agents costs about N full-context turns; the kernel barrier `wait(handles)` inside one `eval` cell collects them in one turn.
- **Conditions:** any agent that fans out several subagents (planner waves, reviewer bands).
- **Evidence:** benchmark with 4 `sonic` children: `task` + repeated `wait` = 5 LLM turns, 44k context tokens; `eval` barrier = 2 turns, 17k. Session archive since 2026-11-14: `wait` turns were 35% of planner cost.
- **Implication:** collect fan-outs with the eval barrier (now in `.omp/agents/planner.md` `## Turn economy`); measure with `plans/token-eval/usage.py`.

## `sonic` has no Glob or Read tools

- **Finding:** the `sonic` helper agent cannot list or read files itself; it can run shell commands.
- **Conditions:** OpenBot runs where a brief hands `sonic` a file or metadata probe.
- **Evidence:** observed during the omboard OpenBot integration on 2026-12-16 and reported by Main; shell probes (git, netstat, GET) worked.
- **Implication:** give file and metadata probes to `Worker`; use `sonic` for shell facts such as git, netstat, and HTTP GET.

## A running Node server keeps its old code

- **Finding:** a Node server started before a code change keeps serving the old code until it is restarted.
- **Conditions:** the owner's long-running omboard server on port 4611 after new commits.
- **Evidence:** the owner's server, started before commit `4a741e6`, showed an empty agents list for a card while a second instance of the same code on port 4612 showed all five agents.
- **Implication:** after a code change, the owner restarts their server; verify on a second port and never stop or restart the owner's server.

## omboard tests need the build first

- **Finding:** the omboard tests fail unless the build has run: `npm run build`, then `npm test`; the blocked esbuild install script does not stop the build.
- **Conditions:** `products/omboard` on a fresh checkout or after source changes.
- **Evidence:** reported by Main from the omboard OpenBot integration on 2026-12-16 (248 of 248 tests pass after the build).
- **Implication:** run the build before the tests and do not treat the blocked install script as a build failure.

## PowerShell `$variables` break through `rtk proxy`

- **Finding:** a command string with PowerShell `$variables` is altered when passed through `rtk proxy`.
- **Conditions:** inline PowerShell commands that use `$name` variables.
- **Evidence:** observed and reported by Main on 2026-12-16 while probing the omboard server.
- **Implication:** write a small script file in a temp folder outside the workspace, run it through `rtk proxy`, and delete it afterwards.
