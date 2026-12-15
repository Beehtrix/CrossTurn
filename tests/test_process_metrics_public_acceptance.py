"""Acceptance tests of the public monthly report (issue #105), written by QA from the acceptance criteria and the
owner's later decisions (decision record 0006, amendment of #105; docs/process-metrics.md, "Public version"): the
scenarios that the Dev's tests leave open. Synthetic CSV files only, in temporary directories."""

from __future__ import annotations

import contextlib
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

from process_metrics_public_support import (
    CATALOGS,
    CLIENT,
    EARLIER,
    EVERY_ROLE,
    NOISES,
    OWN,
    SUPPRESSED,
    PublicTestCase,
    Rows,
    crowd,
    escaped_defect,
    group,
    member,
    unlinked,
    value,
)
from process_metrics_report_support import (
    EXTRACTOR_DIR,
    MONTH,
    OTHER_MODEL,
    PRICES,
    QUALITY_SERIES,
    REPO_ROOT,
    markdown_tables,
    text,
)
from test_process_metrics_public_command import INTERNAL, PUBLIC, PublicCommandTestCase

sys.path.insert(0, str(EXTRACTOR_DIR))

import pm_public  # noqa: E402

AGED_NS = 1_000_000_000
NOT_WRITABLE = "error: out: not_writable\n"


def clients_like_the_own(count: int = 5) -> Rows:
    """Client issues with the same numbers as own ones, in the month and series of the own issues, with an escaped
    defect whose number and origin are those of own rows too, and invocations without an issue of the files."""
    return group(count, alias=CLIENT, kind="client") + escaped_defect(300, 1, CLIENT, "client") + unlinked()


def reversed_rows(rows: Rows) -> Rows:
    return Rows(*(list(reversed(part)) for part in rows.parts))


class CommandAcceptanceTestCase(PublicCommandTestCase):
    def run_public(self, rows: Rows) -> tuple[dict[str, bytes], str]:
        """(the bytes of each public file, the summary) of a public run that must work."""
        rows.extraction().write(self.csv)
        self.assertEqual(self.run_main(*self.public_argv()), 0, self.stderr)

        return {language: (self.out / name).read_bytes() for language, name in PUBLIC.items()}, self.stdout

    def files(self) -> dict[str, tuple[bytes, int, int]]:
        """{name: (content, modification time, permission bits)} of the output directory."""
        return {path.name: (path.read_bytes(), path.stat().st_mtime_ns, path.stat().st_mode & 0o777)
                for path in self.out.iterdir()}


class OwnProjectsAtTheThresholdTests(CommandAcceptanceTestCase):
    """AC8, AC9, AC27 and AC32: the client issues are left out before anything is computed, so they never lift a
    month to the 20 issues that make its rows exist."""

    def test_ac9_ac27_ac32_clients_never_lift_a_month_of_19_own_issues_to_20(self) -> None:
        alone, summary = self.run_public(group(19))
        mixed, mixed_summary = self.run_public(group(19) + clients_like_the_own())
        self.assertEqual((mixed, mixed_summary), (alone, summary))
        self.assertEqual(summary, "files: 2\nissues: 19\ncohort: 19\nmonths: 1\n")

        for language, report in mixed.items():
            with self.subTest(language=language):
                report_text = report.decode("utf-8")
                self.assertIn(CATALOGS[language]["line_public_nothing"], report_text)
                # Each table keeps its header and separator, and no row.
                self.assertEqual({len(table) for table in markdown_tables(report_text)}, {2})

    def test_ac9_ac27_clients_change_no_byte_of_a_month_of_20_own_issues(self) -> None:
        alone, summary = self.run_public(group(20))
        self.assertEqual(self.run_public(group(20) + clients_like_the_own()), (alone, summary))
        self.assertIn("| `cohort` | 20 |", alone["en"].decode("utf-8"))

    def test_ac2_the_order_of_the_rows_changes_no_public_byte(self) -> None:
        rows = crowd() + clients_like_the_own()

        # clients_like_the_own() has the invocations without an issue of the files already.
        for name, noise in NOISES.items():
            if name != "invocations without an issue of the files":
                rows += noise

        self.assertEqual(self.run_public(reversed_rows(rows)), self.run_public(rows))


