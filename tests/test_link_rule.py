"""The link rule (issue #180): links have no underline by default, with an accessible exception in running text.

The rule lives once, in the "Link rule" section of the `ux-review` skill, which checks it; the `ux` agent follows it
when designing and the `web-dev` and `flutter-dev` skills say how to build it, each naming it without restating it. The
validator keeps that single source.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import validate  # noqa: E402

SOURCE = "core/skills/ux-review/SKILL.md"
REFERENCE = "the link rule of the `ux-review` skill"
REFERRERS = ("core/agents/ux.md", "core/skills/web-dev/SKILL.md", "core/skills/flutter-dev/SKILL.md")
# The technique that defines the exception: a second definition of the rule would carry it too.
MARKER = "G183"


def read(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


def section(text: str, heading: str) -> str:
    return text.split(f"\n{heading}\n", 1)[1].split("\n## ", 1)[0]


def one_line(text: str) -> str:
    return " ".join(text.split())


class LinkRuleSourceTests(unittest.TestCase):
    """AC1, AC3 and AC4: the rule, the findings and the project's precedence, in the `ux-review` skill."""

    def setUp(self) -> None:
        self.rule = one_line(section(read(SOURCE), "## Link rule"))

    def test_no_underline_on_navigation_menus_cards_buttons_and_standalone_links(self) -> None:
        self.assertIn("Navigation, menus, cards, buttons and standalone links have no underline", self.rule)

    def test_a_link_in_running_text_has_no_underline_at_rest_but_3_to_1_and_a_non_color_cue(self) -> None:
        for phrase in ("no underline at rest", "at least 3:1 contrast against the surrounding text",
                       "a cue that is not color alone", "on hover and on keyboard focus", "visible focus",
                       "WCAG 1.4.1", "technique G183"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.rule)

    def test_the_review_reports_both_findings(self) -> None:
        self.assertRegex(self.rule, r"Report as a finding: a link in running text that differs from it only by color,"
                                    r" without the 3:1 contrast or without the cue on hover or focus;")
        self.assertIn("an underline on navigation, menus, cards, buttons or standalone links", self.rule)

    def test_the_projects_instructions_take_precedence(self) -> None:
        self.assertIn("The project's instructions, design system or confirmed design take precedence", self.rule)
        self.assertIn("a project that wants underlined links keeps them", self.rule)
        self.assertIn("unless the project asks for it", self.rule)

    def test_the_skill_says_the_ux_designer_also_reads_it(self) -> None:
        description = read(SOURCE).split("\n---\n", 1)[0]

        self.assertIn("link rule", description)
        self.assertIn("UX designer", description)


class LinkRuleReferenceTests(unittest.TestCase):
    """AC1 and AC2: the other files name the rule without restating it, and the stack skills say how to build it."""

    def test_each_referrer_names_the_rule(self) -> None:
        for rel in REFERRERS:
            with self.subTest(rel=rel):
                self.assertIn(REFERENCE, read(rel))

    def test_the_ux_agent_follows_it_in_its_knowledge(self) -> None:
        knowledge = section(read("core/agents/ux.md"), "## Knowledge")

        self.assertIn(REFERENCE, knowledge)

    def test_web_dev_says_how_to_apply_it(self) -> None:
        text = one_line(read("core/skills/web-dev/SKILL.md"))
        line = next(sentence for sentence in text.split("- ") if REFERENCE in sentence)

        for phrase in ("`text-decoration: none`", "at least 3:1", "`:hover`", "`:focus-visible`", "focus outline"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, line)

    def test_flutter_dev_has_the_rich_text_note(self) -> None:
        text = one_line(read("core/skills/flutter-dev/SKILL.md"))
        line = next(sentence for sentence in text.split("- ") if REFERENCE in sentence)

        for phrase in ("rich text", "`TextSpan`", "`TextDecoration.none`", "3:1", "hover", "focus",
                       "on the web and desktop, where every link must be reachable by keyboard",
                       "`WidgetSpan` with a focusable widget aligned to the text baseline",
                       "`alignment: PlaceholderAlignment.baseline`", "`baseline: TextBaseline.alphabetic`",
                       "a widget span does not wrap across lines, so keep the link text short"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, line)

    def test_the_rule_is_defined_only_in_its_source(self) -> None:
        for path in sorted((REPO_ROOT / "core").rglob("*")) + sorted((REPO_ROOT / "targets").rglob("*")):
            rel = path.relative_to(REPO_ROOT).as_posix()

            if not path.is_file() or rel == SOURCE:
                continue

            with self.subTest(rel=rel):
                self.assertNotIn(MARKER, path.read_text(encoding="utf-8", errors="replace"))


class LinkRuleValidatorTests(unittest.TestCase):
    """AC5: the validator keeps the single source: the rule in its section, its technique nowhere else in core/ or
    targets/, and each referrer naming it. The guard is heuristic: a second definition that does not cite the technique
    passes it."""

    def setUp(self) -> None:
        self.texts = {rel: read(rel) for rel in (SOURCE, *REFERRERS)}

    def problems(self) -> list[str]:
        report = validate.Report()
        validate.check_link_rule(self.texts, report)

        return report.errors

    def test_the_repository_passes(self) -> None:
        self.assertEqual(self.problems(), [])

    def test_a_source_without_the_rule_is_refused(self) -> None:
        self.texts[SOURCE] = self.texts[SOURCE].replace("## Link rule", "## Links")

        self.assertEqual(self.problems(), [f"{SOURCE}: the link rule must be defined in its '## Link rule' section"])

    def test_a_second_definition_is_refused(self) -> None:
        self.texts["core/skills/web-dev/SKILL.md"] += "\nLinks in a paragraph follow technique G183.\n"
        self.texts["targets/claude/agents/dev.md"] = "Synthetic.\n\nSee technique G183.\n"

        problems = self.problems()

        self.assertEqual(len(problems), 2)
        self.assertRegex(problems[0], r"^core/skills/web-dev/SKILL\.md:\d+: 'G183' belongs only to the link rule")
        self.assertRegex(problems[1], r"^targets/claude/agents/dev\.md:3: 'G183' belongs only to the link rule"
                                      r" of core/skills/ux-review/SKILL\.md; name it instead")

    def test_a_referrer_that_does_not_name_the_rule_is_refused(self) -> None:
        self.texts["core/agents/ux.md"] = self.texts["core/agents/ux.md"].replace(REFERENCE, "the links guidance")

        self.assertEqual(self.problems(), [f"core/agents/ux.md: must name {REFERENCE}"])

    def test_a_citation_of_the_success_criterion_about_color_is_accepted(self) -> None:
        self.texts["core/skills/web-dev/SKILL.md"] += "\nStatus is never conveyed by color alone (WCAG 1.4.1).\n"

        self.assertEqual(self.problems(), [])

    def test_files_outside_core_and_targets_may_mention_the_markers(self) -> None:
        self.texts["CHANGELOG.md"] = "WCAG 1.4.1 and G183.\n"
        self.texts["docs/team.md"] = "G183.\n"

        self.assertEqual(self.problems(), [])


if __name__ == "__main__":
    unittest.main()
