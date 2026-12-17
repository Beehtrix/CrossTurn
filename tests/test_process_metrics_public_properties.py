"""Property tests of the public monthly report (issue #105, decision record 0006, amendment of #105), in the structures
they generate: changing only values of a series below N = 20, keeping the counts and the totals of the month that stay
published, changes no public byte (AC42); what changes with the records of a part below 20 only is a value of an
accepted total; and no suppressed or removed integer quantity (a count, the k of k/N, a ratio of sums over issues times
its N) that carries those records is a linear combination of the published ones (AC20, AC31). A removed quantity of a
part with 20 or more, such as a breakdown with one member equal to its published total, is not a leak and is not
checked. Each test also proves that it catches the leaks it is meant for."""

from __future__ import annotations

import contextlib
import copy
import dataclasses
import functools
import random
import shutil
import sys
import tempfile
import unittest
from collections.abc import Mapping, Sequence
from fractions import Fraction as Exact
from pathlib import Path
from unittest import mock

from process_metrics_public_support import (
    CATALOGS,
    EARLIER,
    EVERY_ROLE,
    OWN,
    PublicTestCase,
    Rows,
    escaped_defect,
    group,
    project,
)
from process_metrics_report_support import (
    AS_OF,
    EXTRACTOR_DIR,
    MODEL,
    MONTH,
    OTHER_MODEL,
    bug,
    effort,
    estimate,
    finding,
    invocation,
    issue,
)

sys.path.insert(0, str(EXTRACTOR_DIR))

import pm_dataset  # noqa: E402
import pm_document  # noqa: E402
import pm_public  # noqa: E402
import pm_report  # noqa: E402
import pm_shared  # noqa: E402
from pm_document import Fraction, Line, Number, Raw, Table, Text, WithInterval  # noqa: E402
from pm_records import FINDING_ROLES, QA  # noqa: E402
from pm_render import render  # noqa: E402

SMALL = range(200, 203)


# AC42: values of a series below N = 20


def small_series() -> Rows:
    """21 issues of one series and 3 of another, with every role and an escaped defect of each."""
    rows = group(21, roles=EVERY_ROLE) + group(3, first=SMALL[0], model=OTHER_MODEL, roles=EVERY_ROLE)

    return rows + escaped_defect(300, SMALL[0]) + escaped_defect(301, 1)


def perturbed(rows: Rows, rng: random.Random) -> Rows:
    """Other values in the small series only: times, costs, tokens, efficiencies (a zero among them), checks, cycles,
    recurrences, test bugs, the kinds of and decisions on findings and the opening of its escaped defect. The counts of
    issues, the series, the populations and the totals of the month that stay published (effort_unknown,
    invocations_unpriced, invocations_incomplete, findings_without_invocation, the four record counters and
    zero_estimate) stay the same."""
    found = copy.deepcopy(rows)
    small = [row for row in found.roles if row["issue_number"] in SMALL]

    for row in small:
        tokens = [rng.randint(1, 90) for _ in range(4)]
        row.update(dict(zip(("tokens_input", "tokens_output", "tokens_cache_creation", "tokens_cache_read"), tokens)),
                   tokens_total=sum(tokens), active_min=float(rng.randint(1, 60)), cost_usd_eq=rng.randint(1, 300) / 100,
                   checks_run=rng.randint(0, 5), checks_blocked=rng.randint(0, 2),
                   **{name: rng.choice((0.0, 0.5, 1.25, 3.0)) for name in ("eff_time", "eff_cost", "eff_tokens")})

    small[0]["eff_time"] = 0.0

    for row in found.issues:
        if row["issue_number"] in SMALL:
            homologated = f"{MONTH}-{rng.randint(11, 28)}T{rng.randint(10, 23):02d}:00:00Z"
            row.update(cycles=rng.randint(1, 3), recurrences=rng.randint(0, 2), first_to_homologation_at=homologated,
                       last_to_homologation_at=homologated)

    for run in found.runs:
        if run.get("issue_number") in SMALL:
            run["human_wait_min"] = float(rng.randint(0, 9))

    found.findings = [_changed(row, rng) if row["issue_number"] in SMALL else row for row in found.findings]
    found.findings += [bug(number, 150 + index, repo_alias=OWN) for number in SMALL for index in range(rng.randint(0, 2))]
    found.defects[0]["opened_at"] = rng.choice((f"{MONTH}-09T00:00:00Z", f"{MONTH}-29T00:00:00Z", "2026-12-30T00:00:00Z"))

    return found