class MonthBelow20Tests(PublicTestCase):
    """The owner's decision that a month below 20 own issues changes no public byte, for the month of the report
    itself, beside an earlier month of 20 that stays in the trend."""

    def test_the_content_of_a_report_month_below_20_changes_no_public_byte(self) -> None:
        earlier = group(20, month=EARLIER)
        expected = self.texts(earlier)
        varied = (group(12, first=100, roles=EVERY_ROLE, ratio=3.0, bugs=2)
                  + group(7, first=150, model=OTHER_MODEL, roles=("dev", "security-reviewer", "qa"), ratio=0.5)
                  + escaped_defect(400, 100) + escaped_defect(401, 150))

        for name, month in {"nineteen plain issues": group(19, first=100), "nineteen varied issues": varied}.items():
            with self.subTest(month=name):
                self.assertEqual(self.texts(earlier + month), expected)

        trend = self.public(earlier + varied).tables("table_trend_eff")
        self.assertEqual([[text(row[0]) for row in table.rows] for table in trend], [[EARLIER]])


class ValuesThatStayPublishedTests(PublicTestCase):
    """Owner decisions: zero totals are not suppressed, and the two invocation counters stay, a residual risk (R21)."""

    def test_a_total_of_zero_over_20_issues_is_shown_not_suppressed(self) -> None:
        rows = group(20)
        rows.findings = [row for row in rows.findings if (row["role"], row["kind"]) != ("reviewer", "defect")]

        for row in rows.roles:
            row["checks_blocked"] = 0

        document = self.public(rows)
        zeros = {
            "M7 of all roles": document.row("table_m7", series=QUALITY_SERIES.label)["col_m7_total"],
            "G-P3 of all roles": document.row("table_gp3", role="scope_all", series=QUALITY_SERIES.label)["col_gp3"],
            "G-P3 of QA": document.row("table_gp3", role="qa", series=QUALITY_SERIES.label)["col_gp3"],
        }

        for name, cell in zeros.items():
            with self.subTest(total=name):
                self.assertNotEqual(cell, SUPPRESSED)
                self.assertEqual(value(cell), 0)

    def test_r21_the_invocation_counters_of_the_month_stay_published(self) -> None:
        rows = group(20)

        for run in rows.runs:
            if (run["issue_number"], run["role"]) == (1, "dev"):
                run["cost_usd_eq"] = None
            elif (run["issue_number"], run["role"]) == (2, "qa"):
                run["incomplete"] = True

        public = self.public(rows).counts("table_measurement")
        self.assertEqual(list(public), ["open_issues", "invocations_unpriced", "invocations_incomplete"])
        self.assertEqual(public, self.internal(rows).counts("table_measurement"))
        self.assertEqual((public["invocations_unpriced"], public["invocations_incomplete"]), (1, 1))


class MonthInProgressTests(PublicTestCase):
    """The alternative flow of a month in progress: its line stays, M1 and M4 wait for the maturity, and the only days
    are those of `--as-of`, of the maturity and of the price table (AC15, AC29)."""

    def test_ac15_ac29_a_month_in_progress_keeps_its_warning_and_hides_m1_and_m4(self) -> None:
        month, as_of, matures = "2026-12", "2026-12-20", "2027-01-31"
        rows = group(20, month=month)
        document = self.public(rows, month=month, as_of=as_of)
        lines = document.lines()
        self.assertIn("line_in_progress", lines)
        self.assertEqual(lines["line_immature"], {"date": matures})
        self.assertEqual(value(lines["line_cohort"]["n"]), 20)
        self.assertEqual(document.tables("table_escapes"), [])
        escapes = document.rows("table_escapes_immature")[0]
        self.assertEqual({escapes[column] for column in ("col_m4", "col_m4b", "col_recurrences", "col_m1")}, {SUPPRESSED})

        for language, report in self.texts(rows, month=month, as_of=as_of).items():
            with self.subTest(language=language):
                self.assertIn(CATALOGS[language]["line_in_progress"], report)
                self.assertLessEqual(set(re.findall(r"\d{4}-\d{2}-\d{2}", report)), {as_of, matures, PRICES})
                self.assertNotRegex(report, r"\d:\d|\dT\d")


