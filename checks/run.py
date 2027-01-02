#!/usr/bin/env python3
"""Enforce the workspace's mechanical rules with one command.

Run ``python checks/run.py`` from anywhere in the repository; the root is
derived from this file. ``--root`` points the checks at another checkout or a
fixture. The pre-commit hook runs ``checks/staged.py``, which points ``--root``
at the staged content and ``--checkout`` at the real checkout, where the checks
about this machine look. Each check prints PASS or FAIL; any failure exits 1 and its reason
says how to fix the file, because these checks replace prose rules.
"""

from __future__ import annotations

import argparse
import datetime
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path


class CheckFailure(Exception):
    """A check found a violation; the message is the fix instruction."""


DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
SHA_RE = re.compile(r"\b[0-9a-f]{7,40}\b")
INLINE_RE = re.compile(r"`([^`\n]+)`")
HEADING_REF_RE = re.compile(
    r"`(#{2,3} [^`\n]+)`\s+in\s+(?:the\s+workspace\s+)?`([^`\n]+)`"
)
FENCE_RE = re.compile(r"^\s*```")
LEFTOVER_DAYS = 7

BUNDLED_AGENTS = frozenset({"scout", "sonic", "worker", "reviewer", "designer"})
REQUIRED_IGNORES = ("/plans/", "/LOCAL.md", "/.omp/mcp.json")
AGENT_FILES = ("AGENTS.md", "README.md", ".omp/RULES.md", ".memory/MEMORY.md")
# workspace-setup is the one product whose home is this root repository.

# Tokens that are correct by design but may be absent at the workspace root.
# Add here only an optional or product-relative path, with its justification.
REF_ALLOWLIST = {
    "LOCAL.md": "optional Git-ignored machine notes; absent on another machine",
    ".memory/MEMORY.md": "optional per .omp/RULES.md",
    ".memory/": "optional per .omp/RULES.md",
}


# --------------------------------------------------------------------------
# Small helpers


def read_text(path: Path) -> str:
    return (
        path.read_bytes()
        .decode("utf-8-sig", errors="replace")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
    )


def line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def strip_fenced(text: str) -> str:
    """Blank out fenced code blocks so inline-code checks only see prose."""
    kept = []
    fenced = False
    for line in text.split("\n"):
        if FENCE_RE.match(line):
            fenced = not fenced
            kept.append("")
        else:
            kept.append("" if fenced else line)
    return "\n".join(kept)


def tracked_files(root: Path):
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"], capture_output=True
        )
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    return {p for p in proc.stdout.decode("utf-8", "replace").split("\0") if p}


def git_output(root: Path, *args: str) -> str:
    try:
        proc = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    except OSError as exc:
        raise CheckFailure(f"could not run git: {exc}") from exc
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        suffix = f": {detail}" if detail else ""
        raise CheckFailure(
            f"`git {args[0]}` failed{suffix}; run the checks from a Git checkout"
        )
    return proc.stdout.decode("utf-8", "replace")


def index_blob(root: Path, path: str) -> bytes:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "show", f":{path}"], capture_output=True
        )
    except OSError as exc:
        raise CheckFailure(f"could not run git: {exc}") from exc
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        raise CheckFailure(f"could not read the index blob for `{path}`: {detail}")
    return proc.stdout


def is_workspace_path(token: str, root: Path) -> bool:
    if token.startswith(
        ("docs/", ".omp/", ".memory/", "checks/", ".githooks/")
    ):
        return True
    if (
        "/" not in token
        and "\\" not in token
        and token.endswith((".md", ".yml"))
        and (root / token).is_file()
    ):
        return True
    return False


def link_like(path) -> bool:
    """True for a symbolic link or a Windows junction, which checks must not follow."""
    if os.path.islink(path):
        return True
    isjunction = getattr(os.path, "isjunction", None)
    return bool(isjunction is not None and isjunction(path))