def _changed(row: dict, rng: random.Random) -> dict:
    """Another kind of and decision on a finding; a test bug stays a defect."""
    resolution, reason = rng.choice(RESOLUTIONS)
    kind = row["kind"] if row["test_bug"] else rng.choice(("defect", "improvement"))

    return {**row, "kind": kind, "severity": rng.choice(SEVERITIES), "resolution": resolution, "reason": reason}


RESOLUTIONS = ((None, None), ("open", None), ("applied", None), ("deferred", None), ("rejected", "wrong"),
               ("rejected", "not_worth"))
SEVERITIES = ("critical", "high", "medium", "low")


class NonInterferenceTests(PublicTestCase):
    def texts_of(self, rows: Rows) -> tuple[dict[str, str], dict[str, str]]:
        """(public, internal) texts in both languages."""
        own = self.own(rows)
        internal = pm_report.build_document(own, MONTH, AS_OF, 84)
        public = project(own)

        return tuple({language: render(blocks, catalog) for language, catalog in CATALOGS.items()}
                     for blocks in (public, internal))

    def test_ac42_values_of_a_series_below_20_change_no_public_byte(self) -> None:
        rows = small_series()
        public, internal = self.texts_of(rows)
        rng = random.Random(105)

        for attempt in range(6):
            changed_public, changed_internal = self.texts_of(perturbed(rows, rng))

            with self.subTest(attempt=attempt):
                self.assertNotEqual(changed_internal, internal)
                self.assertEqual(changed_public, public)

    def test_the_check_sees_a_counter_that_would_leak(self) -> None:
        """F9: the zero ratio of the small series would show in `zero_ratio`."""
        rule = pm_public.TABLES["table_eff_exclusions"]
        counter = Raw("`zero_ratio`")
        leaking = dataclasses.replace(rule, rows=pm_public.Rows(rule.rows.column, rule.rows.kept | {counter},
                                                                rule.rows.dropped - {counter}))
        rows = small_series()

        with mock.patch.dict(pm_public.TABLES, {"table_eff_exclusions": leaking}):
            self.assertNotEqual(self.texts_of(perturbed(rows, random.Random(105)))[0], self.texts_of(rows)[0])


# AC20 and AC31: no linear derivation


SAMPLES = 48
# How many samples more than the dimension of what is published the check needs to conclude.
MARGIN = 12
# Samples that differ only in the records of the part below 20, to find the quantities that carry them.
PAIRS = 8
LABELS = {"col_series", "col_role", "col_origin", "col_counter", "col_month", "col_axis", "col_amount", "col_class",
          "col_project", "col_issue", "col_status"}
NO_INTERVAL = pm_shared.Interval(None, None, 0)


@dataclasses.dataclass(frozen=True)
class Part:
    """Issues of one month with the same roles; <small> are the roles whose records are below 20 (all of them for a
    part below 20, whose series, among <models>, and whether each issue was delivered, among <delivered>, are drawn
    too)."""

    numbers: range
    roles: tuple[str, ...]
    small: tuple[str, ...] = ()
    models: tuple[str, ...] = (MODEL,)
    month: str = MONTH
    delivered: tuple[bool, ...] = (True,)

    @property
    def is_small(self) -> bool:
        return set(self.small) == set(self.roles)

    def of_issues(self, large: random.Random, small: random.Random) -> random.Random:
        """The draws of the issues themselves: of the part below 20 when all its roles are."""
        return small if self.is_small else large

    def of_escapes(self, large: random.Random, small: random.Random) -> random.Random:
        """The draws of the recurrences and the escaped defects: of the part below 20 when QA is, as its issues are
        the population of M4 and M1 (F9 of #105)."""
        return small if QA in self.small else large


