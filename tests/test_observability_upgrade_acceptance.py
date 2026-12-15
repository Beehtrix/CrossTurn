"""QA acceptance test of the Upgrade note of the `observability-review` skill (issue #167, AC12 and AC22).

A temporary clone of this repository is checked out at the main commit these slices were merged with, installed for
both targets with that commit's own install.sh into a temporary HOME, then moved to the committed HEAD the way
`git pull` would. Until the installer runs again, status.sh reports the new skill as missing and the six Codex agent
copies whose Knowledge changed as outdated; a bare rerun of install.sh, as the Upgrade note says, links the skill for
both targets and refreshes those copies, without backups. The developer's HOME is never used; the test exercises the
committed HEAD and skips when the base commit is not available (shallow clones).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_upgrade_acceptance import git

REPO_ROOT = Path(__file__).resolve().parent.parent
# A main commit from before these slices. Later changes to main may add, move or retire other items between it and
# HEAD, so the test derives the installer's counts from what status.sh reports before the rerun and pins only what
# this change adds: the skill's links are among the missing ones and the six copies among the outdated ones.
BASE_COMMIT = "9585698fe91ec024c8c7907464ad0f40e71547ec"
SKILL = "observability-review"
SKILL_LINKS = (f".claude/skills/{SKILL}", f".agents/skills/{SKILL}")
# The Codex agent copies the Upgrade note says the rerun refreshes: the roles whose Knowledge or description changed.
REFRESHED = ("analyst", "architect", "architect-reviewer", "dev", "dev-reviewer", "qa")
BACKUPS = ".ifdev-ai-tools/backups"
# The destinations the installer copies instead of linking (`is_copied_destination`): the Codex custom agents.
COPY = re.compile(r"\.codex/agents/.+\.toml")
TRIGGER = f"   - `{SKILL}`: a new service, job, asynchronous processing or external integration"


class ObservabilityUpgradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if subprocess.run(["git", "-C", str(REPO_ROOT), "cat-file", "-e", f"{BASE_COMMIT}^{{commit}}"]).returncode:
            raise unittest.SkipTest(f"commit {BASE_COMMIT} is not available in this clone")
        cls.head = git(REPO_ROOT, "rev-parse", "HEAD")

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="ifdev-ai-tools-observability-upgrade-"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.repo = self.tmp / "checkout"
        git(self.tmp, "clone", "--quiet", "--no-checkout", str(REPO_ROOT), str(self.repo))
        git(self.repo, "checkout", "--quiet", "--detach", BASE_COMMIT)
        self.repo_real = self.repo.resolve()
        self.home = self.tmp / "home"
        self.home.mkdir()
        # Not writable by the group whatever the umask: the installer refuses such a home for the settings file.
        self.home.chmod(0o755)

    def run_script(self, name: str, *args: str) -> subprocess.CompletedProcess:
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(self.home)}
        return subprocess.run(["bash", str(self.repo / "scripts" / name), *args], env=env, cwd=self.tmp,
                              capture_output=True, text=True, timeout=120)

    def assert_ok(self, result: subprocess.CompletedProcess) -> None:
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def status_of(self, output: str) -> dict[str, str]:
        return {match[2]: match[1] for match in re.finditer(r"(?m)^(\S+)\s+~/(\S+)$", output)}

    def test_rerunning_the_installer_after_git_pull_links_the_skill_and_refreshes_the_codex_copies(self) -> None:
        self.assert_ok(self.run_script("install.sh", "--target", "all"))
        git(self.repo, "checkout", "--quiet", "--detach", self.head)
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")

        # Before the rerun: the instructions, links to this checkout, already carry the trigger, while the skill they
        # name is missing and the Codex copies keep the earlier Knowledge.
        for rel in (".claude/CLAUDE.md", ".codex/AGENTS.md"):
            with self.subTest(instructions=rel):
                self.assertEqual((self.home / rel).read_text(encoding="utf-8").count(TRIGGER), 1)

        before = self.run_script("status.sh")
        states = self.status_of(before.stdout)

        self.assertEqual(before.returncode, 1, before.stdout + before.stderr)

        for rel in SKILL_LINKS:
            with self.subTest(missing=rel):
                self.assertEqual(states.get(rel), "missing")

        for role in REFRESHED:
            with self.subTest(outdated=role):
                self.assertEqual(states.get(f".codex/agents/{role}.toml"), "outdated")

        # Only states the rerun resolves without a backup: a modified, foreign or broken item would be backed up.
        self.assertLessEqual(set(states.values()), {"ok", "missing", "outdated"}, before.stdout)
        pending = [rel for rel, state in states.items() if state != "ok"]
        copied = sum(1 for rel in pending if COPY.fullmatch(rel))
        linked = len(pending) - copied

        # The rerun the Upgrade note asks for: a bare install.sh reinstalls the recorded targets.
        rerun = self.run_script("install.sh")

        self.assert_ok(rerun)
        self.assertRegex(rerun.stdout, rf"done: {linked} linked, {copied} copied, 0 backed up,"
                                       rf" {len(states) - len(pending)} unchanged, \d+ retired removed")
        self.assertFalse((self.home / BACKUPS).exists())

        for rel in SKILL_LINKS:
            with self.subTest(linked=rel):
                link = self.home / rel
                self.assertTrue(link.is_symlink())
                self.assertEqual(os.readlink(link), str(self.repo_real / f"core/skills/{SKILL}"))
                self.assertTrue((link / "SKILL.md").is_file())

        for role in REFRESHED:
            with self.subTest(copy=role):
                copy = self.home / f".codex/agents/{role}.toml"
                self.assertFalse(copy.is_symlink())
                self.assertEqual(copy.read_bytes(), (self.repo / f"dist/codex/agents/{role}.toml").read_bytes())
                self.assertIn("the observability step of the `devops` skill", copy.read_text(encoding="utf-8"))

        after = self.run_script("status.sh")

        self.assert_ok(after)
        self.assertEqual({state for state in self.status_of(after.stdout).values()}, {"ok"}, after.stdout)


if __name__ == "__main__":
    unittest.main()
