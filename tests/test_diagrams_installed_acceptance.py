"""QA acceptance tests of the `diagrams` skill on an installed machine (issue #184, decision record 0016, AC2, AC3, AC7).

The real install.sh, status.sh and uninstall.sh run with a temporary HOME passed only to their subprocesses. After one
install of both targets the hidden skill is linked on both skill paths with its Codex policy, only the installed `dev`,
`architect`, `qa` and their generated reviewers cite it (Claude Markdown and the `developer_instructions` Codex loads),
the installed global instructions carry nothing of it (decision 13), status.sh reports it as ok, and uninstalling one
target removes only that target's link. The upgrade case clones this repository at the main commit the change started
from, installs it, moves to the committed HEAD the way `git pull` would and reruns install.sh as Upgrade note 20 says:
the skill is linked and the five Codex agent copies whose Knowledge changed are refreshed, without backups. It
exercises the committed HEAD and skips when the base commit is not available (shallow clones).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from test_codex_target import CodexTestCase
from test_role_knowledge_skills import frontmatter
from test_upgrade_acceptance import git

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    tomllib = None

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL = "diagrams"
CLAUDE_LINK = f".claude/skills/{SKILL}"
CODEX_LINK = f".agents/skills/{SKILL}"
LINKS = (CLAUDE_LINK, CODEX_LINK)
CITATION = re.compile(rf"\b[Tt]he `{SKILL}` skill\b")
CITING_AGENTS = {"dev", "dev-reviewer", "architect", "architect-reviewer", "qa"}
INSTRUCTIONS = (".claude/CLAUDE.md", ".codex/AGENTS.md")
# The main commit this change started from (issue #184): it has no `diagrams` skill.
BASE_COMMIT = "56825eea248a319c980e1b6cebf49e6389c9f9f9"
# The Codex agent copies Upgrade note 20 says the rerun refreshes.
REFRESHED = ("architect", "architect-reviewer", "dev", "dev-reviewer", "qa")
BACKUPS = ".ifdev-ai-tools/backups"
COPY = re.compile(r"\.codex/agents/.+\.toml")
STATUS_LINE = re.compile(r"(?m)^(\S+)\s+~/(\S+)$")


class InstalledDiagramsTests(CodexTestCase):
    def test_install_links_a_hidden_skill_cited_only_by_its_roles_and_uninstall_removes_each_target(self) -> None:
        if tomllib is None:
            self.skipTest("tomllib needs Python 3.11+")

        self.assert_ok(self.install("--target", "all"))

        for rel in LINKS:
            with self.subTest(installed=rel):
                link = self.home / rel
                self.assertTrue(link.is_symlink())
                self.assertEqual(os.readlink(link), str(self.repo_real / f"core/skills/{SKILL}"))
                self.assertIs(frontmatter((link / "SKILL.md").read_text(encoding="utf-8"))["disable-model-invocation"],
                              True)
                self.assertEqual(yaml.safe_load((link / "agents/openai.yaml").read_text(encoding="utf-8")),
                                 {"policy": {"allow_implicit_invocation": False}})
                self.assertFalse((link / "references").exists())

        installed = {
            "claude": {path.stem: path.read_text(encoding="utf-8")
                       for path in sorted((self.home / ".claude/agents").glob("*.md"))},
            "codex": {path.stem: tomllib.loads(path.read_text(encoding="utf-8"))["developer_instructions"]
                      for path in sorted((self.home / ".codex/agents").glob("*.toml"))},
        }

        for target, agents in installed.items():
            with self.subTest(target=target):
                self.assertEqual({name for name, text in agents.items() if CITATION.search(text)}, CITING_AGENTS)
                self.assertEqual({name for name, text in agents.items() if "met no diagram trigger" in text}, {"dev"})

        for rel in INSTRUCTIONS:
            with self.subTest(instructions=rel):
                self.assertNotIn("diagram", (self.home / rel).read_text(encoding="utf-8").lower())

        status = self.run_script("status.sh")

        self.assertEqual(status.returncode, 0, status.stdout + status.stderr)
        for rel in LINKS:
            with self.subTest(status=rel):
                self.assertRegex(status.stdout, rf"(?m)^ok\s+~/{re.escape(rel)}$")

        self.assert_ok(self.run_script("uninstall.sh", "--target", "codex"))

        self.assert_absent(self.home / CODEX_LINK)
        self.assertTrue((self.home / CLAUDE_LINK).is_symlink())

        self.assert_ok(self.run_script("uninstall.sh", "--target", "claude"))

        self.assert_absent(self.home / CLAUDE_LINK)


class DiagramsUpgradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if subprocess.run(["git", "-C", str(REPO_ROOT), "cat-file", "-e", f"{BASE_COMMIT}^{{commit}}"]).returncode:
            raise unittest.SkipTest(f"commit {BASE_COMMIT} is not available in this clone")
        cls.head = git(REPO_ROOT, "rev-parse", "HEAD")

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="ifdev-ai-tools-diagrams-upgrade-"))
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
        return {match[2]: match[1] for match in STATUS_LINE.finditer(output)}

    def test_rerunning_the_installer_after_git_pull_links_the_skill_and_refreshes_the_five_copies(self) -> None:
        self.assert_ok(self.run_script("install.sh", "--target", "all"))
        git(self.repo, "checkout", "--quiet", "--detach", self.head)
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")

        # Before the rerun: the Codex copies keep the earlier Knowledge, so they cite a skill that is not linked yet.
        before = self.run_script("status.sh")
        states = self.status_of(before.stdout)

        self.assertEqual(before.returncode, 1, before.stdout + before.stderr)

        for rel in LINKS:
            with self.subTest(missing=rel):
                self.assertEqual(states.get(rel), "missing")

        for role in REFRESHED:
            with self.subTest(outdated=role):
                self.assertEqual(states.get(f".codex/agents/{role}.toml"), "outdated")

        self.assertLessEqual(set(states.values()), {"ok", "missing", "outdated"}, before.stdout)
        pending = [rel for rel, state in states.items() if state != "ok"]
        copied = sum(1 for rel in pending if COPY.fullmatch(rel))

        # The rerun Upgrade note 20 asks for: a bare install.sh reinstalls the recorded targets.
        rerun = self.run_script("install.sh")

        self.assert_ok(rerun)
        self.assertRegex(rerun.stdout, rf"done: {len(pending) - copied} linked, {copied} copied, 0 backed up,"
                                       rf" {len(states) - len(pending)} unchanged, \d+ retired removed")
        self.assertFalse((self.home / BACKUPS).exists())

        for rel in LINKS:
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
                self.assertRegex(copy.read_text(encoding="utf-8"), CITATION)

        after = self.run_script("status.sh")

        self.assert_ok(after)
        self.assertEqual(set(self.status_of(after.stdout).values()), {"ok"}, after.stdout)


if __name__ == "__main__":
    unittest.main()
