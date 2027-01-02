import contextlib
import datetime
import hashlib
import io
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
START_CWD = Path.cwd()
GIT_PATH_VARS = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY",
)
ROOT_GIT_VARS = GIT_PATH_VARS + (
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_NAMESPACE",
)
sys.path.insert(0, str(ROOT))

from checks import run  # noqa: E402


def remove_readonly_tree(path):
    """Remove a directory tree even when Windows marks git objects read-only."""
    if not os.path.exists(path):
        return

    def on_error(func, target, _exc_info):
        os.chmod(target, stat.S_IWRITE)
        func(target)

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=on_error)
    else:
        shutil.rmtree(path, onerror=on_error)


def strip_git_env(base_env=None, keep_config=False):
    source = os.environ if base_env is None else base_env
    env = {}
    for key, value in source.items():
        upper = key.upper()
        if upper.startswith("GIT_"):
            if keep_config and upper.startswith("GIT_CONFIG"):
                env[key] = value
            continue
        env[key] = value
    return env


def clean_git_env(base_env=None):
    env = strip_git_env(base_env, keep_config=False)
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_ATTR_NOSYSTEM"] = "1"
    env["GIT_CONFIG_COUNT"] = "2"
    env["GIT_CONFIG_KEY_0"] = "core.excludesFile"
    env["GIT_CONFIG_VALUE_0"] = os.devnull
    env["GIT_CONFIG_KEY_1"] = "core.attributesFile"
    env["GIT_CONFIG_VALUE_1"] = os.devnull
    return env


def git_subcommand(args):
    skip_next = False
    for raw in args:
        arg = os.fsdecode(raw)
        if skip_next:
            skip_next = False
            continue
        if arg in (
            "-C",
            "-c",
            "--git-dir",
            "--work-tree",
            "--namespace",
            "--config-env",
        ):
            skip_next = True
            continue
        if arg.startswith("-"):
            continue
        return arg
    return os.fsdecode(args[0]) if args else "git"


def run_git_checked(args, env, cwd=None):
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
    )
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        if not detail:
            detail = proc.stdout.decode("utf-8", "replace").strip()
        command = git_subcommand(args)
        raise RuntimeError(
            f"git {command} failed with exit code {proc.returncode}: {detail}"
        )
    return proc.stdout


def init_isolated_repo(root, env):
    run_git_checked(["-C", os.fspath(root), "init", "-q"], env)
    run_git_checked(
        ["-C", os.fspath(root), "config", "core.autocrlf", "false"], env
    )
    run_git_checked(
        ["-C", os.fspath(root), "config", "core.excludesFile", os.devnull], env
    )
    run_git_checked(
        ["-C", os.fspath(root), "config", "core.attributesFile", os.devnull], env
    )


def build_root_env(root, base_env=None, start_dir=START_CWD):
    source = os.environ if base_env is None else base_env
    env = strip_git_env(source, keep_config=True)
    if (root / ".git").exists():
        env["GIT_CEILING_DIRECTORIES"] = os.fspath(root.parent)
        return env
    for key, value in source.items():
        upper = key.upper()
        if upper not in ROOT_GIT_VARS:
            continue
        if upper in GIT_PATH_VARS and value and not os.path.isabs(value):
            value = os.path.join(os.fspath(start_dir), value)
        elif upper == "GIT_ALTERNATE_OBJECT_DIRECTORIES" and value:
            parts = [
                os.path.join(os.fspath(start_dir), part)
                if part and not os.path.isabs(part)
                else part
                for part in value.split(os.pathsep)
            ]
            value = os.pathsep.join(parts)
        env[upper] = value
    env["GIT_CEILING_DIRECTORIES"] = os.fspath(root.parent)
    return env


def list_repo_files(root, env):
    out = run_git_checked(
        [
            "-C",
            os.fspath(root),
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
        ],
        env,
    )
    return [os.fsdecode(rel) for rel in out.split(b"\0") if rel]


def effective_tracked_eol(
    repo_root, root_env, clean_env, path=".githooks/pre-commit"
):
    """Evaluate eol from tracked .gitattributes only, ignoring info/attributes."""
    out = run_git_checked(
        ["-C", os.fspath(repo_root), "ls-files", "-z", "--stage"],
        root_env,
    )
    stages_by_file = {}
    for record in filter(None, out.split(b"\0")):
        info, name = record.split(b"\t", 1)
        stage = info.decode("ascii").split()[2]
        if name == b".gitattributes" or name.endswith(b"/.gitattributes"):
            rel = os.fsdecode(name)
            stages_by_file.setdefault(rel, set()).add(stage)
    temp_dir = Path(tempfile.mkdtemp()).resolve()
    try:
        init_isolated_repo(temp_dir, clean_env)
        for rel, stages in stages_by_file.items():
            if "0" in stages:
                spec = f":{rel}"
            elif "2" in stages:
                spec = f":2:{rel}"
            else:
                continue
            blob = run_git_checked(
                ["-C", os.fspath(repo_root), "show", spec],
                root_env,
            )
            target = temp_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(blob)
            run_git_checked(
                [
                    "-C",
                    os.fspath(temp_dir),
                    "-c",
                    f"core.excludesFile={os.devnull}",
                    "add",
                    "--",
                    rel,
                ],
                clean_env,
            )
        attr_out = run_git_checked(
            [
                "-C",
                os.fspath(temp_dir),
                "-c",
                f"core.attributesFile={os.devnull}",
                "check-attr",
                "--cached",
                "eol",
                "--",
                path,
            ],
            clean_env,
        ).decode("utf-8", "replace").strip()
        return attr_out.rsplit(": ", 1)[-1] if ": " in attr_out else attr_out
    finally:
        remove_readonly_tree(temp_dir)