class FilesAcceptanceTests(CommandAcceptanceTestCase):
    """AC1, AC6 and AC12: the files of the public mode, and the checks that guard them."""

    def test_ac1_a_public_run_changes_no_other_file_and_its_files_are_private(self) -> None:
        crowd().extraction().write(self.csv)
        (self.out / "notes.txt").write_text("kept", encoding="utf-8")

        for name in PUBLIC.values():
            (self.out / name).write_text("an earlier version", encoding="utf-8")
            (self.out / name).chmod(0o644)

        inputs = {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in self.csv.iterdir()}
        before = self.aged()
        self.assertEqual(self.run_main(*self.public_argv()), 0, self.stderr)
        after = self.files()
        self.assertEqual(set(after), set(before))
        self.assertEqual(after["notes.txt"], before["notes.txt"])
        self.assertEqual({path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in self.csv.iterdir()}, inputs)

        for name in PUBLIC.values():
            with self.subTest(file=name):
                self.assertEqual(after[name][2], 0o600)
                self.assertNotEqual(after[name][0], before[name][0])

    def test_ac6_a_link_in_place_of_a_public_file_is_not_followed_and_stops_the_public_run_only(self) -> None:
        crowd().extraction().write(self.csv)
        target = self.tmp / "target.md"
        target.write_text("untouched", encoding="utf-8")
        (self.out / PUBLIC["pt-BR"]).symlink_to(target)
        self.assertEqual(self.run_main(*self.public_argv()), 2)
        self.assertEqual((self.stderr, self.stdout), ("error: out: existing_output_not_a_regular_file\n", ""))
        self.assertEqual(sorted(path.name for path in self.out.iterdir()), [PUBLIC["pt-BR"]])
        self.assertEqual(self.run_main(*self.argv()), 0, self.stderr)
        self.assertEqual(sorted(path.name for path in self.out.iterdir()), sorted([PUBLIC["pt-BR"], *INTERNAL.values()]))
        self.assertTrue((self.out / PUBLIC["pt-BR"]).is_symlink())
        self.assertEqual(target.read_text(encoding="utf-8"), "untouched")

    def test_ac6_an_output_inside_a_git_repository_is_refused_in_the_public_mode(self) -> None:
        crowd().extraction().write(self.csv)
        (self.tmp / "repository" / ".git").mkdir(parents=True)
        self.out = self.tmp / "repository" / "out"
        self.out.mkdir()
        argv = self.public_argv()
        argv[argv.index("--out") + 1] = self.out
        self.assert_refused("error: out: inside_git_repository\n", *argv)

    def test_ac12_only_the_public_mode_refuses_an_alias_with_both_kinds(self) -> None:
        (crowd() + member(90, OWN, "client")).extraction().write(self.csv)
        self.assertEqual(self.run_main(*self.argv()), 0, self.stderr)
        self.assertEqual(sorted(path.name for path in self.out.iterdir()), sorted(INTERNAL.values()))
        self.assertEqual(self.run_main(*self.public_argv()), 2)
        self.assertEqual((self.stderr, self.stdout), ("error: issues.csv: alias_with_two_kinds\n", ""))
        self.assertEqual(sorted(path.name for path in self.out.iterdir()), sorted(INTERNAL.values()))


