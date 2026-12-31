#!/usr/bin/env python3
"""Run the workspace checks on the content that is about to be committed.

The pre-commit hook runs this file. It unpacks the commit's index into a
temporary folder and runs the ``checks/run.py`` found there, so unstaged edits
and untracked files do not decide the result. It reads a copy of the index and
never writes to the repository.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def git(env, *args: str) -> str:
    proc = subprocess.run(["git", *args], env=env, capture_output=True)
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(f"`git {' '.join(args[:3])}` failed: {detail}")
    return os.fsdecode(proc.stdout)


def prepare(temporary: Path):
    """Unpack the staged content; return the checker command and its environment."""
    env = dict(os.environ)
    checkout = Path(git(env, "rev-parse", "--show-toplevel").rstrip("\n")).resolve()
    git_dir = git(env, "rev-parse", "--absolute-git-dir").rstrip("\n")
    # Honors GIT_INDEX_FILE, which names a temporary index in a partial commit.
    source = Path(git(env, "rev-parse", "--git-path", "index").rstrip("\n")).resolve()

    index = temporary / "index"
    snapshot = temporary / "tree"
    snapshot.mkdir()
    if source.is_file():
        shutil.copyfile(source, index)
    env.update(GIT_DIR=git_dir, GIT_INDEX_FILE=str(index), GIT_WORK_TREE=str(checkout))

    # `git add -N` entries are in the index but not in the commit.
    pending = git(env, "diff-files", "--diff-filter=A", "--name-only", "-z")
    for path in filter(None, pending.split("\0")):
        git(env, "-C", str(checkout), "update-index", "--force-remove", "--", path)

    env["GIT_WORK_TREE"] = str(snapshot)
    # No line-ending conversion: the files must match the committed blobs.
    git(
        env,
        "-c", "core.autocrlf=false",
        "-c", "core.eol=lf",
        "-C", str(snapshot),
        "checkout-index", "--all", "--ignore-skip-worktree-bits",
    )
    checker = snapshot / "checks" / "run.py"
    if not checker.is_file():
        raise RuntimeError("checks/run.py is not part of the content being committed")
    command = [
        sys.executable, str(checker),
        "--root", str(snapshot),
        "--checkout", str(checkout),
    ]
    return command, env


def main() -> int:
    try:
        with tempfile.TemporaryDirectory(prefix="precommit-") as folder:
            command, env = prepare(Path(folder).resolve())
            return subprocess.run(command, env=env).returncode
    except Exception as exc:  # never let a preparation problem pass a commit
        print(f"could not check the staged content: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
