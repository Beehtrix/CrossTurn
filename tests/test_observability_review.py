"""The `observability-review` skill (issue #167, slice H2 of decision record 0012, decisions 3, 6 and 7).

A hidden review skill in the format of its siblings, that points to the single source of the criteria (the observability
step of the `devops` skill) instead of copying it, states its boundaries with the neighbouring review skills only in
itself, is a managed item of both targets and is taken by a `dev-reviewer` run of another AI, appended last to the
review skills of that run. Synthetic data only; no real AI is started.
"""

from __future__ import annotations

import re
import sys
import unittest

import yaml

from test_observability_source import ANCHORS, REFERENCE, REPO_ROOT, SHORT_ANCHORS, SOURCE, read, step
from test_review_pairs_acceptance import core_reader
from test_second_ai_phase_runs import PhaseRunTestCase, flat, sa_roles

sys.path.insert(0, str(REPO_ROOT / "scripts"))

import validate  # noqa: E402

SKILL = "observability-review"
SKILL_FILE = f"core/skills/{SKILL}/SKILL.md"
# The review skills a `dev-reviewer` run took before this slice, in their order.
EARLIER_DIFF_REVIEW_SKILLS = ("change-review", "secure-code-review", "privacy-review", "db-review", "api-review",
                              "performance-review")
SIBLINGS = EARLIER_DIFF_REVIEW_SKILLS[1:]
SECTIONS = ["When it applies", "Sources and boundaries", "What to evaluate", "Limits", "Output"]
DESCRIPTION_END = "Read by the Reviewer in a run of its own, never invoked on its own."
# AC13, decision 3: the narrow trigger, in full.
WHEN = ("When the diff adds a service, a job, asynchronous processing or an external integration, changes the"
        " configuration of logging, metrics, tracing or alerting, or the acceptance criteria set an operational"
        " requirement.")
# AC9: what to look for in the diff, in this order, each judged by the source.
CHECKLIST = (
    "The failure paths of what called for this review",
    "The signals the diff emits on those paths",
    "Each operational acceptance criterion: the code that emits its signal and the test that proves it.",
    "The mechanism: the one the project already uses, or a new one the plan does not call for.",
    "Labels and fields of new signals: volume and cardinality that grow with data or users.",
    "Alerts and thresholds in the diff: where each value comes from, documented or marked as an assumption.",
)
# AC10, decision 6: what each neighbouring review skill keeps.
BOUNDARIES = {
    "privacy-review": "Personal data in logs, metrics or traces belongs to the `privacy-review` skill",
    "secure-code-review": "secrets in signals and their exposure to the `secure-code-review` skill",
    "performance-review": "the cost of instrumentation on a hot path to the `performance-review` skill",
}
SWALLOWED_ERROR = "a swallowed error belongs to the `change-review` skill"
# The sentences of the boundaries, which only the new skill states.
BOUNDARY_SENTENCES = (*BOUNDARIES.values(), SWALLOWED_ERROR)
LIMIT = "A static, read-only review: no access to dashboards, log stores, alerting or any other remote environment"
CLOSED = ("error: --skill must be change-review, secure-code-review, privacy-review, db-review, api-review,"
          " performance-review or observability-review")


def skill_text() -> str:
    return read(SKILL_FILE)


def section(text: str, heading: str) -> str:
    return text.split(f"\n## {heading}\n\n", 1)[1].split("\n\n## ", 1)[0]


def frontmatter(text: str) -> dict:
    return yaml.safe_load(text.split("---\n", 2)[1])


