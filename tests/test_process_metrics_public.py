"""Tests of the public monthly report (issue #105, decision record 0006, amendment of #105): the own projects only,
the projection of the internal document through the public rules, and the command with `--public`."""

from __future__ import annotations

import dataclasses
import re
import sys
import unittest
from collections import Counter

from process_metrics_public_support import (
    CATALOGS,
    CLIENT,
    EARLIER,
    EMPTY,
    ESCAPE_VALUES,
    HIDDEN,
    NOISES,
    OWN,
    SHARED_TEXTS,
    SUPPRESSED,
    PublicTestCase,
    Rows,
    crowd,
    escaped_defect,
    group,
    is_suppressed,
    member,
    own_rows,
    project,
    table_rows,
    tables,
    unlinked,
    value,
    without_qa,
)
from process_metrics_report_support import (
    AS_OF,
    EXTRACTOR_DIR,
    MODEL,
    MONTH,
    OTHER_MODEL,
    PRICES,
    QUALITY_SERIES,
    REPO_ROOT,
    SERIES,
    Document,
    Extraction,
    ReportTestCase,
    issue,
    markdown_tables,
    numbers,
    text,
)

sys.path.insert(0, str(EXTRACTOR_DIR))

import pm_dataset  # noqa: E402
import pm_document  # noqa: E402
import pm_public  # noqa: E402
import pm_report  # noqa: E402
from pm_document import Fraction, Line, Marks, Raw, Table, WithInterval  # noqa: E402
from pm_files import InputError  # noqa: E402
from pm_quality import DEFECT_REASONS  # noqa: E402
from pm_records import REVIEWER_ROLES  # noqa: E402

FIRST = "2026-09"

class OwnSubsetTests(ReportTestCase):
    """Slice 1: the filter before any computation (AC8, AC9, AC11 to AC13 at the level of the dataset)."""

    def test_ac8_only_own_issues_and_their_rows_are_kept(self) -> None:
        everything = own_rows()

        for rows in NOISES.values():
            everything += rows

        dataset = self.dataset(everything.extraction())
        subset = pm_public.own_subset(dataset)
        self.assertEqual({issue.row["repo_kind"] for issue in subset.issues}, {"own"})
        self.assertEqual([issue.key for issue in subset.issues],
                         [issue.key for issue in dataset.issues if issue.key[0] == OWN])
        self.assertEqual([pm_dataset.key_of(row) for row in subset.escaped], [(OWN, 30)])
        self.assertEqual(subset.links, Counter())
        self.assertEqual(subset.issues[0].runs, dataset.issues[[issue.key for issue in dataset.issues].index((OWN, 1))].runs)

    def test_ac9_client_and_unlinked_rows_change_nothing(self) -> None:
        expected = pm_public.own_subset(self.dataset(own_rows().extraction()))

        for name, noise in NOISES.items():
            with self.subTest(noise=name):
                self.assertEqual(pm_public.own_subset(self.dataset((own_rows() + noise).extraction())), expected)

        # Changing the client rows, kept valid, changes nothing either.
        changed = group(3, first=40, alias=CLIENT, kind="client", ratio=3.0)
        self.assertEqual(pm_public.own_subset(self.dataset((own_rows() + changed).extraction())), expected)

    def test_ac11_only_clients_give_the_dataset_of_an_empty_extraction(self) -> None:
        clients = group(3, alias=CLIENT, kind="client") + escaped_defect(9, 1, CLIENT, "client") + unlinked()
        self.assertEqual(pm_public.own_subset(self.dataset(clients.extraction())), self.dataset(Extraction()))

    def test_ac12_an_alias_with_both_kinds_is_refused_without_its_name(self) -> None:
        mixed = own_rows() + member(90, OWN, "client")

        with self.assertRaises(InputError) as caught:
            pm_public.check_kinds(self.dataset(mixed.extraction()))

        self.assertEqual(str(caught.exception), "issues.csv: alias_with_two_kinds")

        for rows in (own_rows(), own_rows() + NOISES["client alias that sorts first"], Rows()):
            pm_public.check_kinds(self.dataset(rows.extraction()))

    def test_the_scope_counts_the_own_issues_of_each_month(self) -> None:
        own = pm_public.own_subset(self.dataset((own_rows() + NOISES["client in the same month and series"]).extraction()))
        self.assertEqual(pm_public.scope_of(own, MONTH, AS_OF), pm_public.Scope(MONTH, True, {EARLIER: 3, MONTH: 2}))
        # The month of the report is in it even without issues; M1 matures 30 days after the month ends.
        self.assertEqual(pm_public.scope_of(own, "2026-12", AS_OF), pm_public.Scope("2026-12", False, {EARLIER: 3, MONTH: 2, "2026-12": 0}))
        self.assertTrue(pm_public.scope_of(own, MONTH, "2026-12-31").mature)
        self.assertFalse(pm_public.scope_of(own, MONTH, "2026-12-30").mature)


