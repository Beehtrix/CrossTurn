"""Acceptance tests for the link rule as installed and as the validator enforces it (issue #180, independent QA).

The Dev's module (test_link_rule) pins the texts in core/ and calls the validator's check in process. These tests check
what a machine gets: both targets installed into a temporary HOME with the real install.sh, where the `ux` agent of
Claude and of Codex names the rule and the installed `ux-review` skill carries it (AC1 to AC4); and the real
validate.sh on a fixture copy, which refuses a referrer that stops naming the rule, a second definition and a source
without its section (AC5), plus the CHANGELOG entry under Unreleased, Changed. The developer's HOME is never used.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    tomllib = None

from test_codex_target import CodexTestCase
from test_validate import ValidatorTestCase

REPO_ROOT = Path(__file__).resolve().parent.parent
REFERENCE = "the link rule of the `ux-review` skill"
MARKER = "G183"
SOURCE = "core/skills/ux-review/SKILL.md"
# Where each target reads the agents and the skills.
CLAUDE_UX = ".claude/agents/ux.md"
CODEX_UX = ".codex/agents/ux.toml"
SKILL_ROOTS = {"claude": ".claude/skills", "codex": ".agents/skills"}
REVIEWERS = {"claude": ".claude/agents/ux-reviewer.md", "codex": ".codex/agents/ux-reviewer.toml"}


def one_line(text: str) -> str:
    return " ".join(text.split())


def section(text: str, heading: str) -> str:
    return text.split(f"\n{heading}\n", 1)[1].split("\n## ", 1)[0]


class InstalledLinkRuleTests(CodexTestCase):
    """AC1 to AC4 as installed: Claude and Codex together in one temporary HOME."""

    def setUp(self) -> None:
        super().setUp()
        self.install("--target", "claude", "--target", "codex")

    def read_home(self, rel: str) -> str:
        return (self.home / rel).read_text(encoding="utf-8")

    def codex_instructions(self, rel: str) -> str:
        text = self.read_home(rel)

        if tomllib is None:
            return text

        return tomllib.loads(text)["developer_instructions"]

    def test_ac1_the_installed_ux_agent_of_both_targets_follows_the_rule_by_name(self) -> None:
        for target, text in (("claude", self.read_home(CLAUDE_UX)), ("codex", self.codex_instructions(CODEX_UX))):
            with self.subTest(target=target):
                self.assertIn(f"- Links: {REFERENCE}, in every screen and state you design.", text)
                self.assertNotIn(MARKER, text)
                self.assertNotIn("3:1 contrast against the surrounding text", text)

    def test_ac1_the_installed_ux_review_skill_of_both_targets_carries_the_rule(self) -> None:
        for target, root in SKILL_ROOTS.items():
            with self.subTest(target=target):
                skill = self.read_home(f"{root}/ux-review/SKILL.md")
                rule = one_line(section(skill, "## Link rule"))

                self.assertIn("Navigation, menus, cards, buttons and standalone links have no underline.", rule)
                self.assertIn("no underline at rest", rule)
                self.assertIn("at least 3:1 contrast against the surrounding text", rule)
                self.assertIn("a cue that is not color alone", rule)
                self.assertIn("on hover and on keyboard focus, with visible focus kept", rule)
                self.assertIn(MARKER, rule)

    def test_ac1_the_rule_is_defined_once_in_everything_installed(self) -> None:
        installed = [self.home / ".claude/CLAUDE.md", self.home / ".codex/AGENTS.md"]
        installed += sorted((self.home / ".claude/agents").glob("*.md"))
        installed += sorted((self.home / ".codex/agents").glob("*.toml"))
        installed += sorted((self.home / ".claude/rules").glob("*.md"))

        # Each installed skill is a link to its directory, which rglob does not enter from the parent.
        for root in SKILL_ROOTS.values():
            for skill in sorted((self.home / root).iterdir()):
                installed += sorted(skill / path.relative_to(skill.resolve())
                                    for path in skill.resolve().rglob("*") if path.is_file())

        defining = sorted({path.relative_to(self.home).as_posix() for path in installed
                           if MARKER in path.read_text(encoding="utf-8", errors="replace")})

        self.assertEqual(defining, [f"{root}/ux-review/SKILL.md" for root in sorted(SKILL_ROOTS.values())])

    def test_ac1_the_installed_ux_reviewer_of_both_targets_reviews_with_the_skill_that_holds_the_rule(self) -> None:
        texts = {"claude": self.read_home(REVIEWERS["claude"]), "codex": self.codex_instructions(REVIEWERS["codex"])}

        for target, text in texts.items():
            with self.subTest(target=target):
                self.assertIn("Review the diff as the `ux-review` skill describes.", text)
                self.assertTrue((self.home / SKILL_ROOTS[target] / "ux-review/SKILL.md").is_file())

    def test_ac2_the_installed_stack_skills_say_how_to_build_it(self) -> None:
        expected = {
            "web-dev": ("`text-decoration: none`", "at least 3:1 contrast against the surrounding text",
                        "`:hover` and `:focus-visible`", "the focus outline kept"),
            "flutter-dev": ("`TextSpan`", "`TextDecoration.none`", "at least 3:1 contrast against the surrounding text",
                            "on hover", "on keyboard focus", "`WidgetSpan` with a focusable widget"),
        }

        for target, root in SKILL_ROOTS.items():
            for skill, phrases in expected.items():
                text = one_line(self.read_home(f"{root}/{skill}/SKILL.md"))
                bullet = next(part for part in text.split(" - ") if REFERENCE in part)

                for phrase in phrases:
                    with self.subTest(target=target, skill=skill, phrase=phrase):
                        self.assertIn(phrase, bullet)

                with self.subTest(target=target, skill=skill, check="not restated"):
                    self.assertNotIn(MARKER, text)

    def test_ac3_the_installed_review_reports_both_findings(self) -> None:
        for target, root in SKILL_ROOTS.items():
            with self.subTest(target=target):
                rule = one_line(section(self.read_home(f"{root}/ux-review/SKILL.md"), "## Link rule"))
                finding = rule.split("Report as a finding:", 1)[1]

                self.assertIn("a link in running text that differs from it only by color", finding)
                self.assertIn("without the 3:1 contrast or without the cue on hover or focus", finding)
                self.assertIn("an underline on navigation, menus, cards, buttons or standalone links", finding)

    def test_ac4_the_projects_instructions_win_in_the_installed_rule_and_global_instructions(self) -> None:
        for target, root in SKILL_ROOTS.items():
            with self.subTest(target=target):
                rule = one_line(section(self.read_home(f"{root}/ux-review/SKILL.md"), "## Link rule"))

                self.assertIn("The project's instructions, design system or confirmed design take precedence", rule)
                self.assertIn("a project that wants underlined links keeps them", rule)
                self.assertIn("unless the project asks for it", rule)

        for rel in (".claude/CLAUDE.md", ".codex/AGENTS.md"):
            with self.subTest(instructions=rel):
                self.assertRegex(one_line(self.read_home(rel)),
                                 r"The \*\*project's instructions\*\* .*? they take precedence when more specific")


class ValidatorLinkRuleAcceptanceTests(ValidatorTestCase):
    """AC5 end to end: the real validate.sh on a fixture copy of the repository."""

    def test_ac5_a_ux_agent_that_stops_naming_the_rule_fails_validation(self) -> None:
        self.replace("core/agents/ux.md", REFERENCE, "the links guidance")
        self.build()

        self.assert_reported(self.assert_fails_with("validate: FAILED"), "core/agents/ux.md", f"must name {REFERENCE}")

    def test_ac5_a_second_definition_in_a_stack_skill_fails_validation(self) -> None:
        self.append("core/skills/web-dev/SKILL.md", "\nRunning-text links follow technique G183.\n")

        output = self.assert_fails_with("validate: FAILED")

        self.assert_reported(output, "core/skills/web-dev/SKILL.md",
                             f"'{MARKER}' belongs only to the link rule of {SOURCE}; name it instead")

    def test_ac5_a_review_skill_without_its_link_rule_section_fails_validation(self) -> None:
        self.replace(SOURCE, "## Link rule", "## Links")

        self.assert_reported(self.assert_fails_with("validate: FAILED"), SOURCE,
                             "the link rule must be defined in its '## Link rule' section")


class ChangelogLinkRuleTests(unittest.TestCase):
    """AC5: the user-visible change is under Unreleased, Changed."""

    def test_ac5_the_changelog_describes_it_under_unreleased_changed(self) -> None:
        text = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        unreleased = text.split("\n## Unreleased\n", 1)[1].split("\n## ", 1)[0]
        changed = one_line(re.split(r"\n### ", unreleased.split("\n### Changed\n", 1)[1], maxsplit=1)[0])

        self.assertIn("Links have no underline by default", changed)
        self.assertIn("3:1 contrast against the surrounding text", changed)
        self.assertIn("A project's instructions or design system still win", changed)


if __name__ == "__main__":
    unittest.main()
