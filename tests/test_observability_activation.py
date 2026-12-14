"""The activation of the `observability-review` skill (issue #167, slice H3 of decision record 0012, decisions 3, 4, 5, 7
and 8): its trigger line in the Reviewer step of the instructions under the ceiling rule, the `dev-reviewer`'s
description, the architecture answer of the second AI and the lists that name the review skills. Synthetic data only;
no real AI is started.
"""

from __future__ import annotations

import re
import unittest

from second_ai_support import MODEL, engine, module
from test_observability_review import SKILL, WHEN
from test_observability_source import read, read_before
from test_second_ai_architecture import ArchitectureTestCase, architecture_answer

# The last commit on main before these slices.
BEFORE_COMMIT = "6e2fe66"
INSTRUCTIONS = "core/instructions.md"
CEILING = 16387
# AC14, decision 4: the line chosen at activation, the first of the fallback rule that fits the room measured then
# (270 usable bytes: 16116 of 16386), with its indentation and line break.
TRIGGER = ("   - `observability-review`: a new service, job, asynchronous processing or external integration, changed"
           " logging, metrics, tracing or alerting configuration, or an operational requirement in the acceptance"
           " criteria.\n")
TRIGGER_BYTES = 217
# AC13: every condition of the narrow trigger, worded as the line and the skill's "When it applies" both word it.
CONDITIONS = ("service", "job", "asynchronous processing", "external integration", "logging", "metrics", "tracing",
              "alerting", "configuration", "operational requirement", "acceptance criteria")
# AC14: the three tests that pin the ceiling, each with its assertion, unchanged.
CEILING_TESTS = {
    "tests/test_orchestration_text.py": "self.assertLess(len(INSTRUCTIONS.read_bytes()), 16387)",
    "tests/test_review_pairs.py": 'self.assertLess(len(self.instructions.encode("utf-8")), 16387)',
    "tests/test_role_knowledge_skills.py": "INSTRUCTIONS_BUDGET_BYTES = 16387",
}
EXCEPTION = ("The only exception to Reviewer + QA: documentation-only or trivial changes (typos, comments, formatting"
             " without behavior change) need at least the Reviewer and no other review skill (a typo fix in a"
             " user-facing string does not call the `ux-reviewer`); say so in the report.")
GENERATED_INSTRUCTIONS = ("dist/claude/CLAUDE.md", "dist/codex/AGENTS.md")
DEV_REVIEWERS = ("dist/claude/agents/dev-reviewer.md", "dist/codex/agents/dev-reviewer.toml")
EARLIER_REVIEW_SKILLS = ("secure-code-review", "privacy-review", "db-review", "api-review", "performance-review",
                         "ux-review")
# AC17: the six pairs of a former reviewer and its review skill, which the position of the new name keeps.
SAME_REVIEW = {"security-reviewer": "secure-code-review", "privacy-reviewer": "privacy-review",
               "db-reviewer": "db-review", "api-reviewer": "api-review", "performance-reviewer": "performance-review",
               "ux-reviewer": "ux-review"}


def review_step(text: str) -> str:
    return text.split("5. **Reviewer**", 1)[1].split("\n6. **QA**", 1)[0]


class TriggerLineTests(unittest.TestCase):
    """AC13, AC14 and AC21: one compact trigger line, under the ceiling, with nothing else of the instructions changed."""

    def test_the_reviewer_step_has_exactly_one_line_for_the_skill(self) -> None:
        lines = [line for line in review_step(read(INSTRUCTIONS)).split("\n") if f"`{SKILL}`" in line]

        self.assertEqual(lines, [TRIGGER.rstrip("\n")])
        self.assertEqual(len(TRIGGER.encode("utf-8")), TRIGGER_BYTES)

    def test_the_line_and_the_skill_state_the_same_conditions(self) -> None:
        for condition in CONDITIONS:
            with self.subTest(condition=condition):
                self.assertIn(condition, TRIGGER)
                self.assertIn(condition, WHEN)

    def test_the_generated_instructions_carry_the_line(self) -> None:
        for rel in GENERATED_INSTRUCTIONS:
            with self.subTest(file=rel):
                self.assertEqual(read(rel).count(TRIGGER), 1)

    def test_the_instructions_stay_below_the_ceiling_with_its_tests_unchanged(self) -> None:
        self.assertLess(len(read(INSTRUCTIONS).encode("utf-8")), CEILING)

        for rel, assertion in CEILING_TESTS.items():
            with self.subTest(test=rel):
                self.assertIn(assertion, read(rel))
                self.assertIn(assertion, read_before(rel, BEFORE_COMMIT))

    def test_the_line_follows_the_performance_review_line(self) -> None:
        bullets = re.findall(r"(?m)^   - `([a-z-]+)`", review_step(read(INSTRUCTIONS)))

        self.assertEqual(bullets[-2:], ["performance-review", SKILL])

    def test_the_exception_for_documentation_only_or_trivial_changes_is_unchanged(self) -> None:
        # AC21: the sentence as it was before these slices, still found whole.
        self.assertIn(EXCEPTION, read_before(INSTRUCTIONS, BEFORE_COMMIT))
        self.assertIn(EXCEPTION, read(INSTRUCTIONS))

    def test_the_always_loaded_baseline_is_not_re_pinned(self) -> None:
        # AC21, decision 8: the baseline keeps the commit it was measured at; a later re-pin updates this test.
        self.assertIn("\nBaseline at commit `37d2897` (estimate)", read("docs/development.md"))