# Slice 2: the projection of the internal document (AC14 to AC33, AC38 to AC41, AC43)


class LeftOutTests(PublicTestCase):
    """What the public report never shows, and what it says about itself."""

    def test_ac14_ac16_no_alias_issue_number_or_table_of_issues(self) -> None:
        for language, report in self.texts(crowd()).items():
            catalog = CATALOGS[language]

            with self.subTest(language=language):
                self.assertNotIn(OWN, report)
                self.assertNotRegex(report, r"#\d")

                for key in ("table_eff_issues", "table_links", "note_pseudonymous"):
                    self.assertNotIn(catalog[key], report)

    def test_ac15_no_time_and_no_date_but_the_day_the_maturity_and_the_prices(self) -> None:
        for as_of in ("2026-12-20", "2027-01-15"):
            for report in self.texts(crowd(), as_of=as_of).values():
                with self.subTest(as_of=as_of):
                    self.assertLessEqual(set(re.findall(r"\d{4}-\d{2}-\d{2}", report)), {as_of, "2026-12-31", PRICES})
                    self.assertNotRegex(report, r"\d:\d|\dT\d")

    def test_ac17_ac18_ac38_ac39_ac40_tables_columns_and_counters_left_out(self) -> None:
        document = self.public(crowd())

        for caption in ("table_m5", "table_eff_issues", "table_links"):
            self.assertEqual(document.tables(caption), [])

        # F2 of #105: the QA defects that are not test bugs are of the issues with QA only, which can be fewer than 20.
        self.assertEqual(list(document.counts("table_finding_counters")), ["findings_without_invocation"])
        self.assertNotIn("zero_ratio", document.counts("table_eff_exclusions_public"))
        self.assertEqual(document.tables("table_m7")[0].columns, ("col_role", "col_series", "col_n", "col_m7_total", "col_mark"))
        self.assertEqual(document.tables("table_m6b")[0].columns, ("col_role", "col_series", "col_n", "col_m6b", "col_mark"))
        self.assertNotIn("col_sum", document.tables("table_effort_amounts")[0].columns)
        self.assertEqual({text(row["col_origin"]) for row in document.rows("table_m6")}, {"qa"})
        self.assertEqual({text(row["col_role"]) for row in document.rows("table_gp3")}, {"qa", "scope_all"})

        for caption in ("table_m6b", "table_m7", "table_gp4"):
            self.assertEqual({text(row["col_role"]) for row in document.rows(caption)}, {"scope_all"})

    def test_ac19_no_row_column_or_counter_of_the_hidden_roles(self) -> None:
        own = self.own(crowd())
        internal, public = Document(pm_report.build_document(own, MONTH, AS_OF, 84)), Document(project(own))

        for caption, removed in (("table_eff_role", HIDDEN), ("table_effort_shares", REVIEWER_ROLES),
                                 ("table_effort_amounts", REVIEWER_ROLES)):
            with self.subTest(table=caption):
                roles = [text(row["col_role"]) for row in internal.rows(caption)]
                self.assertLessEqual({*HIDDEN, "dev", "qa"}, set(roles))
                self.assertEqual([text(row["col_role"]) for row in public.rows(caption)],
                                 [role for role in roles if role not in removed])

        pairs = [name for name in internal.counts("table_eff_exclusions") if name.startswith(("planned_not_run", "unplanned"))]
        self.assertEqual(pairs, ["planned_not_run: api-reviewer", "unplanned: ux-reviewer"])
        self.assertEqual(list(public.counts("table_eff_exclusions_public")), [
            "order_not_checkable", "scope_unknown", "nothing_ran", "dev_by_main", "unmeasured", "missing_cost",
            "missing_tokens", "zero_estimate"])
        # The rows of no pair are left out too.
        self.assertIn("planned_not_run", self.internal(group(20)).counts("table_eff_exclusions"))
        self.assertNotIn("planned_not_run", self.public(group(20)).counts("table_eff_exclusions_public"))

        for report in self.texts(crowd()).values():
            for name in (*HIDDEN, "planned_not_run", "unplanned"):
                self.assertNotIn(name, report)

    def test_ac21_ac22_ac23_the_report_says_it_is_public_and_keeps_its_limits(self) -> None:
        for language, report in self.texts(crowd()).items():
            catalog = CATALOGS[language]

            with self.subTest(language=language):
                self.assertTrue(report.startswith(f"# {catalog['title_public'].format(month=MONTH)}\n"))
                self.assertIn(catalog["line_public"], report)
                self.assertNotIn(catalog["line_internal"], report)
                captions = [line for line in report.splitlines()
                            if line.startswith("**") and catalog["label_descriptive"] in line]
                self.assertEqual(len(captions), len(markdown_tables(report)))

                for key in ("label_line", "note_no_control", "note_declared", "note_selection", "note_labelling",
                            "note_skipped", "note_trend_public"):
                    self.assertIn(catalog[key], report)

                # F8 of #105: the note on people names the time outside subagents too.
                self.assertEqual(report.count(catalog["note_people_public"]), 2)

                for key in ("note_people", "note_trend"):
                    self.assertNotIn(catalog[key], report)

    def test_ac26_the_small_n_mark_never_appears(self) -> None:
        for language, report in self.texts(crowd()).items():
            self.assertNotIn(CATALOGS[language]["mark_small_n"], report)

    def test_f14_captions_and_notes_describe_only_what_is_shown(self) -> None:
        """F14 of #105: the internal captions of two counter tables and the note on M1 name rows that are left out
        (the roles on one side only, the defects outside M1 and those without a known origin)."""
        document = self.public(crowd())

        for caption in ("table_eff_exclusions", "table_escape_counters"):
            self.assertEqual(document.tables(caption), [])
            self.assertTrue(document.rows(f"{caption}_public"))

        self.assertNotIn("note_m1", document.lines())
        self.assertIn("note_m1_public", document.lines())

        for language, report in self.texts(crowd()).items():
            catalog = CATALOGS[language]

            for key in ("table_eff_exclusions", "table_escape_counters", "note_m1"):
                with self.subTest(language=language, key=key):
                    self.assertNotIn(catalog[key], report)
                    self.assertIn(catalog[f"{key}_public"], report)


