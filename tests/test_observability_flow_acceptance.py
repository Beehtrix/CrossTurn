"""QA acceptance tests of the observability team flow (issue #167, slices H1, D1, D2, H2 and H3 of decision record 0012).

They cover what the Dev's tests leave open: every place that states the trigger of the `observability-review` skill
states the same conditions and no other (AC13), the anchor phrases of the source stay in one file of everything the
toolkit installs or sends (AC7), the new texts name no technology, vendor or product (AC24), the architecture prompt
the second AI actually receives names the new review skill with the new limit (AC17) and the README's table of skills
lists it (AC19). Synthetic data only; no real AI is started.
"""

from __future__ import annotations

import re
import unittest

from second_ai_support import REPO_ROOT
from test_observability_source import ANCHORS, SHORT_ANCHORS, SOURCE, read, role_item
from test_second_ai_architecture import ArchitectureTestCase
from test_second_ai_phase_runs import flat

SKILL = "observability-review"
SKILL_FILE = f"core/skills/{SKILL}/SKILL.md"
TRIGGER_PREFIX = f"   - `{SKILL}`: "
# Found by its own text in the whole changelog, so a release that moves Unreleased into a dated section keeps it; its
# section and group are checked by `ChangelogTests` of test_observability_source.
CHANGELOG_PHRASE = f"gains the `{SKILL}` trigger"
# AC13, decision 3: the narrow trigger as the acceptance criteria word it.
DECISION_3 = ("a new service, job, asynchronous processing or external integration; changed logging, metrics, tracing or"
              " alerting configuration; an operational requirement in the acceptance criteria.")
# Words that only connect or qualify the conditions; every other word of a trigger is one of its conditions.
CONNECTIVES = {"a", "an", "the", "or", "and", "of", "in", "when", "diff", "adds", "new", "changes", "changed", "set"}
# Products and vendors of logging, metrics, tracing, alerting and crash reporting that a role text must not name.
PRODUCTS = ("Prometheus", "Grafana", "Datadog", "OpenTelemetry", "OTel", "Sentry", "New Relic", "CloudWatch", "Splunk",
            "Elastic", "Elasticsearch", "Kibana", "Logstash", "Loki", "Jaeger", "Zipkin", "PagerDuty", "Opsgenie",
            "Honeycomb", "Dynatrace", "AppDynamics", "Crashlytics", "Firebase", "Stackdriver", "StatsD", "Graylog",
            "Fluentd", "Fluent Bit", "Azure Monitor", "X-Ray", "Bugsnag", "Rollbar")
# Code spans the review skills already use to start from the metadata of the diff.
COMMANDS = {"git status", "--stat", "--name-status"}
# Capitalized words allowed inside a sentence of the new texts: the team role the review skills' descriptions name.
ROLE_WORDS = {"Reviewer"}
# The part of the `dev`'s Knowledge line that D2 added, after the words it kept.
DEV_KEPT = "environments, observability or release automation, and "


def conditions(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z]+", text.lower()) if word not in CONNECTIVES}


def trigger_line(rel: str) -> str:
    lines = [line for line in read(rel).split("\n") if line.startswith(TRIGGER_PREFIX)]

    if len(lines) != 1:
        raise AssertionError(f"expected one trigger line of {SKILL} in {rel}, found {len(lines)}")

    return lines[0][len(TRIGGER_PREFIX):]


def when_it_applies() -> str:
    return read(SKILL_FILE).split("\n## When it applies\n\n", 1)[1].split("\n\n## ", 1)[0]


def new_texts() -> dict[str, str]:
    """The texts these slices added, each by where it lives."""
    dev = role_item("dev")

    return {
        "analyst": role_item("analyst"),
        "architect": role_item("architect"),
        "qa": role_item("qa"),
        "dev": dev.split(DEV_KEPT, 1)[1],
        SKILL_FILE: read(SKILL_FILE),
        "core/instructions.md": trigger_line("core/instructions.md"),
    }


