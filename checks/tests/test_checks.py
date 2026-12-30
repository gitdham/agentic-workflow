import contextlib
import datetime
import io
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from checks import run  # noqa: E402


class CheckFixtureTests(unittest.TestCase):
    def temp_root(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        return Path(temporary.name)

    def init_repo(self, root):
        subprocess.run(
            ["git", "-C", str(root), "init", "-q"],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "-C", str(root), "config", "core.autocrlf", "false"],
            check=True,
            capture_output=True,
        )

    def git_add(self, root, *paths):
        subprocess.run(
            ["git", "-C", str(root), "add", "--", *paths],
            check=True,
            capture_output=True,
        )


    def assert_check_fails(self, name, root, reason):
        check = dict(run.CHECKS)[name]
        with self.assertRaises(run.CheckFailure) as caught:
            check(root)
        self.assertIn(reason, str(caught.exception))















    def test_retired_projects_guard_rejects_live_reference(self):
        root = self.temp_root()
        (root / "docs").mkdir()
        (root / "docs" / "rule.md").write_text("See PROJECTS.md\n", encoding="utf-8")
        self.assert_check_fails("retired_projects_references", root, "docs/rule.md:1")

    def test_retired_projects_guard_allows_retired_reference(self):
        root = self.temp_root()
        (root / "AGENTS.md").write_text("PROJECTS.md is retired\n", encoding="utf-8")
        self.assertIsNone(run.check_retired_projects_references(root))

    def test_agents_budget_broken_fixture_rejects_iso_date(self):
        root = self.temp_root()
        (root / "AGENTS.md").write_text(
            "# Agent rules\nUpdated 2026-12-07.\n",
            encoding="utf-8",
            newline="\n",
        )
        self.assert_check_fails("agents_budget", root, "ISO date `2026-12-07`")

    def test_refs_broken_fixture_rejects_missing_workspace_path(self):
        root = self.temp_root()
        (root / "AGENTS.md").write_text(
            "# Agent rules\nSee `docs/missing.md`.\n",
            encoding="utf-8",
            newline="\n",
        )
        self.assert_check_fails("refs", root, "`docs/missing.md` does not exist")

    def test_refs_broken_fixture_rejects_missing_heading(self):
        root = self.temp_root()
        (root / "docs").mkdir()
        (root / "AGENTS.md").write_text(
            "# Agent rules\nSee `## Missing` in `docs/target.md`.\n",
            encoding="utf-8",
            newline="\n",
        )
        (root / "docs" / "target.md").write_text(
            "# Target\n## Existing\n", encoding="utf-8", newline="\n"
        )
        self.assert_check_fails(
            "refs", root, "`## Missing` is not a heading in `docs/target.md`"
        )

    def test_docs_map_broken_fixture_rejects_unlinked_tracked_doc(self):
        root = self.temp_root()
        (root / "docs").mkdir()
        (root / "AGENTS.md").write_text("# Agent rules\n", encoding="utf-8")
        (root / "docs" / "orphan.md").write_text("# Orphan\n", encoding="utf-8")
        self.init_repo(root)
        self.git_add(root, "AGENTS.md", "docs/orphan.md")
        self.assert_check_fails("docs_map", root, "`docs/orphan.md` is tracked")

    def test_agent_files_broken_fixture_rejects_unknown_model_role(self):
        root = self.temp_root()
        agents = root / ".omp" / "agents"
        agents.mkdir(parents=True)
        (root / ".omp" / "config.yml").write_text(
            "modelPresets:\n"
            "  memo:\n"
            "    modelRoles:\n"
            "      plan: vendor/model\n",
            encoding="utf-8",
            newline="\n",
        )
        (agents / "alpha.md").write_text(
            "---\n"
            "name: alpha\n"
            "description: Fixture agent.\n"
            'model: "@missing"\n'
            "---\n\nBody.\n",
            encoding="utf-8",
            newline="\n",
        )
        self.assert_check_fails(
            "agent_files", root, "model role `missing` is not defined"
        )

    def test_hygiene_broken_fixture_rejects_crlf_index_blob(self):
        root = self.temp_root()
        (root / ".gitignore").write_text(
            "/plans/\n/LOCAL.md\n/.omp/mcp.json\n",
            encoding="utf-8",
            newline="\n",
        )
        (root / "docs").mkdir()
        (root / "docs" / "crlf.md").write_bytes(b"# CRLF\r\ntext\r\n")
        self.init_repo(root)
        self.git_add(root, ".gitignore", "docs/crlf.md")
        self.assert_check_fails("hygiene", root, "`docs/crlf.md` is i/crlf in the index")

    def test_refs_and_memory_accept_absent_root_memory(self):
        root = self.temp_root()
        (root / "AGENTS.md").write_text(
            "# Agent rules\nRead `.memory/MEMORY.md` if present; "
            "edit `.memory/` only when assigned.\n",
            encoding="utf-8",
            newline="\n",
        )
        self.assertIsNone(run.check_refs(root))
        self.assertEqual("absent", run.check_memory(root))

    def test_memory_format_broken_fixture_rejects_wrong_bullet_order(self):
        root = self.temp_root()
        memory = root / ".memory" / "MEMORY.md"
        memory.parent.mkdir(parents=True)
        memory.write_text(
            "# Memory\n\n"
            "## Example\n"
            "- **Finding:** f\n"
            "- **Evidence:** e\n"
            "- **Conditions:** c\n"
            "- **Implication:** i\n",
            encoding="utf-8",
            newline="\n",
        )
        self.assert_check_fails("memory_format", root, "must have exactly four bullet lines in order")

    def test_memory_format_ignores_free_form_local_notes(self):
        root = self.temp_root()
        memory = root / ".memory" / "MEMORY.md"
        memory.parent.mkdir(parents=True)
        memory.write_text(
            "# Memory\n\n"
            "## Example\n"
            "- **Finding:** f\n"
            "- **Conditions:** c\n"
            "- **Evidence:** e\n"
            "- **Implication:** i\n",
            encoding="utf-8",
            newline="\n",
        )
        (root / "LOCAL.md").write_text(
            "# Local notes\n\n"
            "## Shell\n"
            "- `bash` is the WSL launcher here; use `cmd /c` instead.\n"
            "- Python is at a fixed path outside PATH.\n",
            encoding="utf-8",
            newline="\n",
        )
        self.assertIsNone(run.check_memory(root))

    def test_plans_leftovers_lists_stale_entries(self):
        root = self.temp_root()
        plans = root / "plans"
        plans.mkdir()
        now = 2_000_000_000
        old = now - 10 * 86400
        stale = plans / "old-task"
        stale.mkdir()
        (stale / "contract.md").write_text("old\n", encoding="utf-8")
        os.utime(stale / "contract.md", (old, old))
        stale_file = plans / "old-notes.log"
        stale_file.write_text("old\n", encoding="utf-8")
        os.utime(stale_file, (old, old))
        note = run.check_plans_leftovers(root, now=now)
        self.assertIn("2 leftover(s)", note)
        self.assertIn("old-task (0.0 MB, 10 d)", note)
        self.assertIn("old-notes.log (0.0 MB, 10 d)", note)
        self.assertIn("warning only", note)

    def test_plans_leftovers_skips_kept_and_recent(self):
        root = self.temp_root()
        plans = root / "plans"
        plans.mkdir()
        now = 2_000_000_000
        old = now - 10 * 86400
        for name in ("kept", "recent"):
            folder = plans / name
            folder.mkdir()
            note = folder / "note.md"
            note.write_text("x\n", encoding="utf-8")
            os.utime(note, (old, old))
        keep = plans / "kept" / "keep.md"
        keep.write_text("kept for a user review\n", encoding="utf-8")
        os.utime(keep, (old, old))
        os.utime(plans / "recent" / "note.md", (now - 86400, now - 86400))
        self.assertEqual("no leftovers", run.check_plans_leftovers(root, now=now))

    def test_plans_leftovers_empty_keep_does_not_protect(self):
        root = self.temp_root()
        plans = root / "plans"
        plans.mkdir()
        now = 2_000_000_000
        old = now - 10 * 86400
        folder = plans / "old-task"
        folder.mkdir()
        keep = folder / "keep.md"
        keep.write_text("", encoding="utf-8")
        os.utime(keep, (old, old))
        self.assertIn("old-task", run.check_plans_leftovers(root, now=now))


    def test_plans_leftovers_absent(self):
        self.assertEqual("absent", run.check_plans_leftovers(self.temp_root()))

    def test_openbot_temp_leftovers_reports_old_file_without_changing_it(self):
        root = self.temp_root()
        tmp = root / "Servers" / "server" / "Agents" / "worker" / "tmp"
        tmp.mkdir(parents=True)
        item = tmp / "scratch.py"
        item.write_text("print('x')", encoding="utf-8")
        now = 2_000_000_000
        os.utime(item, (now - 10 * 86400, now - 10 * 86400))
        note = run.check_openbot_temp_leftovers(self.temp_root(), root, now=now)
        self.assertIn("scratch.py", note)
        self.assertIn("docs/runtime-openbot.md", note)
        self.assertTrue(item.exists())

    def test_openbot_temp_leftovers_ignores_protected_files(self):
        root = self.temp_root()
        agent = root / "Servers" / "server" / "Agents" / "worker"
        skills = agent / ".agents" / "skills" / "x"
        skills.mkdir(parents=True)
        (agent / "AGENTS.md").write_text("rules", encoding="utf-8")
        (skills / "SKILL.md").write_text("rules", encoding="utf-8")
        now = 2_000_000_000
        for item in (agent / "AGENTS.md", skills / "SKILL.md"):
            os.utime(item, (now - 10 * 86400, now - 10 * 86400))
        self.assertEqual(
            "no leftovers",
            run.check_openbot_temp_leftovers(self.temp_root(), root, now=now),
        )

    def test_openbot_temp_leftovers_missing_root_is_skipped(self):
        note = run.check_openbot_temp_leftovers(self.temp_root(), self.temp_root())
        self.assertIn("absent", note)

    def test_openbot_temp_leftovers_reports_every_server_folder(self):
        root = self.temp_root()
        now = 2_000_000_000
        for server, name in (("server-a", "first.py"), ("server-b", "second.py")):
            tmp = root / "Servers" / server / "Shared" / "tmp"
            tmp.mkdir(parents=True)
            item = tmp / name
            item.write_text("x", encoding="utf-8")
            os.utime(item, (now - 10 * 86400, now - 10 * 86400))
        note = run.check_openbot_temp_leftovers(self.temp_root(), root, now=now)
        self.assertIn("warning only", note)
        self.assertIn("first.py", note)
        self.assertIn("second.py", note)

    def run_main_cp1252(self, checks):
        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding="cp1252")
        with mock.patch.object(run, "CHECKS", checks):
            with contextlib.redirect_stdout(stream):
                code = run.main(["--root", str(self.temp_root())])
        stream.flush()
        return code, raw.getvalue().decode("cp1252")

    def test_main_escapes_unencodable_leftover_name_and_only_warns(self):
        root = self.temp_root()
        tmp = root / "Servers" / "a" / "Shared" / "tmp"
        tmp.mkdir(parents=True)
        item = tmp / "\u8cc7\u6599.txt"
        item.write_text("x", encoding="utf-8")
        old = time.time() - 10 * 86400
        os.utime(item, (old, old))
        checks = [("openbot_temp_leftovers", run.check_openbot_temp_leftovers)]
        with mock.patch.dict(os.environ, {"OPENBOT_ROOT": str(root)}):
            code, output = self.run_main_cp1252(checks)
        self.assertEqual(0, code)
        self.assertIn("PASS openbot_temp_leftovers", output)
        self.assertIn("warning only", output)
        self.assertIn(r"\u8cc7\u6599.txt", output)

    def test_main_escapes_unencodable_failures_and_exits_1(self):
        def fails(root):
            raise run.CheckFailure("bad \u8cc7 caf\u00e9")

        def breaks(root):
            raise ValueError("bad \u6599")

        checks = [("fails", fails), ("breaks", breaks)]
        code, output = self.run_main_cp1252(checks)
        self.assertEqual(1, code)
        self.assertIn("FAIL fails: bad \\u8cc7 caf\u00e9", output)
        self.assertIn(r"FAIL breaks: internal error: ValueError: bad \u6599", output)

        plain = io.StringIO()
        with mock.patch.object(run, "CHECKS", checks):
            with contextlib.redirect_stdout(plain):
                code = run.main(["--root", str(self.temp_root())])
        self.assertEqual(1, code)
        self.assertIn("FAIL fails: bad \u8cc7 caf\u00e9", plain.getvalue())

    def test_warefac_cli_workflow_reports_missing_direct_commands(self):
        with self.assertRaises(run.CheckFailure) as caught:
            run.check_warefac_cli_workflow(self.temp_root())
        self.assertIn("docs/projects.md: missing direct Warefac CLI workflow", str(caught.exception))

    def status_root(self):
        root = self.temp_root()
        for rel in run.AGENT_STATUS_FILES:
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((ROOT / rel).read_bytes())
        return root

    def edit_status_file(self, root, rel, change):
        path = root / rel
        text = path.read_bytes().decode("utf-8")
        path.write_bytes(change(text).encode("utf-8"))

    def test_agent_status_workflow_passes_on_the_real_files(self):
        run.check_warefac_cli_workflow(self.status_root())

    def test_agent_status_workflow_requires_each_command_in_each_file(self):
        for rel in run.AGENT_STATUS_FILES:
            for command in run.AGENT_STATUS_COMMANDS:
                with self.subTest(file=rel, command=command):
                    root = self.status_root()
                    self.edit_status_file(root, rel, lambda t: t.replace(command, "removed"))
                    self.assert_check_fails(
                        "warefac_cli_workflow", root, f"{rel}: missing `{command}`"
                    )

    def test_agent_status_workflow_requires_a_real_heading_line(self):
        projects = "docs/projects.md"
        root = self.status_root()
        self.edit_status_file(root, projects, lambda t: t.replace("## Agent status", "## Status"))
        self.assert_check_fails("warefac_cli_workflow", root, "missing heading line `## Agent status`")
        root = self.status_root()
        self.edit_status_file(
            root,
            projects,
            lambda t: t.replace("\n## Agent status", "\nSee ## Agent status for details."),
        )
        self.assert_check_fails("warefac_cli_workflow", root, "missing heading line `## Agent status`")

    def test_agent_status_workflow_gate_accepts_only_yes_or_no(self):
        projects = "docs/projects.md"
        gate = run.AGENT_STATUS_GATE_PREFIX
        for value in ("yes", "no"):
            with self.subTest(value=value):
                root = self.status_root()
                self.edit_status_file(
                    root,
                    projects,
                    lambda t: re.sub(re.escape(gate) + r" \w+", f"{gate} {value}", t, count=1),
                )
                run.check_warefac_cli_workflow(root)
        for value in ("maybe", "No", "yes please", ""):
            with self.subTest(value=value):
                root = self.status_root()
                self.edit_status_file(
                    root,
                    projects,
                    lambda t: re.sub(re.escape(gate) + r" \w+", f"{gate} {value}".rstrip(), t, count=1),
                )
                self.assert_check_fails("warefac_cli_workflow", root, "gate line")
        root = self.status_root()
        self.edit_status_file(
            root, projects, lambda t: re.sub(re.escape(gate) + r" \w+\r?\n", "", t, count=1)
        )
        self.assert_check_fails("warefac_cli_workflow", root, "missing gate line")

    def test_agent_status_workflow_requires_the_pointer_in_each_template(self):
        for rel in run.AGENT_STATUS_TEMPLATES:
            with self.subTest(file=rel):
                root = self.status_root()
                self.edit_status_file(
                    root, rel, lambda t: t.replace(run.AGENT_STATUS_POINTER, "the status section")
                )
                self.assert_check_fails(
                    "warefac_cli_workflow", root, f"{rel}: missing pointer text"
                )

    def test_real_repository_has_no_docs_ref_failures(self):
        failures = []
        for name, check in run.CHECKS:
            try:
                check(ROOT)
            except run.CheckFailure as exc:
                failures.append(f"{name}: {exc}")
        ref_failures = [failure for failure in failures if failure.startswith("refs: ")]
        self.assertEqual([], ref_failures)
        self.assertEqual(10, len(run.CHECKS))


if __name__ == "__main__":
    unittest.main()