def plans_entry_stats(path: Path):
    """Newest regular-file mtime and total size under path, without following links."""
    if link_like(path):
        return None, 0
    try:
        info = path.stat(follow_symlinks=False)
    except OSError:
        return None, 0
    if not stat.S_ISDIR(info.st_mode):
        if stat.S_ISREG(info.st_mode):
            return info.st_mtime, info.st_size
        return None, 0
    newest = None
    total = 0
    for dirpath, dirnames, filenames in os.walk(path, followlinks=False):
        dirnames[:] = [
            name for name in dirnames if not link_like(os.path.join(dirpath, name))
        ]
        for name in filenames:
            file_path = os.path.join(dirpath, name)
            if link_like(file_path):
                continue
            try:
                file_info = os.stat(file_path, follow_symlinks=False)
            except OSError:
                continue
            if not stat.S_ISREG(file_info.st_mode):
                continue
            total += file_info.st_size
            if newest is None or file_info.st_mtime > newest:
                newest = file_info.st_mtime
    if newest is None:
        newest = info.st_mtime
    return newest, total


def has_nonempty_keep_note(folder: Path) -> bool:
    path = folder / "keep.md"
    if link_like(path):
        return False
    try:
        info = path.stat(follow_symlinks=False)
    except OSError:
        return False
    return stat.S_ISREG(info.st_mode) and info.st_size > 0


def agent_markdown(root: Path):
    """Agent-facing Markdown files, in a stable order."""
    files = []
    tracked = tracked_files(root)
    for rel in AGENT_FILES:
        if (tracked is None or rel in tracked) and (root / rel).is_file():
            files.append(rel)
    docs_dir = root / "docs"
    if docs_dir.is_dir():
        for path in sorted(docs_dir.glob("*.md")):
            rel = path.relative_to(root).as_posix()
            if tracked is None or rel in tracked:
                files.append(rel)
    agents_dir = root / ".omp" / "agents"
    if agents_dir.is_dir():
        for path in sorted(agents_dir.glob("*.md")):
            rel = path.relative_to(root).as_posix()
            if tracked is None or rel in tracked:
                files.append(rel)
    return files


# --------------------------------------------------------------------------
# Checks


def check_plans_leftovers(root: Path, now: float | None = None):
    """List plans/ entries that outlive their task; this check only warns.

    ``plans/`` is local and Git-ignored, so deleting a folder needs the user's
    reading, and a failure here would block unrelated commits.
    """
    plans = root / "plans"
    if not plans.is_dir():
        return "absent"
    if now is None:
        now = time.time()
    try:
        with os.scandir(plans) as scan:
            entries = sorted(scan, key=lambda entry: entry.name)
    except OSError:
        return "unreadable; warning only"
    leftovers = []
    for entry in entries:
        try:
            is_dir = entry.is_dir(follow_symlinks=False)
            is_file = entry.is_file(follow_symlinks=False)
        except OSError:
            continue
        if not is_dir and not is_file:
            continue
        folder = Path(entry.path)
        if is_dir and has_nonempty_keep_note(folder):
            continue
        newest, size = plans_entry_stats(folder)
        if newest is None or now - newest <= LEFTOVER_DAYS * 86400:
            continue
        leftovers.append((entry.name, size, now - newest))
    if not leftovers:
        return "no leftovers"
    total = sum(size for _, size, _ in leftovers)
    detail = ", ".join(
        f"{name} ({size / (1024 * 1024):.1f} MB, {int(age // 86400)} d)"
        for name, size, age in leftovers
    )
    return (
        f"{len(leftovers)} leftover(s), {total / (1024 * 1024):.1f} MB, "
        f"warning only; read docs/projects.md: {detail}"
    )