class WritingAcceptanceTests(CommandAcceptanceTestCase):
    """The owner's decision that both files of a run are written all or nothing, in both modes, except the documented
    window between the two renames; and AC41 when earlier public files exist."""

    def written(self) -> dict[str, tuple[bytes, int, int]]:
        """The files of both modes of a clean extraction, aged so that a new write shows."""
        crowd().extraction().write(self.csv)

        for argv in (self.argv(), self.public_argv()):
            self.assertEqual(self.run_main(*argv), 0, self.stderr)

        return self.aged()

    def failing_rename(self, failing: int) -> contextlib.AbstractContextManager:
        real, calls = os.replace, []

        def replace(source: object, destination: object) -> None:
            calls.append(destination)

            if len(calls) == failing:
                raise OSError("synthetic failure")

            real(source, destination)

        return mock.patch("os.replace", replace)

    def test_a_failing_first_rename_replaces_no_file_and_leaves_no_temporary(self) -> None:
        before = self.written()

        for argv in (self.argv(), self.public_argv()):
            with self.subTest(public="--public" in argv), self.failing_rename(1):
                self.assertEqual(self.run_main(*argv), 2)
                self.assertEqual((self.stderr, self.stdout), (NOT_WRITABLE, ""))
                self.assertEqual(self.files(), before)

    def test_a_failure_between_the_two_renames_is_the_documented_window_and_leaves_no_temporary(self) -> None:
        before = self.written()

        for argv, names in ((self.argv(), INTERNAL), (self.public_argv(), PUBLIC)):
            with self.subTest(public="--public" in argv), self.failing_rename(2):
                self.assertEqual(self.run_main(*argv), 2)
                self.assertEqual((self.stderr, self.stdout), (NOT_WRITABLE, ""))
                after = self.files()
                self.assertEqual(set(after), set(before))
                replaced = [name for name in names.values() if after[name][1] != AGED_NS]
                self.assertEqual(len(replaced), 1)
                self.assertEqual(after[replaced[0]][2], 0o600)
                self.assertEqual({name: after[name] for name in after if name not in replaced},
                                 {name: before[name] for name in before if name not in replaced})
                os.utime(self.out / replaced[0], ns=(AGED_NS, AGED_NS))

        doc = (REPO_ROOT / "docs/process-metrics.md").read_text(encoding="utf-8")
        self.assertIn("unless the failure comes between the two renames", doc)

    def test_ac41_a_counter_without_a_rule_keeps_the_earlier_public_files(self) -> None:
        before = self.written()
        rule = pm_public.TABLES["table_flow_counters"]
        narrower = pm_public.Rows(rule.rows.column, frozenset(cell for cell in rule.rows.kept if cell.text != "`measured`"))

        with mock.patch.dict(pm_public.TABLES, {"table_flow_counters": pm_public.TableRule(rule.columns, narrower)}):
            self.assertEqual(self.run_main(*self.public_argv()), 3)

        self.assertEqual((self.stderr, self.stdout), ("error: internal: NoPublicRule\n", ""))
        self.assertEqual(self.files(), before)


class PublicProcessTests(CommandAcceptanceTestCase):
    """The command as the owner runs it, in a process of its own: the summary and the files of the own projects only."""

    def test_ac1_ac10_the_command_writes_the_public_files_of_the_own_projects(self) -> None:
        (crowd() + clients_like_the_own()).extraction().write(self.csv)
        result = subprocess.run([sys.executable, str(EXTRACTOR_DIR / "pm_report.py"), *map(str, self.public_argv())],
                                capture_output=True, text=True, timeout=300, check=False)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(result.stdout, "files: 2\nissues: 25\ncohort: 23\nmonths: 1\n")
        self.assertEqual(sorted(path.name for path in self.out.iterdir()), sorted(PUBLIC.values()))

        for language, name in PUBLIC.items():
            report = (self.out / name).read_text(encoding="utf-8")

            with self.subTest(language=language):
                self.assertTrue(report.startswith(f"# {CATALOGS[language]['title_public'].format(month=MONTH)}\n"))

                for hidden in (OWN, CLIENT, "security-reviewer", "privacy-reviewer", "qa_other_defects", "other_month"):
                    self.assertNotIn(hidden, report)


class DecisionsDocumentationTests(unittest.TestCase):
    """The owner's later decisions are stated where the documentation and decision record 0006 keep the rules."""

    def test_the_documentation_states_the_owner_decisions(self) -> None:
        doc = (REPO_ROOT / "docs/process-metrics.md").read_text(encoding="utf-8")
        public = doc.split("### Public version")[1].split("\n## ")[0]
        amendment = (REPO_ROOT / "docs/decisions/0006-process-metrics-instrument.md").read_text(
            encoding="utf-8").split("## Amendment: public monthly report (#105)")[1]

        for phrase in ("`qa_other_defects`", "other than `cohort`", "a total of zero", "Zeros are not suppressed",
                       "`invocations_incomplete`", "residual risk", "trend has only the months with 20 own issues"):
            with self.subTest(document="docs", phrase=phrase):
                self.assertIn(phrase, public)

        for phrase in ("`qa_other_defects`", "other than `cohort`", "zeros are not suppressed", "Status: Accepted"):
            with self.subTest(document="decision record", phrase=phrase):
                self.assertIn(phrase, amendment)


if __name__ == "__main__":
    unittest.main()
