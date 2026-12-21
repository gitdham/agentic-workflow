#!/usr/bin/env python3
"""Enforce the workspace's mechanical rules with one command.

Run ``python checks/run.py`` from anywhere in the repository; the root is
derived from this file. ``--root`` points the checks at another checkout or a
fixture. Each check prints PASS or FAIL; any failure exits 1 and its reason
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
CARD_RE = re.compile(r"^### (\S+) / (\S+)   \[(active|parked)\]$")
UPDATED_RE = re.compile(r"^Updated: (\d{4}-\d{2}-\d{2})$")
CARD_TEMPLATE = (
    "## <product>\n"
    "Product: <one line>\n"
    "\n"
    "### <product> / <kebab-project>   [active|parked]\n"
    "Goal: <user's words, verbatim>\n"
    "Why: <1 line>\n"
    "Done when: <1 checkable line>\n"
    "Now: <status> · Needs you: <nothing | one question>\n"
    "Updated: <YYYY-MM-DD>"
)
PROJECT_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
INLINE_RE = re.compile(r"`([^`\n]+)`")
HEADING_REF_RE = re.compile(
    r"`(#{2,3} [^`\n]+)`\s+in\s+(?:the\s+workspace\s+)?`([^`\n]+)`"
)
FENCE_RE = re.compile(r"^\s*```")
LEFTOVER_DAYS = 7
ACTIVE_LIMIT = 3

BUNDLED_AGENTS = frozenset({"scout", "sonic", "worker", "reviewer", "designer"})
REQUIRED_IGNORES = ("/plans/", "/PROJECTS.md", "/LOCAL.md", "/.omp/mcp.json")
AGENT_FILES = ("AGENTS.md", "README.md", ".omp/RULES.md", ".memory/MEMORY.md")
# workspace-setup is the one product whose home is this root repository.
ROOT_PRODUCTS = frozenset({"workspace-setup"})

# Tokens that are correct by design but may be absent at the workspace root.
# Add here only an optional or product-relative path, with its justification.
REF_ALLOWLIST = {
    "PROJECTS.md": "optional Git-ignored project queue; absent in a fresh clone",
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


def active_card_claims(root: Path) -> set:
    """Names claimed by active cards in PROJECTS.md; an absent file claims nothing."""
    path = root / "PROJECTS.md"
    if not path.is_file():
        return set()
    try:
        text = read_text(path)
    except OSError:
        return set()
    claims = set()
    for line in text.splitlines():
        match = CARD_RE.match(line)
        if match is None or match.group(3) != "active":
            continue
        product, project = match.group(1), match.group(2)
        claims.add(project)
        claims.add(f"{product}-{project}")
    return claims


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


def check_cards(root: Path, today: datetime.date | None = None):
    path = root / "PROJECTS.md"
    if not path.is_file():
        return "absent"
    today_date = today if today is not None else datetime.date.today()

    text = read_text(path)
    lines = text.split("\n")
    while lines and lines[-1] == "":
        lines.pop()
    if not lines or lines[0] != "# Projects":
        raise CheckFailure("PROJECTS.md:1: first line must be exactly `# Projects`")

    errors = []
    sections = []
    seen_products = set()
    section = None
    card = None
    card_keys = set()
    active = 0

    def finish_card():
        nonlocal card
        if card is None:
            return
        body = card["body"]
        where = (
            f"PROJECTS.md:{card['line']}: card "
            f"`{card['product']} / {card['project']}`"
        )
        expected = ["Goal: ", "Why: ", "Done when: ", "Now: ", "Updated: "]
        if len(body) != len(expected):
            labels = ", ".join(f"`{prefix.strip()}`" for prefix in expected)
            errors.append(
                f"{where} must have exactly five non-empty body lines ({labels}); "
                f"found {len(body)}"
            )
        updated_lines = [
            (index, lineno, line)
            for index, (lineno, line) in enumerate(body)
            if line.startswith("Updated:")
        ]
        slot = next((item for item in updated_lines if item[0] == 4), None)
        misplaced = [item for item in updated_lines if item[0] != 4]
        for index in range(min(len(body), 4)):
            lineno, line = body[index]
            if line.startswith("Updated:"):
                continue
            if not line.startswith(expected[index]):
                errors.append(
                    f"PROJECTS.md:{lineno}: line must start with "
                    f"`{expected[index]}` (card `{card['product']} / {card['project']}`)"
                )
        if len(body) >= 4 and body[3][1].startswith("Now: "):
            now = body[3][1][len("Now: ") :]
            marker = " · Needs you: "
            lineno = body[3][0]
            if now.count(marker) != 1:
                errors.append(
                    f"PROJECTS.md:{lineno}: the Now line must contain exactly one "
                    f"`{marker}` separator"
                )
            else:
                needs = now.split(marker, 1)[1].strip()
                if not needs:
                    errors.append(
                        f"PROJECTS.md:{lineno}: `Needs you` must be `nothing` or "
                        "one short instruction or question"
                    )
                elif needs != "nothing":
                    if card["status"] == "parked":
                        errors.append(
                            f"PROJECTS.md:{lineno}: `Needs you` on a parked card "
                            "must be `nothing`"
                        )
                    elif needs.count("?") > 1:
                        errors.append(
                            f"PROJECTS.md:{lineno}: `Needs you` must contain at most "
                            "one `?` (one question)"
                        )
                    elif " · " in needs:
                        errors.append(
                            f"PROJECTS.md:{lineno}: `Needs you` must not contain "
                            "another ` · ` separator"
                        )
        card_label = f"`{card['product']} / {card['project']}`"
        example = f"`Updated: {today_date.isoformat()}`"
        if not updated_lines:
            errors.append(
                f"{where} must have one `Updated: YYYY-MM-DD` line directly "
                f"after its `Now:` line; add {example}"
            )
        elif slot is None:
            for _, lineno, _ in misplaced:
                errors.append(
                    f"PROJECTS.md:{lineno}: card {card_label}: the "
                    "`Updated: YYYY-MM-DD` line must come directly after "
                    f"`Now:`, not elsewhere in the card; move it to directly "
                    f"after `Now:` as {example}"
                )
            if len(misplaced) > 1:
                lineno = misplaced[1][1]
                errors.append(
                    f"PROJECTS.md:{lineno}: card {card_label}: `Updated` "
                    "appears more than once; keep exactly one "
                    f"`Updated: YYYY-MM-DD` line directly after `Now:`, for "
                    f"example {example}"
                )
        else:
            if len(updated_lines) > 1:
                lineno = misplaced[0][1]
                errors.append(
                    f"PROJECTS.md:{lineno}: card {card_label}: `Updated` "
                    "appears more than once; keep exactly one "
                    f"`Updated: YYYY-MM-DD` line directly after `Now:`, for "
                    f"example {example}"
                )
            lineno, line = slot[1], slot[2]
            match = UPDATED_RE.fullmatch(line)
            updated_date = None
            if match is not None:
                try:
                    updated_date = datetime.date.fromisoformat(match.group(1))
                except ValueError:
                    updated_date = None
            if updated_date is None:
                errors.append(
                    f"PROJECTS.md:{lineno}: card {card_label}: `Updated` must "
                    "be a real ISO date as `Updated: YYYY-MM-DD`, for example "
                    f"{example}"
                )
            elif updated_date > today_date:
                errors.append(
                    f"PROJECTS.md:{lineno}: card {card_label}: `Updated` date "
                    f"`{updated_date.isoformat()}` is later than today "
                    f"(`{today_date.isoformat()}`); set {example} or an "
                    "earlier date"
                )
        card = None

    for lineno, line in enumerate(lines, 1):
        if line.startswith("## "):
            finish_card()
            product = line[3:].strip()
            section = {
                "product": product,
                "line": lineno,
                "product_lines": [],
                "card_started": False,
            }
            sections.append(section)
            if not product:
                errors.append(
                    f"PROJECTS.md:{lineno}: product heading is empty; write "
                    "`## <product>`"
                )
            elif product in seen_products:
                errors.append(
                    f"PROJECTS.md:{lineno}: duplicate product heading "
                    f"`## {product}`; keep one heading per product"
                )
            else:
                seen_products.add(product)
                if not (product in ROOT_PRODUCTS or (root / "products" / product).is_dir()):
                    errors.append(
                        f"PROJECTS.md:{lineno}: product `{product}` has no "
                        f"directory; create `products/{product}/`"
                    )
            continue

        if line.startswith("### "):
            finish_card()
            if section is None:
                errors.append(
                    f"PROJECTS.md:{lineno}: card before any product heading; add "
                    "a `## <product>` heading first"
                )
                continue
            section["card_started"] = True
            match = CARD_RE.match(line)
            if not match:
                errors.append(
                    f"PROJECTS.md:{lineno}: card header must be exactly "
                    "`### <product> / <project>   [active|parked]`"
                )
                continue
            product, project, status = match.groups()
            if product != section["product"]:
                errors.append(
                    f"PROJECTS.md:{lineno}: card product `{product}` must equal "
                    f"its heading `## {section['product']}`"
                )
            if not PROJECT_RE.match(project):
                errors.append(
                    f"PROJECTS.md:{lineno}: project `{project}` must be kebab-case "
                    "(`^[a-z0-9]+(-[a-z0-9]+)*$`)"
                )
            key = (section["product"], project)
            if key in card_keys:
                errors.append(
                    f"PROJECTS.md:{lineno}: duplicate card "
                    f"`{section['product']} / {project}` within the product"
                )
            card_keys.add(key)
            if status == "active":
                active += 1
            card = {
                "line": lineno,
                "product": section["product"],
                "project": project,
                "status": status,
                "body": [],
            }
            continue

        if card is not None:
            if not line.strip():
                continue
            if line.startswith("Product: "):
                errors.append(
                    f"PROJECTS.md:{lineno}: `Product:` must come before the first "
                    "card of a product"
                )
                continue
            card["body"].append((lineno, line.strip()))
            continue

        if section is not None:
            if not line.strip():
                continue
            if line.startswith("Product: "):
                if section["card_started"]:
                    errors.append(
                        f"PROJECTS.md:{lineno}: `Product:` must come before the "
                        "first card of a product"
                    )
                else:
                    content = line[len("Product: ") :].strip()
                    if not content:
                        errors.append(
                            f"PROJECTS.md:{lineno}: `Product:` line is empty; "
                            "describe the product"
                        )
                    section["product_lines"].append(lineno)
            else:
                errors.append(
                    f"PROJECTS.md:{lineno}: only one `Product: ` line may appear "
                    "between a product heading and its first card"
                )
            continue

        if line.strip() and not (lineno == 1 and line == "# Projects"):
            errors.append(
                f"PROJECTS.md:{lineno}: content before the first `## <product>` "
                "heading; put project cards under a product"
            )

    finish_card()

    for current in sections:
        if len(current["product_lines"]) != 1:
            errors.append(
                f"PROJECTS.md:{current['line']}: product heading "
                f"`## {current['product']}` must be followed by exactly one "
                f"`Product: ` line before any card; found "
                f"{len(current['product_lines'])}"
            )
    if not sections:
        errors.append(
            "PROJECTS.md: no product sections; add a `## <product>` heading and "
            "its `Product:` line"
        )
    if active > ACTIVE_LIMIT:
        errors.append(
            f"PROJECTS.md has {active} active cards; at most {ACTIVE_LIMIT} "
            "may be active. Ask the user which active project to park; never "
            "park one yourself."
        )
    if errors:
        raise CheckFailure(
            "; ".join(errors) + "\n\nCard format:\n" + CARD_TEMPLATE
        )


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
    claims = active_card_claims(root)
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
        if entry.name in claims:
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
            server_dirs = sorted(e for e in scan if e.is_dir(follow_symlinks=False))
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


def check_hygiene(root: Path):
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
            ".gitignore is missing; add /plans/, /PROJECTS.md, /LOCAL.md, and "
            "/.omp/mcp.json"
        )
    ignore_lines = {
        line.strip() for line in read_text(ignore_path).splitlines() if line.strip()
    }
    for entry in REQUIRED_IGNORES:
        if entry not in ignore_lines:
            errors.append(f".gitignore is missing `{entry}`; add it")
    for path in sorted(tracked):
        if path in ("PROJECTS.md", "LOCAL.md", ".omp/mcp.json") or (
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

    for dirpath, dirnames, _ in os.walk(root):
        relative = os.path.relpath(dirpath, root)
        depth = 0 if relative == "." else len(Path(relative).parts)
        dirnames[:] = [name for name in dirnames if name != ".git"]
        if depth >= 3:
            dirnames[:] = []
        if depth == 0:
            continue
        if (Path(dirpath) / ".git").exists():
            nested = Path(relative).as_posix()
            try:
                proc = subprocess.run(
                    [
                        "git",
                        "-C",
                        str(root),
                        "check-ignore",
                        "-q",
                        "--",
                        nested,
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
        if (root / name).exists():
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


CHECKS = [
    ("cards", check_cards),
    ("agents_budget", check_agents_budget),
    ("refs", check_refs),
    ("docs_map", check_docs_map),
    ("agent_files", check_agent_files),
    ("hygiene", check_hygiene),
    ("memory_format", check_memory),
    ("plans_leftovers", check_plans_leftovers),
    ("openbot_temp_leftovers", check_openbot_temp_leftovers),
]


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
    args = parser.parse_args(argv)
    root = (
        args.root.resolve()
        if args.root is not None
        else Path(__file__).resolve().parent.parent
    )
    failures = 0
    for name, check in CHECKS:
        try:
            note = check(root)
        except CheckFailure as exc:
            failures += 1
            reason = str(exc).replace("\n", " ")
            print(f"FAIL {name}: {reason}")
        except Exception as exc:  # keep one line per check even on a bug
            failures += 1
            reason = str(exc).replace("\n", " ")
            print(f"FAIL {name}: internal error: {exc.__class__.__name__}: {reason}")
        else:
            suffix = f": {note}" if note else ""
            print(f"PASS {name}{suffix}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