def check_openbot_temp_leftovers(
    root: Path, openbot_root: Path | None = None, now: float | None = None
):
    """Report old files only in the explicitly permitted OpenBot tmp folders."""
    del root  # This check targets the runtime tree, not the checkout.
    if openbot_root is None:
        override = os.environ.get("OPENBOT_ROOT")
        openbot_root = Path(override).expanduser() if override else Path.home() / "OpenBot"
    if now is None:
        now = time.time()
    servers = openbot_root / "Servers"
    if not servers.is_dir():
        return "OpenBot root absent; skipped"
    candidates = []
    try:
        with os.scandir(servers) as scan:
            server_dirs = sorted(
                (e for e in scan if e.is_dir(follow_symlinks=False)),
                key=lambda e: e.name,
            )
    except OSError:
        return "OpenBot folders unreadable; skipped"
    for server in server_dirs:
        for parent_name in ("Agents", "Shared"):
            parent = Path(server.path) / parent_name
            if not parent.is_dir():
                continue
            if parent_name == "Agents":
                try:
                    with os.scandir(parent) as scan:
                        owners = [e for e in scan if e.is_dir(follow_symlinks=False)]
                except OSError:
                    continue
            else:
                owners = [None]
            for owner in owners:
                tmp_dir = (Path(owner.path) if owner else parent) / "tmp"
                try:
                    with os.scandir(tmp_dir) as scan:
                        entries = sorted(scan, key=lambda e: e.name)
                except (OSError, FileNotFoundError):
                    continue
                for entry in entries:
                    try:
                        if not entry.is_file(follow_symlinks=False):
                            continue
                        age = now - entry.stat(follow_symlinks=False).st_mtime
                    except OSError:
                        continue
                    if age > LEFTOVER_DAYS * 86400:
                        candidates.append((str(Path(entry.path).relative_to(openbot_root)), int(age // 86400)))
    if not candidates:
        return "no leftovers"
    detail = ", ".join(f"{name} ({age} d)" for name, age in candidates)
    return f"{len(candidates)} leftover(s), warning only; read docs/runtime-openbot.md: {detail}"


def check_agents_budget(root: Path):
    path = root / "AGENTS.md"
    if not path.is_file():
        raise CheckFailure("AGENTS.md is missing; restore the root guidance file")
    text = read_text(path)
    errors = []
    line_count = len(text.splitlines())
    if line_count > 150:
        errors.append(
            f"AGENTS.md is {line_count} lines (limit 150); move detail to docs/"
        )
    size = len(text.encode("utf-8"))
    if size > 10240:
        errors.append(
            f"AGENTS.md is {size} bytes (limit 10240); move detail to docs/"
        )
    for match in DATE_RE.finditer(text):
        errors.append(
            f"AGENTS.md:{line_of(text, match.start())}: ISO date "
            f"`{match.group(0)}` must not appear; put dates in reports or docs/"
        )
    for match in SHA_RE.finditer(text):
        token = match.group(0)
        if re.search(r"[0-9]", token) and re.search(r"[a-z]", token):
            errors.append(
                f"AGENTS.md:{line_of(text, match.start())}: commit-like token "
                f"`{token}` must not appear; put SHAs in reports or docs/"
            )
    if errors:
        raise CheckFailure("; ".join(errors))


def check_refs(root: Path):
    errors = []
    for rel in agent_markdown(root):
        text = read_text(root / rel)
        prose = strip_fenced(text)
        for match in INLINE_RE.finditer(prose):
            token = match.group(1).strip()
            if not token or token in REF_ALLOWLIST:
                continue
            if "<" in token or "*" in token:
                continue
            if not is_workspace_path(token, root):
                continue
            if not (root / token).exists():
                errors.append(
                    f"{rel}:{line_of(prose, match.start())}: `{token}` does not "
                    "exist; create it, fix the path, or add it to REF_ALLOWLIST "
                    "with a justification"
                )
        for match in HEADING_REF_RE.finditer(prose):
            heading = match.group(1).rstrip()
            target = match.group(2).strip()
            if target in REF_ALLOWLIST:
                continue
            target_path = root / target
            if not target_path.is_file():
                errors.append(
                    f"{rel}:{line_of(prose, match.start())}: heading reference "
                    f"target `{target}` does not exist"
                )
                continue
            headings = {
                line.rstrip()
                for line in read_text(target_path).splitlines()
                if re.match(r"^#{1,6} ", line)
            }
            if heading not in headings:
                errors.append(
                    f"{rel}:{line_of(prose, match.start())}: `{heading}` is not "
                    f"a heading in `{target}`; fix the heading or the target"
                )
    if errors:
        raise CheckFailure("; ".join(errors))


def check_docs_map(root: Path):
    agents = root / "AGENTS.md"
    if not agents.is_file():
        raise CheckFailure("AGENTS.md is missing; restore the root guidance file")
    tracked = tracked_files(root)
    if tracked is None:
        raise CheckFailure(
            "could not read tracked files with `git -C . ls-files`; run from a "
            "Git checkout"
        )
    docs = sorted(
        path for path in tracked if path.startswith("docs/") and path.endswith(".md")
    )
    text = strip_fenced(read_text(agents))
    referenced = {match.group(1).strip() for match in INLINE_RE.finditer(text)}
    errors = [
        f"`{path}` is tracked but not referenced as a backticked path from "
        "AGENTS.md; add a line such as `- `docs/...`: when to read it`"
        for path in docs
        if path not in referenced
    ]
    if errors:
        raise CheckFailure("; ".join(errors))


def split_front_matter(text: str):
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        raise ValueError("missing YAML front matter; start the file with `---`")
    end = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            end = index
            break
    if end is None:
        raise ValueError("unterminated YAML front matter; close it with `---`")
    return lines[1:end]


def front_matter_values(lines):
    values = {}
    for offset, line in enumerate(lines, start=2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.startswith((" ", "\t")):
            continue
        key, separator, value = line.partition(":")
        if not separator:
            raise ValueError(f"line {offset}: front matter must be `key: value`")
        values[key.strip()] = value.strip()
    return values


def spawns_names(lines):
    names = []
    for index, line in enumerate(lines):
        if not line.strip().startswith("spawns:"):
            continue
        rest = line.partition(":")[2].strip()
        if rest.startswith("["):
            rest = rest[1:]
            if "]" in rest:
                rest = rest[: rest.rfind("]")]
        if rest:
            names.extend(
                part.strip().strip("'\"") for part in rest.split(",") if part.strip()
            )
        else:
            for follow in lines[index + 1 :]:
                if not follow.strip():
                    continue
                if follow.startswith((" ", "\t")) and follow.strip().startswith("- "):
                    names.append(follow.strip()[2:].strip().strip("'\""))
                elif not follow.startswith((" ", "\t")):
                    break
        break
    return [name for name in names if name]


def parse_model_roles(path: Path):
    if not path.is_file():
        raise CheckFailure(
            ".omp/config.yml is missing; add modelPresets.memo.modelRoles"
        )
    roles = set()
    in_memo = False
    in_roles = False
    for line in read_text(path).split("\n"):
        without_comment = line.split("#", 1)[0].rstrip()
        if not without_comment.strip():
            continue
        indent = len(without_comment) - len(without_comment.lstrip(" "))
        stripped = without_comment.strip()
        if stripped == "memo:" and indent == 2:
            in_memo = True
            in_roles = False
            continue
        if in_memo and stripped == "modelRoles:" and indent == 4:
            in_roles = True
            continue
        if in_roles:
            if indent == 6:
                role, separator, _ = stripped.partition(":")
                if separator:
                    roles.add(role.strip())
            elif indent < 6:
                in_roles = False
    if not roles:
        raise CheckFailure(
            "could not parse modelPresets.memo.modelRoles from .omp/config.yml; "
            "check its indentation"
        )
    return roles


def check_agent_files(root: Path):
    agents_dir = root / ".omp" / "agents"
    if not agents_dir.is_dir():
        return None
    files = sorted(agents_dir.glob("*.md"))
    if not files:
        return None
    roles = parse_model_roles(root / ".omp" / "config.yml")
    local_stems = {path.stem for path in files}
    allowed = local_stems | BUNDLED_AGENTS
    errors = []
    for path in files:
        rel = path.relative_to(root).as_posix()
        try:
            lines = split_front_matter(read_text(path))
            values = front_matter_values(lines)
        except ValueError as exc:
            errors.append(f"{rel}: {exc}")
            continue
        name = values.get("name", "").strip().strip("'\"")
        if name != path.stem:
            errors.append(
                f"{rel}: front matter `name` must be `{path.stem}`; found "
                f"`{name or 'missing'}`"
            )
        description = values.get("description", "").strip().strip("'\"")
        if not description:
            errors.append(f"{rel}: front matter `description` must be non-empty")
        model = values.get("model", "").strip()
        match = re.fullmatch(r'"@([A-Za-z0-9_-]+)"', model)
        if not match:
            errors.append(
                f"{rel}: front matter `model` must be a quoted role like "
                '`"@plan"`'
            )
        elif match.group(1) not in roles:
            errors.append(
                f"{rel}: model role `{match.group(1)}` is not defined under "
                "modelPresets.memo.modelRoles in .omp/config.yml"
            )
        for spawned in spawns_names(lines):
            if spawned not in allowed:
                bundled = ", ".join(sorted(BUNDLED_AGENTS))
                errors.append(
                    f"{rel}: `spawns` names `{spawned}`, which is not a local "
                    f"agent stem or a bundled agent ({bundled})"
                )
    if errors:
        raise CheckFailure("; ".join(errors))


def entry_errors(text: str, rel: str):
    errors = []
    entries = []
    current = None
    for lineno, line in enumerate(text.split("\n"), 1):
        if line.startswith("## "):
            if current is not None:
                entries.append(current)
            current = {"line": lineno, "heading": line[3:].strip(), "lines": []}
        elif current is not None:
            current["lines"].append((lineno, line))
    if current is not None:
        entries.append(current)

    expected = ["Finding", "Conditions", "Evidence", "Implication"]
    for entry in entries:
        labels = []
        for _, line in entry["lines"]:
            if line.startswith("- "):
                match = re.match(
                    r"- \*\*(Finding|Conditions|Evidence|Implication):\*\*", line
                )
                labels.append(match.group(1) if match else "?")
        if labels != expected:
            found = labels if labels else "none"
            errors.append(
                f"{rel}:{entry['line']}: entry `## {entry['heading']}` must "
                "have exactly four bullet lines in order: `- **Finding:**`, "
                "`- **Conditions:**`, `- **Evidence:**`, "
                f"`- **Implication:**`; found {found}"
            )
    return errors


def check_memory(root: Path):
    memory = root / ".memory" / "MEMORY.md"
    if not memory.is_file():
        return "absent"
    text = read_text(memory)
    errors = []
    size = len(memory.read_bytes())
    if size > 10240:
        errors.append(
            f".memory/MEMORY.md is {size} bytes (limit 10240); consolidate or "
            "move entries"
        )
    errors.extend(entry_errors(text, ".memory/MEMORY.md"))
    if errors:
        raise CheckFailure("; ".join(errors))


def check_hygiene(root: Path, checkout: Path | None = None):
    """Check ``root``; look for nested repositories and file queues in ``checkout``."""
    checkout = root if checkout is None else checkout
    errors = []
    eol = git_output(root, "ls-files", "--eol")
    for line in eol.splitlines():
        if not line.strip():
            continue
        head, separator, path = line.partition("\t")
        if not separator:
            continue
        fields = head.split()
        eol_field = next((field for field in fields if field.startswith("i/")), "")
        if eol_field not in ("i/lf", "i/none"):
            errors.append(
                f"`{path}` is {eol_field or 'not LF'} in the index; rewrite it "
                "with LF and re-add it"
            )

    tracked = tracked_files(root)
    if tracked is None:
        raise CheckFailure(
            "could not read tracked files with `git -C . ls-files`; run from a "
            "Git checkout"
        )
    for path in sorted(tracked):
        blob = index_blob(root, path)
        if b"\0" in blob:
            continue
        if blob.startswith(b"\xef\xbb\xbf"):
            errors.append(
                f"`{path}` starts with a UTF-8 BOM in the index; strip the BOM "
                "and re-add it"
            )

    ignore_path = root / ".gitignore"
    if not ignore_path.is_file():
        raise CheckFailure(
            ".gitignore is missing; add /plans/, /LOCAL.md, and "
            "/.omp/mcp.json"
        )
    ignore_lines = {
        line.strip() for line in read_text(ignore_path).splitlines() if line.strip()
    }
    for entry in REQUIRED_IGNORES:
        if entry not in ignore_lines:
            errors.append(f".gitignore is missing `{entry}`; add it")
    for path in sorted(tracked):
        if path in ("LOCAL.md", ".omp/mcp.json") or (
            path == "plans" or path.startswith("plans/")
        ):
            errors.append(
                f"`{path}` is Git-ignored but tracked; remove it with "
                f"`git rm --cached -- {path}`"
            )

    for path in sorted(tracked):
        if path.startswith("products/") or path.startswith("docs/agentic-td-rnd/"):
            errors.append(
                f"`{path}` is tracked under a nested-repository location; "
                "untrack it and add that repository to `.git/info/exclude`"
            )

    for dirpath, dirnames, _ in os.walk(checkout):
        relative = os.path.relpath(dirpath, checkout)
        depth = 0 if relative == "." else len(Path(relative).parts)
        dirnames[:] = [name for name in dirnames if name != ".git"]
        if depth >= 3:
            dirnames[:] = []
        if depth == 0:
            continue
        if (Path(dirpath) / ".git").exists():
            nested = Path(relative).as_posix()
            # The folder may be missing from ``root``; the slash says it is one.
            query = nested if checkout == root else f"{nested}/"
            try:
                proc = subprocess.run(
                    [
                        "git",
                        "-C",
                        str(root),
                        "check-ignore",
                        "-q",
                        "--",
                        query,
                    ],
                    capture_output=True,
                )
            except OSError as exc:
                raise CheckFailure(f"could not run git: {exc}") from exc
            if proc.returncode != 0:
                errors.append(
                    f"nested repository `{nested}` is not ignored; add "
                    f"`/{nested}/` to `.git/info/exclude`"
                )

    for name in ("INBOX.md", "REVIEW.md"):
        if (root / name).exists() or (checkout / name).exists():
            errors.append(
                f"`{name}` exists; delete it because reviews happen in chat, "
                "not in file queues"
            )
        for rel in agent_markdown(root):
            text = read_text(root / rel)
            for match in re.finditer(re.escape(name), text):
                errors.append(
                    f"{rel}:{line_of(text, match.start())}: mentions stale "
                    f"`{name}`; remove the reference"
                )
    if errors:
        raise CheckFailure("; ".join(errors))


def check_retired_projects_references(root: Path):
    paths = [root / "AGENTS.md", root / ".memory" / "MEMORY.md"]
    for directory, pattern in ((root / "docs", "**/*.md"), (root / ".omp" / "agents", "*.md")):
        if directory.is_dir():
            paths.extend(sorted(directory.glob(pattern)))
    errors = []
    for path in paths:
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        for number, line in enumerate(read_text(path).splitlines(), 1):
            if "PROJECTS.md" in line and "retired" not in line.lower():
                errors.append(f"{rel}:{number}: PROJECTS.md is retired; remove this live dependency")
    if errors:
        raise CheckFailure("; ".join(errors))


AGENT_STATUS_TEMPLATES = (
    "openbot/agents/planner/AGENTS.md",
    "openbot/agents/worker/AGENTS.md",
    "openbot/agents/sonic/AGENTS.md",
    "openbot/agents/reviewer/AGENTS.md",
    "openbot/agents/creative/AGENTS.md",
)
AGENT_STATUS_FILES = ("docs/projects.md",) + AGENT_STATUS_TEMPLATES
AGENT_STATUS_COMMANDS = ("warefac agent status", "warefac agent clear")
AGENT_STATUS_POINTER = "`## Agent status` in `docs/projects.md`"
AGENT_STATUS_HEADING_RE = re.compile(r"^## Agent status[ \t]*\r?$", re.MULTILINE)
AGENT_STATUS_GATE_PREFIX = "Agent status live on `dalang-vps`:"
AGENT_STATUS_GATE_RE = re.compile(
    r"^Agent status live on `dalang-vps`: (?:yes|no)[ \t]*$", re.MULTILINE
)
AGENT_STATUS_SECTION_HEADINGS = {
    "docs/projects.md": "Agent status",
}
AGENT_STATUS_ROLE_SECTION_HEADING = "Status on the board"
AGENT_STATUS_REPEAT_PHRASES = {
    "docs/projects.md": "repeat `warefac agent status` at least every 15 minutes",
}
AGENT_STATUS_ROLE_REPEAT_PHRASE = "repeat it at least every 15 minutes"


def extract_h2_section(text: str, heading: str) -> str | None:
    """Return the markdown section under `## <heading>` up to the next `## ` heading, or None."""
    match = re.search(rf"^## {re.escape(heading)}[ \t]*\r?$", text, re.MULTILINE)
    if not match:
        return None
    rest = text[match.end() :]
    next_heading = re.search(r"^## [^\n]*$", rest, re.MULTILINE)
    return rest[: next_heading.start()] if next_heading else rest


def check_warefac_cli_workflow(root: Path):
    required = {
        "docs/projects.md": (
            "warefac auth",
            "warefac card create <project|backlog>",
            "warefac card update <card-id>",
            "warefac card move <card-id>",
            "card@<source>/<title>",
            "card@` prefix as reserved",
            "cards cannot be renamed",
        ),
        "openbot/agents/worker/AGENTS.md": (
            "warefac auth",
            "warefac card create",
            "warefac card update",
            "warefac card move",
            "card@` prefix",
            "cards cannot be renamed",
        ),
    }
    errors = []
    for rel, phrases in required.items():
        path = root / rel
        if not path.is_file():
            errors.append(f"{rel}: missing direct Warefac CLI workflow")
            continue
        text = read_text(path).lower()
        for phrase in phrases:
            if phrase.lower() not in text:
                errors.append(f"{rel}: missing `{phrase}`")
    for rel in AGENT_STATUS_FILES:
        path = root / rel
        if not path.is_file():
            if rel not in required:
                errors.append(f"{rel}: missing direct Warefac CLI workflow")
            continue
        text = read_text(path)
        for command in AGENT_STATUS_COMMANDS:
            if command not in text:
                errors.append(f"{rel}: missing `{command}`")
        section_heading = AGENT_STATUS_SECTION_HEADINGS.get(
            rel, AGENT_STATUS_ROLE_SECTION_HEADING
        )
        repeat_phrase = AGENT_STATUS_REPEAT_PHRASES.get(
            rel, AGENT_STATUS_ROLE_REPEAT_PHRASE
        )
        section = extract_h2_section(text, section_heading)
        if section is None:
            if rel != "docs/projects.md":
                errors.append(f"{rel}: missing heading line `## {section_heading}`")
        elif repeat_phrase not in section:
            errors.append(
                f"{rel}: missing 15-minute repeat rule `{repeat_phrase}` in `## {section_heading}`"
            )
        if rel == "docs/projects.md":
            if not AGENT_STATUS_HEADING_RE.search(text):
                errors.append(f"{rel}: missing heading line `## Agent status`")
            gate_lines = [
                line
                for line in text.splitlines()
                if line.startswith(AGENT_STATUS_GATE_PREFIX)
            ]
            if not gate_lines:
                errors.append(
                    f"{rel}: missing gate line `{AGENT_STATUS_GATE_PREFIX} yes` or `no`"
                )
            for line in gate_lines:
                if not AGENT_STATUS_GATE_RE.match(line):
                    errors.append(
                        f"{rel}: gate line must end in `yes` or `no`, found `{line}`"
                    )
        elif AGENT_STATUS_POINTER not in text:
            errors.append(f"{rel}: missing pointer text {AGENT_STATUS_POINTER}")
    if errors:
        raise CheckFailure("; ".join(errors))


CHECKS = [
    ("agents_budget", check_agents_budget),
    ("refs", check_refs),
    ("docs_map", check_docs_map),
    ("agent_files", check_agent_files),
    ("hygiene", check_hygiene),
    ("memory_format", check_memory),
    ("retired_projects_references", check_retired_projects_references),
    ("warefac_cli_workflow", check_warefac_cli_workflow),
    ("plans_leftovers", check_plans_leftovers),
    ("openbot_temp_leftovers", check_openbot_temp_leftovers),
]


def emit(line: str) -> None:
    """Print a line, escaping characters the output encoding cannot hold."""
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    print(line.encode(encoding, "backslashreplace").decode(encoding))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the workspace's mechanical checks."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="repository root (default: the parent of the checks/ directory)",
    )
    parser.add_argument(
        "--checkout",
        type=Path,
        default=None,
        help="real checkout for the machine checks (default: the root)",
    )
    args = parser.parse_args(argv)
    root = (
        args.root.resolve()
        if args.root is not None
        else Path(__file__).resolve().parent.parent
    )
    checkout = root if args.checkout is None else args.checkout.resolve()
    failures = 0
    for name, check in CHECKS:
        try:
            if check is check_hygiene:
                note = check(root, checkout)
            elif check is check_plans_leftovers:
                note = check(checkout)
            else:
                note = check(root)
        except CheckFailure as exc:
            failures += 1
            reason = str(exc).replace("\n", " ")
            emit(f"FAIL {name}: {reason}")
        except Exception as exc:  # keep one line per check even on a bug
            failures += 1
            reason = str(exc).replace("\n", " ")
            emit(f"FAIL {name}: internal error: {exc.__class__.__name__}: {reason}")
        else:
            suffix = f": {note}" if note else ""
            emit(f"PASS {name}{suffix}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
