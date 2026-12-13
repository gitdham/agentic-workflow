"""Unit tests for omp_hygiene.py archive/restore.

Everything here runs on synthetic trees in temporary directories; no omp binary,
no real session data. The lease check is replaced through LEASE_CHECKER.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
import zipfile
from unittest import mock

import omp_hygiene

OLD_UUID = "11111111-1111-4111-8111-111111111111"
NEW_UUID = "22222222-2222-4222-8222-222222222222"
OLD_STEM = f"2026-01-02T03-04-05-006Z_{OLD_UUID}"
NEW_STEM = f"2026-06-07T08-09-10-011Z_{NEW_UUID}"
SLUG = "-projects-demo"


def write_file(path: str, data: bytes) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)


def set_mtime_ns(path: str, value: int) -> None:
    os.utime(path, ns=(value, value))


def set_tree_mtime_ns(root: str, value: int) -> None:
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            set_mtime_ns(os.path.join(dirpath, name), value)


def listing(root: str) -> list:
    entries = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            path = os.path.join(dirpath, name)
            st = os.stat(path)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            digest = hashlib.sha256()
            with open(path, "rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
            entries.append(
                (rel, int(st.st_size), int(st.st_mtime_ns), digest.hexdigest())
            )
    entries.sort()
    return entries


def listing_hash(root: str) -> str:
    return hashlib.sha256(repr(listing(root)).encode("utf-8")).hexdigest()


class ArchiveRestoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.mkdtemp(prefix="omp-hygiene-test-")
        self.addCleanup(shutil.rmtree, self.temp, True)
        self.agent = os.path.join(self.temp, "agent")
        self.archive = os.path.join(self.temp, "archive")
        self.log = os.path.join(self.temp, "archive.log")
        self.sessions = os.path.join(self.agent, "sessions")
        self.blobs = os.path.join(self.agent, "blobs")
        self.slug_dir = os.path.join(self.sessions, SLUG)

        self.old_main = os.path.join(self.slug_dir, OLD_STEM + ".jsonl")
        self.old_artifact = os.path.join(self.slug_dir, OLD_STEM)
        self.child = os.path.join(self.old_artifact, "child.jsonl")
        self.note = os.path.join(self.old_artifact, "notes.md")
        self.new_main = os.path.join(self.slug_dir, NEW_STEM + ".jsonl")
        self.blob_hash = hashlib.sha256(b"synthetic image bytes").hexdigest()
        self.blob = os.path.join(self.blobs, self.blob_hash)
        self.blob_sidecar = os.path.join(self.blobs, self.blob_hash + ".png")

        now_ns = time.time_ns()
        self.old_ns = now_ns - 200 * 86400 * 10**9 + 123_456_789
        self.new_ns = now_ns - 5 * 86400 * 10**9 + 987_654_321

        # Synthetic transcripts only: enough structure to carry a blob reference.
        write_file(
            self.old_main,
            (
                json.dumps({"type": "session_init", "sessionId": OLD_UUID})
                + "\n"
                + json.dumps(
                    {
                        "type": "custom",
                        "note": f"synthetic attachment blob:sha256:{self.blob_hash} trailing"
                    }
                )
                + "\n"
            ).encode("utf-8"),
        )
        write_file(
            self.child,
            (
                json.dumps({"type": "session_init", "sessionId": "child-session"})
                + "\n"
                + json.dumps(
                    {"type": "custom", "note": f"child copy blob:sha256:{self.blob_hash}"}
                )
                + "\n"
            ).encode("utf-8"),
        )
        write_file(self.note, b"artifact note\n")
        write_file(self.new_main, b'{"type":"session_init","sessionId":"recent"}\n')
        write_file(self.blob, b"synthetic image bytes")
        write_file(self.blob_sidecar, b"PNG-SIDECAR")

        for path in (self.old_main, self.child, self.note):
            set_mtime_ns(path, self.old_ns)
        set_mtime_ns(self.new_main, self.new_ns)
        set_mtime_ns(self.blob, self.old_ns)
        set_mtime_ns(self.blob_sidecar, self.old_ns)

        self._lease = omp_hygiene.LEASE_CHECKER
        omp_hygiene.LEASE_CHECKER = lambda session_id: False
        self.addCleanup(self.restore_lease)

    def restore_lease(self) -> None:
        omp_hygiene.LEASE_CHECKER = self._lease

    def run_cli(self, *argv: str) -> tuple:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = omp_hygiene.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def archive_args(self, *extra: str) -> tuple:
        return (
            "archive",
            "--agent-dir",
            self.agent,
            "--archive-root",
            self.archive,
            "--min-days",
            "90",
            "--log",
            self.log,
            *extra,
        )

    def restore_args(self, *extra: str) -> tuple:
        return (
            "restore",
            "--session",
            OLD_UUID,
            "--agent-dir",
            self.agent,
            "--archive-root",
            self.archive,
            *extra,
        )

    def archive_files(self) -> list:
        if not os.path.isdir(self.archive):
            return []
        return sorted(
            os.path.join(self.archive, name)
            for name in os.listdir(self.archive)
            if name.lower().endswith(".zip")
        )

    def test_dry_run_changes_nothing(self) -> None:
        before = listing(self.agent)
        code, out, err = self.run_cli(*self.archive_args())
        self.assertEqual(code, 0, err)
        self.assertEqual(listing(self.agent), before)
        self.assertFalse(os.path.exists(self.archive))
        self.assertIn("eligible: 1", out)
        self.assertIn(OLD_UUID[:6], out)
        self.assertNotIn(NEW_UUID[:6], out)
        with open(self.log, encoding="utf-8") as handle:
            lines = [json.loads(line) for line in handle if line.strip()]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["mode"], "dry-run")
        self.assertEqual(lines[0]["eligible"], 1)

    def test_apply_archives_only_the_old_session(self) -> None:
        code, out, err = self.run_cli(*self.archive_args("--apply"))
        self.assertEqual(code, 0, err)
        self.assertFalse(os.path.exists(self.old_main))
        self.assertFalse(os.path.exists(self.old_artifact))
        self.assertTrue(os.path.exists(self.new_main))
        self.assertTrue(os.path.exists(self.blob))
        self.assertTrue(os.path.exists(self.blob_sidecar))

        zips = self.archive_files()
        self.assertEqual(len(zips), 1)
        with zipfile.ZipFile(zips[0]) as zf:
            self.assertIsNone(zf.testzip())
            names = set(zf.namelist())
        self.assertIn(f"{SLUG}/{OLD_STEM}.jsonl", names)
        self.assertIn(f"{SLUG}/{OLD_STEM}/child.jsonl", names)
        self.assertIn(f"{SLUG}/{OLD_STEM}/notes.md", names)
        self.assertIn(f"__blobs__/{self.blob_hash}", names)
        self.assertIn(f"__blobs__/{self.blob_hash}.png", names)
        self.assertNotIn(f"{SLUG}/{NEW_STEM}.jsonl", names)

        with open(
            os.path.join(self.archive, omp_hygiene.ARCHIVE_INDEX_NAME), encoding="utf-8"
        ) as handle:
            index = [json.loads(line) for line in handle if line.strip()]
        self.assertEqual(len(index), 1)
        entry = index[0]
        self.assertEqual(entry["session_id"], OLD_UUID)
        self.assertEqual(entry["slug"], SLUG)
        self.assertEqual(entry["archive"], os.path.basename(zips[0]))
        self.assertGreaterEqual(entry["entries"], 5)
        self.assertEqual(entry["blobs"], 1)
        self.assertTrue(entry["deleted"])

    def test_restore_round_trip_is_identical(self) -> None:
        before = listing(self.agent)
        before_hash = listing_hash(self.agent)
        code, _out, err = self.run_cli(*self.archive_args("--apply"))
        self.assertEqual(code, 0, err)
        self.assertFalse(os.path.exists(self.old_main))

        # Simulate omp's blob sweep: archived blobs must come back with the session.
        shutil.rmtree(self.blobs)

        code, out, err = self.run_cli(*self.restore_args())
        self.assertEqual(code, 0, err)
        self.assertIn("DRY RUN", out)
        self.assertFalse(os.path.exists(self.old_main))
        self.assertFalse(os.path.exists(self.blob))

        code, out, err = self.run_cli(*self.restore_args("--apply"))
        self.assertEqual(code, 0, err)
        self.assertEqual(listing(self.agent), before)
        self.assertEqual(listing_hash(self.agent), before_hash)
        self.assertTrue(os.path.exists(self.old_main))
        self.assertTrue(os.path.exists(self.child))
        self.assertTrue(os.path.exists(self.blob))
        self.assertTrue(os.path.exists(self.blob_sidecar))
        self.assertEqual(len(self.archive_files()), 1)

    def test_restore_refuses_to_overwrite(self) -> None:
        self.assertEqual(self.run_cli(*self.archive_args("--apply"))[0], 0)
        self.assertEqual(self.run_cli(*self.restore_args("--apply"))[0], 0)
        before = listing(self.agent)
        code, _out, err = self.run_cli(*self.restore_args("--apply"))
        self.assertEqual(code, 3, err)
        self.assertEqual(listing(self.agent), before)

    def test_min_days_below_30_is_refused(self) -> None:
        before = listing(self.agent)
        args = list(self.archive_args())
        args[args.index("90")] = "10"
        code, _out, err = self.run_cli(*args)
        self.assertEqual(code, 2)
        self.assertIn("at least 30", err)
        self.assertEqual(listing(self.agent), before)
        self.assertFalse(os.path.exists(self.archive))
        self.assertFalse(os.path.exists(self.log))

    def test_recent_child_keeps_whole_session_ineligible(self) -> None:
        set_mtime_ns(self.child, self.new_ns)
        code, out, err = self.run_cli(*self.archive_args())
        self.assertEqual(code, 0, err)
        self.assertIn("eligible: 0", out)

    def test_held_session_is_skipped(self) -> None:
        omp_hygiene.LEASE_CHECKER = lambda session_id: True
        code, out, err = self.run_cli(*self.archive_args())
        self.assertEqual(code, 0, err)
        self.assertIn("eligible: 0", out)
        self.assertIn("held=1", out)
        code, _out, err = self.run_cli(*self.archive_args("--apply"))
        self.assertEqual(code, 0, err)
        self.assertTrue(os.path.exists(self.old_main))
        self.assertEqual(self.archive_files(), [])

    def test_lease_error_is_skipped_and_logged(self) -> None:
        omp_hygiene.LEASE_CHECKER = lambda session_id: None
        code, out, err = self.run_cli(*self.archive_args())
        self.assertEqual(code, 0, err)
        self.assertIn("eligible: 0", out)
        self.assertIn("lease check failed=1", out)
        with open(self.log, encoding="utf-8") as handle:
            record = json.loads(handle.readline())
        self.assertEqual(record["eligible"], 0)
        self.assertEqual(record["skipped"][0]["reason"], "lease check failed")

    def test_archive_root_inside_agent_dir_is_refused(self) -> None:
        args = list(self.archive_args())
        args[args.index(self.archive)] = os.path.join(self.agent, "archive")
        code, _out, err = self.run_cli(*args)
        self.assertEqual(code, 2)
        self.assertIn("outside the agent dir", err)

    def test_restore_unknown_session_fails(self) -> None:
        os.makedirs(self.archive, exist_ok=True)
        code, _out, err = self.run_cli(
            "restore",
            "--session",
            "deadbeef-dead-4ead-8ead-deadbeefdead",
            "--agent-dir",
            self.agent,
            "--archive-root",
            self.archive,
            "--apply",
        )
        self.assertEqual(code, 2)
        self.assertIn("session not found", err)


class MonthlyTest(unittest.TestCase):
    """Tests for the `monthly` flow: blob sweep then 90-day archive."""

    def setUp(self) -> None:
        self.temp = tempfile.mkdtemp(prefix="omp-hygiene-monthly-")
        self.addCleanup(shutil.rmtree, self.temp, True)
        self.agent = os.path.join(self.temp, "agent")
        self.archive = os.path.join(self.temp, "archive")
        self.logs = os.path.join(self.temp, "logs")
        self.monthly_log = os.path.join(self.logs, "monthly.log")
        self.sessions = os.path.join(self.agent, "sessions")
        self.slug_dir = os.path.join(self.sessions, SLUG)
        self.old_main = os.path.join(self.slug_dir, OLD_STEM + ".jsonl")
        self.recent_main = os.path.join(self.slug_dir, NEW_STEM + ".jsonl")
        os.makedirs(self.slug_dir, exist_ok=True)
        os.makedirs(self.logs, exist_ok=True)
        write_file(self.old_main, b'{"type":"session_init","sessionId":"old"}\n')
        set_mtime_ns(self.old_main, time.time_ns() - 200 * 86400 * 10**9)

        self._lease = omp_hygiene.LEASE_CHECKER
        omp_hygiene.LEASE_CHECKER = lambda session_id: False
        self.addCleanup(self.restore_lease)

        patcher = mock.patch.object(
            omp_hygiene,
            "default_log_path",
            lambda: os.path.join(self.logs, "gc-maintain.log"),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def restore_lease(self) -> None:
        omp_hygiene.LEASE_CHECKER = self._lease

    def add_recent_session(self) -> None:
        write_file(self.recent_main, b'{"type":"session_init","sessionId":"recent"}\n')
        set_mtime_ns(self.recent_main, time.time_ns())

    def run_cli(self, *argv: str) -> tuple:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = omp_hygiene.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def monthly_args(self, *extra: str) -> tuple:
        return (
            "monthly",
            "--agent-dir",
            self.agent,
            "--archive-root",
            self.archive,
            "--log",
            self.monthly_log,
            "--omp",
            "fake-omp",
            *extra,
        )

    def fake_gc(self, calls: list):
        def run(cmd):
            calls.append(list(cmd))
            applying = "--apply" in cmd
            data = {
                "apply": applying,
                "blobs": {
                    "referenced": 2,
                    "candidates": 1,
                    "wouldDelete": 1,
                    "deleted": 1 if applying else 0,
                    "bytes": 64,
                },
            }
            return subprocess.CompletedProcess(cmd, 0, json.dumps(data), ""), None

        return run

    def monthly_records(self) -> list:
        with open(self.monthly_log, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def archive_files(self) -> list:
        if not os.path.isdir(self.archive):
            return []
        return sorted(
            name for name in os.listdir(self.archive) if name.lower().endswith(".zip")
        )

    def test_dry_run_changes_nothing(self) -> None:
        before = listing(self.agent)
        calls = []
        with mock.patch.object(omp_hygiene, "run_gc", self.fake_gc(calls)):
            code, out, err = self.run_cli(*self.monthly_args())
        self.assertEqual(code, 0, err)
        self.assertEqual(listing(self.agent), before)
        self.assertEqual(self.archive_files(), [])
        self.assertEqual(len(calls), 1)
        self.assertNotIn("--apply", calls[0])
        self.assertIn("eligible: 1", out)
        records = self.monthly_records()
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["mode"], "dry-run")
        self.assertEqual(record["steps"]["blobs"]["status"], "preview")
        self.assertEqual(record["steps"]["archive"]["status"], "preview")
        self.assertEqual(record["steps"]["archive"]["eligible"], 1)

    def test_recent_session_skips_sweep_and_still_archives(self) -> None:
        self.add_recent_session()
        recent_mtime = os.stat(self.recent_main).st_mtime_ns
        calls = []
        with mock.patch.object(omp_hygiene, "run_gc", self.fake_gc(calls)):
            code, out, err = self.run_cli(*self.monthly_args("--apply"))
        self.assertEqual(code, 0, err)
        self.assertEqual(calls, [])
        self.assertIn("skipped: agents active", out)
        self.assertFalse(os.path.exists(self.old_main))
        self.assertTrue(os.path.exists(self.recent_main))
        self.assertEqual(os.stat(self.recent_main).st_mtime_ns, recent_mtime)
        self.assertEqual(len(self.archive_files()), 1)
        record = self.monthly_records()[0]
        self.assertEqual(record["steps"]["blobs"]["status"], "skipped: agents active")
        self.assertEqual(record["steps"]["archive"]["status"], "applied")
        self.assertEqual(record["steps"]["archive"]["archived"], 1)

    def test_apply_previews_blobs_before_applying(self) -> None:
        calls = []
        with mock.patch.object(omp_hygiene, "run_gc", self.fake_gc(calls)):
            code, _out, err = self.run_cli(*self.monthly_args("--apply"))
        self.assertEqual(code, 0, err)
        self.assertEqual(len(calls), 2)
        self.assertIn("--blobs", calls[0])
        self.assertNotIn("--apply", calls[0])
        self.assertIn("--blobs", calls[1])
        self.assertIn("--apply", calls[1])
        record = self.monthly_records()[0]
        self.assertEqual(record["mode"], "apply")
        self.assertEqual(record["steps"]["blobs"]["status"], "applied")
        self.assertEqual(record["steps"]["blobs"]["summary"]["blobs"]["deleted"], 1)


if __name__ == "__main__":
    unittest.main()
