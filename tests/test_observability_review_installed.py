"""The `observability-review` skill on an installed machine (issue #167, slice H2 of decision record 0012, AC12).

The real install.sh, status.sh and uninstall.sh run with a temporary HOME passed only to their subprocesses: the skill is
linked for both targets, reported as ok, and removed with the rest of the toolkit.
"""

from __future__ import annotations

import os
import re
import unittest

from test_codex_target import CodexTestCase

SKILL = "observability-review"
LINKS = (f".claude/skills/{SKILL}", f".agents/skills/{SKILL}")


class InstalledObservabilityReviewTests(CodexTestCase):
    def test_install_links_the_skill_for_both_targets_status_reports_it_and_uninstall_removes_it(self) -> None:
        self.assert_ok(self.install("--target", "all"))

        for rel in LINKS:
            with self.subTest(installed=rel):
                link = self.home / rel
                self.assertTrue(link.is_symlink())
                self.assertEqual(os.readlink(link), str(self.repo_real / f"core/skills/{SKILL}"))
                self.assertTrue((link / "SKILL.md").is_file())
                self.assertTrue((link / "agents/openai.yaml").is_file())

        status = self.run_script("status.sh")

        self.assertEqual(status.returncode, 0, status.stdout + status.stderr)
        for rel in LINKS:
            with self.subTest(status=rel):
                self.assertRegex(status.stdout, rf"(?m)^ok\s+~/{re.escape(rel)}$")

        self.assert_ok(self.run_script("uninstall.sh", "--target", "all"))

        for rel in LINKS:
            with self.subTest(uninstalled=rel):
                self.assert_absent(self.home / rel)


if __name__ == "__main__":
    unittest.main()