SMALL_SERIES = ("dev", "reviewer", "qa")
FIRST = "2026-09"
# The configurations of N that expose each relation, and the inverse ones (F8 of the second architecture review).
STRUCTURES = {
    # N1: QA in every issue and the reviewers in three.
    "reviewed below 20": (Part(range(1, 4), ("dev", "reviewer", "qa"), ("reviewer",)), Part(range(4, 23), ("dev", "qa"))),
    # F1: a specialized reviewer in three issues of a series of 22.
    "specialized below 20": (Part(range(1, 4), ("dev", "reviewer", "db-reviewer", "qa"), ("db-reviewer",)),
                             Part(range(4, 23), ("dev", "reviewer", "qa"))),
    # Its inverse: the `reviewer` origin in three issues, the specialized reviewers in all.
    "reviewer origin below 20": (Part(range(1, 4), ("dev", "reviewer", "db-reviewer", "qa"), ("reviewer",)),
                                 Part(range(4, 23), ("dev", "db-reviewer", "qa"))),
    # AC20: a hidden role in three issues, its records in the totals.
    "hidden reviewer below 20": (Part(range(1, 4), ("dev", "reviewer", "security-reviewer", "qa"), ("security-reviewer",)),
                                 Part(range(4, 23), ("dev", "reviewer", "qa"))),
    "QA below 20": (Part(range(1, 4), ("dev", "reviewer", "qa"), ("qa",)), Part(range(4, 23), ("dev", "reviewer"))),
    "small series": (Part(range(1, 22), SMALL_SERIES),
                     Part(range(22, 25), SMALL_SERIES, SMALL_SERIES, (OTHER_MODEL,))),
    # F4 and F5 of #105: a month below 20 between two of 21, whose series and deliveries break the blocks of the trend
    # and move issues between the counters of the coverage.
    "month below 20": (Part(range(1, 22), SMALL_SERIES, month=FIRST),
                       Part(range(22, 25), SMALL_SERIES, SMALL_SERIES, (MODEL, OTHER_MODEL), EARLIER, (True, False)),
                       Part(range(25, 46), SMALL_SERIES)),
}


def sample(parts: Sequence[Part], large: random.Random, small: random.Random) -> Rows:
    """One extraction of the structure: every count of issues and every population of a part of 20 or more fixed, the
    values random, those of the part below 20 from <small>. Every finding is of a role that recorded an invocation, so
    no relation is broken by `findings_without_invocation`."""
    found = Rows()

    for part in parts:
        for number in part.numbers:
            found += _issue(number, part, large, small)

    for index, part in enumerate(parts):
        rng = part.of_escapes(large, small)

        for offset in range(2):
            opened = rng.choice((f"{MONTH}-20T00:00:00Z", "2026-12-20T00:00:00Z"))
            found += escaped_defect(900 + 2 * index + offset, rng.choice(part.numbers), opened=opened)

    return found


def _issue(number: int, part: Part, large: random.Random, small: random.Random) -> Rows:
    day = f"{part.month}-10"
    whole = part.of_issues(large, small)
    homologated = f"{day}T14:00:00Z" if whole.choice(part.delivered) else None
    model = whole.choice(part.models)
    found = Rows([issue(number, OWN, homologated=homologated, first_doing_at=f"{day}T10:00:00Z",
                        planning_created_at=f"{day}T09:00:00Z", records_valid=9, records_rejected=1,
                        cycles=whole.randint(1, 3), recurrences=part.of_escapes(large, small).randint(0, 1))])

    for role in part.roles:
        rng = small if role in part.small else large
        found += Rows(
            roles=[effort(number, role, alias=OWN, minutes=rng.randint(1, 30), usd=1, tokens=(10, 20, 30, 40),
                          checks_run=rng.randint(0, 4), checks_blocked=rng.randint(0, 2), **estimate(10, 1, 100, 1, 1, 1))],
            findings=_findings(number, role, rng, len(found.findings) + 1),
            runs=[invocation(number, role, f"{day}T10:00:00.000Z", f"{day}T11:00:00Z", repo_alias=OWN, model_id=model)],
        )

    return found