class FormatTests(unittest.TestCase):
    """AC8: the format of the sibling review skills."""

    def test_the_skill_is_hidden_like_its_siblings(self) -> None:
        fields = frontmatter(skill_text())
        policy = yaml.safe_load(read(f"core/skills/{SKILL}/agents/openai.yaml"))

        self.assertEqual(fields["name"], SKILL)
        self.assertTrue(fields["description"].startswith("The observability review of a diff - when it applies"))
        self.assertTrue(fields["description"].endswith(DESCRIPTION_END))
        self.assertIs(fields["disable-model-invocation"], True)
        self.assertEqual(policy, {"policy": {"allow_implicit_invocation": False}})
        self.assertEqual(read(f"core/skills/{SKILL}/agents/openai.yaml"),
                         read("core/skills/performance-review/agents/openai.yaml"))
        self.assertFalse((REPO_ROOT / f"core/skills/{SKILL}/references").exists())

    def test_the_skill_has_the_sections_of_its_siblings(self) -> None:
        self.assertEqual(re.findall(r"(?m)^## (.+)$", skill_text()), SECTIONS)

        for sibling in SIBLINGS:
            text = read(f"core/skills/{sibling}/SKILL.md")

            with self.subTest(sibling=sibling):
                self.assertTrue(frontmatter(text)["description"].endswith(DESCRIPTION_END))
                self.assertEqual(re.findall(r"(?m)^## (.+)$", text), SECTIONS)

    def test_the_trigger_is_the_narrow_one(self) -> None:
        self.assertEqual(section(skill_text(), "When it applies"), WHEN)


class SourceTests(unittest.TestCase):
    """AC7 and AC9: the skill points to the source for the criteria instead of copying it."""

    def test_the_skill_points_to_the_source_where_it_judges(self) -> None:
        text = skill_text()

        self.assertIn(f"The criteria are those of {REFERENCE}", section(text, "Sources and boundaries"))
        self.assertIn(f"In priority order, each judged by {REFERENCE}:", section(text, "What to evaluate"))

    def test_the_skill_holds_no_anchor_and_no_line_of_the_source(self) -> None:
        text = skill_text()
        source_lines = {line.strip(" -") for line in step(read(SOURCE), 3).split("\n") if len(line.strip(" -")) >= 40}

        for anchor in (*ANCHORS, *SHORT_ANCHORS):
            with self.subTest(anchor=anchor):
                self.assertNotIn(anchor.lower(), text.lower())

        self.assertEqual({line.strip(" -") for line in text.split("\n")} & source_lines, set())

    def test_the_checklist_is_the_six_items_in_order(self) -> None:
        items = re.findall(r"(?m)^(\d+)\. (.+)$", section(skill_text(), "What to evaluate"))

        self.assertEqual([number for number, _ in items], ["1", "2", "3", "4", "5", "6"])

        for (_, item), expected in zip(items, CHECKLIST):
            with self.subTest(item=expected):
                self.assertTrue(item.startswith(expected), item)

    def test_no_text_names_the_devops_agent_or_a_remote_setup(self) -> None:
        text = skill_text()

        self.assertNotIn("the `devops` agent", text)
        self.assertNotRegex(text, r"(?i)\b(configure|set up|install|enable|deploy)\b")


class BoundaryTests(unittest.TestCase):
    """AC10, decision 6: the boundaries live in the new skill only; the neighbouring skills state none of them and do not name it."""

    def test_each_boundary_points_to_its_skill_instead_of_duplicating(self) -> None:
        sources = section(skill_text(), "Sources and boundaries")

        for neighbour, boundary in BOUNDARIES.items():
            with self.subTest(neighbour=neighbour):
                self.assertIn(boundary, sources)

        self.assertIn("when a finding is mainly about one of them, point to it instead of duplicating it.", sources)
        self.assertIn(SWALLOWED_ERROR, sources)

    def test_the_neighbouring_skills_do_not_state_the_boundaries(self) -> None:
        # Only what AC10 keeps is checked, not the whole files, so a later change to a neighbour for another reason
        # does not break this test.
        for neighbour in BOUNDARIES:
            text = read(f"core/skills/{neighbour}/SKILL.md")

            with self.subTest(neighbour=neighbour):
                self.assertNotIn(SKILL, text)

                for sentence in BOUNDARY_SENTENCES:
                    self.assertNotIn(sentence, text)


class LimitsAndOutputTests(unittest.TestCase):
    """AC11: a static, read-only review that reports findings like its siblings and asks for proportionate signals."""

    def test_the_limits_keep_the_review_static_and_local(self) -> None:
        limits = section(skill_text(), "Limits")

        self.assertTrue(limits.startswith(LIMIT))
        self.assertIn("What only a real environment shows (alert delivery, retention, dashboards) is listed as not"
                      " verified.", limits)

    def test_the_output_reports_findings_by_severity_or_says_there_are_none(self) -> None:
        text = skill_text()
        output = section(text, "Output")

        self.assertIn("Findings ordered by severity (critical, high, medium, low), each with: file:line, the scenario",
                      output)
        self.assertIn("the suggested fix", output)
        self.assertIn("Without findings: say so and list the review's limitations", output)
        self.assertIn("do not manufacture findings or demand instrumentation the change does not need",
                      section(text, "What to evaluate"))