class DevReviewerDescriptionTests(unittest.TestCase):
    """AC15: the `dev-reviewer`'s description names observability among the review skills it runs."""

    def test_the_description_names_observability_in_both_generated_reviewers(self) -> None:
        description = re.search(r"(?m)^review_description: (.*)$", read("core/agents/dev.md"))[1]

        self.assertIn("(security, privacy, database, API, performance or observability)", description)

        for rel in DEV_REVIEWERS:
            with self.subTest(file=rel):
                self.assertIn(description.replace('"', '\\"'), read(rel))


class ArchitectureAnswerTests(ArchitectureTestCase):
    """AC17 and AC18: the architecture answer accepts the skill, appended last, within the new limit, in `v: 1`."""

    def test_the_skill_is_appended_last_and_the_six_pairs_hold(self) -> None:
        with engine():
            answers = module("sa_answer")

        self.assertEqual(answers.REVIEW_SKILLS, (*EARLIER_REVIEW_SKILLS, SKILL))
        self.assertEqual(answers.SAME_REVIEW, SAME_REVIEW)
        self.assertEqual(answers.MAX_REVIEWERS, 7)

    def test_the_prompt_lists_the_skill_with_its_limit(self) -> None:
        with engine():
            prompt = module("sa_prompt")

        self.assertIn(f"ux-review and {SKILL} skills the review of the diff will need", " ".join(
            prompt.ARCHITECTURE_INTRO.split()))
        self.assertIn(f'"ux-review" or "{SKILL}"', " ".join(prompt.ARCHITECTURE_FINDINGS.split()))
        self.assertIn(" At most 7 review skills, each named once", prompt.ARCHITECTURE_LIMITS)

    def test_an_answer_with_the_skill_and_seven_names_is_accepted_in_v1(self) -> None:
        for names in ((SKILL,), (*EARLIER_REVIEW_SKILLS, SKILL), ("security-reviewer", SKILL)):
            with self.subTest(names=names):
                reviewers = [{"name": name, "reason": "r"} for name in names]
                self.set_mode(answer=architecture_answer(specialized_reviewers=reviewers), model=MODEL)
                result = self.run_architecture()

                self.assertEqual((result["v"], result["status"]), (1, "done"))
                self.assertEqual(result["result"]["specialized_reviewers"], reviewers)

    def test_an_unknown_repeated_or_eighth_name_is_still_refused(self) -> None:
        reviewer = {"name": SKILL, "reason": "r"}
        cases = {
            "unknown": [{"name": "observability-reviewer", "reason": "r"}],
            "repeated": [reviewer, reviewer],
            "eight names": [{"name": name, "reason": "r"} for name in (*EARLIER_REVIEW_SKILLS, SKILL)]
                           + [{"name": "security-reviewer", "reason": "r"}],
        }

        for name, reviewers in cases.items():
            with self.subTest(case=name):
                self.set_mode(answer=architecture_answer(specialized_reviewers=reviewers), model=MODEL)

                self.assert_not_run(self.run_architecture(), "bad_output")


class ListTests(unittest.TestCase):
    """AC19 and AC20: the lists that name the review skills name the new one; the records' vocabulary is unchanged."""

    def test_each_list_names_the_skill(self) -> None:
        lists = (
            ("core/skills/architecture-review/SKILL.md", r"(?m)^7\. Review skills: .*$"),
            ("core/skills/process-metrics/references/estimation.md", r"(?m)^3\. \*\*Review skills:\*\* .*$"),
            ("docs/second-ai.md", r"(?m)^- At most 30 findings, .*at most 7 `specialized_reviewers`.*$"),
            # The accepted values of `--skill`, up to the parenthesis that follows them.
            ("docs/second-ai.md", r"one of `change-review` \(the default\), [^(]*"),
            # The global skill names a project must not reuse.
            ("docs/customization.md", r"do not reuse a global skill's name \([^)]*\)"),
            # The layout's list of the hidden skills of the roles, across its continuation lines.
            ("docs/development.md", r"(?m)^  skills/<role skill>/ +-> [^)]*\)"),
            ("README.md", r"(?m)^ *specialized\[.*$"),
        )

        for rel, pattern in lists:
            with self.subTest(file=rel, pattern=pattern):
                self.assertIn(SKILL, re.search(pattern, read(rel))[0])

    def test_the_team_page_names_observability_among_the_reviewer_triggers(self) -> None:
        reviewer = re.search(r"(?m)^- \*\*Reviewer:\*\* .*$", read("docs/team.md"))[0]

        self.assertIn("observability (a new service, job, asynchronous processing or external integration", reviewer)

    def test_the_records_vocabulary_has_no_name_for_the_skill(self) -> None:
        # AC20: the run is a `dev-reviewer` invocation, so the records keep their vocabulary.
        for rel in ("core/skills/process-metrics/references/records-v1.md", "process-metrics/pm_records.py"):
            with self.subTest(file=rel):
                self.assertNotIn(SKILL, read(rel))


if __name__ == "__main__":
    unittest.main()