def _findings(number: int, role: str, rng: random.Random, first: int) -> list[dict]:
    found: list[dict] = []

    for kind in ("improvement", "defect") if role in FINDING_ROLES else ():
        for _ in range(rng.randint(0, 2)):
            resolution, reason = rng.choice(RESOLUTIONS)
            found.append(finding(number, first + len(found), role, kind, severity=rng.choice(SEVERITIES),
                                 repo_alias=OWN, resolution=resolution, reason=reason))

    for _ in range(rng.randint(0, 2) if role == "qa" else 0):
        found.append(bug(number, first + len(found), repo_alias=OWN))

    return found


def _number(cell: object) -> float | None:
    """The integer behind a cell when there is one: a count or a sum, the k of k/N, or an estimate times its N, which
    is the sum of the numerators of a ratio of sums over issues."""
    if isinstance(cell, Number):
        return cell.value

    if isinstance(cell, WithInterval) and cell.estimate.value is not None:
        return cell.estimate.value * cell.estimate.n

    return cell.part if isinstance(cell, Fraction) else None


def _labels(cells: Mapping[str, object]) -> tuple[str, ...]:
    return tuple(cell.text if isinstance(cell, Raw) else cell.key
                 for column, cell in cells.items() if column in LABELS and isinstance(cell, (Raw, Text)))


def quantities(blocks: Sequence[object]) -> dict[tuple, float]:
    """Every number of a document, by caption, the labels of its row and column; a suppressed cell has none."""
    found = {}

    for block in blocks:
        if isinstance(block, Line):
            found.update({(block.key, name): _number(cell) for name, cell in block.params.items()})
        elif isinstance(block, Table):
            for row in block.rows:
                cells = dict(zip(block.columns, row))
                found.update({(block.caption, _labels(cells), column): _number(cell) for column, cell in cells.items()})

    return {key: number for key, number in found.items() if number is not None}


def published_quantities(blocks: Sequence[object]) -> dict[tuple, float]:
    """The quantities of a public document, by the caption of each table in the internal one."""
    internal = {rule.key: caption for caption, rule in pm_public.TABLES.items() if rule is not None and rule.key}

    return {(internal.get(key[0], key[0]), *key[1:]): number for key, number in quantities(blocks).items()}


def placed(blocks: Sequence[object]) -> dict[tuple, object]:
    """Everything a document shows, by place: each heading and line with its parameters, each table with its
    parameters, columns and the labels of its rows in order, and each other cell by caption, parameters of its table,
    labels of its row and column."""
    found: dict[tuple, object] = {}

    for index, block in enumerate(blocks):
        if not isinstance(block, Table):
            found[(index,)] = block
            continue

        params = tuple(sorted(block.params.items()))
        rows = [dict(zip(block.columns, row)) for row in block.rows]
        found[(index,)] = (block.caption, params, block.columns, tuple(map(_labels, rows)))

        for cells in rows:
            found.update({(block.caption, params, _labels(cells), column): cell
                          for column, cell in cells.items() if column not in LABELS})

    return found


# The published totals that hold the records of a part below 20 by decision: the efficiencies of the issues, in the
# month and in the trend, which hold every role of an issue (P2 = a); the shares of the effort, whose total holds every
# role (the share of a role with few issues is shown); and the rows of all roles of G-P3, M6b, M7 and G-P4.
ACCEPTED = {"table_eff_issue": None, "table_trend_eff": None, "table_effort_shares": None,
            **dict.fromkeys(("table_gp3", "table_m6b", "table_m7", "table_gp4"), "scope_all")}


