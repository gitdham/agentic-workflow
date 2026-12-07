# Agent Orchestration Workspace

This template is a workspace for coordinating agent-driven changes across one or more Git repositories.
It keeps orchestration guidance in the root while nested repositories retain their own history, guidance, and checks.

## Use the template

1. Clone or copy this repository as your workspace root.
2. Place or clone repositories anywhere beneath the root.
3. Add every nested repository directory to the root repository's local `.git/info/exclude` file so it remains local:

   ```sh
   echo '/my-repo/' >> .git/info/exclude
   ```

4. Optionally create an untracked `LOCAL.md` containing machine-specific notes or a repository inventory for routing.
5. Point the agent runtime at root `AGENTS.md` (Main), `.omp/agents/planner.md`, `.omp/agents/worker.md`, and `.omp/RULES.md` (loaded into every session, including subagents). Open sessions from the root so these are discovered, and restart a session after editing `RULES.md`.
6. Keep repository-specific guidance and optional memory inside each nested repository. Keep machine-specific notes in the untracked `LOCAL.md`.
7. Apply the model roles on the new machine by starting a session at the workspace root and running `/modelpreset switch memo`; the preset ships in `.omp/config.yml` and is described in `docs/model-roles.md`.

`rtk` is required on `PATH` because the workspace policy routes all shell commands through `rtk proxy`.
Read `AGENTS.md` for role boundaries, routing, and memory policy; the worker `SIGNAL` values are defined in `.omp/agents/worker.md`.
