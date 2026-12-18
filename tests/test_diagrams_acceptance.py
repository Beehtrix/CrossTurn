"""QA acceptance tests of the `diagrams` skill (issue #184, slices S1 and S2 of decision record 0016).

They complement `test_diagrams`, which pins the text of the skill and of the role items: here a role run by another AI
loads its definition through the engine's real reader (the checkout, and a trusted copy with the installation check on)
and receives the skill only when its role cites it (AC4); the installer's usage counts agree with the managed items of
each target (AC7); the Upgrade note is the twentieth (AC7); and the decision record has the structure of the confirmed
proposal, with dated sources (AC1). Synthetic data only; no real AI is started.
"""

from __future__ import annotations

import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from second_ai_support import REPO_ROOT, engine, module, safe_modes

SKILL = "diagrams"
# The roles another AI may run whose definition carries the skill: the `architect` cites it in its Knowledge, and the
# generated reviewers inherit the Knowledge of the `architect` and the `dev` (decision record 0011, decision 4).
CARRYING = {"architect", "architect-reviewer", "dev-reviewer"}
RECORD = "docs/decisions/0016-diagrams-as-code.md"
RECORD_SECTIONS = ["Context", "Decision", "Consequences", "Revisit when", "Sources"]
NUMBERS = {"forty-five": 45, "forty-six": 46, "forty-seven": 47, "forty-eight": 48, "forty-nine": 49}


def read(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


def flat(text: str) -> str:
    return " ".join(text.split())


class DelegatedRoleRunTests(unittest.TestCase):
    """AC4: through the engine's own reader, each role run carries the skill and its review section only when its
    definition cites it, with every review skill a `dev-reviewer` run may take."""

    def assert_carried_as_cited(self, command, roles) -> None:
        for role in roles.ROLES:
            for skill in roles.review_skills(role):
                with self.subTest(role=role, skill=skill):
                    definition = roles.load(role, command.read_definition, skill)
                    skills = dict(definition.skills)

                    self.assertEqual(SKILL in skills, role in CARRYING, sorted(skills))

                    if role in CARRYING:
                        self.assertIn("\n## Review\n", skills[SKILL])
                        self.assertIn("Findings are medium severity and material by default.", skills[SKILL])

    def test_each_delegable_role_receives_the_skill_only_when_it_cites_it(self) -> None:
        with engine() as command:
            roles = module("sa_roles")

            self.assertLessEqual(CARRYING, set(roles.ROLES))
            self.assert_carried_as_cited(command, roles)
            self.assertIsNone(module("sa_run")._unusable(tuple(roles.ROLES),
                                                         mock.Mock(read_definition=command.read_definition)))

    def test_the_same_from_a_trusted_copy_with_the_installation_check_on(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="diagrams-acceptance-"))
        self.addCleanup(shutil.rmtree, tmp)
        core = tmp / "core"
        shutil.copytree(REPO_ROOT / "core", core, ignore=shutil.ignore_patterns("__pycache__"))
        safe_modes(core)

        with engine() as command:
            roles = module("sa_roles")

            with mock.patch.object(command, "CORE", str(core)), mock.patch.object(command._SourceFinder, "verify", True):
                self.assert_carried_as_cited(command, roles)

    def test_a_skill_with_references_would_make_the_carrying_roles_unusable(self) -> None:
        # The 6 KiB skill must stay without references/ (AC2): the reader refuses one, and every carrying role with it.
        tmp = Path(tempfile.mkdtemp(prefix="diagrams-acceptance-"))
        self.addCleanup(shutil.rmtree, tmp)
        core = tmp / "core"
        shutil.copytree(REPO_ROOT / "core", core, ignore=shutil.ignore_patterns("__pycache__"))
        (core / "skills" / SKILL / "references").mkdir()

        with engine() as command:
            roles = module("sa_roles")

            with mock.patch.object(command, "CORE", str(core)):
                for role in roles.ROLES:
                    with self.subTest(role=role):
                        if role in CARRYING:
                            with self.assertRaises(roles.Unusable):
                                roles.load(role, command.read_definition)
                        else:
                            roles.load(role, command.read_definition)


