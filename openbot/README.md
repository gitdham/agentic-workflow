# OpenBot Team Blueprint

Portable definition of the 6-agent OpenBot workspace team (`Main`, `Planner`, `Worker`, `Sonic`, `Creative`, `Reviewer`) so the exact setup can be recreated on a new machine.

## Contents

- `team.json`: Agent profiles (`name`, `title`, `description`, `provider`, `model`, `reasoningEffort`, `backupModels`, access/tool settings, `template` path, and `skills` list).
- `agents/<name>/AGENTS.md`: Sanitized role instruction files using `<workspace>` as the placeholder for the local repository root.
- `skills/<slug>/SKILL.md`: Local OpenBot skills referenced by `team.json`.

## Prerequisites

1. Clone this repository to your local workspace path (referred to below as `<workspace>`).
2. Install and start OpenBot on the target machine, with the providers listed in `team.json` (`antigravity`, `claude`, `codex`, `deepseek`) connected.
3. Ensure `rtk` and `python` are available on `PATH`, and confirm `python checks/run.py` passes in `<workspace>`.
4. Enable the repository's pre-commit hook in `<workspace>` so that every commit runs the workspace checks (this Git setting is local to each clone, so it does not travel with the repository):
   ```sh
   git config core.hooksPath .githooks
   ```

## Apply on a New Machine

### Option A: Agent-driven setup (recommended)

Give an existing OpenBot agent (such as the default assistant) `openbot/team.json` and ask it to provision the team:

1. Call `openbot.list_models` to confirm the target machine's available providers and model IDs.
2. For each entry in `team.json` (`Main`, `Planner`, `Worker`, `Sonic`, `Creative`, `Reviewer`):
   - Replace `<workspace>` in `description` with the real local path of `<workspace>`.
   - Call `openbot.create_agent` with `name`, `title`, `description`, `provider`, `model`, `reasoningEffort`, `folders: ["<workspace>"]`, and an initial task instructing the agent to read its `AGENTS.md`.
   - Note: `Worker` also records a `usageLimitReturn` (`codex` / `gpt-6-luna` / `high`) in `team.json` for reference when switching back after usage limits.
   - If you need to update models or access settings across existing agents later, use `openbot.update_agents` or `openbot.update_profile`.
3. Copy each agent's `openbot/agents/<name>/AGENTS.md` into that agent's OpenBot working directory (`AGENTS.md`), replacing every `<workspace>` placeholder with the real local path of `<workspace>`.
4. For each skill in `team.json`:
   - Register the skill in OpenBot from `openbot/skills/<slug>/SKILL.md` (`openbot.create_skill`), then install it onto the matching agent (`openbot.install_local_skill`).
   - For skills marked `"enabled": false` (such as `UI/UX Design Principles` on `Main`), disable them with `openbot.set_skill_enabled`.

### Option B: Manual setup

1. In the OpenBot UI, create each of the 6 agents from `team.json` with its exact `name`, `title`, `description` (substituting `<workspace>`), `provider`, `model`, `reasoningEffort`, `backupModels`, `access: "full"`, `computerUse: true`, and `computer_use` MCP server.
2. Grant each agent folder access to `<workspace>`.
3. Copy `openbot/agents/<name>/AGENTS.md` to each agent's `AGENTS.md` file, replacing `<workspace>` with the real local path.
4. Import the skills from `openbot/skills/<slug>/SKILL.md` and enable/disable them per `team.json`.

## Verification

1. Call `openbot.read_agent` for each of the 6 agents and verify `title`, `description`, `provider`, `model`, `reasoningEffort`, `skills`, and `computerUse` match `team.json`.
2. Confirm each agent's `AGENTS.md` has no remaining `<workspace>` placeholders.
3. Run `rtk proxy python checks/run.py` in `<workspace>` and confirm exit code `0`.
4. Confirm the pre-commit hook blocks a bad commit in `<workspace>` (works in Linux and Windows shells; start with a clean `git status`):
   - Create and stage a file that fails the workspace hygiene check, then try to commit it:
     ```sh
     python -c "open('INBOX.md', 'w').close()"
     git add INBOX.md
     git commit -m "test pre-commit hook"
     ```
   - You should see the commit fail (non-zero exit) and print both ``FAIL hygiene: `INBOX.md` exists;`` and `commit blocked: fix the failing workspace checks above.` with no new commit created.
   - If `commit blocked` appears without the `FAIL hygiene` line, the checks did not run (for example, `python` was not found); fix the error printed above `commit blocked` before repeating this check.
   - If the hook did not run and the commit went through, undo that test commit first without discarding any other work:
     ```sh
     git reset --soft HEAD~1
     ```
   - In all cases, unstage and delete `INBOX.md`:
     ```sh
     git reset HEAD -- INBOX.md
     python -c "import os; os.remove('INBOX.md')"
     ```
   - Run `git status --porcelain` and confirm it prints nothing.
   - If the commit had gone through, re-run `git config core.hooksPath .githooks` and repeat this check; if the `FAIL hygiene` line was missing, repeat this check after fixing the error above `commit blocked`.
