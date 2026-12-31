# Rules for every agent in this workspace

These rules reach every session, including subagents, which receive no `AGENTS.md` automatically.

- Before working in a repository, read its `AGENTS.md` and its `.memory/MEMORY.md` if present. Before running shell commands, read the workspace `LOCAL.md` if present: it records this machine's shell and tooling pitfalls.
- Run every shell command through `rtk proxy`: inspection, Git, dependency installs, dev servers, builds, tests. Proxy each command of a chain separately, or run the whole script through one proxied shell. Native read and edit tools need no proxy. If `rtk proxy` cannot run a required command, report the blocker; never fall back to a bare command.
- On this machine never run `rtk proxy bash` (including `bash -c` and `bash -lc`): `bash` resolves to the WSL launcher and starts the WSL VM, which the user forbids for its memory cost. Use `rtk proxy cmd /c` (forward slashes), `rtk proxy python`, `rtk proxy npm`, `rtk proxy git`, or a `.ps1` run with `rtk proxy powershell -NoProfile -ExecutionPolicy Bypass -File`; see `LOCAL.md`.
- Commit only when your assignment or the repository policy requires it, and only inside the repository whose files you changed; never stage a nested repository's files in the root repository. Never push any repository unless the user asks. The owner's close of a card that is not stacked, in a GitHub repository, is that approval, for the card branch and its pull request only (`docs/worktrees.md`, R5).
- Memory stays inside this workspace: never write to global or user-level memory stores, never install a memory plugin or enable a memory backend. Edit `.memory/` only when assigned; propose a learning as one line `LEARNING: ...` in your report.
