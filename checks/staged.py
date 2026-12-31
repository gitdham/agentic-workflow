#!/usr/bin/env python3
"""Run the workspace checks on the content that is about to be committed.

The pre-commit hook runs this file. It writes the blobs of the commit's index
into a temporary folder and runs the ``checks/run.py`` found there, so unstaged
edits and untracked files do not decide the result. The blobs are written byte
for byte: a checkout would apply filters and other attributes, which change the
bytes and can run commands. It reads a copy of the index and never writes to the
repository.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Names that Windows cannot store as given, or that Git treats as its own folder.
UNSAFE_NAME = re.compile(
    r'[\x00-\x1f<>:"|?*\\]'
    r"|[. ]$"
    r"|^(\.git|git~1)$"
    r"|^(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³]|conin\$|conout\$) *(\.|$)",
    re.IGNORECASE,
)
INTENT_TO_ADD = 0x20000000
EMPTY_BLOBS = {
    hashlib.sha1(b"blob 0\0").hexdigest(),
    hashlib.sha256(b"blob 0\0").hexdigest(),
}


def git(env, *args: str, feed: bytes | None = None) -> bytes:
    proc = subprocess.run(["git", *args], env=env, input=feed, capture_output=True)
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(f"`git {' '.join(args[:3])}` failed: {detail}")
    return proc.stdout


def git_line(env, *args: str) -> str:
    return os.fsdecode(git(env, *args)).rstrip("\n")


def is_intent_to_add(env, path: str) -> bool:
    """Whether ``path`` was added with `git add -N`, so is not in the commit."""
    listing = git(env, "ls-files", "--debug", "--", f":(top,literal){path}")
    flags = re.search(rb"\bflags: ([0-9a-f]+)", listing)
    if flags is None:
        raise RuntimeError(f"cannot read the index flags of {path!r}")
    return bool(int(flags[1], 16) & INTENT_TO_ADD)


def staged_files(env) -> list[tuple[str, str]]:
    """Return (path, blob id) for each file in the commit; refuse all else."""
    files = []
    pending = []
    spellings: dict[str, str] = {}
    for record in filter(None, git(env, "ls-files", "--stage", "-z").split(b"\0")):
        info, name = record.split(b"\t", 1)
        mode, oid, stage = info.decode("ascii").split()
        path = os.fsdecode(name)
        if stage != "0":
            raise RuntimeError(f"unmerged entry {path!r}; resolve it first")
        if oid in EMPTY_BLOBS and is_intent_to_add(env, path):
            pending.append(path)
            continue
        if mode == "160000":
            raise RuntimeError(f"{path!r} is a submodule link, which cannot be checked")
        if mode == "120000":
            raise RuntimeError(f"{path!r} is a symbolic link, which cannot be checked")
        if mode not in ("100644", "100755"):
            raise RuntimeError(f"{path!r} has unsupported mode {mode}")
        parts = path.split("/")
        if any(not part or UNSAFE_NAME.search(part) for part in parts):
            raise RuntimeError(f"unsafe path {path!r}")
        for depth in range(1, len(parts) + 1):
            prefix = "/".join(parts[:depth])
            other = spellings.setdefault(prefix.casefold(), prefix)
            if other != prefix:
                raise RuntimeError(f"paths {other!r} and {prefix!r} collide on disk")
        files.append((path, oid))
    # Drop `git add -N` entries from the copied index, which the checks also read.
    if pending:
        git(
            env,
            "-c", "core.splitIndex=false",
            "update-index", "-z", "--force-remove", "--stdin",
            feed=b"".join(os.fsencode(path) + b"\0" for path in pending),
        )
    return files


def parse_blobs(oids: list[str], output: bytes):
    """Yield each blob of `git cat-file --batch` output, verified against its id."""
    start = 0
    for oid in oids:
        end = output.find(b"\n", start)
        header = output[start:end].split() if end >= 0 else []
        if len(header) != 3 or header[:2] != [oid.encode(), b"blob"]:
            raise RuntimeError(f"cannot read blob {oid}")
        size = int(header[2])
        start = end + 1
        data = output[start:start + size]
        algorithm = hashlib.sha1 if len(oid) == 40 else hashlib.sha256
        digest = algorithm(b"blob %d\0" % len(data) + data).hexdigest()
        if digest != oid or output[start + size:start + size + 1] != b"\n":
            raise RuntimeError(f"short or damaged read of blob {oid}")
        start += size + 1
        yield data
    if start != len(output):
        raise RuntimeError("unexpected output after the last blob")


def unpack(env, snapshot: Path) -> None:
    """Write the staged files into ``snapshot``, byte for byte."""
    files = staged_files(env)
    oids = [oid for _, oid in files]
    feed = "".join(f"{oid}\n" for oid in oids).encode("ascii")
    output = git(env, "cat-file", "--batch", feed=feed)
    for (path, _), data in zip(files, parse_blobs(oids, output), strict=True):
        target = snapshot / path
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "xb") as handle:
            handle.write(data)


def prepare(temporary: Path):
    """Unpack the staged content; return the checker command and its environment."""
    env = dict(os.environ)
    checkout = Path(git_line(env, "rev-parse", "--show-toplevel")).resolve()
    git_dir = git_line(env, "rev-parse", "--absolute-git-dir")
    # Honors GIT_INDEX_FILE, which names a temporary index in a partial commit.
    source = Path(git_line(env, "rev-parse", "--git-path", "index")).resolve()

    index = temporary / "index"
    snapshot = temporary / "tree"
    snapshot.mkdir()
    shutil.copyfile(source, index)
    env.update(
        GIT_DIR=git_dir,
        GIT_INDEX_FILE=str(index),
        GIT_WORK_TREE=str(snapshot),
        GIT_NO_REPLACE_OBJECTS="1",
    )
    unpack(env, snapshot)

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
