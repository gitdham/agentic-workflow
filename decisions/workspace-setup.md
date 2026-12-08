# workspace-setup decisions

## Defaults taken
- context-audit: the root repository enables its pre-commit hook with `git config core.hooksPath .githooks`, so `python checks/run.py` runs before every root commit. Undo: `git config --unset core.hooksPath`.