class SuppressionTests(PublicTestCase):
    """N >= 20 for every value, rows only from 20 issues in their month, and M1 with M4 (AC24 to AC33)."""

    def test_ac24_a_value_is_shown_from_n_20_and_suppressed_below_without_its_digits(self) -> None:
        small = QUALITY_SERIES._replace(model=OTHER_MODEL).label

        for count, shown in ((20, True), (19, False)):
            rows = group(count) + member(100, model=OTHER_MODEL)
            document = self.public(rows)

            with self.subTest(n=count):
                big = document.row("table_m9", series=QUALITY_SERIES.label)
                self.assertEqual(value(big["col_n"]), count)
                self.assertEqual(is_suppressed(big, ("col_m9", "col_m9_median", "col_m9_share")), {not shown})
                self.assertEqual(is_suppressed(document.row("table_m9", series=small), ("col_m9",)), {True})
                efficiencies = document.row("table_eff_issue", series=SERIES.label)
                columns = ("col_time_median", "col_time_quartiles", "col_time_geometric", "col_time_within")
                self.assertEqual(is_suppressed(efficiencies, columns), {not shown})

                for language, report in self.texts(rows).items():
                    self.assertEqual(f"| {CATALOGS[language]['suppressed']} |" in report, True)

        for catalog in CATALOGS.values():
            self.assertNotRegex(catalog["suppressed"], r"\d")

    def test_ac25_each_axis_and_each_share_follows_its_own_n(self) -> None:
        rows = group(20)

        for row in rows.roles:
            if row["issue_number"] == 1:
                row["eff_cost"] = row["cost_usd_eq"] = None

        document = self.public(rows)
        efficiencies = document.row("table_eff_issue", series=SERIES.label)
        self.assertEqual((value(efficiencies["col_time_n"]), value(efficiencies["col_cost_n"])), (20, 19))
        self.assertEqual(is_suppressed(efficiencies, ("col_time_median", "col_tokens_median")), {False})
        self.assertEqual(is_suppressed(efficiencies, ("col_cost_median", "col_cost_quartiles", "col_cost_geometric",
                                                      "col_cost_within")), {True})
        self.assertEqual(efficiencies["col_mark"], Marks(("mark_axes_n",)))
        shares = document.row("table_effort_shares", role="dev")
        self.assertEqual((value(shares["col_n_active_min"]), value(shares["col_n_cost_usd_eq"])), (20, 19))
        self.assertEqual(is_suppressed(shares, ("col_share_active_min", "col_share_tokens_total")), {False})
        self.assertEqual(shares["col_share_cost_usd_eq"], SUPPRESSED)

    def test_ac27_rows_exist_from_20_own_issues_in_their_month(self) -> None:
        for count in (19, 20):
            document = self.public(group(count))
            lines = document.lines()

            with self.subTest(issues=count):
                if count == 19:
                    self.assertFalse(any(table.rows for table in tables(document)))
                    self.assertIn("line_public_nothing", lines)
                    self.assertFalse({"line_cohort", "line_gp5", "line_gp5_incomplete"} & set(lines))
                else:
                    self.assertEqual(document.counts("table_cohort_public")["cohort"], 20)
                    self.assertEqual(value(lines["line_cohort"]["n"]), 20)
                    self.assertEqual(value(document.row("table_m9", series=QUALITY_SERIES.label)["col_n"]), 20)
                    self.assertIn("line_gp5", lines)

    def test_ac28_m1_and_m4_are_shown_or_suppressed_together(self) -> None:
        cases = {
            "both N of 20": (group(20), 20, False),
            "M1 of 19": (group(19) + member(20, escaped_tracked=False), 19, True),
            "M1 not tracked": (group(20, escaped_tracked=False), 0, True),
        }

        for name, (rows, tracked, suppressed) in cases.items():
            row = self.public(rows).rows("table_escapes")[0]

            with self.subTest(case=name):
                self.assertEqual((value(row["col_n_m4"]), value(row["col_n_m1"])), (20, tracked))
                self.assertEqual(is_suppressed(row, ESCAPE_VALUES), {suppressed})

    def test_ac29_an_immature_month_has_no_m1_m4_and_no_defect_reason_appears(self) -> None:
        rows = group(20) + escaped_defect(300, 1)

        for as_of, mature in (("2026-12-30", False), ("2026-12-31", True)):
            document = self.public(rows, as_of=as_of)

            with self.subTest(as_of=as_of):
                row = document.rows("table_escapes" if mature else "table_escapes_immature")[0]
                self.assertEqual(is_suppressed(row, ESCAPE_VALUES), {not mature})
                self.assertEqual("line_immature" in document.lines(), not mature)
                self.assertEqual(list(document.counts("table_escape_counters_public")), [
                    "no_cycle_block", "qa_applicable", "qa_not_recorded", "without_qa", "not_exported", "not_tracked"])

    def test_ac30_the_trend_shows_months_of_20_issues_and_g_p1_with_both_rows(self) -> None:
        # M4 falls from October to November and M1 rises.
        november = group(20, first=100, bugs=0)

        for number in range(5):
            november += escaped_defect(300 + number, 100 + number)

        warned = group(20, month=EARLIER) + november
        self.assertIn("mark_gp1", self.internal(warned).rows("table_escapes")[0]["col_mark"].keys)
        document = self.public(warned)
        trend = table_rows(document, "table_trend_escapes")
        self.assertEqual([text(row["col_month"]) for row in trend], [EARLIER, MONTH])
        self.assertEqual(trend[1]["col_mark"].keys, ("mark_gp1",))
        self.assertEqual(document.rows("table_escapes")[0]["col_mark"].keys, ())
        # With 19 issues in October, its row goes, and the mark with it.
        trend = table_rows(self.public(group(19, month=EARLIER) + november), "table_trend_escapes")
        self.assertEqual([(text(row["col_month"]), row["col_mark"].keys) for row in trend], [(MONTH, ())])
        # The blocks are made of the months of 20 alone, so the series of a month below 20 leaves no block.
        rows = group(5, first=400, month="2026-09", model=OTHER_MODEL) + warned
        self.assertEqual([table.params for table in self.internal(rows).tables("table_trend_eff")], [{"block": "1"}, {"block": "2"}])
        found = self.public(rows).tables("table_trend_eff")
        self.assertEqual([(table.params, [row[0] for row in table.rows]) for table in found],
                         [({"block": "1"}, [Raw(EARLIER), Raw(MONTH)])])

    def test_ac32_below_20_in_every_month_the_files_are_those_of_an_empty_extraction(self) -> None:
        self.assertEqual(self.texts(group(19) + group(19, first=100, month=EARLIER)), self.texts(Rows()))
        # A month of 20 before it stays in the trend.
        document = self.public(group(19) + group(20, first=100, month=EARLIER))
        self.assertIn("line_public_nothing", document.lines())
        self.assertEqual([text(row["col_month"]) for row in table_rows(document, "table_trend_eff")], [EARLIER])

    def test_f4_a_month_below_20_changes_neither_the_blocks_of_the_trend_nor_their_order(self) -> None:
        """F4 of #105: the scenarios of the change review (between two months of 20, a month below 20 of another
        series, of the same one, or without issues) and of the privacy review (another series in a month below 20 before
        the first month of 20) give the same files, as the blocks are made of the months of 20 alone."""
        around = group(20, first=100, month=FIRST) + group(20)
        expected = self.texts(around)

        for model in (OTHER_MODEL, MODEL):
            with self.subTest(between=model):
                rows = around + group(5, first=200, month=EARLIER, model=model)
                self.assertEqual(self.texts(rows), expected)
                found = self.public(rows).tables("table_trend_eff")
                self.assertEqual([[row[0] for row in table.rows] for table in found], [[Raw(FIRST), Raw(MONTH)]])

        first = group(21, first=100, month=FIRST) + group(2, first=150, month=FIRST, model=OTHER_MODEL) + group(20)
        self.assertEqual(self.texts(first + group(3, first=200, month="2026-08", model=OTHER_MODEL)), self.texts(first))

    def test_f5_the_coverage_counts_the_month_only_and_no_other_issue_changes_a_byte(self) -> None:
        """F5 of #105: the other counters of the coverage hold the issues of every month, those below 20 included."""
        rows = group(20)
        document = self.public(rows)
        self.assertEqual(document.tables("table_cohort"), [])
        self.assertEqual(document.counts("table_cohort_public"), {"cohort": 20})
        others = {
            "a month below 20 before": group(3, first=100, month=EARLIER),
            "a later month": group(3, first=100, month="2026-12"),
            "an issue not delivered": Rows([issue(100, OWN, homologated=None)]),
            "a canceled issue": Rows([issue(100, OWN, homologated=None, closed_at="2026-11-28T00:00:00Z",
                                            closed_reason="not_planned")]),
        }

        for name, other in others.items():
            with self.subTest(other=name):
                self.assertEqual(self.texts(rows + other), self.texts(rows))

    def test_ac33_another_seed_changes_only_the_intervals_and_its_line(self) -> None:
        first, second = (self.texts(crowd(), seed=seed) for seed in (84, 7))

        for language in CATALOGS:
            self.assertNotEqual(first[language], second[language])
            self.assertEqual(*(re.sub(r"\[-?[\d.%]+; [\d.%]+\]", "[]", text).replace(f" {seed}, B", "", 1)
                               for text, seed in ((first[language], 84), (second[language], 7))))