class InstallerUsageCountTests(unittest.TestCase):
    """AC7: the installer's usage text counts the managed items of each target, the new skill included."""

    def managed_count(self, target: str) -> int:
        block = read("scripts/lib/common.sh").split("MANAGED_ITEMS=(\n", 1)[1].split("\n)\n", 1)[0]
        owners = re.findall(r'(?m)^\s*"[^"|]+\|[^"|]+\|([a-z,]+)"\s*$', block)

        return sum(1 for owner in owners if target in owner.split(","))

    def test_the_usage_counts_match_the_managed_items(self) -> None:
        usage = flat(read("scripts/install.sh").split("<<'EOF'\n", 1)[1].split("\nEOF\n", 1)[0])

        for target in ("claude", "codex"):
            with self.subTest(target=target):
                stated = re.search(rf"{target}: ([a-z-]+) items", usage)

                self.assertIsNotNone(stated, usage)
                self.assertEqual(NUMBERS.get(stated[1]), self.managed_count(target))


class UpgradeNoteTests(unittest.TestCase):
    """AC7: the note of this change is Upgrade note 20 and names both targets' rerun and the Codex copies it refreshes.
    Later notes may follow it, and may name the skill, without moving it (as in `test_discovery_acceptance`)."""

    def test_the_note_is_the_twentieth_and_names_the_refreshed_copies(self) -> None:
        unreleased = read("CHANGELOG.md").split("\n## Unreleased\n", 1)[1].split("\n## ", 1)[0]
        upgrade = unreleased.split("\n### Upgrade\n", 1)[1]
        numbers = [int(number) for number in re.findall(r"(?m)^(\d+)\. ", upgrade)]
        notes = dict(re.findall(r"(?ms)^(\d+)\. (.+?)(?=^\d+\. |\Z)", upgrade))
        own = [number for number, body in notes.items() if f"link the new `{SKILL}` skill" in flat(body)]

        self.assertEqual(numbers, list(range(1, len(numbers) + 1)))
        self.assertEqual(own, ["20"])
        self.assertIn("the Codex copies of the `architect`, `architect-reviewer`, `dev`, `dev-reviewer` and `qa`"
                      " agents", flat(notes["20"]))


class DecisionRecordTests(unittest.TestCase):
    """AC1: the record has the confirmed proposal's structure, thirteen decisions and dated sources."""

    def setUp(self) -> None:
        self.record = read(RECORD)

    def section(self, heading: str) -> str:
        return self.record.split(f"\n## {heading}\n\n", 1)[1].split("\n## ", 1)[0]

    def test_the_sections_are_the_confirmed_ones_in_order(self) -> None:
        self.assertEqual(re.findall(r"(?m)^## (.+)$", self.record), RECORD_SECTIONS)

    def test_the_decision_has_thirteen_numbered_items(self) -> None:
        numbers = [int(number) for number in re.findall(r"(?m)^(\d+)\. \*\*", self.section("Decision"))]

        self.assertEqual(numbers, list(range(1, 14)))

    def test_the_approval_records_the_reviews_and_the_owner_confirmation(self) -> None:
        header = flat(self.record.split("\n## Context\n", 1)[0])

        self.assertIn("- **Status:** Accepted (2026-12-17)", header)
        self.assertIn("reviewed by the architect-reviewer", header)
        self.assertIn("The owner confirmed it on 2026-12-17", header)

    def test_the_sources_are_dated_and_linked(self) -> None:
        sources = self.section("Sources")

        self.assertRegex(sources.split("\n", 1)[0], r"^Consulted by the main agent on \d{4}-\d{2}-\d{2}\.$")
        self.assertGreaterEqual(len(re.findall(r"https://\S+", sources)), 5)

    def test_the_review_decision_keeps_sources_from_being_a_trigger(self) -> None:
        # AC6 in the record: decision 7 holds the review rules the skill's review section follows.
        decision = flat(self.section("Decision").split("\n7. **", 1)[1].split("\n8. **", 1)[0])

        self.assertIn("`Sources:`", decision)
        self.assertIn("Only the triggers of decision 6, or a changed diagram, start the check;", decision)


if __name__ == "__main__":
    unittest.main()
