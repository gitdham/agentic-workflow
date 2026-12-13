# Model roles

The workspace ships the `memo` model-role preset in `.omp/config.yml`; omp loads project settings only from the process working directory's `.omp/` folder and does not search parent directories, so start every session at the workspace root. Read this when setting up a machine or changing role models.

- Apply the preset with `/modelpreset switch memo`. Switching writes the roles into the scope chosen by `modelRoleStorage` (default `global`), so it updates `~/.omp/agent/config.yml` on the new machine and replaces the session's `--model`/`--smol` overrides.
- A named preset resolves whole across layers: this project's `memo` replaces a global `memo` entirely, with no role-by-role merge. `/modelpreset save` always writes to the global config; project presets are listed and applied, never copied there.
- The project preset adds `creative` because `.omp/agents/creative.md` uses `@creative`, and a switch clears roles the preset omits. Keep that role while any agent references `@creative`.
- Every provider the preset names must be signed in on the new machine: run `omp login <provider>` (or `/login <provider>`) for each.
- Portable role fallback chains live in the workspace's top-level `retry.fallbackChains` in `.omp/config.yml` and apply workspace-wide regardless of the selected preset; switching presets does not save or apply chains. `shellPath` and other machine-specific retry controls stay in the global config.
