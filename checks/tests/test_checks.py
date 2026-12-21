import datetime
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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

    def write_card(self, root, body, status="active", project="one"):
        (root / "products" / "alpha").mkdir(parents=True, exist_ok=True)
        (root / "PROJECTS.md").write_text(
            "# Projects\n\n"
            "## alpha\n"
            "Product: Alpha product.\n\n"
            f"### alpha / {project}   [{status}]\n" + body,
            encoding="utf-8",
            newline="\n",
        )

    def assert_check_fails(self, name, root, reason):
        check = dict(run.CHECKS)[name]
        with self.assertRaises(run.CheckFailure) as caught:
            check(root)
        self.assertIn(reason, str(caught.exception))

    def test_cards_broken_fixture_rejects_parked_question(self):
        root = self.temp_root()
        (root / "products" / "alpha").mkdir(parents=True)
        (root / "PROJECTS.md").write_text(
            "# Projects\n\n"
            "## alpha\n"
            "Product: Alpha product.\n\n"
            "### alpha / one   [parked]\n"
            "Goal: g\n"
            "Why: w\n"
            "Done when: d\n"
            "Now: n · Needs you: Should this stay?\n"
            "Updated: 2020-01-01\n",
            encoding="utf-8",
            newline="\n",
        )
        self.assert_check_fails("cards", root, "parked card must be `nothing`")

    def test_cards_accepts_instruction_without_question_mark(self):
        root = self.temp_root()
        (root / "products" / "alpha").mkdir(parents=True)
        (root / "PROJECTS.md").write_text(
            "# Projects\n\n"
            "## alpha\n"
            "Product: Alpha product.\n\n"
            "### alpha / one   [active]\n"
            "Goal: g\n"
            "Why: w\n"
            "Done when: d\n"
            "Now: n · Needs you: Try saving with a real photo later\n"
            "Updated: 2020-01-01\n",
            encoding="utf-8",
            newline="\n",
        )
        self.assertIsNone(run.check_cards(root))

    def test_cards_rejects_product_with_only_a_plans_folder(self):
        root = self.temp_root()
        (root / "plans" / "alpha").mkdir(parents=True)
        (root / "PROJECTS.md").write_text(
            "# Projects\n\n"
            "## alpha\n"
            "Product: Alpha product.\n\n"
            "### alpha / one   [active]\n"
            "Goal: g\n"
            "Why: w\n"
            "Done when: d\n"
            "Now: n · Needs you: nothing\n"
            "Updated: 2020-01-01\n",
            encoding="utf-8",
            newline="\n",
        )
        self.assert_check_fails(
            "cards", root, "create `products/alpha/`"
        )

    def test_cards_rejects_product_with_only_a_decision_file(self):
        root = self.temp_root()
        (root / "decisions").mkdir()
        (root / "decisions" / "alpha.md").write_text(
            "# alpha decisions\n", encoding="utf-8", newline="\n"
        )
        (root / "PROJECTS.md").write_text(
            "# Projects\n\n"
            "## alpha\n"
            "Product: Alpha product.\n\n"
            "### alpha / one   [active]\n"
            "Goal: g\n"
            "Why: w\n"
            "Done when: d\n"
            "Now: n · Needs you: nothing\n"
            "Updated: 2020-01-01\n",
            encoding="utf-8",
            newline="\n",
        )
        self.assert_check_fails("cards", root, "create `products/alpha/`")

    def test_cards_accepts_product_homed_in_root_repository(self):
        root = self.temp_root()
        (root / "PROJECTS.md").write_text(
            "# Projects\n\n"
            "## workspace-setup\n"
            "Product: Workspace setup in this root repository.\n\n"
            "### workspace-setup / remove-decisions   [active]\n"
            "Goal: g\n"
            "Why: w\n"
            "Done when: d\n"
            "Now: n · Needs you: nothing\n"
            "Updated: 2020-01-01\n",
            encoding="utf-8",
            newline="\n",
        )
        self.assertIsNone(run.check_cards(root))

    def test_cards_accepts_three_active_projects(self):
        root = self.temp_root()
        (root / "products" / "alpha").mkdir(parents=True)
        cards = "".join(
            f"### alpha / {name}   [active]\n"
            "Goal: g\n"
            "Why: w\n"
            "Done when: d\n"
            "Now: n · Needs you: nothing\n"
            "Updated: 2020-01-01\n\n"
            for name in ("one", "two", "three")
        )
        (root / "PROJECTS.md").write_text(
            "# Projects\n\n## alpha\nProduct: Alpha product.\n\n" + cards,
            encoding="utf-8",
            newline="\n",
        )
        self.assertIsNone(run.check_cards(root))

    def test_cards_broken_fixture_asks_which_project_to_park(self):
        root = self.temp_root()
        (root / "products" / "alpha").mkdir(parents=True)
        cards = "".join(
            f"### alpha / {name}   [active]\n"
            "Goal: g\n"
            "Why: w\n"
            "Done when: d\n"
            "Now: n · Needs you: nothing\n"
            "Updated: 2020-01-01\n\n"
            for name in ("one", "two", "three", "four")
        )
        (root / "PROJECTS.md").write_text(
            "# Projects\n\n## alpha\nProduct: Alpha product.\n\n" + cards,
            encoding="utf-8",
            newline="\n",
        )
        self.assert_check_fails(
            "cards",
            root,
            "PROJECTS.md has 4 active cards; at most 3 may be active. "
            "Ask the user which active project to park; never park one yourself.",
        )

    def test_cards_broken_fixture_shows_the_card_template(self):
        root = self.temp_root()
        (root / "products" / "alpha").mkdir(parents=True)
        (root / "PROJECTS.md").write_text(
            "# Projects\n\n"
            "## alpha\n"
            "Product: Alpha product.\n\n"
            "### alpha / one   [active]\n"
            "Goal: g\n"
            "Why: w\n"
            "Done when: d\n"
            "Status: n\n",
            encoding="utf-8",
            newline="\n",
        )
        self.assert_check_fails(
            "cards", root, "### <product> / <kebab-project>   [active|parked]"
        )

    def test_cards_accepts_updated_line(self):
        root = self.temp_root()
        self.write_card(
            root,
            "Goal: g\n"
            "Why: w\n"
            "Done when: d\n"
            "Now: n · Needs you: nothing\n"
            "Updated: 2026-12-13\n",
        )
        self.assertIsNone(
            run.check_cards(root, today=datetime.date(2026, 12, 13))
        )

    def test_cards_rejects_missing_updated_line(self):
        root = self.temp_root()
        self.write_card(
            root,
            "Goal: g\n"
            "Why: w\n"
            "Done when: d\n"
            "Now: n · Needs you: nothing\n",
        )
        with self.assertRaises(run.CheckFailure) as caught:
            run.check_cards(root, today=datetime.date(2026, 12, 13))
        self.assertIn(
            "card `alpha / one` must have one `Updated: YYYY-MM-DD` line "
            "directly after its `Now:` line; add `Updated: 2026-12-13`",
            str(caught.exception),
        )

    def test_cards_rejects_bad_updated_date(self):
        for value in ("2026-02-30", "13/12/2026"):
            with self.subTest(value=value):
                root = self.temp_root()
                self.write_card(
                    root,
                    "Goal: g\n"
                    "Why: w\n"
                    "Done when: d\n"
                    "Now: n · Needs you: nothing\n"
                    f"Updated: {value}\n",
                )
                self.assert_check_fails(
                    "cards", root, "`Updated` must be a real ISO date as "
                    "`Updated: YYYY-MM-DD`"
                )

    def test_cards_rejects_future_updated_date(self):
        root = self.temp_root()
        self.write_card(
            root,
            "Goal: g\n"
            "Why: w\n"
            "Done when: d\n"
            "Now: n · Needs you: nothing\n"
            "Updated: 2999-01-01\n",
        )
        with self.assertRaises(run.CheckFailure) as caught:
            run.check_cards(root, today=datetime.date(2026, 12, 13))
        self.assertIn(
            "`Updated` date `2999-01-01` is later than today (`2026-12-13`)",
            str(caught.exception),
        )

    def test_cards_rejects_duplicate_updated_line(self):
        root = self.temp_root()
        self.write_card(
            root,
            "Goal: g\n"
            "Why: w\n"
            "Done when: d\n"
            "Now: n · Needs you: nothing\n"
            "Updated: 2026-12-13\n"
            "Updated: 2026-12-12\n",
        )
        with self.assertRaises(run.CheckFailure) as caught:
            run.check_cards(root, today=datetime.date(2026, 12, 13))
        self.assertIn(
            "`Updated` appears more than once; keep exactly one",
            str(caught.exception),
        )

    def test_cards_rejects_updated_before_now(self):
        root = self.temp_root()
        self.write_card(
            root,
            "Goal: g\n"
            "Why: w\n"
            "Done when: d\n"
            "Updated: 2026-12-13\n"
            "Now: n · Needs you: nothing\n",
        )
        with self.assertRaises(run.CheckFailure) as caught:
            run.check_cards(root, today=datetime.date(2026, 12, 13))
        self.assertIn(
            "the `Updated: YYYY-MM-DD` line must come directly after `Now:`, "
            "not elsewhere in the card",
            str(caught.exception),
        )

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
            "/plans/\n/PROJECTS.md\n/LOCAL.md\n/.omp/mcp.json\n",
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

    def test_plans_leftovers_skips_claimed_kept_and_recent(self):
        root = self.temp_root()
        plans = root / "plans"
        plans.mkdir()
        now = 2_000_000_000
        old = now - 10 * 86400
        (root / "PROJECTS.md").write_text(
            "# Projects\n\n"
            "## alpha\n"
            "Product: Alpha product.\n\n"
            "### alpha / beta   [active]\n"
            "Goal: g\n"
            "Why: w\n"
            "Done when: d\n"
            "Now: n · Needs you: nothing\n"
            "Updated: 2020-01-01\n",
            encoding="utf-8",
            newline="\n",
        )
        for name in ("beta", "alpha-beta", "kept", "recent"):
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

    def test_plans_leftovers_parked_card_does_not_claim(self):
        root = self.temp_root()
        plans = root / "plans"
        plans.mkdir()
        now = 2_000_000_000
        old = now - 10 * 86400
        (root / "PROJECTS.md").write_text(
            "# Projects\n\n"
            "## alpha\n"
            "Product: Alpha product.\n\n"
            "### alpha / old-task   [parked]\n"
            "Goal: g\n"
            "Why: w\n"
            "Done when: d\n"
            "Now: n · Needs you: nothing\n"
            "Updated: 2020-01-01\n",
            encoding="utf-8",
            newline="\n",
        )
        folder = plans / "old-task"
        folder.mkdir()
        (folder / "contract.md").write_text("old\n", encoding="utf-8")
        os.utime(folder / "contract.md", (old, old))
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

    def test_real_repository_has_no_docs_ref_failures(self):
        failures = []
        for name, check in run.CHECKS:
            try:
                check(ROOT)
            except run.CheckFailure as exc:
                failures.append(f"{name}: {exc}")
        ref_failures = [failure for failure in failures if failure.startswith("refs: ")]
        self.assertEqual([], ref_failures)
        self.assertEqual(9, len(run.CHECKS))


if __name__ == "__main__":
    unittest.main()