def is_accepted(key: tuple) -> bool:
    """A value of a row of an accepted total, never one of its counts, labels or marks."""
    if len(key) != 4 or key[0] not in ACCEPTED:
        return False

    caption, _, labels, column = key

    return (isinstance(pm_public.TABLES[caption].columns[column], pm_public.Value)
            and (ACCEPTED[caption] is None or ACCEPTED[caption] in labels))


def without_intervals() -> contextlib.AbstractContextManager:
    return mock.patch.object(pm_document, "bootstrap_interval", lambda *args: NO_INTERVAL)


def integers(samples: Sequence[dict[tuple, float]]) -> dict[tuple, list[int]]:
    """The quantities known in every sample and always integers: the others are not linear in the records."""
    keys = set.intersection(*(set(found) for found in samples))
    columns = {key: [found[key] for found in samples] for key in keys}

    return {key: [round(number) for number in values] for key, values in columns.items()
            if all(abs(number - round(number)) < 1e-6 for number in values)}


def _reduced(vector: Sequence[Exact], basis: Sequence[tuple[int, list[Exact]]]) -> list[Exact]:
    found = list(vector)

    for pivot, row in basis:
        if found[pivot]:
            factor = found[pivot]
            found = [mine - factor * theirs for mine, theirs in zip(found, row)]

    return found


def basis_of(vectors: Sequence[Sequence[int]]) -> list[tuple[int, list[Exact]]]:
    """An echelon basis of the span of <vectors>, exact."""
    basis: list[tuple[int, list[Exact]]] = []

    for vector in vectors:
        found = _reduced([Exact(number) for number in vector], basis)
        pivot = next((index for index, number in enumerate(found) if number), None)

        if pivot is not None:
            basis.append((pivot, [number / found[pivot] for number in found]))

    return basis


@dataclasses.dataclass
class Samples:
    """The own data of every sample of a structure, with its internal quantities; the first PAIRS samples have a pair
    in <others> that differs only in the records of the part below 20, and <sensitive> are the internal quantities that
    change with them."""

    owns: list[pm_dataset.Dataset]
    others: list[pm_dataset.Dataset]
    quantities: list[dict[tuple, float]]
    sensitive: set[tuple]


@functools.cache
def samples_of(name: str) -> Samples:
    directory = Path(tempfile.mkdtemp(prefix="process-metrics-public-test-"))

    def own_of(large: str, small: str) -> pm_dataset.Dataset:
        sample(STRUCTURES[name], random.Random(large), random.Random(small)).extraction().write(directory)

        return pm_public.own_subset(pm_dataset.load_dataset(directory))

    try:
        owns = [own_of(f"{name} {index}", f"{name} small {index}") for index in range(SAMPLES)]
        others = [own_of(f"{name} {index}", f"{name} other {index}") for index in range(PAIRS)]
    finally:
        shutil.rmtree(directory)

    with without_intervals():
        found, theirs = ([quantities(pm_report.build_document(own, MONTH, AS_OF, 84)) for own in mine]
                         for mine in (owns, others))

    sensitive = {key for mine, other in zip(found, theirs) for key in mine.keys() | other.keys()
                 if mine.get(key) != other.get(key)}

    return Samples(owns, others, found, sensitive)