class RelationTests(PublicTestCase):
    """AC31: the relations R1 to R21 of decision record 0006 (amendment of #105), written again here."""

    def test_ac31_no_relation_leaves_exactly_one_term_suppressed(self) -> None:
        # QA did not record in two issues: G-P3 has QA below 20 and all roles above.
        for rows in (crowd(), without_qa(crowd(), 1, 2), crowd(19) + group(5, first=400, month=EARLIER)):
            for as_of in ("2026-12-20", AS_OF):
                with self.subTest(as_of=as_of):
                    self.assert_relations(self.public(rows, as_of=as_of))

    def assert_relations(self, document: Document) -> None:
        # R1: a k/N is shown whole.
        for table in tables(document):
            for row in table.rows:
                for cell in row:
                    if isinstance(cell, Fraction):
                        self.assertGreaterEqual(cell.whole, 20)

        # R2: M4, M4b, the recurrences and M1 together.
        for caption in ("table_escapes", "table_escapes_immature", "table_trend_escapes"):
            for row in table_rows(document, caption):
                self.assertEqual(len(is_suppressed(row, ESCAPE_VALUES)), 1)

        # R3: the shares of one series and amount, with the same N in each row.
        for amount in ("active_min", "cost_usd_eq", "tokens_total"):
            found: dict[str, set] = {}

            for row in document.rows("table_effort_shares"):
                found.setdefault(text(row["col_series"]), set()).add((value(row[f"col_n_{amount}"]),
                                                                       row[f"col_share_{amount}"] == SUPPRESSED))

            self.assertTrue(all(len(decisions) == 1 for decisions in found.values()), found)

        # R4, R5: no sum of effort. R7 to R10: totals only, QA only in M6 and no count in M6b.
        self.assertNotIn("col_sum", document.tables("table_effort_amounts")[0].columns)
        self.assertFalse({"col_m7_critical", "col_m7_high", "col_m7_medium", "col_m7_low"} & set(document.tables("table_m7")[0].columns))
        self.assertFalse({"col_applied", "col_decided", "col_undecided"} & set(document.tables("table_m6b")[0].columns))
        self.assertLessEqual({text(row["col_origin"]) for row in document.rows("table_m6")}, {"qa"})

        for caption in ("table_m6b", "table_m7", "table_gp4"):
            self.assertLessEqual({text(row["col_role"]) for row in document.rows(caption)}, {"scope_all"})

        # R11: G-P4 and M7 of a series have the same N, so the same decision.
        reviewed = {text(row["col_series"]): row for row in document.rows("table_m7")}

        for row in document.rows("table_gp4"):
            other = reviewed[text(row["col_series"])]
            self.assertEqual(value(row["col_n"]), value(other["col_n"]))
            self.assertEqual(is_suppressed(row, ("col_wrong", "col_decided", "col_undecided", "col_gp4")),
                             is_suppressed(other, ("col_m7_total",)))

        # R6, R12, R13, R17: counters of the month only with its rows, and no defect reason, zero ratio or pair.
        names = [name for caption in ("table_eff_exclusions_public", "table_escape_counters_public")
                 for name in document.counts(caption)]
        self.assertFalse(set(names) & {*DEFECT_REASONS, "zero_ratio", "planned_not_run", "unplanned"})
        self.assertFalse([name for name in names if ": " in name])

        # R14: the QA of G-P3 is never more than all roles, so with the total shown the rest stays two terms.
        found = {}

        for row in document.rows("table_gp3"):
            found.setdefault(text(row["col_series"]), {})[text(row["col_role"])] = value(row["col_n"])

        self.assertTrue(all(counts.get("qa", 0) <= counts["scope_all"] for counts in found.values()), found)

        # R15: the month in the trend is decided as in its own table.
        month = {text(row["col_series"]): row for row in document.rows("table_eff_issue")}

        for row in table_rows(document, "table_trend_eff"):
            if text(row["col_month"]) == MONTH:
                for axis in ("time", "cost", "tokens"):
                    mine = month[text(row["col_series"])]
                    self.assertEqual(row[f"col_{axis}_median"] == SUPPRESSED, mine[f"col_{axis}_median"] == SUPPRESSED)

        # R18 is in test_f4. R19, R20: of the coverage, the cohort only, and no QA defect that is not a test bug.
        self.assertLessEqual(set(document.counts("table_cohort_public")), {"cohort"})
        self.assertNotIn("qa_other_defects", document.counts("table_finding_counters"))
        # R21: the invocation counters are kept, a residual risk, with the rows of the month only.
        self.assertLessEqual(set(document.counts("table_measurement")),
                             {"open_issues", "invocations_unpriced", "invocations_incomplete"})


