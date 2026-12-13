#!/usr/bin/env python3
"""omp session-storage hygiene: read-only size report, a dry-run-first omp gc wrapper,
and a dry-run-first 90-day monthly zip archive with restore.

This tool never opens session, blob, transcript, database or credential file contents
for display or analysis. `archive --apply` streams them only to find blob references
and to copy them verbatim into a verified zip; `restore` copies them back. It only
stats paths for `report`, dry runs and maintenance, and delegates `maintain` to
`omp gc` (omp 19.5.0+).

Subcommands
  report    sizes/counts by kind and age bucket; read-only
  maintain  runs a preview, then (only with --apply) the same phase set with --apply
  archive   zip sessions whose whole tree is older than --min-days into monthly
            archives outside the agent dir; dry run unless --apply
  restore   put one archived session (and its missing blobs) back; dry run unless --apply
  monthly   one monthly run: blob-sweep preview/apply, then the 90-day archive;
            dry run unless --apply

Safety
  * `archive` and `restore` default to a dry run.
  * `monthly` defaults to a dry run. It runs the blob phase and the archive flow
    only: never compress, strip, stale or an archive gc phase, and it never
    deletes an archive. When a session .jsonl changed within the quiet window,
    it skips the blob sweep and still runs the archive step.
  * `archive` never deletes a session until its zip passed testzip and an
    entry/size comparison against the sources, and it never deletes blobs.
  * `restore` refuses to overwrite any existing file.
  * No command deletes an archive.
  * `maintain` defaults to a dry run and prints the exact apply command.
  * `maintain --apply` requires a successful preview in the same invocation and
    refuses when a session .jsonl changed within --quiet-minutes (default 15)
    unless --allow-active is given.
  * `strip` and `stale` phases are always refused.
  * No credential file is read, written or passed to omp.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone

DEFAULT_AGENT_DIR = os.path.join(os.path.expanduser("~"), ".omp", "agent")
DEFAULT_ARCHIVE_ROOT = os.path.join(os.path.expanduser("~"), "omp-session-archive")
MIN_MIN_DAYS = 30
ARCHIVE_INDEX_NAME = "index.jsonl"
BLOB_ENTRY_PREFIX = "__blobs__/"
BLOB_REF_RE = re.compile(rb"blob:sha256:([0-9a-f]{64})")
BLOB_ENTRY_RE = re.compile(r"^__blobs__/([0-9a-f]{64})(\.[0-9A-Za-z][0-9A-Za-z._-]{0,16})?$")
SESSION_ID_RE = re.compile(
    r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$"
)
ZIP_MTIME_EXTRA_ID = 0x6F6D
ZIP_CHUNK = 1024 * 1024

# Tests (or callers embedding this module) set LEASE_CHECKER to a callable
# session_id -> True (held) / False (not held) / None (check failed) so no omp
# binary is needed. When it is None, omp session lease is used.
LEASE_CHECKER = None
AGE_BUCKETS = (
    ("<=24h", 24 * 60 * 60),
    ("<=7d", 7 * 24 * 60 * 60),
    ("<=30d", 30 * 24 * 60 * 60),
    (">30d", None),
)
PHASE_FLAGS = {
    "blobs": "--blobs",
    "archive": "--archive",
    "wal": "--wal",
    "compress": "--compress",
}
FORBIDDEN_PHASES = ("strip", "stale")
SUMMARY_KEYS = {
    "blobs": ("referenced", "candidates", "wouldDelete", "deleted", "bytes"),
    "archive": (
        "scanned",
        "skippedActive",
        "keptNewestGlobal",
        "keptNewestPerCwd",
        "wouldArchive",
        "archived",
        "historyRowsDeleted",
        "statsRowsDeleted",
        "wouldDeleteTemps",
        "deletedTemps",
        "tempBytes",
    ),
    "wal": ("walBytes", "wouldCheckpoint", "checkpointed", "busy", "log", "checkpointedFrames"),
    "compress": (
        "supported",
        "method",
        "scanned",
        "skippedLive",
        "sessions",
        "wouldCompress",
        "compressed",
        "bytes",
        "allocatedBefore",
        "allocatedAfter",
        "leftoverScratchDirs",
    ),
}
SENSITIVE_PREFIXES = ("auth", "token", "credential", "cookie", "secret")

_GET_COMPRESSED_FILE_SIZE = None
if os.name == "nt":
    try:
        from ctypes import wintypes

        _KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)
        _GET_COMPRESSED_FILE_SIZE = _KERNEL32.GetCompressedFileSizeW
        _GET_COMPRESSED_FILE_SIZE.argtypes = [
            wintypes.LPCWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ]
        _GET_COMPRESSED_FILE_SIZE.restype = wintypes.DWORD
    except (AttributeError, OSError):
        _GET_COMPRESSED_FILE_SIZE = None


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def tilde(path: str) -> str:
    home = os.path.expanduser("~")
    p = os.path.abspath(path)
    if os.path.normcase(p).startswith(os.path.normcase(home) + os.sep):
        return "~" + p[len(home):]
    return p


def human_bytes(n: int) -> str:
    value = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.2f} {unit}"
        value /= 1024
    return f"{int(n)} B"


def allocated_bytes(path: str, st: os.stat_result) -> int:
    """On-disk allocation for one file. Metadata only; never reads content."""
    if _GET_COMPRESSED_FILE_SIZE is not None:
        high = ctypes.c_ulong(0)
        low = _GET_COMPRESSED_FILE_SIZE(os.fspath(path), ctypes.byref(high))
        if low != 0xFFFFFFFF or ctypes.get_last_error() == 0:
            return (int(high.value) << 32) | int(low)
    blocks = getattr(st, "st_blocks", None)
    if blocks is not None:
        return int(blocks) * 512
    return int(st.st_size)


def walk_files(root: str):
    """Yield (path, stat) for regular files under root, without following links."""
    if not os.path.isdir(root):
        return
    stack = [root]
    while stack:
        directory = stack.pop()
        try:
            entries = list(os.scandir(directory))
        except OSError:
            continue
        for entry in entries:
            try:
                st = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if entry.is_dir(follow_symlinks=False):
                stack.append(entry.path)
            elif entry.is_file(follow_symlinks=False):
                yield entry.path, st


@dataclass
class KindStats:
    name: str
    files: int = 0
    logical: int = 0
    allocated: int = 0
    buckets: dict = field(
        default_factory=lambda: {label: [0, 0, 0] for label, _ in AGE_BUCKETS}
    )

    def add(self, st: os.stat_result, allocated: int, now: float) -> None:
        self.files += 1
        self.logical += int(st.st_size)
        self.allocated += allocated
        age = max(0.0, now - float(st.st_mtime))
        for label, limit in AGE_BUCKETS:
            if limit is None or age <= limit:
                bucket = self.buckets[label]
                bucket[0] += 1
                bucket[1] += int(st.st_size)
                bucket[2] += allocated
                return

    def as_dict(self) -> dict:
        return {
            "files": self.files,
            "logical": self.logical,
            "allocated": self.allocated,
            "age_buckets": {
                label: {"files": v[0], "logical": v[1], "allocated": v[2]}
                for label, v in self.buckets.items()
            },
        }


def collect_report(agent_dir: str) -> dict:
    now = time.time()
    kinds = {
        name: KindStats(name)
        for name in ("main_jsonl", "child_jsonl", "other_sessions", "blobs", "archive")
    }

    sessions_root = os.path.join(agent_dir, "sessions")
    for path, st in walk_files(sessions_root):
        rel = os.path.relpath(path, sessions_root)
        parts = rel.split(os.sep)
        lower = parts[-1].lower()
        if len(parts) == 2 and lower.endswith(".jsonl"):
            kind = "main_jsonl"
        elif len(parts) >= 3 and lower.endswith(".jsonl") and lower != "changes.jsonl":
            kind = "child_jsonl"
        else:
            kind = "other_sessions"
        kinds[kind].add(st, allocated_bytes(path, st), now)

    for path, st in walk_files(os.path.join(agent_dir, "blobs")):
        kinds["blobs"].add(st, allocated_bytes(path, st), now)

    for path, st in walk_files(os.path.join(agent_dir, "archive")):
        kinds["archive"].add(st, allocated_bytes(path, st), now)

    total = KindStats("total")
    for stats in kinds.values():
        total.files += stats.files
        total.logical += stats.logical
        total.allocated += stats.allocated
        for label in total.buckets:
            for index in range(3):
                total.buckets[label][index] += stats.buckets[label][index]

    return {
        "agent_dir": os.path.abspath(agent_dir),
        "generated": now_iso(),
        "kinds": {name: stats.as_dict() for name, stats in kinds.items()},
        "total": total.as_dict(),
    }


def print_report(report: dict) -> None:
    print(f"agent dir: {tilde(report['agent_dir'])}")
    print(f"generated: {report['generated']}")
    print()
    header = (
        f"{'kind':<16}{'files':>8}{'logical':>14}{'on disk':>14}"
        f"{'<=24h':>8}{'<=7d':>8}{'<=30d':>8}{'>30d':>8}"
    )
    print(header)
    print("-" * len(header))
    for name, stats in report["kinds"].items():
        buckets = stats["age_buckets"]
        print(
            f"{name:<16}{stats['files']:>8}{stats['logical']:>14}{stats['allocated']:>14}"
            f"{buckets['<=24h']['files']:>8}{buckets['<=7d']['files']:>8}"
            f"{buckets['<=30d']['files']:>8}{buckets['>30d']['files']:>8}"
        )
    total = report["total"]
    print("-" * len(header))
    buckets = total["age_buckets"]
    print(
        f"{'total':<16}{total['files']:>8}{total['logical']:>14}{total['allocated']:>14}"
        f"{buckets['<=24h']['files']:>8}{buckets['<=7d']['files']:>8}"
        f"{buckets['<=30d']['files']:>8}{buckets['>30d']['files']:>8}"
    )
    print()
    print(
        f"total: {total['files']} files, logical {human_bytes(total['logical'])}, "
        f"on disk {human_bytes(total['allocated'])}"
    )
    if total["allocated"] < total["logical"]:
        saved = total["logical"] - total["allocated"]
        pct = 100.0 * saved / total["logical"] if total["logical"] else 0.0
        print(f"transparent compression saved {human_bytes(saved)} ({pct:.1f}%)")
    print("read-only report: file contents were never opened")


def find_omp(explicit: str | None) -> str | None:
    if explicit:
        return explicit
    env = os.environ.get("OMP_BIN")
    if env:
        return env
    found = shutil.which("omp")
    if found:
        return found
    local = os.environ.get("LOCALAPPDATA")
    if local:
        for name in ("omp.exe", "omp"):
            candidate = os.path.join(local, "omp", name)
            if os.path.isfile(candidate):
                return candidate
    return None


def default_log_path() -> str:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
        return os.path.join(base, "omp-hygiene", "gc-maintain.log")
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(base, "omp-hygiene", "gc-maintain.log")


def default_archive_log_path() -> str:
    return os.path.join(os.path.dirname(default_log_path()), "archive.log")


def default_monthly_log_path() -> str:
    return os.path.join(os.path.dirname(default_log_path()), "monthly.log")


def sensitive_name(path: str) -> bool:
    name = os.path.basename(path).lower()
    return (
        name.startswith("agent.db")
        or name.endswith(".key")
        or name.startswith(SENSITIVE_PREFIXES)
    )


def parse_phases(raw: str) -> list[str]:
    selected: list[str] = []
    for part in raw.split(","):
        phase = part.strip().lower()
        if not phase:
            continue
        if phase in FORBIDDEN_PHASES:
            raise ValueError(
                f"phase '{phase}' is never allowed: it is irreversible or prunes state; "
                "run it manually after reviewing `omp gc --help`"
            )
        if phase not in PHASE_FLAGS:
            raise ValueError(
                f"unknown phase '{phase}'; choose from {','.join(PHASE_FLAGS)} "
                f"(refused: {','.join(FORBIDDEN_PHASES)})"
            )
        if phase not in selected:
            selected.append(phase)
    if not selected:
        raise ValueError("no phases selected")
    return selected


def build_command(
    omp: str,
    agent_dir: str,
    phases: list[str],
    archive_after_days: int,
    compress_after_days: int,
    apply: bool,
) -> list[str]:
    cmd = [omp, "gc", "--agent-dir", agent_dir]
    for phase in phases:
        cmd.append(PHASE_FLAGS[phase])
    if "archive" in phases:
        cmd.extend(["--cold-archive-after-days", str(archive_after_days)])
    if "compress" in phases:
        cmd.extend(["--compress-after-days", str(compress_after_days)])
    cmd.append("--json")
    if apply:
        cmd.append("--apply")
    return cmd


def render_command(cmd: list[str]) -> str:
    if os.name == "nt":
        return subprocess.list2cmdline(cmd)
    import shlex

    return shlex.join(cmd)


def run_gc(cmd: list[str]) -> tuple[subprocess.CompletedProcess | None, str | None]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=900,
            check=False,
        )
        return proc, None
    except subprocess.TimeoutExpired:
        return None, "omp gc timed out after 900 seconds"
    except OSError as exc:
        return None, f"cannot run {cmd[0]}: {exc}"


def parse_json_output(proc: subprocess.CompletedProcess) -> dict | None:
    text = (proc.stdout or "").strip()
    if not text:
        return None
    try:
        value = json.loads(text)
        return value if isinstance(value, dict) else None
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            try:
                value = json.loads(text[start : end + 1])
                return value if isinstance(value, dict) else None
            except json.JSONDecodeError:
                return None
    return None


def extract_summary(data: dict) -> dict:
    summary = {}
    for phase, keys in SUMMARY_KEYS.items():
        obj = data.get(phase)
        if not isinstance(obj, dict):
            continue
        entry = {key: obj[key] for key in keys if key in obj}
        databases = obj.get("databases")
        if isinstance(databases, list):
            entry["databases"] = len(databases)
        errors = obj.get("errors")
        if isinstance(errors, list) and errors:
            entry["errors"] = len(errors)
            entry["error_sample"] = [str(item)[:300] for item in errors[:3]]
        summary[phase] = entry
    return summary


def print_summary(summary: dict, phases: list[str]) -> None:
    for phase in phases:
        entry = summary.get(phase)
        if not entry:
            continue
        parts = []
        for key, value in entry.items():
            if key == "error_sample":
                continue
            parts.append(f"{key}={json.dumps(value)}")
        print(f"{phase}: " + " ".join(parts))
        if phase == "compress":
            before = entry.get("allocatedBefore")
            after = entry.get("allocatedAfter")
            if isinstance(before, int) and before > 0 and isinstance(after, int) and after > 0:
                ratio = after / before
                print(
                    f"  allocated ratio {ratio:.4f} "
                    f"({100.0 * (1.0 - ratio):.1f}% smaller, {before} -> {after} bytes)"
                )


def iter_strings(value):
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
        elif isinstance(item, str):
            yield item


def looks_absolute(path: str) -> bool:
    if len(path) >= 3 and path[0].isalpha() and path[1] == ":" and path[2] in "\\/":
        return True
    if path.startswith("\\\\"):
        return True
    if os.name != "nt" and path.startswith("/"):
        return True
    return False


def paths_outside(data: dict, agent_dir: str) -> list[str]:
    root = os.path.normcase(os.path.abspath(agent_dir))
    outside = []
    for text in iter_strings(data):
        if not looks_absolute(text):
            continue
        candidate = os.path.normcase(os.path.abspath(text))
        try:
            common = os.path.commonpath([root, candidate])
        except ValueError:
            outside.append(text)
            continue
        if common != root:
            outside.append(text)
    return outside


def recent_jsonl(sessions_root: str, minutes: int) -> list[dict]:
    cutoff = time.time() - minutes * 60
    hits = []
    for path, st in walk_files(sessions_root):
        if path.lower().endswith(".jsonl") and float(st.st_mtime) >= cutoff:
            hits.append({"path": path, "mtime": now_iso_from_epoch(st.st_mtime)})
    hits.sort(key=lambda item: item["mtime"], reverse=True)
    return hits


def now_iso_from_epoch(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def append_log(log_path: str, record: dict) -> None:
    parent = os.path.dirname(os.path.abspath(log_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")


def finish(log_path: str, record: dict, code: int) -> int:
    try:
        append_log(log_path, record)
    except OSError as exc:
        print(f"error: cannot write log {tilde(log_path)}: {exc}", file=sys.stderr)
        if code == 0:
            return 1
    return code


# ---------------------------------------------------------------------------
# archive / restore


@dataclass
class Session:
    """One main session .jsonl plus its artifact folder under sessions/<slug>/."""

    slug: str
    stem: str
    session_id: str
    main_path: str
    files: list  # (abs path, size, mtime_ns, rel path from sessions root)
    newest_ns: int
    byte_count: int

    @property
    def artifact_dir(self) -> str:
        return os.path.join(os.path.dirname(self.main_path), self.stem)


def session_id_from_stem(stem: str) -> str:
    match = SESSION_ID_RE.search(stem)
    return match.group(1) if match else stem


def short_id(session_id: str) -> str:
    return session_id[:6] + "\u2026" if len(session_id) > 6 else session_id


def discover_sessions(agent_dir: str) -> list[Session]:
    """Find sessions by their main .jsonl only; never open a session file."""
    sessions_root = os.path.join(agent_dir, "sessions")
    found: list[Session] = []
    if not os.path.isdir(sessions_root):
        return found
    try:
        slug_entries = sorted(os.scandir(sessions_root), key=lambda entry: entry.name)
    except OSError:
        return found
    for slug_entry in slug_entries:
        if not slug_entry.is_dir(follow_symlinks=False):
            continue
        try:
            entries = sorted(os.scandir(slug_entry.path), key=lambda entry: entry.name)
        except OSError:
            continue
        for entry in entries:
            if not entry.is_file(follow_symlinks=False):
                continue
            if not entry.name.lower().endswith(".jsonl"):
                continue
            stem = entry.name[: -len(".jsonl")]
            try:
                st = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            files = [
                (
                    entry.path,
                    int(st.st_size),
                    int(st.st_mtime_ns),
                    os.path.relpath(entry.path, sessions_root),
                )
            ]
            artifact = os.path.join(slug_entry.path, stem)
            if os.path.isdir(artifact):
                for path, st2 in walk_files(artifact):
                    files.append(
                        (
                            path,
                            int(st2.st_size),
                            int(st2.st_mtime_ns),
                            os.path.relpath(path, sessions_root),
                        )
                    )
            found.append(
                Session(
                    slug=slug_entry.name,
                    stem=stem,
                    session_id=session_id_from_stem(stem),
                    main_path=entry.path,
                    files=files,
                    newest_ns=max(item[2] for item in files),
                    byte_count=sum(item[1] for item in files),
                )
            )
    found.sort(key=lambda session: (session.newest_ns, session.slug, session.stem))
    return found


def month_key(mtime_ns: int) -> str:
    return datetime.fromtimestamp(mtime_ns / 1e9, timezone.utc).strftime("%Y-%m")


def iso_from_ns(mtime_ns: int) -> str:
    return now_iso_from_epoch(mtime_ns / 1e9)


def iter_blob_refs_from_stream(stream, seen: set) -> None:
    """Stream bytes and collect blob hashes; the text is never kept or printed."""
    overlap = b""
    while True:
        chunk = stream.read(ZIP_CHUNK)
        if not chunk:
            return
        data = overlap + chunk
        for match in BLOB_REF_RE.finditer(data):
            seen.add(match.group(1).decode("ascii"))
        overlap = data[-96:]


def blob_refs_in_files(paths) -> set:
    seen: set = set()
    for path in paths:
        if not path.lower().endswith(".jsonl"):
            continue
        try:
            with open(path, "rb") as handle:
                iter_blob_refs_from_stream(handle, seen)
        except OSError:
            continue
    return seen


def blob_refs_in_zip(zf: zipfile.ZipFile, infos) -> set:
    seen: set = set()
    for info in infos:
        if not info.filename.lower().endswith(".jsonl"):
            continue
        try:
            with zf.open(info, "r") as handle:
                iter_blob_refs_from_stream(handle, seen)
        except (OSError, zipfile.BadZipFile, RuntimeError):
            continue
    return seen


def build_blob_inventory(blob_dir: str) -> dict:
    """Map sha256 -> existing paths (bare file and any <hash>.<ext> sidecars)."""
    inventory: dict = {}
    if not os.path.isdir(blob_dir):
        return inventory
    try:
        entries = list(os.scandir(blob_dir))
    except OSError:
        return inventory
    for entry in entries:
        if not entry.is_file(follow_symlinks=False):
            continue
        name = entry.name
        if len(name) < 64 or (len(name) > 64 and name[64] != "."):
            continue
        digest = name[:64]
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            continue
        inventory.setdefault(digest, []).append(entry.path)
    for paths in inventory.values():
        paths.sort(key=lambda p: (len(os.path.basename(p)), p))
    return inventory


def next_archive_path(archive_root: str, month: str) -> str:
    """First free monthly archive name: sessions-YYYY-MM.zip, then -2, -3, ..."""
    candidate = os.path.join(archive_root, f"sessions-{month}.zip")
    if not os.path.exists(candidate):
        return candidate
    suffix = 2
    while True:
        candidate = os.path.join(archive_root, f"sessions-{month}-{suffix}.zip")
        if not os.path.exists(candidate):
            return candidate
        suffix += 1


def _zip_mtime_extra(mtime_ns: int) -> bytes:
    data = struct.pack("<Q", int(mtime_ns))
    return struct.pack("<HH", ZIP_MTIME_EXTRA_ID, len(data)) + data


def _zip_mtime_from_info(info: zipfile.ZipInfo) -> int | None:
    extra = info.extra or b""
    offset = 0
    while offset + 4 <= len(extra):
        tag, length = struct.unpack_from("<HH", extra, offset)
        offset += 4
        if offset + length > len(extra):
            break
        if tag == ZIP_MTIME_EXTRA_ID and length == 8:
            return int(struct.unpack_from("<Q", extra, offset)[0])
        offset += length
    try:
        return int(datetime(*info.date_time, tzinfo=timezone.utc).timestamp() * 1e9)
    except (TypeError, ValueError, OverflowError):
        return None


def _zip_date_time(mtime_ns: int) -> tuple:
    value = datetime.fromtimestamp(mtime_ns / 1e9, timezone.utc)
    if value.year < 1980:
        value = datetime(1980, 1, 1, tzinfo=timezone.utc)
    return (value.year, value.month, value.day, value.hour, value.minute, value.second)


def write_verified_zip(path: str, entries: dict) -> None:
    """Write entries = {zip name: (source path, size, mtime_ns)} to a verified zip.

    The zip is written under a temporary name, checked with testzip plus an exact
    entry-name and entry-size comparison against the sources, and only then moved
    into place. On any failure the temporary file is removed and `path` is untouched.
    """
    if os.path.exists(path):
        raise FileExistsError(f"archive already exists: {path}")
    tmp = f"{path}.tmp-{os.getpid()}-{time.time_ns()}"
    try:
        with zipfile.ZipFile(
            tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as zf:
            for name in sorted(entries):
                source, size, mtime_ns = entries[name]
                info = zipfile.ZipInfo(name, date_time=_zip_date_time(mtime_ns))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o600 << 16
                info.extra = _zip_mtime_extra(mtime_ns)
                with open(source, "rb") as src, zf.open(info, "w") as dst:
                    shutil.copyfileobj(src, dst, ZIP_CHUNK)
        with zipfile.ZipFile(tmp, "r") as zf:
            bad = zf.testzip()
            if bad is not None:
                raise RuntimeError(f"zip CRC verification failed for {bad}")
            infos = {info.filename: info for info in zf.infolist()}
            if set(infos) != set(entries):
                missing = sorted(set(entries) - set(infos))[:3]
                extra = sorted(set(infos) - set(entries))[:3]
                raise RuntimeError(
                    f"zip entry list mismatch (missing {missing}, extra {extra})"
                )
            for name, (source, size, _mtime) in entries.items():
                if infos[name].file_size != size:
                    raise RuntimeError(
                        f"zip size mismatch for {name}: "
                        f"{infos[name].file_size} != {size}"
                    )
            if zf.testzip() is not None:
                raise RuntimeError("zip verification failed on second pass")
        if os.path.exists(path):
            raise FileExistsError(f"archive appeared during write: {path}")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def plan_session_entries(
    session: Session, sessions_root: str, blob_inventory: dict
) -> tuple[dict, int, list]:
    """Return (zip entries for one session, referenced blob count, missing hashes)."""
    entries: dict = {}
    for abs_path, size, mtime_ns, rel in session.files:
        name = rel.replace("\\", "/")
        if name.startswith(BLOB_ENTRY_PREFIX):
            raise ValueError(f"session path collides with blob prefix: {session.slug}")
        entries[name] = (abs_path, size, mtime_ns)
    refs = blob_refs_in_files(
        abs_path for abs_path, _size, _mtime, _rel in session.files
    )
    missing = []
    for digest in sorted(refs):
        paths = blob_inventory.get(digest)
        if not paths:
            missing.append(digest)
            continue
        for path in paths:
            try:
                st = os.stat(path, follow_symlinks=False)
            except OSError:
                continue
            entries[BLOB_ENTRY_PREFIX + os.path.basename(path)] = (
                path,
                int(st.st_size),
                int(st.st_mtime_ns),
            )
    return entries, len(refs), missing


def delete_session_files(session: Session, sessions_root: str) -> list:
    errors = []
    for abs_path, _size, _mtime, _rel in session.files:
        try:
            os.remove(abs_path)
        except FileNotFoundError:
            pass
        except OSError as exc:
            errors.append(f"{abs_path}: {exc}")
    artifact = session.artifact_dir
    if os.path.isdir(artifact):
        for dirpath, _dirnames, _filenames in os.walk(artifact, topdown=False):
            try:
                os.rmdir(dirpath)
            except OSError:
                pass
    try:
        os.rmdir(os.path.join(sessions_root, session.slug))
    except OSError:
        pass
    return errors


def check_lease(session_id: str, omp: str | None) -> bool | None:
    if LEASE_CHECKER is not None:
        try:
            value = LEASE_CHECKER(session_id)
        except Exception:  # noqa: BLE001 - a lease failure must skip, not abort
            return None
        return value if value in (True, False) else None
    if not omp:
        return None
    try:
        proc = subprocess.run(
            [omp, "session", "lease", "--json", "--", session_id],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    data = parse_json_output(proc)
    if not isinstance(data, dict) or not isinstance(data.get("held"), list):
        return None
    return any(str(item) == session_id for item in data["held"])


def is_inside(path: str, parent: str) -> bool:
    candidate = os.path.normcase(os.path.abspath(path))
    root = os.path.normcase(os.path.abspath(parent))
    try:
        return os.path.commonpath([root, candidate]) == root
    except ValueError:
        return False


def perform_archive(
    agent_dir: str,
    archive_root: str,
    min_days: int,
    log_path: str,
    apply: bool,
    omp: str | None,
) -> tuple:
    """Zip sessions older than min_days; return (exit code, log record).

    `cmd_archive` and `monthly` share this. Callers resolve the paths.
    """
    if min_days < MIN_MIN_DAYS:
        print(
            f"error: --min-days must be at least {MIN_MIN_DAYS} (got {min_days})",
            file=sys.stderr,
        )
        return 2, None
    if not os.path.isdir(agent_dir):
        print(f"error: agent dir not found: {agent_dir}", file=sys.stderr)
        return 2, None
    sessions_root = os.path.join(agent_dir, "sessions")
    if not os.path.isdir(sessions_root):
        print(f"error: sessions dir not found: {sessions_root}", file=sys.stderr)
        return 2, None
    if is_inside(archive_root, agent_dir):
        print(
            "error: archive root must be outside the agent dir: "
            f"{tilde(archive_root)}",
            file=sys.stderr,
        )
        return 2, None
    if sensitive_name(log_path):
        print(
            f"error: refusing log path that looks like a credential store: {tilde(log_path)}",
            file=sys.stderr,
        )
        return 2, None
    if os.path.isdir(log_path):
        print(f"error: log path is a directory: {tilde(log_path)}", file=sys.stderr)
        return 2, None
    if LEASE_CHECKER is None and not omp:
        print(
            "error: omp binary not found; pass --omp or set OMP_BIN "
            "(needed for `omp session lease`)",
            file=sys.stderr,
        )
        return 2, None

    record = {
        "time": now_iso(),
        "command": "archive",
        "mode": "apply" if apply else "dry-run",
        "agent_dir": agent_dir,
        "archive_root": archive_root,
        "min_days": min_days,
        "scanned": 0,
        "older_than_min_days": 0,
        "eligible": 0,
        "archived": 0,
        "skipped": [],
        "archives": [],
        "errors": [],
    }

    sessions = discover_sessions(agent_dir)
    record["scanned"] = len(sessions)
    now = time.time()
    cutoff_ns = int(now * 1e9) - int(min_days * 86400 * 1e9)
    age_candidates = [s for s in sessions if s.newest_ns < cutoff_ns]
    record["older_than_min_days"] = len(age_candidates)

    selected = []
    skipped = []
    for session in age_candidates:
        sensitive = next(
            (path for path, _s, _m, _r in session.files if sensitive_name(path)), None
        )
        if sensitive is not None:
            skipped.append(
                {
                    "id": session.session_id,
                    "slug": session.slug,
                    "reason": "credential-like filename in session tree",
                }
            )
            continue
        held = check_lease(session.session_id, omp)
        if held is None:
            skipped.append(
                {
                    "id": session.session_id,
                    "slug": session.slug,
                    "reason": "lease check failed",
                }
            )
            continue
        if held:
            skipped.append(
                {"id": session.session_id, "slug": session.slug, "reason": "held"}
            )
            continue
        selected.append(session)

    selected.sort(key=lambda session: (session.newest_ns, session.session_id))
    record["skipped"] = skipped
    record["eligible"] = len(selected)

    blob_inventory = build_blob_inventory(os.path.join(agent_dir, "blobs"))
    groups: dict = {}
    for session in selected:
        groups.setdefault(month_key(session.newest_ns), []).append(session)

    plans = []
    if apply:
        for month in sorted(groups):
            archive_path = next_archive_path(archive_root, month)
            month_entries: dict = {}
            session_plans = []
            collision = False
            for session in groups[month]:
                try:
                    entries, blob_count, missing = plan_session_entries(
                        session, sessions_root, blob_inventory
                    )
                except (OSError, ValueError) as exc:
                    record["errors"].append(f"{short_id(session.session_id)}: {exc}")
                    continue
                for name, item in entries.items():
                    existing = month_entries.get(name)
                    if existing is not None and (
                        existing[1] != item[1] or existing[0] != item[0]
                    ):
                        record["errors"].append(
                            f"archive entry collision for {name}; refusing {session.slug}"
                        )
                        collision = True
                        break
                    month_entries[name] = item
                if collision:
                    break
                session_plans.append((session, entries, blob_count, missing))
            if session_plans and not collision:
                plans.append((archive_path, month_entries, session_plans))
    else:
        # Dry run stays metadata-only: no session file is opened.
        for month in sorted(groups):
            plans.append(
                (
                    next_archive_path(archive_root, month),
                    {},
                    [(session, {}, 0, []) for session in groups[month]],
                )
            )

    print(f"agent dir: {tilde(agent_dir)}")
    print(f"archive root: {tilde(archive_root)}")
    print(f"mode: {'APPLY' if apply else 'DRY RUN (nothing will change)'}")
    print(
        f"min age: {min_days} days; sessions scanned: {len(sessions)}; "
        f"older: {len(age_candidates)}"
    )
    for archive_path, _all_entries, session_plans in plans:
        for session, _entries, _blobs, _missing in session_plans:
            print(
                f"  {short_id(session.session_id)}  {session.slug}  "
                f"{len(session.files)} files  {human_bytes(session.byte_count)}  "
                f"-> {os.path.basename(archive_path)}"
            )
    reasons: dict = {}
    for item in skipped:
        reasons[item["reason"]] = reasons.get(item["reason"], 0) + 1
    if reasons:
        summary = ", ".join(f"{reason}={count}" for reason, count in sorted(reasons.items()))
        print(f"skipped: {summary}")
    else:
        print("skipped: 0")
    print(f"eligible: {len(selected)}")

    if not apply:
        record["plans"] = [
            {
                "archive": os.path.basename(path),
                "sessions": [s.session_id for s, *_ in group],
                "session_files": sum(len(s.files) for s, *_ in group),
                "bytes": sum(s.byte_count for s, *_ in group),
            }
            for path, all_entries, group in plans
        ]
        print(f"dry run: no files changed; log: {tilde(log_path)}")
        try:
            append_log(log_path, record)
        except OSError as exc:
            print(f"error: cannot write log {tilde(log_path)}: {exc}", file=sys.stderr)
            return 1, record
        return 0, record

    if not plans:
        print(f"archived: 0 session(s)")
        print(f"log: {tilde(log_path)}")
        try:
            append_log(log_path, record)
        except OSError as exc:
            print(f"error: cannot write log {tilde(log_path)}: {exc}", file=sys.stderr)
            return 1, record
        return 0 if not record["errors"] else 1, record

    try:
        os.makedirs(archive_root, exist_ok=True)
    except OSError as exc:
        print(f"error: cannot create archive root: {exc}", file=sys.stderr)
        record["errors"].append(f"cannot create archive root: {exc}")
        try:
            append_log(log_path, record)
        except OSError:
            pass
        return 1, record

    error_count = 0
    for archive_path, all_entries, session_plans in plans:
        try:
            write_verified_zip(archive_path, all_entries)
        except (OSError, RuntimeError) as exc:
            record["errors"].append(f"archive {os.path.basename(archive_path)}: {exc}")
            error_count += 1
            continue
        archive_name = os.path.basename(archive_path)
        record["archives"].append(
            {
                "archive": archive_name,
                "entries": len(all_entries),
                "bytes": sum(item[1] for item in all_entries.values()),
                "zip_bytes": os.path.getsize(archive_path),
            }
        )
        print(
            f"archived {archive_name}: {len(session_plans)} session(s), "
            f"{len(all_entries)} entries, "
            f"{human_bytes(sum(item[1] for item in all_entries.values()))} -> "
            f"{human_bytes(os.path.getsize(archive_path))}"
        )
        for session, entries, blob_count, missing in session_plans:
            delete_errors = delete_session_files(session, sessions_root)
            if delete_errors:
                error_count += 1
                record["errors"].extend(delete_errors[:5])
            blob_bytes = sum(
                size
                for name, (_path, size, _mtime) in entries.items()
                if name.startswith(BLOB_ENTRY_PREFIX)
            )
            index_record = {
                "time": now_iso(),
                "session_id": session.session_id,
                "slug": session.slug,
                "session_path": os.path.join(session.slug, session.stem + ".jsonl"),
                "archive": archive_name,
                "month": month_key(session.newest_ns),
                "newest_mtime": iso_from_ns(session.newest_ns),
                "entries": len(entries),
                "bytes": session.byte_count + blob_bytes,
                "session_bytes": session.byte_count,
                "blobs": blob_count,
                "missing_blobs": len(missing),
                "deleted": not delete_errors,
            }
            try:
                append_log(os.path.join(archive_root, ARCHIVE_INDEX_NAME), index_record)
            except OSError as exc:
                error_count += 1
                record["errors"].append(f"index append: {exc}")
            record["archived"] += 1
            print(
                f"  {short_id(session.session_id)}  {session.slug}  "
                f"{len(entries)} entries  blobs={blob_count}"
                + (f"  missing_blobs={len(missing)}" if missing else "")
                + ("  DELETE ERRORS" if delete_errors else "")
            )
    print(f"archived: {record['archived']} session(s)")
    print(f"log: {tilde(log_path)}")
    try:
        append_log(log_path, record)
    except OSError as exc:
        print(f"error: cannot write log {tilde(log_path)}: {exc}", file=sys.stderr)
        return 1, record
    return 0 if error_count == 0 else 1, record


def cmd_archive(args: argparse.Namespace) -> int:
    agent_dir = os.path.abspath(os.path.expanduser(args.agent_dir))
    archive_root = os.path.abspath(os.path.expanduser(args.archive_root))
    log_path = (
        os.path.abspath(os.path.expanduser(args.log))
        if args.log
        else default_archive_log_path()
    )
    omp = None
    if LEASE_CHECKER is None:
        omp = find_omp(args.omp)
    code, _record = perform_archive(
        agent_dir,
        archive_root,
        int(args.min_days),
        log_path,
        bool(args.apply),
        omp,
    )
    return code


def safe_zip_name(name: str) -> bool:
    if not name or name.startswith("/") or "\\" in name:
        return False
    parts = name.split("/")
    if any(not part or part in (".", "..") for part in parts):
        return False
    if any(":" in part for part in parts):
        return False
    return True


def session_matches(query: str, slug: str, stem: str, session_id: str) -> bool:
    value = query.strip().lower()
    if not value:
        return False
    if value.endswith(".jsonl"):
        value = value[: -len(".jsonl")]
    if value in (stem.lower(), session_id.lower(), f"{slug}/{stem}".lower()):
        return True
    return len(value) >= 6 and session_id.lower().startswith(value)


def find_archived_session(archive_root: str, query: str):
    """Return (zip path, main entry, slug, stem) or (None, error message)."""
    if not os.path.isdir(archive_root):
        return None, f"archive root not found: {archive_root}"
    candidates = []
    try:
        names = sorted(os.listdir(archive_root))
    except OSError as exc:
        return None, f"cannot list archive root: {exc}"
    for name in names:
        if not name.lower().endswith(".zip"):
            continue
        path = os.path.join(archive_root, name)
        try:
            with zipfile.ZipFile(path, "r") as zf:
                for info in zf.infolist():
                    entry = info.filename
                    if entry.startswith(BLOB_ENTRY_PREFIX):
                        continue
                    parts = entry.split("/")
                    if len(parts) != 2 or not parts[1].endswith(".jsonl"):
                        continue
                    stem = parts[1][: -len(".jsonl")]
                    if session_matches(query, parts[0], stem, session_id_from_stem(stem)):
                        candidates.append((path, entry, parts[0], stem))
        except (OSError, zipfile.BadZipFile):
            continue
    unique = []
    for item in candidates:
        if item not in unique:
            unique.append(item)
    if not unique:
        return None, f"session not found in any zip under {archive_root}: {query}"
    if len(unique) > 1:
        return None, (
            f"session query is ambiguous: {len(unique)} archived sessions match "
            f"{query!r}; pass the full session id"
        )
    return unique[0], None


def restore_blob_names(zf: zipfile.ZipFile, refs: set) -> list:
    selected = []
    for info in zf.infolist():
        match = BLOB_ENTRY_RE.match(info.filename)
        if not match:
            continue
        if match.group(1) not in refs:
            continue
        selected.append(info)
    return selected


def cmd_restore(args: argparse.Namespace) -> int:
    agent_dir = os.path.abspath(os.path.expanduser(args.agent_dir))
    archive_root = os.path.abspath(os.path.expanduser(args.archive_root))
    if not os.path.isdir(agent_dir):
        print(f"error: agent dir not found: {agent_dir}", file=sys.stderr)
        return 2
    found, error = find_archived_session(archive_root, args.session)
    if error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    archive_path, main_entry, slug, stem = found
    sessions_root = os.path.join(agent_dir, "sessions")
    blob_dir = os.path.join(agent_dir, "blobs")

    try:
        zf = zipfile.ZipFile(archive_path, "r")
    except (OSError, zipfile.BadZipFile) as exc:
        print(f"error: cannot open archive: {exc}", file=sys.stderr)
        return 2

    with zf:
        prefix = f"{slug}/{stem}"
        selected = [
            info
            for info in zf.infolist()
            if info.filename == main_entry or info.filename.startswith(prefix + "/")
        ]
        if not any(info.filename == main_entry for info in selected):
            print(f"error: archive lacks {main_entry}", file=sys.stderr)
            return 2
        for info in selected:
            if not safe_zip_name(info.filename):
                print(
                    f"error: unsafe path in archive: {info.filename!r}",
                    file=sys.stderr,
                )
                return 2

        targets = [
            (info, os.path.join(sessions_root, *info.filename.split("/")))
            for info in selected
        ]
        existing = [target for _info, target in targets if os.path.lexists(target)]

        refs = blob_refs_in_zip(zf, [info for info in selected if info.filename.endswith(".jsonl")])
        blob_infos = restore_blob_names(zf, refs)
        blob_targets = []
        missing_blobs = 0
        for info in blob_infos:
            filename = info.filename[len(BLOB_ENTRY_PREFIX):]
            target = os.path.join(blob_dir, filename)
            if os.path.lexists(target):
                continue
            missing_blobs += 1
            blob_targets.append((info, target))

        total_bytes = sum(info.file_size for info in selected)
        print(f"archive root: {tilde(archive_root)}")
        print(f"archive: {os.path.basename(archive_path)}")
        print(f"session: {main_entry}")
        print(
            f"files: {len(selected)} ({human_bytes(total_bytes)}); "
            f"blobs: {len(blob_infos)} referenced, {missing_blobs} missing locally"
        )
        print(f"target: {tilde(os.path.join(sessions_root, *main_entry.split('/')))}")
        if existing:
            print(f"would refuse: {len(existing)} target file(s) already exist")
        print(f"mode: {'APPLY' if args.apply else 'DRY RUN (nothing will be extracted)'}")

        if not args.apply:
            print("dry run: no files changed")
            return 0
        if existing:
            print(
                "refused: refusing to overwrite existing file(s):", file=sys.stderr
            )
            for target in existing[:5]:
                print(f"  {tilde(target)}", file=sys.stderr)
            return 3

        created = []
        try:
            for info, target in targets:
                parent = os.path.dirname(target)
                if parent:
                    os.makedirs(parent, exist_ok=True)
                with open(target, "xb") as dst:
                    created.append(target)
                    with zf.open(info, "r") as src:
                        shutil.copyfileobj(src, dst, ZIP_CHUNK)
                mtime_ns = _zip_mtime_from_info(info)
                if mtime_ns is not None:
                    os.utime(target, ns=(mtime_ns, mtime_ns))
            if blob_targets:
                os.makedirs(blob_dir, exist_ok=True)
            for info, target in blob_targets:
                if os.path.lexists(target):
                    continue
                with open(target, "xb") as dst:
                    created.append(target)
                    with zf.open(info, "r") as src:
                        shutil.copyfileobj(src, dst, ZIP_CHUNK)
                mtime_ns = _zip_mtime_from_info(info)
                if mtime_ns is not None:
                    os.utime(target, ns=(mtime_ns, mtime_ns))
        except OSError as exc:
            for path in reversed(created):
                try:
                    os.remove(path)
                except OSError:
                    pass
            print(f"error: restore failed, rolled back: {exc}", file=sys.stderr)
            return 1

    print(
        f"restored: {len(selected)} session file(s), {len(blob_targets)} blob file(s)"
    )
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    agent_dir = os.path.abspath(os.path.expanduser(args.agent_dir))
    if not os.path.isdir(agent_dir):
        print(f"error: agent dir not found: {agent_dir}", file=sys.stderr)
        return 2
    report = collect_report(agent_dir)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print_report(report)
    return 0


def perform_maintain(
    agent_dir: str,
    omp: str,
    phases_raw: str,
    archive_after_days: int,
    compress_after_days: int,
    quiet_minutes: int,
    allow_active: bool,
    log_path: str,
    apply: bool,
) -> tuple:
    """Run the maintain flow; return (exit code, log record).

    `cmd_maintain` and `monthly` share this. Callers validate the agent dir,
    the log path and the omp binary first.
    """
    record = {
        "time": now_iso(),
        "mode": "apply" if apply else "dry-run",
        "phases": [],
        "options": {
            "agent_dir": agent_dir,
            "archive_after_days": archive_after_days,
            "compress_after_days": compress_after_days,
            "quiet_minutes": quiet_minutes,
            "allow_active": bool(allow_active),
        },
        "omp": omp,
        "omp_exit_code": None,
        "summary": None,
    }

    for label, value in (
        ("archive-after-days", archive_after_days),
        ("compress-after-days", compress_after_days),
        ("quiet-minutes", quiet_minutes),
    ):
        if value < 0:
            record["error"] = f"--{label} must be >= 0"
            print(f"error: --{label} must be >= 0", file=sys.stderr)
            return finish(log_path, record, 2), record

    try:
        phases = parse_phases(phases_raw)
    except ValueError as exc:
        record["phases"] = [part.strip().lower() for part in phases_raw.split(",") if part.strip()]
        record["error"] = str(exc)
        print(f"error: {exc}", file=sys.stderr)
        return finish(log_path, record, 2), record
    record["phases"] = phases

    if apply:
        hits = recent_jsonl(os.path.join(agent_dir, "sessions"), quiet_minutes)
        if hits and not allow_active:
            record["refused"] = "session .jsonl modified within the quiet window"
            record["recent_jsonl"] = hits[:10]
            print(
                f"refused: {len(hits)} session .jsonl file(s) changed within "
                f"{quiet_minutes} minutes; use --allow-active to override",
                file=sys.stderr,
            )
            for hit in hits[:5]:
                print(f"  {tilde(hit['path'])}  {hit['mtime']}", file=sys.stderr)
            return finish(log_path, record, 3), record
        if hits:
            print(
                f"warning: {len(hits)} session .jsonl file(s) changed within "
                f"{quiet_minutes} minutes; continuing because --allow-active is set",
                file=sys.stderr,
            )

    preview_cmd = build_command(
        omp,
        agent_dir,
        phases,
        archive_after_days,
        compress_after_days,
        apply=False,
    )
    proc, error = run_gc(preview_cmd)
    if error:
        record["error"] = error
        print(f"error: {error}", file=sys.stderr)
        return finish(log_path, record, 1), record
    assert proc is not None
    record["omp_exit_code"] = proc.returncode
    data = parse_json_output(proc)
    if proc.returncode != 0 or data is None:
        record["error"] = "preview failed or did not return JSON"
        record["stdout_tail"] = (proc.stdout or "")[-2000:]
        record["stderr_tail"] = (proc.stderr or "")[-2000:]
        print(
            f"error: preview failed (exit {proc.returncode}); JSON output was not parseable",
            file=sys.stderr,
        )
        if proc.stderr:
            print(proc.stderr.rstrip(), file=sys.stderr)
        return finish(log_path, record, 1), record
    if data.get("apply") is not False:
        record["error"] = "preview did not report apply=false"
        print("error: preview JSON did not report apply=false; refusing", file=sys.stderr)
        return finish(log_path, record, 1), record
    outside = paths_outside(data, agent_dir)
    if outside:
        record["refused"] = "preview reported paths outside the agent dir"
        record["outside_paths"] = outside[:10]
        print(
            "refused: preview JSON contains paths outside the agent dir:",
            file=sys.stderr,
        )
        for item in outside[:5]:
            print(f"  {item}", file=sys.stderr)
        return finish(log_path, record, 3), record

    preview_summary = extract_summary(data)
    record["preview_summary"] = preview_summary

    if not apply:
        record["summary"] = preview_summary
        print(f"dry run ok (omp exit 0); agent dir {tilde(agent_dir)}")
        print_summary(preview_summary, phases)
        print(f"apply command: {render_command(preview_cmd + ['--apply'])}")
        print(f"log: {tilde(log_path)}")
        return finish(log_path, record, 0), record

    apply_cmd = preview_cmd + ["--apply"]
    proc, error = run_gc(apply_cmd)
    if error:
        record["error"] = error
        record["apply_command"] = render_command(apply_cmd)
        print(f"error: {error}", file=sys.stderr)
        return finish(log_path, record, 1), record
    assert proc is not None
    record["omp_exit_code"] = proc.returncode
    record["apply_command"] = render_command(apply_cmd)
    data = parse_json_output(proc)
    if proc.returncode != 0 or data is None:
        record["error"] = "apply failed or did not return JSON"
        record["stdout_tail"] = (proc.stdout or "")[-2000:]
        record["stderr_tail"] = (proc.stderr or "")[-2000:]
        print(
            f"error: apply failed (exit {proc.returncode}); JSON output was not parseable",
            file=sys.stderr,
        )
        if proc.stderr:
            print(proc.stderr.rstrip(), file=sys.stderr)
        return finish(log_path, record, 1), record
    if data.get("apply") is not True:
        record["error"] = "apply did not report apply=true"
        print("error: apply JSON did not report apply=true", file=sys.stderr)
        return finish(log_path, record, 1), record
    outside = paths_outside(data, agent_dir)
    if outside:
        record["refused"] = "apply reported paths outside the agent dir"
        record["outside_paths"] = outside[:10]
        print("refused: apply JSON contains paths outside the agent dir", file=sys.stderr)
        return finish(log_path, record, 3), record

    summary = extract_summary(data)
    record["summary"] = summary
    print(f"apply ok (omp exit {proc.returncode}); agent dir {tilde(agent_dir)}")
    print_summary(summary, phases)
    print(f"applied command: {render_command(apply_cmd)}")
    print(f"log: {tilde(log_path)}")
    return finish(log_path, record, 0 if proc.returncode == 0 else 1), record


def cmd_maintain(args: argparse.Namespace) -> int:
    agent_dir = os.path.abspath(os.path.expanduser(args.agent_dir))
    if not os.path.isdir(agent_dir):
        print(f"error: agent dir not found: {agent_dir}", file=sys.stderr)
        return 2

    log_path = os.path.abspath(os.path.expanduser(args.log)) if args.log else default_log_path()
    if sensitive_name(log_path):
        print(
            f"error: refusing log path that looks like a credential store: {tilde(log_path)}",
            file=sys.stderr,
        )
        return 2
    if os.path.isdir(log_path):
        print(f"error: log path is a directory: {tilde(log_path)}", file=sys.stderr)
        return 2

    omp = find_omp(args.omp)
    if not omp:
        print(
            "error: omp binary not found; pass --omp or set OMP_BIN",
            file=sys.stderr,
        )
        return 2

    code, _record = perform_maintain(
        agent_dir,
        omp,
        args.phases,
        args.archive_after_days,
        args.compress_after_days,
        args.quiet_minutes,
        bool(args.allow_active),
        log_path,
        bool(args.apply),
    )
    return code


def cmd_monthly(args: argparse.Namespace) -> int:
    agent_dir = os.path.abspath(os.path.expanduser(args.agent_dir))
    archive_root = os.path.abspath(os.path.expanduser(args.archive_root))
    min_days = int(args.min_days)
    quiet_minutes = int(args.quiet_minutes)
    log_path = (
        os.path.abspath(os.path.expanduser(args.log))
        if args.log
        else default_monthly_log_path()
    )
    if sensitive_name(log_path):
        print(
            f"error: refusing log path that looks like a credential store: {tilde(log_path)}",
            file=sys.stderr,
        )
        return 2
    if os.path.isdir(log_path):
        print(f"error: log path is a directory: {tilde(log_path)}", file=sys.stderr)
        return 2
    if not os.path.isdir(agent_dir):
        print(f"error: agent dir not found: {agent_dir}", file=sys.stderr)
        return 2
    if min_days < MIN_MIN_DAYS:
        print(
            f"error: --min-days must be at least {MIN_MIN_DAYS} (got {min_days})",
            file=sys.stderr,
        )
        return 2
    omp = find_omp(args.omp)
    if not omp:
        print(
            "error: omp binary not found; pass --omp or set OMP_BIN",
            file=sys.stderr,
        )
        return 2

    record = {
        "time": now_iso(),
        "command": "monthly",
        "mode": "apply" if args.apply else "dry-run",
        "agent_dir": agent_dir,
        "archive_root": archive_root,
        "min_days": min_days,
        "quiet_minutes": quiet_minutes,
        "steps": {},
        "errors": [],
    }

    print("== step A: blob sweep ==")
    blobs = None
    if args.apply:
        hits = recent_jsonl(os.path.join(agent_dir, "sessions"), quiet_minutes)
        if hits:
            blobs = {"status": "skipped: agents active", "recent_jsonl": len(hits)}
            print(
                f"skipped: agents active ({len(hits)} session .jsonl changed "
                f"within {quiet_minutes} minutes)"
            )
    if blobs is None:
        code, maintain_record = perform_maintain(
            agent_dir,
            omp,
            "blobs",
            90,
            7,
            quiet_minutes,
            False,
            default_log_path(),
            bool(args.apply),
        )
        summary = maintain_record.get("summary") or {}
        error = maintain_record.get("error")
        if (
            args.apply
            and code == 3
            and maintain_record.get("refused")
            == "session .jsonl modified within the quiet window"
        ):
            blobs = {"status": "skipped: agents active"}
            print("skipped: agents active")
        elif code == 0:
            blobs = {
                "status": "applied" if args.apply else "preview",
                "summary": summary,
            }
        else:
            blobs = {"status": "error", "exit": code}
            if error:
                blobs["error"] = str(error)
                record["errors"].append(f"blob sweep: {error}")
            else:
                record["errors"].append("blob sweep failed")
    record["steps"]["blobs"] = blobs

    print("== step B: archive sessions older than 90 days ==")
    archive_code, archive_record = perform_archive(
        agent_dir,
        archive_root,
        min_days,
        default_archive_log_path(),
        bool(args.apply),
        omp,
    )
    if archive_code == 0 and archive_record is not None:
        archive = {
            "status": "applied" if args.apply else "preview",
            "eligible": archive_record["eligible"],
            "archived": archive_record["archived"],
            "skipped": len(archive_record["skipped"]),
        }
    else:
        archive = {"status": "error", "exit": archive_code}
        if archive_record is not None and archive_record.get("errors"):
            archive["errors"] = archive_record["errors"][:5]
            record["errors"].append(f"archive: {archive_record['errors'][0]}")
        else:
            record["errors"].append("archive failed")
    record["steps"]["archive"] = archive

    print(f"mode: {'APPLY' if args.apply else 'DRY RUN (nothing will change)'}")
    print(f"monthly log: {tilde(log_path)}")
    try:
        append_log(log_path, record)
    except OSError as exc:
        print(f"error: cannot write log {tilde(log_path)}: {exc}", file=sys.stderr)
        return 1
    return 0 if not record["errors"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="omp session-storage hygiene: read-only report + dry-run-first omp gc wrapper"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    report = subparsers.add_parser(
        "report", help="read-only sizes and counts (never opens file contents)"
    )
    report.add_argument(
        "--agent-dir",
        default=DEFAULT_AGENT_DIR,
        help="omp agent dir (default: ~/.omp/agent)",
    )
    report.add_argument("--json", action="store_true", help="print machine-readable JSON")
    report.set_defaults(func=cmd_report)

    maintain = subparsers.add_parser(
        "maintain", help="preview or apply omp gc phases (dry run by default)"
    )
    maintain.add_argument(
        "--agent-dir",
        default=DEFAULT_AGENT_DIR,
        help="omp agent dir (default: ~/.omp/agent)",
    )
    maintain.add_argument(
        "--phases",
        default="compress",
        help="comma-separated safe phases: blobs,archive,wal,compress (default: compress); "
        "strip/stale are refused",
    )
    maintain.add_argument(
        "--archive-after-days",
        type=int,
        default=90,
        help="cold-archive age floor (default: 90)",
    )
    maintain.add_argument(
        "--compress-after-days",
        type=int,
        default=7,
        help="idle days before NTFS/APFS compression (default: 7)",
    )
    maintain.add_argument(
        "--quiet-minutes",
        type=int,
        default=15,
        help="refuse --apply when a session .jsonl changed this recently (default: 15)",
    )
    maintain.add_argument(
        "--allow-active",
        action="store_true",
        help="apply even when a session .jsonl changed inside the quiet window",
    )
    maintain.add_argument(
        "--log",
        default=None,
        help="JSONL log path (default: %%LOCALAPPDATA%%\\omp-hygiene\\gc-maintain.log)",
    )
    maintain.add_argument("--apply", action="store_true", help="apply after a successful preview")
    maintain.add_argument("--omp", default=None, help="omp binary path (default: OMP_BIN or PATH)")
    maintain.set_defaults(func=cmd_maintain)

    archive = subparsers.add_parser(
        "archive",
        help="zip sessions older than --min-days (dry run by default)",
    )
    archive.add_argument(
        "--agent-dir",
        default=DEFAULT_AGENT_DIR,
        help="omp agent dir (default: ~/.omp/agent)",
    )
    archive.add_argument(
        "--archive-root",
        default=DEFAULT_ARCHIVE_ROOT,
        help="archive root outside the agent dir (default: ~/omp-session-archive)",
    )
    archive.add_argument(
        "--min-days",
        type=int,
        default=90,
        help=f"minimum age in days; values below {MIN_MIN_DAYS} are refused (default: 90)",
    )
    archive.add_argument(
        "--log",
        default=None,
        help="JSONL run log (default: %%LOCALAPPDATA%%\\omp-hygiene\\archive.log)",
    )
    archive.add_argument(
        "--apply",
        action="store_true",
        help="write zips, verify, delete the archived sessions, append the index",
    )
    archive.add_argument("--omp", default=None, help="omp binary path (default: OMP_BIN or PATH)")
    archive.set_defaults(func=cmd_archive)

    restore = subparsers.add_parser(
        "restore",
        help="restore one archived session (dry run by default)",
    )
    restore.add_argument(
        "--session",
        required=True,
        help="session id (full or >=6-char prefix), full stem, or <slug>/<stem>",
    )
    restore.add_argument(
        "--agent-dir",
        default=DEFAULT_AGENT_DIR,
        help="omp agent dir (default: ~/.omp/agent)",
    )
    restore.add_argument(
        "--archive-root",
        default=DEFAULT_ARCHIVE_ROOT,
        help="archive root (default: ~/omp-session-archive)",
    )
    restore.add_argument(
        "--apply",
        action="store_true",
        help="extract the session and any missing blobs; never overwrites",
    )
    restore.set_defaults(func=cmd_restore)

    monthly = subparsers.add_parser(
        "monthly",
        help="blob sweep then 90-day archive (dry run by default; for the scheduled task)",
    )
    monthly.add_argument(
        "--agent-dir",
        default=DEFAULT_AGENT_DIR,
        help="omp agent dir (default: ~/.omp/agent)",
    )
    monthly.add_argument(
        "--archive-root",
        default=DEFAULT_ARCHIVE_ROOT,
        help="archive root outside the agent dir (default: ~/omp-session-archive)",
    )
    monthly.add_argument(
        "--min-days",
        type=int,
        default=90,
        help=f"archive age in days; values below {MIN_MIN_DAYS} are refused (default: 90)",
    )
    monthly.add_argument(
        "--quiet-minutes",
        type=int,
        default=15,
        help="skip the blob sweep when a session .jsonl changed this recently (default: 15)",
    )
    monthly.add_argument(
        "--log",
        default=None,
        help="monthly summary JSONL (default: %%LOCALAPPDATA%%\\omp-hygiene\\monthly.log)",
    )
    monthly.add_argument(
        "--apply",
        action="store_true",
        help="apply the blob sweep after its preview and write the archive",
    )
    monthly.add_argument("--omp", default=None, help="omp binary path (default: OMP_BIN or PATH)")
    monthly.set_defaults(func=cmd_monthly)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
