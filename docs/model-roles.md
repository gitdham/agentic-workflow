# Model roles

A record of the `memo` model-role preset. The workspace ships it as a project config, `.omp/config.yml`, so a clone of this repository carries the role assignment to another machine. omp reads that file whenever a session starts in the workspace root; the same preset also exists in the global `~/.omp/agent/config.yml` on this machine.

## The `memo` preset

The `memo` entry of `modelPresets` in `~/.omp/agent/config.yml`, copied verbatim (indentation included; it sits under `modelPresets:`):

```yaml
  memo:
    modelRoles:
      advisor: anthropic/claude-opus-5-5:high
      slow: anthropic/claude-opus-5-5:low
      plan: anthropic/claude-opus-5-5:medium
      commit: google-antigravity/gemini-3.8-flash:auto
      vision: openai-codex/gpt-6.1-sol:auto
      tiny: google-antigravity/gemini-3.8-flash:auto
      memory: openai-codex/gpt-6.1-sol:auto
      smol: openai-codex/gpt-6-luna:auto
      default: anthropic/claude-sonnet-5-5:medium
      task: opencode-go/deepseek-v4.1-flash:max
      reviewer: anthropic/claude-opus-5-5:medium
    defaultThinkingLevel: auto
```

Applying the preset makes its `modelRoles` the active role map and sets `defaultThinkingLevel`.

## The project preset

`.omp/config.yml` at the workspace root defines `modelPresets.memo` and nothing else. It is the global block above with one added role: `creative: anthropic/claude-opus-5-5:high`, because `.omp/agents/creative.md` uses `model: "@creative"` and switching to a preset clears roles the preset omits.

- omp loads project settings only from the process working directory's `.omp/` folder. It does not search parent directories, so start the session from the workspace root.
- `/modelpreset list` shows `memo` alongside the global presets, and `/modelpreset switch memo` applies it.
- A named preset resolves whole across layers: this project's `memo` replaces a global `memo` of the same name entirely, with no role-by-role merge.
- Switching writes role assignments into the scope chosen by `modelRoleStorage` (default `global`), so `/modelpreset switch memo` writes these roles into `~/.omp/agent/config.yml` on the new machine and replaces the session's `--model`/`--smol` overrides.
- `/modelpreset save` always writes the named entry to the global config. Project presets are listed and applied but never copied into the global file.
- The project file carries no settings beyond the preset. `shellPath`, fallback chains, and every other key stay in the global config.

## Roles the workspace agents reference

| Role | Referenced by | Value in this preset |
|---|---|---|
| `default` | a session with no `model:` override (Main) | `anthropic/claude-sonnet-5-5:medium` |
| `plan` | `.omp/agents/planner.md`, `model: "@plan"` | `anthropic/claude-opus-5-5:medium` |
| `task` | `.omp/agents/worker.md`, `model: "@task"` | `opencode-go/deepseek-v4.1-flash:max` |
| `reviewer` | `.omp/agents/reviewer.md`, `model: "@reviewer"` | `anthropic/claude-opus-5-5:medium` |
| `creative` | `.omp/agents/creative.md`, `model: "@creative"` | `anthropic/claude-opus-5-5:high` (project preset only) |

The preset also sets `advisor`, `slow`, `commit`, `vision`, `tiny`, `memory`, and `smol`; omp uses those internally rather than through agent frontmatter.

`creative` is **not** in the global `memo`; only the project copy adds it, at the value the live config used on 2026-12-01. Because a preset switch clears roles the preset leaves out, drop that line from the project preset only if no agent references `@creative` any more.

## Machine-specific and credential notes

- `shellPath` is machine-specific: it points at a shell binary whose path differs on every machine, so set it per machine in the global config instead of shipping it here.
- Provider login credentials are stored locally by omp and are never part of the preset or of this repository. Every provider named in the preset must be signed in and available on the new machine: `anthropic`, `google-antigravity`, `openai-codex`, `opencode-go`. Run `omp login <provider>` (or `/login <provider>` in a session) for each.
- Fallback chains, retry behavior, and every other setting live in `~/.omp/agent/config.yml` and are not part of the preset.