class RuleTests(PublicTestCase):
    """The rules cover the internal report, declare the N of each value and stop at anything else (AC41, AC43)."""

    def test_every_text_of_the_internal_report_has_a_rule(self) -> None:
        written = {"title_public", "line_public", "line_public_nothing", "note_trend_public", "note_people_public",
                   "table_cohort_public", "table_eff_exclusions_public", "table_escape_counters_public", "note_m1_public"}
        keys = {key for key in CATALOGS["en"] if key.startswith(("heading_", "line_", "note_", "table_", "title"))}
        self.assertEqual(keys - written | {"label_line"}, {*pm_public.HEADINGS, *pm_public.LINES, *pm_public.TABLES})

    def test_every_value_declares_the_n_of_its_cells(self) -> None:
        for rows in (crowd(), Rows(), group(20, escaped_tracked=False) + member(50, model=OTHER_MODEL)):
            for table in tables(self.internal(rows)):
                rule = pm_public.TABLES[table.caption]

                for row in [] if rule is None else table.rows:
                    cells = dict(zip(table.columns, row))

                    for column, kind in rule.columns.items():
                        if isinstance(kind, pm_public.Value) and column in cells:
                            counts = {cells[n].value for n in kind.ns}
                            cell = cells[column]

                            if isinstance(cell, WithInterval):
                                self.assertIn(cell.estimate.n, counts, (table.caption, column))
                            elif isinstance(cell, Fraction):
                                self.assertIn(cell.whole, counts, (table.caption, column))

    def test_every_counter_name_is_kept_or_removed(self) -> None:
        for rows in (crowd(), Rows(), own_rows()):
            for table in tables(self.internal(rows)):
                rule = pm_public.TABLES[table.caption]

                if rule is not None and table.columns == ("col_counter", "col_count"):
                    names = {row[0] for row in table.rows}
                    self.assertLessEqual(names, rule.rows.kept | rule.rows.dropped, table.caption)

    def test_ac41_anything_without_a_rule_stops_the_projection(self) -> None:
        own = self.own(group(20))
        blocks = pm_report.build_document(own, MONTH, AS_OF, 84)
        scope, empty = pm_public.scope_of(own, MONTH, AS_OF), pm_report.build_document(EMPTY, MONTH, AS_OF, 84)

        def changed(caption: str, change) -> list:
            return [change(block) if isinstance(block, Table) and block.caption == caption else block for block in blocks]

        def first_row(table: Table, cells: tuple) -> Table:
            return dataclasses.replace(table, rows=(cells, *table.rows[1:]))

        variants = {
            "heading": [*blocks, pm_document.Heading("heading_new")],
            "line": [*blocks, Line("line_new")],
            "table": [*blocks, Table("table_new", ("col_n",), ())],
            "line parameter": [dataclasses.replace(block, params={**block.params, "extra": "x"})
                               if isinstance(block, Line) and block.key == "line_period" else block for block in blocks],
            "table parameter": changed("table_m9", lambda table: dataclasses.replace(table, params={"extra": "x"})),
            "column": changed("table_m9", lambda table: dataclasses.replace(
                table, columns=(*table.columns, "col_new"), rows=tuple((*row, Raw("x")) for row in table.rows))),
            "counter": changed("table_flow_counters", lambda table: dataclasses.replace(
                table, rows=(*table.rows, (Raw("`new_counter`"), pm_document.Number(0))))),
            "role": changed("table_gp3", lambda table: first_row(table, (Raw("reviewer"), *table.rows[0][1:]))),
            "origin": changed("table_m6", lambda table: first_row(table, (pm_document.Text("scope_new"), *table.rows[0][1:]))),
            "mark": changed("table_m9", lambda table: first_row(table, (*table.rows[0][:-1], Marks(("mark_new",))))),
            "count": changed("table_m9", lambda table: first_row(table, (table.rows[0][0], Raw("1"), *table.rows[0][2:]))),
        }
        self.assertTrue(pm_public.public_document(blocks, scope, empty))

        for name, variant in variants.items():
            with self.subTest(change=name), self.assertRaises(pm_public.NoPublicRule):
                pm_public.public_document(variant, scope, empty)

    def test_f4_a_trend_with_a_month_below_20_stops_the_projection(self) -> None:
        own = self.own(group(20) + group(3, first=100, month=EARLIER))
        scope, empty = pm_public.scope_of(own, MONTH, AS_OF), pm_report.build_document(EMPTY, MONTH, AS_OF, 84)
        self.assertEqual(scope.shown, {MONTH})
        self.assertTrue(pm_public.public_document(pm_report.build_document(own, MONTH, AS_OF, 84, scope.shown), scope, empty))

        with self.assertRaises(pm_public.NoPublicRule):
            pm_public.public_document(pm_report.build_document(own, MONTH, AS_OF, 84), scope, empty)

    def test_ac43_a_table_left_without_rows_is_the_one_of_an_extraction_without_those_roles(self) -> None:
        without = self.public(group(20, roles=()))
        self.assertEqual(self.public(group(20, roles=HIDDEN)).tables("table_eff_role"), without.tables("table_eff_role"))
        reviewers = self.public(group(20, roles=("reviewer", "db-reviewer")))

        for caption in ("table_effort_shares", "table_effort_amounts"):
            self.assertEqual(reviewers.tables(caption), without.tables(caption))

        self.assertEqual(len(without.rows("table_effort_amounts")), 8)