class CheckFixtureTests(unittest.TestCase):
    def setUp(self):
        self._inherited_env = dict(os.environ)
        patcher = mock.patch.dict(
            os.environ, clean_git_env(self._inherited_env), clear=True
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def temp_root(self):
        temporary = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(remove_readonly_tree, temporary)
        return temporary

    def init_repo(self, root):
        init_isolated_repo(root, clean_git_env())

    def git_add(self, root, *paths):
        run_git_checked(
            ["-C", str(root), "add", "--", *paths],
            clean_git_env(),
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

    def test_agent_status_workflow_requires_repeat_rule_in_each_file(self):
        for rel in run.AGENT_STATUS_FILES:
            phrase = run.AGENT_STATUS_REPEAT_PHRASES.get(
                rel, run.AGENT_STATUS_ROLE_REPEAT_PHRASE
            )
            with self.subTest(file=rel):
                root = self.status_root()
                self.edit_status_file(
                    root, rel, lambda t, p=phrase: t.replace(p, "update periodically")
                )
                self.assert_check_fails(
                    "warefac_cli_workflow", root, f"{rel}: missing 15-minute repeat rule"
                )

    def test_agent_status_workflow_rejects_repeat_rule_outside_status_section(self):
        for rel in run.AGENT_STATUS_FILES:
            phrase = run.AGENT_STATUS_REPEAT_PHRASES.get(
                rel, run.AGENT_STATUS_ROLE_REPEAT_PHRASE
            )
            with self.subTest(file=rel):
                root = self.status_root()
                self.edit_status_file(
                    root,
                    rel,
                    lambda t, p=phrase: f"Note: {p}.\n" + t.replace(p, "update periodically"),
                )
                self.assert_check_fails(
                    "warefac_cli_workflow", root, f"{rel}: missing 15-minute repeat rule"
                )

    def test_real_repository_has_no_docs_ref_failures(self):
        failures = []
        base_env = getattr(self, "_inherited_env", os.environ)
        with mock.patch.dict(
            os.environ,
            build_root_env(ROOT, base_env=base_env),
            clear=True,
        ):
            for name, check in run.CHECKS:
                try:
                    check(ROOT)
                except run.CheckFailure as exc:
                    failures.append(f"{name}: {exc}")
        ref_failures = [failure for failure in failures if failure.startswith("refs: ")]
        git_failures = [
            failure for failure in failures if "could not read tracked files" in failure
        ]
        self.assertEqual([], ref_failures)
        self.assertEqual([], git_failures)
        self.assertEqual(10, len(run.CHECKS))

    def test_real_repository_checks_ignore_inherited_broken_git_dir(self):
        if not (ROOT / ".git").exists():
            self.skipTest("requires a .git checkout")
        case = CheckFixtureTests("test_real_repository_has_no_docs_ref_failures")
        case._inherited_env = {
            **self._inherited_env,
            "GIT_DIR": str(self.temp_root() / "missing.git"),
        }
        with mock.patch.dict(os.environ, case._inherited_env, clear=True):
            case.test_real_repository_has_no_docs_ref_failures()

    def test_fixture_setup_isolates_inherited_git_dir(self):
        other = self.temp_root()
        self.init_repo(other)
        (other / "AGENTS.md").write_text("# Valid\n", encoding="utf-8", newline="\n")
        self.git_add(other, "AGENTS.md")
        inherited = {
            **clean_git_env(),
            "GIT_DIR": str(other / ".git"),
            "GIT_WORK_TREE": str(other),
        }
        with mock.patch.dict(os.environ, inherited, clear=True):
            for test_name in (
                "test_refs_broken_fixture_rejects_missing_workspace_path",
                "test_docs_map_broken_fixture_rejects_unlinked_tracked_doc",
            ):
                case = CheckFixtureTests(test_name)
                case.setUp()
                try:
                    getattr(case, test_name)()
                finally:
                    case.doCleanups()

    def test_fixture_git_helpers_ignore_inherited_git_variables(self):
        other = self.temp_root()
        self.init_repo(other)
        (other / "real.txt").write_text("real\n", encoding="utf-8", newline="\n")
        self.git_add(other, "real.txt")
        index_path = other / ".git" / "index"
        config_path = other / ".git" / "config"
        before_index = index_path.read_bytes()
        before_config = config_path.read_bytes()

        fixture = self.temp_root()
        (fixture / ".gitignore").write_text(
            "/plans/\n/LOCAL.md\n/.omp/mcp.json\n",
            encoding="utf-8",
            newline="\n",
        )
        (fixture / "docs").mkdir()
        (fixture / "docs" / "crlf.md").write_bytes(b"# CRLF\r\ntext\r\n")
        inherited = {
            "GIT_DIR": str(other / ".git"),
            "GIT_WORK_TREE": str(other),
            "GIT_INDEX_FILE": str(index_path),
        }
        with mock.patch.dict(os.environ, inherited):
            self.init_repo(fixture)
            self.git_add(fixture, ".gitignore", "docs/crlf.md")
        self.assert_check_fails("hygiene", fixture, "`docs/crlf.md` is i/crlf in the index")

        self.assertEqual(before_index, index_path.read_bytes())
        self.assertEqual(before_config, config_path.read_bytes())


class PreCommitHookTests(unittest.TestCase):
    """Real commits through the tracked hook in throwaway repositories.

    Note: the hook tests were run on Linux only; Windows compatibility was
    checked by reading only.
    """

    MEMORY = ".memory/MEMORY.md"
    BAD_DATE = b"\nUpdated 2026-01-01.\n"
    BAD_ENTRY = b"\n## Broken\n- **Finding:** only one bullet\n"

    def setUp(self):
        base = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(remove_readonly_tree, base)
        self.repo = base / "repo"
        self.scratch = base / "scratch"
        self.scratch.mkdir()
        self.root_env = build_root_env(ROOT)
        base_env = strip_git_env(os.environ, keep_config=False)
        for key in list(base_env):
            if key.upper() in {"TMP", "TEMP", "TMPDIR", "OPENBOT_ROOT"}:
                del base_env[key]
        self.env = {
            **base_env,
            "TMP": str(self.scratch),
            "TEMP": str(self.scratch),
            "TMPDIR": str(self.scratch),
            "OPENBOT_ROOT": str(base / "no-openbot"),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_ATTR_NOSYSTEM": "1",
            "GIT_CONFIG_COUNT": "2",
            "GIT_CONFIG_KEY_0": "core.excludesFile",
            "GIT_CONFIG_VALUE_0": os.devnull,
            "GIT_CONFIG_KEY_1": "core.attributesFile",
            "GIT_CONFIG_VALUE_1": os.devnull,
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.invalid",
        }
        for rel in list_repo_files(ROOT, self.root_env):
            if (ROOT / rel).is_file():
                (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / rel, self.repo / rel)
        shutil.copymode(
            ROOT / ".githooks/pre-commit",
            self.repo / ".githooks/pre-commit",
        )
        self.git("init", "-q")
        self.git("config", "core.attributesFile", os.devnull)
        self.git("config", "core.excludesFile", os.devnull)
        self.git("config", "core.autocrlf", "true")
        self.git("add", "-A")
        if (self.repo / ".githooks" / "pre-commit").is_file():
            self.git("update-index", "--chmod=+x", ".githooks/pre-commit")
        self.git("commit", "-qm", "base")
        self.git("config", "core.hooksPath", ".githooks")

    def git(self, *args, cwd=None, code=0, env=None, stdout_only=False):
        proc = subprocess.run(
            ["git", *args],
            cwd=cwd or self.repo,
            env=self.env if env is None else env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        output = proc.stdout + proc.stderr
        if code is not None:
            self.assertEqual(code, proc.returncode, output)
        return proc.stdout if stdout_only else output

    def append(self, rel, data, root=None):
        with open((root or self.repo) / rel, "ab") as handle:
            handle.write(data)

    def state(self, cwd=None):
        index = self.git("rev-parse", "--git-path", "index", cwd=cwd).strip()
        return (
            ((cwd or self.repo) / index).read_bytes(),
            self.git("status", "--porcelain", "--untracked-files=all", cwd=cwd),
            self.git("stash", "list", cwd=cwd),
            self.git("config", "--local", "--list", cwd=cwd),
        )

    def run_hook(self, code, cwd=None):
        """Run the hook alone and require that it leaves nothing behind."""
        self.git("status", cwd=cwd)
        before = self.state(cwd)
        output = self.git("hook", "run", "pre-commit", cwd=cwd, code=code)
        self.assertEqual(before, self.state(cwd))
        self.assertEqual([], list(self.scratch.iterdir()))
        return output

    def assert_blocked(self, check, *commit_args):
        head = self.git("rev-parse", "HEAD")
        output = self.git("commit", "-m", "x", *commit_args, code=1)
        self.assertIn(f"FAIL {check}", output)
        self.assertIn("commit blocked: fix the failing workspace checks above.", output)
        self.assertEqual(head, self.git("rev-parse", "HEAD"))

    def test_staged_error_fixed_only_on_disk_is_blocked(self):
        good = (self.repo / "AGENTS.md").read_bytes()
        self.append("AGENTS.md", self.BAD_DATE)
        self.git("add", "AGENTS.md")
        (self.repo / "AGENTS.md").write_bytes(good)
        self.run_hook(1)
        self.assert_blocked("agents_budget")

    def test_unstaged_and_untracked_errors_do_not_block(self):
        self.append(self.MEMORY, self.BAD_ENTRY)
        dirty = (self.repo / self.MEMORY).read_bytes()
        (self.repo / "docs" / "untracked.md").write_text(
            "`docs/none.md`\n", encoding="utf-8", newline="\n"
        )
        self.append("checks/run.py", b"\nraise SystemExit('unstaged')\n")
        self.append("docs/projects.md", b"\nnote\n")
        self.git("add", "docs/projects.md")
        self.run_hook(0)
        self.git("commit", "-qm", "good")
        self.assertEqual(dirty, (self.repo / self.MEMORY).read_bytes())

    def test_partial_commit_judges_only_what_it_commits(self):
        self.append("AGENTS.md", self.BAD_DATE)
        self.git("add", "AGENTS.md")
        self.append("docs/projects.md", b"\nnote\n")
        self.git("commit", "-qm", "partial", "--", "docs/projects.md")
        self.assert_blocked("agents_budget", "--", "AGENTS.md")
        self.assertEqual([], list(self.scratch.iterdir()))

    def test_intent_to_add_file_is_not_judged(self):
        (self.repo / "docs" / "later.md").write_text(
            "# Later\n", encoding="utf-8", newline="\n"
        )
        self.git("add", "-N", "docs/later.md")
        self.run_hook(0)

    def test_machine_checks_see_the_real_checkout(self):
        nested = self.repo / "nested"
        nested.mkdir()
        self.git("init", "-q", cwd=nested)
        self.assertIn("nested repository `nested` is not ignored", self.run_hook(1))
        self.append(".git/info/exclude", b"/nested/\n")
        stale = self.repo / "plans" / "old-task"
        stale.mkdir(parents=True)
        (stale / "note.md").write_text("x", encoding="utf-8", newline="\n")
        os.utime(stale / "note.md", (0, 0))
        self.assertIn("old-task", self.run_hook(0))
        (self.repo / "INBOX.md").write_text("x", encoding="utf-8", newline="\n")
        self.assertIn("`INBOX.md` exists", self.run_hook(1))

    def test_linked_worktree_judges_its_own_index(self):
        entry = self.git(
            "ls-files", "-s", ".githooks/pre-commit", cwd=ROOT, env=self.root_env,
            stdout_only=True,
        ).strip()
        mode = entry.split()[0] if entry else ""
        self.assertEqual(
            "100755",
            mode,
            f".githooks/pre-commit recorded mode in index is {mode!r}, expected '100755'",
        )
        attr_entry = self.git(
            "ls-files", "-s", "--", ".gitattributes", cwd=ROOT, env=self.root_env,
            stdout_only=True,
        ).strip()
        attrs = (
            self.git(
                "show", ":.gitattributes", cwd=ROOT, env=self.root_env, stdout_only=True
            )
            if attr_entry
            else ""
        )
        self.assertIn(
            ".githooks/pre-commit eol=lf",
            [line.strip() for line in attrs.splitlines()],
            ".gitattributes in index is missing recorded rule '.githooks/pre-commit eol=lf'",
        )
        eol_attr = effective_tracked_eol(ROOT, self.root_env, self.env)
        self.assertEqual(
            "lf",
            eol_attr,
            f".githooks/pre-commit effective cached eol attribute is {eol_attr!r}, expected 'lf'",
        )
        eol_entry = self.git(
            "ls-files", "--eol", "--", ".githooks/pre-commit", cwd=ROOT, env=self.root_env,
            stdout_only=True,
        ).strip()
        index_eol = eol_entry.split()[0] if eol_entry else ""
        self.assertEqual(
            "i/lf",
            index_eol,
            f".githooks/pre-commit recorded line endings in index are {index_eol!r}, expected 'i/lf'",
        )
        linked = self.repo.parent / "linked"
        self.git("worktree", "add", "-q", "--detach", str(linked))
        hook = linked / ".githooks" / "pre-commit"
        self.assertNotIn(
            b"\r\n",
            hook.read_bytes(),
            ".githooks/pre-commit in linked worktree has CRLF line endings",
        )
        if os.name != "nt":
            self.assertTrue(
                os.access(hook, os.X_OK),
                ".githooks/pre-commit in linked worktree is not executable",
            )
        self.append("AGENTS.md", self.BAD_DATE)
        self.git("add", "AGENTS.md")
        self.run_hook(0, cwd=linked)
        self.git("commit", "-qm", "good", "--allow-empty", cwd=linked)
        self.append("AGENTS.md", self.BAD_DATE, root=linked)
        self.git("add", "AGENTS.md", cwd=linked)
        self.assertIn("FAIL agents_budget", self.run_hook(1, cwd=linked))

    def test_unprepared_content_blocks_the_commit(self):
        self.git("rm", "-q", "--cached", "checks/run.py")
        self.assertIn("could not check the staged content", self.run_hook(1))

    def install_filter(self):
        """A filter that repairs a bad date on checkout and records every run."""
        script = self.repo.parent / "filter.py"
        script.write_text(
            "import sys\n"
            "open(sys.argv[1], 'a').close()\n"
            "data = sys.stdin.buffer.read()\n"
            "if sys.argv[2] == 'smudge':\n"
            "    data = data.replace(b'2026-01-01', b'today')\n"
            "sys.stdout.buffer.write(data)\n",
            encoding="utf-8",
            newline="\n",
        )
        marker = self.repo.parent / "filter-ran"
        for side in ("smudge", "clean"):
            command = " ".join(
                f'"{Path(part).as_posix()}"' for part in (sys.executable, script, marker)
            )
            self.git("config", f"filter.repair.{side}", f"{command} {side}")
        return marker

    def assert_filter_does_not_run(self, attributes):
        marker = self.install_filter()
        self.append("AGENTS.md", self.BAD_DATE)
        self.git("add", "AGENTS.md")
        self.append(attributes, b"AGENTS.md filter=repair\n")
        if attributes == ".gitattributes":
            self.git("add", attributes)
        marker.unlink(missing_ok=True)
        output = self.git("hook", "run", "pre-commit", code=None)
        self.assertFalse(marker.exists(), "the hook ran a filter command")
        self.assertIn("FAIL agents_budget", output)
        self.assert_blocked("agents_budget")
        self.assertEqual([], list(self.scratch.iterdir()))

    def test_smudge_filter_from_gitattributes_is_not_applied(self):
        self.assert_filter_does_not_run(".gitattributes")

    def test_smudge_filter_from_info_attributes_is_not_applied(self):
        self.assert_filter_does_not_run(".git/info/attributes")

    def test_working_tree_encoding_is_not_applied(self):
        self.append(".git/info/attributes", b"AGENTS.md working-tree-encoding=UTF-16\n")
        self.git("hook", "run", "pre-commit")
        (self.repo / ".git" / "info" / "attributes").write_bytes(b"")
        self.append("AGENTS.md", self.BAD_DATE)
        self.git("add", "AGENTS.md")
        self.append(".git/info/attributes", b"AGENTS.md working-tree-encoding=UTF-16\n")
        self.assert_blocked("agents_budget")

    def test_ident_is_not_applied(self):
        self.append("AGENTS.md", b"\n$Id$\n")
        self.git("add", "AGENTS.md")
        self.append(".git/info/attributes", b"AGENTS.md ident\n")
        self.git("commit", "-qm", "good")

    def test_amend_is_judged(self):
        self.append("docs/projects.md", b"\nnote\n")
        self.git("add", "docs/projects.md")
        self.git("commit", "-q", "--amend", "-m", "good")
        self.append("AGENTS.md", self.BAD_DATE)
        self.git("add", "AGENTS.md")
        self.assert_blocked("agents_budget", "--amend")

    def start_conflicted_merge(self):
        for branch, text in (("side", b"\nside\n"), ("main-line", b"\nmain\n")):
            self.git("checkout", "-q", "-b", branch, "HEAD" if branch == "side" else "side~1")
            self.append("docs/projects.md", text)
            self.git("commit", "-qam", branch)
        self.git("merge", "side", code=1)

    def test_unmerged_entries_block(self):
        self.start_conflicted_merge()
        self.assertIn("unmerged", self.run_hook(1))

    def test_concluding_a_conflicted_merge_is_judged(self):
        self.start_conflicted_merge()
        good = (self.repo / "AGENTS.md").read_bytes()
        (self.repo / "docs" / "projects.md").write_bytes(
            (ROOT / "docs" / "projects.md").read_bytes() + b"\nboth\n"
        )
        self.append("AGENTS.md", self.BAD_DATE)
        self.git("add", "AGENTS.md", "docs/projects.md")
        self.assert_blocked("agents_budget")
        (self.repo / "AGENTS.md").write_bytes(good)
        self.git("add", "AGENTS.md")
        self.git("commit", "-qm", "merged")
        self.git("rev-parse", "--verify", "HEAD^2")

    def test_missing_blob_blocks(self):
        self.append("docs/projects.md", b"\nlost\n")
        self.git("add", "docs/projects.md")
        oid = self.git("rev-parse", ":docs/projects.md").strip()
        blob = self.repo / ".git" / "objects" / oid[:2] / oid[2:]
        blob.chmod(0o600)
        blob.unlink()
        output = self.git("hook", "run", "pre-commit", code=1)
        self.assertIn("could not check the staged content", output)
        self.assertIn(oid, output)
        self.assertEqual([], list(self.scratch.iterdir()))

    def test_short_or_wrong_blob_reads_are_rejected(self):
        from checks import staged

        data = b"hello\n"
        oid = hashlib.sha1(b"blob 6\0" + data).hexdigest()
        whole = f"{oid} blob 6\n".encode() + data + b"\n"
        self.assertEqual([data], list(staged.parse_blobs([oid], whole)))
        for bad in (b"", whole[:-3], whole + b"x", whole.replace(b"hello", b"jello"),
                    f"{oid} missing\n".encode()):
            with self.subTest(output=bad), self.assertRaises(RuntimeError):
                list(staged.parse_blobs([oid], bad))

    def test_entries_that_are_not_plain_files_block(self):
        blob = self.git("rev-parse", "HEAD:AGENTS.md").strip()
        commit = self.git("rev-parse", "HEAD").strip()
        cases = (
            ("120000", blob, "link", "symbolic link"),
            ("160000", commit, "module", "submodule"),
            ("100644", blob, "Docs/Projects.md", "collide"),
            ("100644", blob, "docs/trailing.", "unsafe path"),
        )
        for mode, oid, path, reason in cases:
            with self.subTest(path=path):
                self.git("-c", "core.protectNTFS=false", "-c", "core.ignorecase=false",
                         "update-index", "--add", "--cacheinfo", f"{mode},{oid},{path}")
                output = self.git("hook", "run", "pre-commit", code=1)
                self.assertIn("could not check the staged content", output)
                self.assertIn(reason, output)
                self.assertEqual([], list(self.scratch.iterdir()))
                self.git("read-tree", "HEAD")

    def test_inherited_git_variables(self):
        linked = self.repo.parent / "linked"
        self.git("worktree", "add", "-q", "--detach", str(linked))
        for top in (self.repo, linked):
            git_dir = self.git("rev-parse", "--absolute-git-dir", cwd=top).strip()
            index = Path(git_dir) / "index"
            env = dict(self.env, GIT_DIR=git_dir, GIT_WORK_TREE=str(top),
                       GIT_INDEX_FILE=str(index))
            good = (top / "AGENTS.md").read_bytes()
            for staged_bytes, code in ((good, 0), (good + self.BAD_DATE, 1)):
                with self.subTest(top=top.name, code=code):
                    (top / "AGENTS.md").write_bytes(staged_bytes)
                    self.git("add", "AGENTS.md", cwd=top)
                    (top / "AGENTS.md").write_bytes(good)
                    before = index.read_bytes()
                    proc = subprocess.run(
                        [sys.executable, "checks/staged.py"],
                        cwd=top, env=env, capture_output=True, text=True,
                    )
                    self.assertEqual(code, proc.returncode, proc.stdout + proc.stderr)
                    self.assertEqual(before, index.read_bytes())
                    self.assertEqual([], list(self.scratch.iterdir()))

    def test_queue_file_left_on_disk_after_staged_deletion_blocks(self):
        for name in ("INBOX.md", "REVIEW.md"):
            with self.subTest(name=name):
                (self.repo / name).write_text("x\n", encoding="utf-8", newline="\n")
                self.git("add", name)
                # Seed the tracked queue file without the hook under test.
                self.git("-c", "core.hooksPath=.git/hooks", "commit", "-qm", "seed")
                self.git("rm", "-q", "--cached", name)
                self.assert_blocked("hygiene")
                (self.repo / name).unlink()
                self.git("commit", "-qm", "deleted")

    def test_root_env_supports_git_dir_without_outer_discovery(self):
        base = self.repo.parent / "git-dir-cases"
        outer = base / "outer"
        sub = outer / "sub"
        moved_git = base / "moved.git"
        start_dir = base / "runner"
        sub.mkdir(parents=True)
        start_dir.mkdir(parents=True)
        self.git("init", "-q", cwd=outer)
        (outer / "outer.txt").write_text("outer\n", encoding="utf-8", newline="\n")
        self.git("add", "outer.txt", cwd=outer)

        (sub / "inner.txt").write_text("inner\n", encoding="utf-8", newline="\n")
        env_init = {
            **self.env,
            "GIT_DIR": str(moved_git),
            "GIT_WORK_TREE": str(sub),
        }
        self.git("init", "-q", cwd=sub, env=env_init)
        self.git("add", "inner.txt", cwd=sub, env=env_init)

        abs_env = build_root_env(sub, base_env=env_init, start_dir=start_dir)
        self.assertEqual(["inner.txt"], list_repo_files(sub, abs_env))

        rel_env_in = {
            **self.env,
            "GIT_DIR": os.path.relpath(moved_git, start_dir),
            "GIT_WORK_TREE": os.path.relpath(sub, start_dir),
        }
        rel_env = build_root_env(sub, base_env=rel_env_in, start_dir=start_dir)
        self.assertEqual(["inner.txt"], list_repo_files(sub, rel_env))

        no_git_env = build_root_env(sub, base_env=self.env, start_dir=start_dir)
        with self.assertRaises(RuntimeError) as caught:
            list_repo_files(sub, no_git_env)
        self.assertIn("exit code 128", str(caught.exception))
        self.assertIn("fatal:", str(caught.exception))

    def test_root_env_prefers_own_dot_git_over_inherited_git_dir(self):
        other = self.repo.parent / "other-repo"
        other.mkdir()
        self.git("init", "-q", cwd=other)
        (other / "other.txt").write_text("other\n", encoding="utf-8", newline="\n")
        self.git("add", "other.txt", cwd=other)

        own = self.repo.parent / "own-repo"
        own.mkdir()
        self.git("init", "-q", cwd=own)
        (own / "own.txt").write_text("own\n", encoding="utf-8", newline="\n")
        self.git("add", "own.txt", cwd=own)
        self.git("commit", "-qm", "own", cwd=own)

        linked = self.repo.parent / "own-linked"
        self.git("worktree", "add", "-q", "--detach", str(linked), cwd=own)

        inherited = {
            **self.env,
            "GIT_DIR": str(other / ".git"),
            "GIT_WORK_TREE": str(other),
        }
        for checkout, expected in ((own, "own.txt"), (linked, "own.txt")):
            with self.subTest(checkout=checkout.name):
                env = build_root_env(checkout, base_env=inherited)
                self.assertEqual([expected], list_repo_files(checkout, env))

    def test_list_repo_files_surfaces_git_stderr_and_exit_code(self):
        broken_dir = self.repo.parent / "missing.git"
        broken_env = {
            **self.env,
            "GIT_DIR": str(broken_dir),
            "GIT_WORK_TREE": str(self.repo),
        }
        with self.assertRaises(RuntimeError) as caught:
            list_repo_files(self.repo, broken_env)
        self.assertIn("exit code 128", str(caught.exception))
        self.assertIn("fatal:", str(caught.exception))

    def test_effective_tracked_eol_ignores_local_info_attributes(self):
        linked = self.repo.parent / "attr-linked"
        self.git("worktree", "add", "-q", "--detach", str(linked))
        info_attrs = self.repo / ".git" / "info" / "attributes"
        info_attrs.parent.mkdir(parents=True, exist_ok=True)
        info_bytes = b".githooks/pre-commit eol=crlf\n"
        info_attrs.write_bytes(info_bytes)

        for target in (self.repo, linked):
            with self.subTest(case="good-with-local-crlf", target=target.name):
                env = build_root_env(target, base_env=self.env)
                self.assertEqual(
                    "lf", effective_tracked_eol(target, env, self.env)
                )
        self.assertEqual(info_bytes, info_attrs.read_bytes())

        (self.repo / ".gitattributes").write_text(
            ".githooks/pre-commit eol=lf\n.githooks/* eol=crlf\n",
            encoding="utf-8",
            newline="\n",
        )
        self.git("add", ".gitattributes")
        self.git("commit", "-qm", "override eol")
        new_head = self.git("rev-parse", "HEAD").strip()
        self.git("checkout", "-q", new_head, cwd=linked)
        override_bytes = b".githooks/pre-commit eol=lf\n"
        info_attrs.write_bytes(override_bytes)

        for target in (self.repo, linked):
            with self.subTest(case="bad-with-local-lf", target=target.name):
                env = build_root_env(target, base_env=self.env)
                self.assertEqual(
                    "crlf", effective_tracked_eol(target, env, self.env)
                )
        self.assertEqual(override_bytes, info_attrs.read_bytes())

        (self.repo / ".gitattributes").write_text(
            ".githooks/pre-commit eol=lf\n",
            encoding="utf-8",
            newline="\n",
        )
        (self.repo / ".githooks" / ".gitattributes").write_text(
            "pre-commit eol=crlf\n",
            encoding="utf-8",
            newline="\n",
        )
        self.git("add", ".gitattributes", ".githooks/.gitattributes")
        self.git("commit", "-qm", "nested override eol")
        nested_head = self.git("rev-parse", "HEAD").strip()
        self.git("checkout", "-q", nested_head, cwd=linked)
        for target in (self.repo, linked):
            with self.subTest(case="nested-override-with-local-lf", target=target.name):
                env = build_root_env(target, base_env=self.env)
                self.assertEqual(
                    "crlf", effective_tracked_eol(target, env, self.env)
                )

    def test_setup_uses_git_dir_and_surfaces_ls_files_errors(self):
        base = self.repo.parent / "setup-cases"
        checkout = base / "checkout"
        moved_git = base / "moved.git"
        checkout.mkdir(parents=True)
        (checkout / "AGENTS.md").write_text("# Rules\n", encoding="utf-8", newline="\n")
        (checkout / ".gitattributes").write_text(
            ".githooks/pre-commit eol=lf\n", encoding="utf-8", newline="\n"
        )
        (checkout / ".githooks").mkdir()
        (checkout / ".githooks" / "pre-commit").write_text(
            "#!/bin/sh\nexit 0\n", encoding="utf-8", newline="\n"
        )
        env_init = {
            **self.env,
            "GIT_DIR": str(moved_git),
            "GIT_WORK_TREE": str(checkout),
        }
        init_isolated_repo(checkout, env_init)
        run_git_checked(["-C", str(checkout), "add", "-A"], env_init)

        with mock.patch.object(sys.modules[__name__], "ROOT", checkout):
            with mock.patch.dict(
                os.environ,
                {"GIT_DIR": str(moved_git), "GIT_WORK_TREE": str(checkout)},
            ):
                case = PreCommitHookTests("test_intent_to_add_file_is_not_judged")
                case.setUp()
                try:
                    self.assertTrue((case.repo / "AGENTS.md").is_file())
                finally:
                    case.doCleanups()

            with mock.patch.dict(
                os.environ,
                {"GIT_DIR": str(base / "missing.git"), "GIT_WORK_TREE": str(checkout)},
            ):
                bad_case = PreCommitHookTests("test_intent_to_add_file_is_not_judged")
                with self.assertRaises(RuntimeError) as caught:
                    bad_case.setUp()
                self.assertIn("git ls-files failed with exit code 128:", str(caught.exception))
                self.assertIn("fatal:", str(caught.exception))

    def test_linked_worktree_check_rejects_overridden_eol_despite_info_attributes(self):
        fake_root = self.repo.parent / "fake-root"
        fake_root.mkdir()
        init_isolated_repo(fake_root, self.env)
        (fake_root / ".githooks").mkdir()
        hook = fake_root / ".githooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8", newline="\n")
        if os.name != "nt":
            hook.chmod(0o755)
        (fake_root / ".gitattributes").write_text(
            ".githooks/pre-commit eol=lf\n.githooks/* eol=crlf\n",
            encoding="utf-8",
            newline="\n",
        )
        run_git_checked(["-C", str(fake_root), "add", ".githooks/pre-commit", ".gitattributes"], self.env)
        run_git_checked(
            ["-C", str(fake_root), "update-index", "--chmod=+x", ".githooks/pre-commit"],
            self.env,
        )
        run_git_checked(["-C", str(fake_root), "commit", "-qm", "seed"], self.env)
        info_attrs = fake_root / ".git" / "info" / "attributes"
        info_attrs.parent.mkdir(parents=True, exist_ok=True)
        info_attrs.write_bytes(b".githooks/pre-commit eol=lf\n")

        with mock.patch.object(sys.modules[__name__], "ROOT", fake_root):
            case = PreCommitHookTests("test_linked_worktree_judges_its_own_index")
            case.setUp()
            try:
                with self.assertRaises(AssertionError) as caught:
                    case.test_linked_worktree_judges_its_own_index()
                self.assertIn("crlf", str(caught.exception))
            finally:
                case.doCleanups()

    def test_xdg_ignore_non_utf8_names_symlinks_and_damaged_git_are_handled(self):
        base = self.repo.parent / "edge-cases"
        xdg = base / "xdg"
        (xdg / "git").mkdir(parents=True)
        (xdg / "git" / "ignore").write_text(
            ".gitattributes\n*.txt\n", encoding="utf-8", newline="\n"
        )
        env_xdg = {**self.env, "XDG_CONFIG_HOME": str(xdg)}

        r1 = base / "r1"
        r1.mkdir()
        init_isolated_repo(r1, env_xdg)
        (r1 / ".gitattributes").write_text(
            ".githooks/pre-commit eol=lf\n", encoding="utf-8", newline="\n"
        )
        (r1 / "note.txt").write_text("hi\n", encoding="utf-8", newline="\n")
        run_git_checked(["-C", str(r1), "add", ".gitattributes", "note.txt"], env_xdg)
        self.assertEqual(
            "lf",
            effective_tracked_eol(r1, build_root_env(r1, base_env=env_xdg), clean_git_env(env_xdg)),
        )

        # Non-UTF-8 filename decoded via os.fsdecode instead of replacement char
        if os.name != "nt":
            bad_name = os.fsencode("docs/bad") + b"\xff.txt"
            (r1 / "docs").mkdir()
            with open(os.fsencode(str(r1)) + b"/" + bad_name, "wb") as handle:
                handle.write(b"x\n")
            run_git_checked([b"-C", os.fsencode(str(r1)), b"add", bad_name], env_xdg)
            files = list_repo_files(r1, build_root_env(r1, base_env=env_xdg))
            self.assertIn(os.fsdecode(bad_name), files)

        # Conflicted nested docs/.gitattributes does not crash effective_tracked_eol
        self.git("checkout", "-qb", "attr-side")
        (self.repo / "docs" / ".gitattributes").write_text(
            "* text=auto\n", encoding="utf-8", newline="\n"
        )
        self.git("add", "docs/.gitattributes")
        self.git("commit", "-qm", "side")
        self.git("checkout", "-q", "-")
        (self.repo / "docs" / ".gitattributes").write_text(
            "* -text\n", encoding="utf-8", newline="\n"
        )
        self.git("add", "docs/.gitattributes")
        self.git("commit", "-qm", "main")
        self.git("merge", "attr-side", code=1)
        self.assertEqual(
            "lf",
            effective_tracked_eol(self.repo, build_root_env(self.repo, base_env=self.env), self.env),
        )
        self.git("merge", "--abort")

        # Conflicted .githooks/.gitattributes uses stage 2 (our side), ignoring unstaged working tree
        self.git("checkout", "-qb", "hook-attr-side")
        (self.repo / ".githooks" / ".gitattributes").write_text(
            "pre-commit eol=lf\n", encoding="utf-8", newline="\n"
        )
        self.git("add", ".githooks/.gitattributes")
        self.git("commit", "-qm", "hook attr side")
        self.git("checkout", "-q", "-")
        (self.repo / ".githooks" / ".gitattributes").write_text(
            "pre-commit eol=crlf\n", encoding="utf-8", newline="\n"
        )
        self.git("add", ".githooks/.gitattributes")
        self.git("commit", "-qm", "hook attr main")
        self.git("merge", "hook-attr-side", code=1)
        (self.repo / ".githooks" / ".gitattributes").write_text(
            "pre-commit eol=lf\n", encoding="utf-8", newline="\n"
        )
        self.assertEqual(
            "crlf",
            effective_tracked_eol(self.repo, build_root_env(self.repo, base_env=self.env), self.env),
        )
        self.git("merge", "--abort")

        # Symlink in relative GIT_DIR is not collapsed lexically
        if os.name != "nt":
            sbase = base / "sym"
            (sbase / "real" / "sub").mkdir(parents=True)
            (sbase / "decoy.git").mkdir(parents=True)
            init_isolated_repo(sbase / "decoy.git", self.env)
            right_git = sbase / "real" / "right.git"
            work = sbase / "work"
            work.mkdir()
            (work / "right.txt").write_text("r\n", encoding="utf-8", newline="\n")
            env_right = {**self.env, "GIT_DIR": str(right_git), "GIT_WORK_TREE": str(work)}
            init_isolated_repo(work, env_right)
            run_git_checked(["-C", str(work), "add", "right.txt"], env_right)
            (sbase / "link").symlink_to(sbase / "real" / "sub")
            sym_env = build_root_env(
                work,
                base_env={**self.env, "GIT_DIR": "link/../right.git", "GIT_WORK_TREE": str(work)},
                start_dir=sbase,
            )
            self.assertEqual(["right.txt"], list_repo_files(work, sym_env))

        # Damaged own .git (no HEAD) inside outer repo does not fall through
        outer = base / "outer-damaged"
        inner = outer / "inner"
        inner.mkdir(parents=True)
        init_isolated_repo(outer, self.env)
        (outer / "outer.txt").write_text("o\n", encoding="utf-8", newline="\n")
        run_git_checked(["-C", str(outer), "add", "outer.txt"], self.env)
        init_isolated_repo(inner, self.env)
        (inner / ".git" / "HEAD").unlink()
        with self.assertRaises(RuntimeError) as caught:
            list_repo_files(inner, build_root_env(inner, base_env=self.env))
        self.assertIn("git ls-files failed with exit code 128:", str(caught.exception))
        self.assertIn("fatal:", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