class TriggerConditionTests(unittest.TestCase):
    """AC13: the trigger line, the skill's "When it applies" and every text that restates them name the same conditions
    as decision 3, none missing and none added."""

    def test_every_statement_of_the_trigger_has_exactly_the_conditions_of_decision_3(self) -> None:
        changelog = flat(read("CHANGELOG.md"))

        self.assertEqual(changelog.count(CHANGELOG_PHRASE), 1)

        activation = changelog.split(CHANGELOG_PHRASE, 1)[1]
        team = re.search(r"(?m)^- \*\*Reviewer:\*\* .*$", read("docs/team.md"))[0]
        statements = {
            "core/instructions.md": trigger_line("core/instructions.md"),
            "dist/claude/CLAUDE.md": trigger_line("dist/claude/CLAUDE.md"),
            "dist/codex/AGENTS.md": trigger_line("dist/codex/AGENTS.md"),
            SKILL_FILE: when_it_applies(),
            "docs/team.md": team.split(" and observability (", 1)[1].split(")", 1)[0],
            "CHANGELOG.md": activation.split(" in a fresh context, when ", 1)[1].split(". ", 1)[0],
        }
        expected = conditions(DECISION_3)

        self.assertEqual(expected, {"service", "job", "asynchronous", "processing", "external", "integration",
                                    "logging", "metrics", "tracing", "alerting", "configuration", "operational",
                                    "requirement", "acceptance", "criteria"})

        for rel, statement in statements.items():
            with self.subTest(file=rel):
                self.assertEqual(conditions(statement), expected, statement)

    def test_a_trigger_with_one_condition_more_or_less_would_be_told_apart(self) -> None:
        # The comparison above is meaningful only if it separates a wider or narrower trigger from the decided one.
        line = trigger_line("core/instructions.md")

        self.assertNotEqual(conditions(line.replace(", or an operational", ", changed error handling, or an"
                                                    " operational")), conditions(DECISION_3))
        self.assertNotEqual(conditions(line.replace("changed logging, metrics, tracing or alerting configuration, ",
                                                    "")), conditions(DECISION_3))


class SingleSourceTests(unittest.TestCase):
    """AC7: no installed or sent text other than the source carries its anchor phrases, in any case."""

    def test_the_anchors_live_only_in_the_source_among_installed_and_sent_files(self) -> None:
        roots = ("core", "dist", "targets", "second-ai")

        for anchor in (*ANCHORS, *SHORT_ANCHORS):
            with self.subTest(anchor=anchor):
                holders = [path.relative_to(REPO_ROOT).as_posix() for root in roots
                           for path in sorted((REPO_ROOT / root).rglob("*"))
                           if path.is_file() and anchor.lower() in path.read_text(encoding="utf-8",
                                                                                  errors="replace").lower()]

                self.assertEqual(holders, [SOURCE])


class NeutralityTests(unittest.TestCase):
    """AC24: the new texts stay tool-neutral and name no technology, vendor or product."""

    def test_no_new_text_names_an_observability_product(self) -> None:
        for name, text in new_texts().items():
            for product in PRODUCTS:
                with self.subTest(text=name, product=product):
                    self.assertNotRegex(text, rf"(?i)(?<![\w-]){re.escape(product)}(?![\w-])")

    def test_every_code_span_of_the_new_texts_names_a_toolkit_item_or_a_git_option(self) -> None:
        known = {path.name for path in (REPO_ROOT / "core/skills").iterdir() if path.is_dir()}
        known |= {path.stem for path in (REPO_ROOT / "core/agents").glob("*.md")}
        known |= {"dev-reviewer", "architect-reviewer"}
        known |= {path.stem for path in (REPO_ROOT / "core/rules").glob("*.md")}

        for name, text in new_texts().items():
            for span in re.findall(r"`([^`\n]+)`", text):
                with self.subTest(text=name, span=span):
                    self.assertIn(span, known | COMMANDS)

    def test_no_new_text_capitalizes_a_name_inside_a_sentence(self) -> None:
        # A product or technology would be capitalized; sentences and list items start with a capital, nothing else.
        for name, text in new_texts().items():
            body = text.split("\n---\n", 1)[-1] if name == SKILL_FILE else text
            body = re.sub(r"`[^`\n]*`", "x", body)
            body = re.sub(r"(?m)^ *(?:-|\d+\.|#+) +", "", body)
            inner = re.findall(r"(?<![.:#\n]) +([A-Z][\w-]*)", body)
            inner += re.findall(r"\(([A-Z][\w-]*)", body)

            with self.subTest(text=name):
                self.assertEqual(set(inner) - ROLE_WORDS, set(), body)


class ArchitecturePromptTests(ArchitectureTestCase):
    """AC17: the prompt of a real architecture run names the seven review skills and the limit of seven."""

    def test_the_prompt_sent_to_the_second_ai_names_the_skill_and_the_limit_of_seven(self) -> None:
        self.run_architecture()
        prompt = flat(self.records()[0]["prompt"])

        self.assertIn("7. Review skills: which of the secure-code-review, privacy-review, db-review, api-review,"
                      f" performance-review, ux-review and {SKILL} skills the review of the diff will need", prompt)
        self.assertIn(f'"ux-review" or "{SKILL}"', prompt)
        self.assertIn("At most 7 review skills, each named once", prompt)
        self.assertNotIn("At most 6 review skills", prompt)


class ReadmeTests(unittest.TestCase):
    """AC19: the README's table of skills links the new review skill with its siblings."""

    def test_the_table_of_review_skills_links_the_skill(self) -> None:
        row = re.search(r"(?m)^\| \[`change-review`\].*$", read("README.md"))[0]

        self.assertIn(f"[`{SKILL}`]({SKILL_FILE})", row)
        self.assertLess(row.index("[`ux-review`]"), row.index(f"[`{SKILL}`]"))
        self.assertLess(row.index(f"[`{SKILL}`]"), row.index("[`architecture-review`]"))


if __name__ == "__main__":
    unittest.main()