class LanguageTests(PublicTestCase):
    def test_ac2_both_languages_have_the_same_structure_and_numbers(self) -> None:
        for rows in (Rows(), crowd()):
            english, portuguese = self.texts(rows).values()
            self.assertNotEqual(english, portuguese)
            lines = [report.splitlines() for report in (english, portuguese)]
            self.assertEqual(len(lines[0]), len(lines[1]))

            for found in zip(*lines):
                if found[0].startswith("|"):
                    self.assertEqual(*([numbers(cell) for cell in line.split(" | ")] for line in found))
                else:
                    self.assertEqual(*(sorted(numbers(line)) for line in found))

    def test_ac34_no_text_of_one_language_is_in_the_other(self) -> None:
        reports = self.texts(crowd(), as_of="2026-12-20")

        for language, other in (("en", "pt-BR"), ("pt-BR", "en")):
            for name, shown in CATALOGS[other].items():
                if name in SHARED_TEXTS:
                    continue

                with self.subTest(language=language, name=name):
                    for part in re.split(r"\{[a-z_]+\}", shown):
                        if re.search(r"[^\W\d]{4}", part):
                            self.assertNotIn(part.strip(), reports[language])


class DocumentationTests(unittest.TestCase):
    """AC35, AC36 and F12: the public mode is documented, with the relations its rules keep."""

    def read(self, rel: str) -> str:
        return (REPO_ROOT / rel).read_text(encoding="utf-8")

    def test_ac35_the_public_mode_is_documented(self) -> None:
        doc = self.read("docs/process-metrics.md")
        report = doc.split("## Monthly report")[1].split("\n## ")[0]

        for phrase in ("--public", "`report-YYYY-MM.public.en.md`", "`report-YYYY-MM.public.pt-BR.md`", "`repo_kind`",
                     "N = 20", "suppressed", "M1 and M4", "the files of the other mode", "the day of `--as-of`",
                     "cannot be recalled", "publish a month once", "alias_with_two_kinds", "security-reviewer"):
            self.assertIn(phrase, report)

        self.assertNotIn("The public version is #105", doc)
        self.assertNotIn("a public one (#105) should", doc)
        self.assertIn("--public", doc.split("## Aggregates")[1].split("\n## ")[0])

    def test_f12_the_amendment_keeps_the_relations(self) -> None:
        adr = self.read("docs/decisions/0006-process-metrics-instrument.md")
        amendment = adr.split("## Amendment: public monthly report (#105)")[1]
        self.assertIn("- Status: Accepted", amendment)

        for number in range(1, 22):
            self.assertIn(f"| R{number} |", amendment)

        # F13 of #105: the two invocation counters are kept by decision, as a residual risk.
        kept = next(line for line in amendment.splitlines() if line.startswith("| R21 |"))

        for phrase in ("`invocations_unpriced`", "`invocations_incomplete`", "estimation", "residual risk"):
            self.assertIn(phrase, kept)

        self.assertIn("only they worked", amendment)

    def test_ac36_the_change_is_in_the_changelog(self) -> None:
        unreleased = self.read("CHANGELOG.md").split("## Unreleased")[1].split("\n## ")[0]
        self.assertIn("--public", unreleased)
        self.assertIn("report-YYYY-MM.public.en.md", unreleased)