class ManagedItemTests(unittest.TestCase):
    """AC12: a managed item of both targets, required by the validator (installation: the installed tests)."""

    def test_the_skill_is_managed_for_both_targets_and_required(self) -> None:
        managed = read("scripts/lib/common.sh")

        self.assertIn(f'"core/skills/{SKILL}|.claude/skills/{SKILL}|claude"', managed)
        self.assertIn(f'"core/skills/{SKILL}|.agents/skills/{SKILL}|codex"', managed)
        self.assertIn(SKILL_FILE, validate.REQUIRED_FILES)
        self.assertIn(f"core/skills/{SKILL}/agents/openai.yaml", validate.REQUIRED_FILES)


class UpgradeNoteTests(unittest.TestCase):
    """AC22: the managed item has its Upgrade note, numbered after the earlier ones."""

    def test_the_upgrade_note_follows_the_earlier_ones(self) -> None:
        unreleased = read("CHANGELOG.md").split("\n## Unreleased\n", 1)[1].split("\n## ", 1)[0]
        upgrade = unreleased.split("\n### Upgrade\n", 1)[1]
        numbers = [int(number) for number in re.findall(r"(?m)^(\d+)\. ", upgrade)]

        self.assertEqual(numbers, list(range(1, len(numbers) + 1)))
        self.assertRegex(upgrade, rf"(?m)^\d+\. Rerun `\./scripts/install\.sh` to link the new `{SKILL}` skill for each"
                                  r" installed\n")


class DevReviewerRunTests(PhaseRunTestCase):
    """AC16 and AC18: a `dev-reviewer` run of another AI takes the skill, appended last; misuse is still refused."""

    def test_the_skill_is_appended_last_to_the_review_skills_of_a_run(self) -> None:
        self.assertEqual(sa_roles.DIFF_REVIEW_SKILLS, (*EARLIER_DIFF_REVIEW_SKILLS, SKILL))

    def test_a_run_with_the_skill_sends_it_and_its_source(self) -> None:
        result = self.role("dev-reviewer", "--skill", SKILL)
        prompts = [record["prompt"] for record in self.records()]

        self.assertEqual((result["status"], result["role"], result["phase"], result["skill"]),
                         ("done", "dev-reviewer", "Review", SKILL))
        self.assertEqual(len(prompts), 1)
        self.assertIn(f"The toolkit's {SKILL} skill (the toolkit's instructions):", prompts[0])
        self.assertIn(flat(LIMIT), flat(prompts[0]))
        # The source of the criteria, which the `dev`'s Knowledge cites, travels with the run.
        self.assertIn("The toolkit's devops skill (the toolkit's instructions):", prompts[0])

        for other in EARLIER_DIFF_REVIEW_SKILLS:
            self.assertNotIn(f"The toolkit's {other} skill (the toolkit's instructions):", prompts[0])

    def test_the_plan_composes_the_dev_reviewer_with_the_skill(self) -> None:
        def review(**reader: object) -> tuple[str, str | None]:
            phase = self.plan(patches=(("second_ai", "read_definition", core_reader(**reader)),))["phases"]["Review"]

            return phase["readiness"], phase["reason"]

        self.assertEqual(review(), ("ready", None))
        self.assertEqual(review(refused={("skills", SKILL)}), ("not_run", "role_definition_unusable"))
        self.assert_nothing_started()

    def test_an_unknown_or_repeated_skill_is_still_refused(self) -> None:
        for value in ("observability", "Observability-Review", "observability-review-x"):
            with self.subTest(value=value):
                errors = self.role("dev-reviewer", "--skill", value, status=2)["errors"]

                self.assertEqual(errors.split("\n", 1)[0], CLOSED)

        repeated = self.role("dev-reviewer", "--skill", SKILL, "--skill", SKILL, status=2)["errors"]
        self.assertEqual(repeated.split("\n", 1)[0], "error: missing or unknown arguments")
        self.assert_nothing_started()


if __name__ == "__main__":
    unittest.main()
