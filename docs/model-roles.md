# Model roles

A record of the `memo` model-role preset, kept in the workspace repository so a copy of this setup carries the role assignment to another machine.

omp does not read this file. It is a reference for recreating model roles: the runtime reads `~/.omp/agent/config.yml`, and you apply the preset there on the new machine. The roles are per user and per machine, not per repository.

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

## Roles the workspace agents reference

| Role | Referenced by | Value in this preset |
|---|---|---|
| `default` | a session with no `model:` override (Main) | `anthropic/claude-sonnet-5-5:medium` |
| `plan` | `.omp/agents/planner.md`, `model: "@plan"` | `anthropic/claude-opus-5-5:medium` |
| `task` | `.omp/agents/worker.md`, `model: "@task"` | `opencode-go/deepseek-v4.1-flash:max` |
| `reviewer` | `.omp/agents/reviewer.md`, `model: "@reviewer"` | `anthropic/claude-opus-5-5:medium` |
| `creative` | `.omp/agents/creative.md`, `model: "@creative"` | not in this preset |

The preset also sets `advisor`, `slow`, `commit`, `vision`, `tiny`, `memory`, and `smol`; omp uses those internally rather than through agent frontmatter.

`creative` is **not** in the preset, so applying it leaves whatever `creative` the target config already has. Observed on 2026-12-01, the live value in the user's config is `creative: anthropic/claude-opus-5-5:high`. Extend the preset with that line when reusing it.

## Machine-specific and credential notes

- `shellPath` is machine-specific: it points at a shell binary whose path differs on every machine, so set it for the new machine instead of copying one.
- Provider login credentials are stored locally by omp and are never part of the preset or of this repository. Every provider named in the preset must be signed in and available on the new machine: `anthropic`, `google-antigravity`, `openai-codex`, `opencode-go`.
- Fallback chains, retry behavior, and every other setting live in `~/.omp/agent/config.yml` and are not part of the preset.
