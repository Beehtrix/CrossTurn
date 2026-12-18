"""The `diagrams` skill and its place in the flow (issue #184, slices S1 and S2 of decision record 0016).

A hidden knowledge skill, at most 6 KiB and without `references/`, holds the format, the place and header of a kept
diagram, who creates and updates each one, the criteria of the situational ones, the validation, the report and the
review rules; the `dev`, the `architect` and `qa` cite it in their Knowledge, so the generated reviewers inherit it, the
`devops` and `tech-writing` skills point to it in a sub-item under a pinned line, and the `change-review` and
`architecture-review` skills point to its review section without a new numbered label. A project's `Diagrams:` line
turns it off or names another location, format or types. Synthetic data only; no real AI is started.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO_ROOT / "scripts"), str(REPO_ROOT / "second-ai"), str(REPO_ROOT / "settings")]

import sa_roles  # noqa: E402
import validate  # noqa: E402
from test_review_pairs_acceptance import core_reader  # noqa: E402

SKILL = "diagrams"
SKILL_FILE = f"core/skills/{SKILL}/SKILL.md"
# Cited as a role run by another AI sends it, also at the start of a sentence (`sa_roles.CITED_SKILL`).
CITATION = rf"\b[Tt]he `{SKILL}` skill\b"
MAX_SKILL_BYTES = 6 * 1024
MAX_REVIEW_ITEM_BYTES = 200
# The ceiling of core/instructions.md (decision record 0011, AC34).
INSTRUCTIONS_CEILING_BYTES = 16387
SECTIONS = ["Project line", "Format and types", "Place, names and header", "Who keeps what",
            "Generated or hand-written", "Validation and report", "Review"]
DESCRIPTION_END = "Read by the roles whose definition cites it, never invoked on its own."
BASE_TYPES = ("flowchart", "sequenceDiagram", "classDiagram", "stateDiagram-v2", "erDiagram")
BETA_TYPES = ("usecase-beta", "architecture-beta")
OPT_OUT = "Diagrams: this project keeps no diagrams"
TABLE_HEADER = "| Kept diagram | Created | Updated in the same branch on | Author / records it |"
KEPT = ("`er.md`", "`architecture.md`", "`domain-model.md`")
# The criteria below which a situational diagram is not required (decision 6).
SITUATIONAL = (
    "Sequence: 3 or more participants where order, asynchrony or failure and compensation are part of the criteria, or"
    " a new external integration protocol.",
    "State: an entity with 4 or more states, or with forbidden or guarded transitions the code enforces.",
    "Activity: a process with 2 or more decisions or parallel paths across more than one actor or module.",
    "Use cases: 3 or more cases and 2 or more actors with distinct permissions, only when the confirmed requirements or"
    " the project ask for them.",
    "Other UML: only when the confirmed decision or the project's instructions name it.",
)
# AC6, decision 7: the review rules, in order.
REVIEW_RULES = (
    "The project's opt-out, or a diff without a trigger and without a changed diagram: no finding.",
    "A trigger met and its kept diagram (the main one of its kind, found by `Sources:`) outside the diff:",
    "A changed diagram: its entity, module and relationship names checked against the diff and the code.",
    "A changed diagram with a type outside the always-allowed ones that the project did not declare: a finding.",
    "A trigger met without the matching kept diagram: a finding unless the diff creates the limited one;",
)
# Cycle 2 (F1): a changed diagram starts the check too, so rules 3 and 4 apply without a trigger of the table.
STARTS = "Only the table's triggers, or a changed diagram, start it;"
NOT_A_TRIGGER = ("a file's `Sources:` line tells which kept diagram matches the trigger met and is not a trigger by"
                 " itself, so a diff that touches a listed path without meeting a trigger raises nothing.")
PARTIAL = "`Not covered:` covers only the rest, and a partial diagram without that line is a finding."
# AC3: the new lines of the role sources.
DEV_ITEM = ("- The `diagrams` skill when the change touches the data model, module or service boundaries, integrations,"
            " deployment or domain types, or a kept diagram.")
DEV_OUTPUT = ("A check you did not run is not a passing check. Outside a delivery invocation, also name the kept"
              " diagrams you created or changed, or say that the change met no diagram trigger.")
ARCHITECT_ITEM = ("- Diagrams: the proposal names each kept diagram the decision creates or changes and carries its"
                  " whole block or its delta, as the `diagrams` skill describes, or says none and why.")
QA_ITEM = ("- Diagrams, only when the criteria ask for one: an acceptance criterion that requires a kept diagram is a"
           " scenario; check that the file exists where the `diagrams` skill places it and shows what the criterion"
           " names, and report a missing or contradicting diagram as a finding for the Dev.")
# Whole lines a test pins (tests/test_role_knowledge_skills.py): they stay unchanged and gain a sub-item.
PINNED = {
    "core/skills/devops/SKILL.md": (
        "6. Update in-scope documentation (runbooks, environment and deploy notes) and the project's changelog entry"
        " (`CHANGELOG.md`, \"Unreleased\" section) when the project keeps one.",
        "   - a change to a deployment boundary also updates the kept architecture diagram, as the `diagrams` skill"
        " describes."),
    "core/skills/tech-writing/SKILL.md": (
        "3. Keep one source for each fact: link to the existing reference instead of copying it, and update every place"
        " that the change makes wrong.",
        "   - kept diagrams are documentation too: update the ones the change makes wrong, as the `diagrams` skill"
        " describes."),
    "core/skills/architecture-review/SKILL.md": (
        "3. Boundaries and contracts: module responsibilities are cohesive, dependencies flow one way, contracts and"
        " data shapes at the boundaries are complete, including errors, and data ownership is clear.",
        "   - Diagrams: the proposal names each kept diagram it creates or changes and carries its block or delta, as"
        " the `diagrams` skill describes."),
}
REVIEW_ITEM = ("7. Diagrams: when the project keeps diagrams or the diff meets a diagram trigger, follow the review"
               " section of the `diagrams` skill.")
# The numbered labels of the `architecture-review` skill, mirrored by the engine's summary: unchanged.
ARCHITECTURE_LABELS = ("Options", "Coherence", "Boundaries and contracts", "Risks, reversibility and migration",
                       "Cost and performance", "Slicing", "Review skills")
CITING_AGENTS = ("dev", "dev-reviewer", "architect", "architect-reviewer", "qa")


def read(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


def skill_text() -> str:
    return read(SKILL_FILE)


def section(text: str, heading: str) -> str:
    return text.split(f"\n## {heading}\n\n", 1)[1].split("\n\n## ", 1)[0]


def flat(text: str) -> str:
    return " ".join(text.split())


def frontmatter(text: str) -> dict:
    return yaml.safe_load(text.split("---\n", 2)[1])


def knowledge(role: str) -> list[str]:
    return section(read(f"core/agents/{role}.md"), "Knowledge").split("\n")


class SkillFormatTests(unittest.TestCase):
    """AC2: a hidden knowledge skill, small, without references, managed for both targets."""

    def test_the_skill_is_hidden_with_its_codex_policy_and_no_references(self) -> None:
        fields = frontmatter(skill_text())

        self.assertEqual(fields["name"], SKILL)
        self.assertTrue(fields["description"].endswith(DESCRIPTION_END), fields["description"])
        self.assertIs(fields["disable-model-invocation"], True)
        self.assertEqual(read(f"core/skills/{SKILL}/agents/openai.yaml"), read("core/skills/devops/agents/openai.yaml"))
        self.assertFalse((REPO_ROOT / f"core/skills/{SKILL}/references").exists())

    def test_the_skill_stays_within_six_kib(self) -> None:
        self.assertLessEqual(len(skill_text().encode("utf-8")), MAX_SKILL_BYTES)

    def test_the_skill_has_its_sections_in_order(self) -> None:
        self.assertEqual(re.findall(r"(?m)^## (.+)$", skill_text()), SECTIONS)

    def test_the_skill_is_managed_for_both_targets_and_required(self) -> None:
        managed = read("scripts/lib/common.sh")

        self.assertIn(f'"core/skills/{SKILL}|.claude/skills/{SKILL}|claude"', managed)
        self.assertIn(f'"core/skills/{SKILL}|.agents/skills/{SKILL}|codex"', managed)
        self.assertIn(SKILL_FILE, validate.REQUIRED_FILES)
        self.assertIn(f"core/skills/{SKILL}/agents/openai.yaml", validate.REQUIRED_FILES)

    def test_the_module_is_in_the_fast_tier(self) -> None:
        self.assertIn("fast test_diagrams", read("tests/tiers.txt").splitlines())


class FormatAndPlaceTests(unittest.TestCase):
    """AC2, decisions 1 to 4: Mermaid with the base types, rendering on the host, place, names and header."""

    def setUp(self) -> None:
        self.types = flat(section(skill_text(), "Format and types"))
        self.place = flat(section(skill_text(), "Place, names and header"))

    def test_the_always_allowed_types_are_the_five_base_ones(self) -> None:
        allowed = re.search(r"Always allowed: (.+?)\. ", self.types)

        self.assertIsNotNone(allowed, self.types)
        self.assertEqual(tuple(re.findall(r"`([^`]+)`", allowed[1])), BASE_TYPES)

    def test_beta_types_are_not_used_and_c4_needs_a_declaration(self) -> None:
        self.assertIn("Beta types (`usecase-beta`, `architecture-beta`, swimlanes) are not used in kept diagrams; use"
                      " cases are a `flowchart LR`.", self.types)
        self.assertIn("the C4 syntax only when the project's `Diagrams:` line declares it", self.types)

        for beta in BETA_TYPES:
            with self.subTest(beta=beta):
                self.assertNotIn(beta, re.search(r"Always allowed: (.+?)\. ", self.types)[1])

    def test_rendering_is_checked_on_the_host_by_a_person(self) -> None:
        self.assertIn("no version is pinned", self.types)
        self.assertIn("A person checks the rendering in the pull request's preview", self.types)
        self.assertIn("with an `info` block in a throwaway comment, never in a kept file", self.types)
        self.assertIn("as plain text gets the `mermaid` fence", self.types)

    def test_place_names_and_header(self) -> None:
        self.assertIn("The project's diagrams location, else `docs/diagrams/`.", self.place)

        for name in (*KEPT, "`sequence-<flow>.md`", "`state-<entity>.md`", "`activity-<process>.md`",
                     "`use-cases-<area>.md`"):
            with self.subTest(name=name):
                self.assertIn(name, self.place)

        self.assertIn("one scope line, `Sources: <paths or globs of the code described>` or `Generated by: <command>`,"
                      " and `Not covered: <areas>` when partial", self.place)


class WhoKeepsWhatTests(unittest.TestCase):
    """AC2, decision 6: the table of the three kept diagrams and the criteria of the situational ones."""

    def setUp(self) -> None:
        self.text = section(skill_text(), "Who keeps what")

    def rows(self) -> list[list[str]]:
        lines = self.text.split("\n")
        start = lines.index(TABLE_HEADER)

        return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[start + 2:start + 5]]

    def test_the_table_has_creation_update_and_author_of_each_kept_diagram(self) -> None:
        rows = self.rows()

        self.assertEqual([row[0] for row in rows], list(KEPT))
        self.assertTrue(all(len(row) == 4 for row in rows), rows)
        self.assertIn("A migration; a schema, persisted entity or relationship change", rows[0][2])
        self.assertIn("a deployment boundary; a dependency between modules", rows[1][2])
        self.assertIn("never internal details", rows[2][2])
        self.assertIn("Only where a domain model exists", rows[2][1])

        for row in rows[:2]:
            with self.subTest(diagram=row[0]):
                self.assertIn("(limited)", row[1])
                self.assertTrue(row[3].startswith("`architect` in its proposal / Dev"), row[3])

        self.assertEqual(rows[2][3], "Dev")

    def test_the_roles_build_keep_and_check_as_decided(self) -> None:
        text = flat(self.text)

        self.assertIn("proposal names each kept diagram its decision creates or changes and carries the whole block or"
                      " its delta, or says none and why; the Dev records it.", text)
        self.assertIn("updates the diagram in the same branch as the change", text)
        self.assertIn("creates one limited to the touched area with `Not covered:` and proposes the full initial"
                      " diagram as backlog", text)
        self.assertIn("QA checks a diagram only when an acceptance criterion requires it, and never writes one.", text)

    def test_the_situational_criteria(self) -> None:
        items = [line[2:] for line in self.text.split("\n") if line.startswith("- ") and ": " in line[:14]]

        self.assertEqual(tuple(items), SITUATIONAL)


class GeneratedValidationAndReportTests(unittest.TestCase):
    """AC2, decisions 8 and 9: generated or hand-written, validation by reading, the report."""

    def test_generated_or_hand_written(self) -> None:
        text = flat(section(skill_text(), "Generated or hand-written"))

        self.assertTrue(text.startswith("Hand-written from the code read, by default"), text)
        self.assertIn("declares `Generated by: <command>`, is not edited by hand, and rerunning the command leaves an"
                      " empty diff", text)
        self.assertIn("Never generate from a database connection or dump.", text)
        self.assertIn("a conflict between code and diagram is reported, not resolved", text)
        # Cycle 2 (F3): what a diagram never holds.
        self.assertIn("No secrets, real data or internal hosts.", text)

    def test_validation_installs_nothing_and_the_report_names_the_diagrams(self) -> None:
        text = flat(section(skill_text(), "Validation and report"))

        self.assertIn("balanced fences, a first line of each block with an allowed type, the header", text)
        self.assertIn("install nothing", text)
        self.assertIn("Report the diagram files created or changed, or that the change met no diagram trigger", text)
        self.assertIn("\"render not executed\"", text)


class ProjectLineTests(unittest.TestCase):
    """AC5, decision 10: on by default; the project's `Diagrams:` line turns it off or names another location,
    format or types, in the skill, the template and the customization guide."""

    def test_the_skill_states_the_opt_out_and_the_other_choices(self) -> None:
        text = flat(section(skill_text(), "Project line"))

        self.assertIn("The guidance is on by default.", text)
        self.assertIn(f"`{OPT_OUT}` turns it off", text)
        self.assertIn("another location, another format the project already uses, or the types also allowed on its"
                      " host", text)

    def test_the_template_offers_the_line_without_choosing_the_opt_out(self) -> None:
        template = read("docs/templates/project/AGENTS.md")
        overrides = template.split("\n## Overrides of global defaults\n", 1)[1].split("\n## ", 1)[0]
        lines = [line for line in overrides.splitlines() if line.startswith("- Diagrams: ")]

        self.assertEqual(len(lines), 1, overrides)
        self.assertIn("this project keeps no diagrams |", lines[0])
        self.assertIn("diagrams live in <dir>", lines[0])
        self.assertEqual(template.count("Diagrams:"), 1)
        # Cycle 2 (F2): the default place is the project's own, as in the skill and the customization guide.
        self.assertTrue(lines[0].endswith("; without this line, the agents keep Mermaid diagrams where the project"
                                          " already has them, else in `docs/diagrams/`."), lines[0])

    def test_the_customization_guide_documents_the_line(self) -> None:
        guide = read("docs/customization.md")
        rows = [line for line in guide.splitlines() if line.startswith("| Diagrams")]

        self.assertEqual(len(rows), 1)
        self.assertIn(f"`{OPT_OUT}`", rows[0])
        self.assertIn("../core/skills/diagrams/SKILL.md", rows[0])
        self.assertIn("`diagrams`", guide.split("do not reuse a global skill's name", 1)[1].split("\n", 1)[0])


class ReviewSectionTests(unittest.TestCase):
    """AC6, decision 7: only what a reviewer receives; no trigger, no finding; `Sources:` is not a trigger."""

    def setUp(self) -> None:
        self.text = section(skill_text(), "Review")

    def test_only_the_change_review_run_follows_it_and_sources_is_not_a_trigger(self) -> None:
        text = flat(self.text)

        self.assertTrue(text.startswith("Only the `change-review` run follows this section, with the diff, the"
                                        " repository and the project's instructions."), text)
        self.assertIn(NOT_A_TRIGGER, text)

    def test_a_changed_diagram_starts_the_check_without_a_trigger(self) -> None:
        self.assertIn(STARTS, flat(self.text))
        self.assertIn("Only the triggers of decision 6, or a changed diagram, start the check;",
                      flat(read("docs/decisions/0016-diagrams-as-code.md")))

    def test_the_rules_in_order(self) -> None:
        items = re.findall(r"(?m)^(\d+)\. (.+)$", self.text)

        self.assertEqual([number for number, _ in items], ["1", "2", "3", "4", "5"])

        for (_, item), expected in zip(items, REVIEW_RULES):
            with self.subTest(rule=expected[:40]):
                self.assertTrue(item.startswith(expected), item)

    def test_a_missing_or_partial_kept_diagram_and_an_outdated_one(self) -> None:
        text = flat(self.text)

        self.assertIn(PARTIAL, text)
        self.assertIn("a finding (file, trigger, fix) when it now contradicts or omits what its scope says it shows",
                      text)
        self.assertIn("Findings are medium severity and material by default.", text)


class RoleCitationTests(unittest.TestCase):
    """AC3: the role sources cite the skill; the pinned lines stay whole and gain a sub-item."""

    def test_the_dev_architect_and_qa_cite_the_skill_in_their_knowledge(self) -> None:
        for role, item in (("dev", DEV_ITEM), ("architect", ARCHITECT_ITEM), ("qa", QA_ITEM)):
            with self.subTest(role=role):
                self.assertIn(item, knowledge(role))

    def test_the_dev_output_names_the_diagrams_outside_a_delivery(self) -> None:
        output = section(read("core/agents/dev.md"), "Output")

        self.assertTrue(output.startswith("In a delivery invocation, the report the `delivery` skill defines"))
        self.assertTrue(output.rstrip("\n").endswith(DEV_OUTPUT), output)

    def test_each_pinned_line_is_intact_and_followed_by_its_sub_item(self) -> None:
        for rel, (line, sub_item) in PINNED.items():
            with self.subTest(file=rel):
                self.assertIn(f"\n{line}\n{sub_item}\n", read(rel))

    def test_the_generated_agents_cite_the_skill_and_only_the_dev_has_the_output_sentence(self) -> None:
        for role in CITING_AGENTS:
            for rel in (f"dist/claude/agents/{role}.md", f"dist/codex/agents/{role}.toml"):
                text = read(rel)

                with self.subTest(file=rel):
                    self.assertRegex(text, CITATION)
                    self.assertEqual("met no diagram trigger" in text, role == "dev")

    def test_the_global_instructions_carry_nothing_of_the_skill(self) -> None:
        # Decision 13: the trigger reaches the roles through their Knowledge only; the instructions stay below their
        # ceiling (tests/test_role_knowledge_skills.py) without a diagram line.
        instructions = read("core/instructions.md")

        self.assertNotIn("diagram", instructions.lower())
        self.assertLess(len(instructions.encode("utf-8")), INSTRUCTIONS_CEILING_BYTES)


class ReviewItemTests(unittest.TestCase):
    """AC4: one short item in `change-review`; a sub-item in `architecture-review` without a new numbered label."""

    def test_change_review_gains_one_short_last_item(self) -> None:
        evaluate = section(read("core/skills/change-review/SKILL.md"), "What to evaluate")
        items = re.findall(r"(?m)^(\d+)\. ", evaluate)

        self.assertEqual(items, ["1", "2", "3", "4", "5", "6", "7"])
        self.assertIn(f"\n{REVIEW_ITEM}\n", evaluate)
        self.assertLessEqual(len(REVIEW_ITEM.encode("utf-8")), MAX_REVIEW_ITEM_BYTES)

    def test_architecture_review_keeps_its_numbered_labels(self) -> None:
        evaluate = section(read("core/skills/architecture-review/SKILL.md"), "What to evaluate")

        self.assertEqual(tuple(re.findall(r"(?m)^\d+\. ([^:\n]+):", evaluate)), ARCHITECTURE_LABELS)
        self.assertNotIn("diagram", read("second-ai/sa_prompt.py").lower())


class SecondAiDefinitionTests(unittest.TestCase):
    """AC4: a role run by another AI loads the paired reviewers with the skill and its review section."""

    def test_the_paired_reviewers_and_the_architect_load_with_the_skill(self) -> None:
        for role, skill in (("dev-reviewer", None), ("dev-reviewer", "secure-code-review"),
                            ("architect-reviewer", None), ("architect", None)):
            with self.subTest(role=role, skill=skill):
                definition = sa_roles.load(role, core_reader(), skill)
                skills = dict(definition.skills)

                self.assertIn(SKILL, skills)
                self.assertIn("\n## Review\n", skills[SKILL])

    def test_the_dev_reviewer_run_carries_the_review_item(self) -> None:
        skills = dict(sa_roles.load("dev-reviewer", core_reader()).skills)

        self.assertIn(REVIEW_ITEM, skills["change-review"])

    def test_a_refused_skill_makes_the_definition_unusable(self) -> None:
        with self.assertRaises(sa_roles.Unusable):
            sa_roles.load("dev-reviewer", core_reader(refused={("skills", SKILL)}))


class ChangelogAndDocsTests(unittest.TestCase):
    """AC7: the changelog's Added entry and Upgrade note, and the team guide's list of role skills."""

    def setUp(self) -> None:
        self.unreleased = read("CHANGELOG.md").split("\n## Unreleased\n", 1)[1].split("\n## ", 1)[0]

    def test_the_added_entry_names_the_skill_for_both_targets(self) -> None:
        added = self.unreleased.split("\n### Added\n", 1)[1].split("\n### ", 1)[0]

        self.assertIn(f"- `{SKILL}` skill, hidden, installed for Claude Code", added)
        self.assertIn("See decision record 0016.", flat(added))

    def test_the_upgrade_note_is_numbered_after_the_earlier_ones_and_names_the_opt_out(self) -> None:
        upgrade = self.unreleased.split("\n### Upgrade\n", 1)[1]
        numbers = [int(number) for number in re.findall(r"(?m)^(\d+)\. ", upgrade)]
        last = flat(re.split(r"(?m)^\d+\. ", upgrade)[-1])

        self.assertEqual(numbers, list(range(1, len(numbers) + 1)))
        self.assertTrue(last.startswith(f"Rerun `./scripts/install.sh` to link the new `{SKILL}` skill for each"
                                        " installed target"), last)
        self.assertIn("on by default", last)
        self.assertIn(f"`{OPT_OUT}`", last)

    def test_the_team_guide_lists_the_skill_with_its_roles(self) -> None:
        self.assertIn(f"[`{SKILL}`](../core/skills/{SKILL}/SKILL.md) (the `dev`, the `architect`, `qa` and their"
                      " reviewers:", flat(read("docs/team.md")))

    def test_the_decision_record_is_accepted(self) -> None:
        record = read("docs/decisions/0016-diagrams-as-code.md")

        self.assertTrue(record.startswith("# 0016. Diagrams as code in the development flow\n"))
        self.assertIn("- **Status:** Accepted (2026-12-17)", record)
        self.assertNotIn("provisional", record)
        self.assertNotIn("owner pending", record)


if __name__ == "__main__":
    unittest.main()