class DerivationTests(unittest.TestCase):
    def exposed(self, name: str) -> list[tuple]:
        """The places of a public document that change with the records of the part below 20 only, in some pair of
        samples, and are not a value of an accepted total, with the rules in effect."""
        found = samples_of(name)
        changed: set[tuple] = set()

        with without_intervals():
            for mine, other in zip(found.owns, found.others):
                mine, other = placed(project(mine)), placed(project(other))
                changed |= {key for key in mine.keys() | other.keys() if mine.get(key) != other.get(key)}

        return sorted((key for key in changed if not is_accepted(key)), key=repr)

    def derivable(self, name: str) -> list[tuple]:
        """The suppressed or removed quantities that carry the records of the part below 20 and are a linear
        combination of the published ones and a constant, with the rules in effect."""
        found = samples_of(name)

        with without_intervals():
            published = set(published_quantities(project(found.owns[0])))

        columns = integers(found.quantities)
        self.assertLessEqual(published, set(found.quantities[0]))
        basis = basis_of([[1] * SAMPLES, *(values for key, values in columns.items() if key in published)])
        # With as many dimensions as samples, every vector would be in the span: the check could not conclude.
        self.assertLessEqual(len(basis) + MARGIN, SAMPLES, f"inconclusive: rank {len(basis)}")
        hidden = {key: values for key, values in columns.items()
                  if key not in published and key in found.sensitive and len(set(values)) > 1}
        self.assertTrue(hidden)

        return sorted(key for key, values in hidden.items() if not any(_reduced(values, basis)))

    def test_ac20_ac31_no_suppressed_quantity_is_a_linear_combination_of_published_ones(self) -> None:
        for name in STRUCTURES:
            with self.subTest(structure=name):
                self.assertEqual(self.derivable(name), [])

    def test_only_an_accepted_total_changes_with_a_part_below_20(self) -> None:
        """F7 of #105: a published number that holds only the records of a part below 20, or a block, row or count
        that depends on them, is a leak even when nothing is subtracted."""
        for name in STRUCTURES:
            with self.subTest(structure=name):
                self.assertEqual(self.exposed(name), [])

    def test_the_check_sees_the_counters_of_a_part_below_20(self) -> None:
        """F2 and F5 of #105: `qa_other_defects` would hold the QA of three issues, and the coverage counters the
        issues of a month below 20."""
        cases = {"QA below 20": ("table_finding_counters", "qa_other_defects"),
                 "month below 20": ("table_cohort", "other_month")}

        for name, (caption, counter) in cases.items():
            rule = pm_public.TABLES[caption]
            leaking = dataclasses.replace(rule, rows=pm_public.Rows(rule.rows.column, rule.rows.kept | rule.rows.dropped))

            with self.subTest(structure=name), mock.patch.dict(pm_public.TABLES, {caption: leaking}):
                self.assertIn((rule.key or caption, (), (f"`{counter}`",), "col_count"), self.exposed(name))

    def test_the_check_finds_the_reviewers_from_the_counts_of_m6b(self) -> None:
        """N1: with the counts of M6b, the improvements of three reviewed issues are a subtraction."""
        rule = pm_public.TABLES["table_m6b"]
        counts = {**rule.columns, **dict.fromkeys(("col_applied", "col_decided", "col_undecided"), pm_public.Value(("col_n",)))}

        with mock.patch.dict(pm_public.TABLES, {"table_m6b": dataclasses.replace(rule, columns=counts)}):
            found = self.derivable("reviewed below 20")

        self.assertIn(("table_m6", ("scope_reviewer_origin", "claude-opus-5-5 · claude-code · unknown · n/a · n/a"),
                       "col_m6_raised"), found)

    def test_the_check_finds_a_specialized_reviewer_from_the_origins_of_m6(self) -> None:
        """F1: with the other origins of M6 and the counts of M6b, the specialized reviewers are a subtraction."""
        m6, m6b = pm_public.TABLES["table_m6"], pm_public.TABLES["table_m6b"]
        origins = pm_public.Rows("col_origin", m6.rows.kept | m6.rows.dropped)
        counts = {**m6b.columns, **dict.fromkeys(("col_applied", "col_decided", "col_undecided"), pm_public.Value(("col_n",)))}
        rules = {"table_m6": dataclasses.replace(m6, rows=origins), "table_m6b": dataclasses.replace(m6b, columns=counts)}

        with mock.patch.dict(pm_public.TABLES, rules):
            found = self.derivable("specialized below 20")

        self.assertIn(("table_m6", ("scope_specialized", "claude-opus-5-5 · claude-code · unknown · n/a · n/a"),
                       "col_m6_raised"), found)


if __name__ == "__main__":
    unittest.main()
