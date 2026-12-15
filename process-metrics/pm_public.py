"""The public version of the monthly report (issue #105): the owner's own projects only, and a projection of the
internal document, whose trend has only the months with 20 own issues, through an allow-list of rules. A value is shown
only from N = 20, the rows of a table only when their month has 20 own issues, and every additive relation stays inside
what is shown or suppressed together, or its detail is not published. Anything without a rule stops the run. See
docs/process-metrics.md and decision record 0006 (amendment of #105)."""

from __future__ import annotations

import dataclasses
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import NamedTuple, Union

from pm_cohort import NO_SERIES, cohort_months, cohort_of, is_mature
from pm_dataset import Dataset, key_of
from pm_document import SMALL, SMALL_N, Block, Cell, Heading, Line, Marks, Number, Raw, Table, Text
from pm_files import InputError
from pm_quality import DEFECT_REASONS, GP1, INCOMPLETE
from pm_reader import PLANNED_NOT_RUN, UNPLANNED
from pm_records import FINDING_ROLES, QA, REVIEWER_ROLES
from pm_shared import ROLES
from pm_tables import ISSUES_FILE

OWN = "own"
TWO_KINDS = "alias_with_two_kinds"
MIN_N = SMALL_N
# Their records stay in every total: only their rows are never shown.
HIDDEN_ROLES = ("security-reviewer", "privacy-reviewer")
SUPPRESSED = Text("suppressed")
# The marks a row keeps; the small-N mark never, and G-P1 only where its rule says.
KEPT_MARKS = ("mark_axes_n", INCOMPLETE)
TREND_BLOCK = "block"


class NoPublicRule(Exception):
    """A heading, line, table, column, parameter, row, counter or mark without a public rule: nothing is written."""


class Scope(NamedTuple):
    """What the rules of a public report depend on: its month, whether M1 is mature, and the own issues of each month
    of the report, its own month included."""

    month: str
    mature: bool
    cohorts: Mapping[str, int]

    @property
    def shown(self) -> frozenset[str]:
        """The months whose rows exist: those with 20 own issues or more. The trend is made of them alone."""
        return frozenset(month for month, issues in self.cohorts.items() if issues >= MIN_N)


# The own projects


def check_kinds(dataset: Dataset) -> None:
    """An alias is one repository, so it cannot be own and a client's: the error names neither it nor a row."""
    pairs = {(issue.row["repo_alias"], issue.row["repo_kind"]) for issue in dataset.issues}

    if len(pairs) != len({alias for alias, _ in pairs}):
        raise InputError(ISSUES_FILE, TWO_KINDS)


def own_subset(dataset: Dataset) -> Dataset:
    """The own issues with their rows. Invocations without an issue of the files have no known project, so none is
    kept: the links are not counted."""
    issues = tuple(issue for issue in dataset.issues if issue.row["repo_kind"] == OWN)
    keys = {issue.key for issue in issues}

    return Dataset(issues, tuple(row for row in dataset.escaped if key_of(row) in keys), Counter())


def scope_of(own: Dataset, month: str, as_of: str) -> Scope:
    months = sorted({*cohort_months(own, month), month})

    return Scope(month, is_mature(month, as_of), {found: len(cohort_of(own, found)) for found in months})


# Rules of headings and lines


@dataclass(frozen=True)
class Kept:
    """A heading or a line that stays with the parameters <params> at most, under <key> when given. When the count of
    the parameter <n> is below MIN_N, it becomes <below> without parameters, or goes without one."""

    params: tuple[str, ...] = ()
    key: str | None = None
    n: str | None = None
    below: str | None = None


REMOVED = None
GP5 = Kept(("share", "valid", "lines", "n"), n="n")
NOTES = ("note_unit", "note_not_measured", "note_statistics", "note_series", "note_toolkit", "note_usd",
         "note_eff_cost_bias", "note_eff_local_order", "note_effort", "note_planning", "note_no_control",
         "note_declared", "note_selection", "note_labelling", "note_skipped")
HEADINGS: dict[str, Kept] = {
    "title": Kept(("month",), "title_public"),
    **dict.fromkeys(("heading_efficiencies", "heading_effort", "heading_planning", "heading_quality", "heading_flow",
                     "heading_trend", "heading_coverage", "heading_limitations"), Kept()),
}
LINES: dict[str, Kept | None] = {
    "label_line": Kept(),
    "line_internal": Kept(key="line_public"),
    "line_period": Kept(("month", "as_of")),
    "line_in_progress": Kept(),
    "line_immature": Kept(("date",)),
    "line_cohort": Kept(("n",), n="n", below="line_public_nothing"),
    "line_seed": Kept(("seed", "resamples")),
    "line_gp5": GP5,
    "line_gp5_incomplete": GP5,
    "line_effort_by_main": Kept(("issues", "minutes"), n="issues"),
    **dict.fromkeys(NOTES, Kept()),
    # The months below 20 are not in the trend, the Flow section shows the time outside subagents too, and the defects
    # without a known origin are in no public counter.
    "note_trend": Kept(key="note_trend_public"),
    "note_people": Kept(key="note_people_public"),
    "note_m1": Kept(key="note_m1_public"),
    "note_pseudonymous": REMOVED,
}


# Rules of tables

LABEL = "label"
COUNT = "count"
DROP = "drop"


@dataclass(frozen=True)
class Value:
    """Shown when the smallest count of the columns <ns>, of the same row, is MIN_N or more and, with <mature>, the month
    of the report is mature; otherwise SUPPRESSED, an unknown value too."""

    ns: tuple[str, ...]
    mature: bool = False


@dataclass(frozen=True)
class Marked:
    """The marks of a row: those of KEPT_MARKS, and G-P1 when <gp1> names a value shown in the row and in the row before
    it of the same table."""

    gp1: str | None = None


MARKS = Marked()
Column = Union[str, Value, Marked]


@dataclass(frozen=True)
class Rows:
    """The rows a table keeps and those it drops, by the cell of one column; any other row stops the run."""

    column: str
    kept: frozenset
    dropped: frozenset = frozenset()


@dataclass(frozen=True)
class TableRule:
    """<columns> has a rule for every column. <month> is the column with the month of each row, in the trend; without
    one, the rows are of the month of the report. With <substitute>, a table left without rows by <rows> takes the rows
    of the same table of an empty extraction, as if the removed roles had not worked. <key> is the public caption of a
    table whose internal caption no longer describes the rows it keeps."""

    columns: Mapping[str, Column]
    rows: Rows | None = None
    params: tuple[str, ...] = ()
    month: str | None = None
    substitute: bool = False
    key: str | None = None


def _values(n: str, *columns: str) -> dict[str, Value]:
    return {column: Value((n,)) for column in columns}


def _axis(axis: str, *columns: str) -> dict[str, Column]:
    """The count of one axis of the efficiencies, and the values over it."""
    n = f"col_{axis}_n"

    return {n: COUNT, **_values(n, *(f"col_{axis}_{column}" for column in columns))}


def _shares() -> dict[str, Column]:
    found: dict[str, Column] = {}

    for amount in ("active_min", "cost_usd_eq", "tokens_total"):
        found.update({f"col_n_{amount}": COUNT, **_values(f"col_n_{amount}", f"col_share_{amount}")})

    return found


def _escapes(mature: bool) -> dict[str, Column]:
    """M4, M4b, the recurrences and M1 depend on both N, so they are shown or suppressed together."""
    both = Value(("col_n_m4", "col_n_m1"), mature)

    return {"col_series": LABEL, "col_n_m4": COUNT, "col_n_m1": COUNT,
            **dict.fromkeys(("col_m4", "col_m4b", "col_recurrences", "col_m1"), both)}


def _names(names: Sequence[str]) -> frozenset:
    return frozenset(Raw(f"`{name}`") for name in names)


def _counters(kept: Sequence[str], removed: Sequence[str] = (), key: str | None = None) -> TableRule:
    return TableRule({"col_counter": LABEL, "col_count": COUNT}, Rows("col_counter", _names(kept), _names(removed)),
                     key=key)


def _roles(removed: Sequence[str]) -> Rows:
    """One row per role, and the row of a table without any."""
    shown = [role for role in (*ROLES, NO_SERIES.model) if role not in removed]

    return Rows("col_role", frozenset(map(Raw, shown)), frozenset(map(Raw, removed)))


def _all_roles(removed: Sequence[str]) -> Rows:
    return Rows("col_role", frozenset({Text("scope_all")}), frozenset(map(Raw, removed)))


DISTRIBUTION = {"col_series": LABEL, "col_n": COUNT, **_values("col_n", "col_median", "col_quartiles"), "col_mark": MARKS}
RATIOS = ("median", "quartiles", "geometric", "within")
EFFICIENCIES = {"col_series": LABEL, "col_n": COUNT, **_axis("time", *RATIOS), **_axis("cost", *RATIOS),
                **_axis("tokens", *RATIOS), "col_mark": MARKS}
PAIRS = (PLANNED_NOT_RUN, UNPLANNED, *(f"{value}: {role}" for value in (PLANNED_NOT_RUN, UNPLANNED) for role in ROLES))
ESCAPES = TableRule({**_escapes(mature=True), "col_mark": MARKS}, params=("date",))
TABLES: dict[str, TableRule | None] = {
    "table_eff_issue": TableRule(EFFICIENCIES),
    "table_eff_role": TableRule({"col_role": LABEL, **EFFICIENCIES}, _roles(HIDDEN_ROLES), substitute=True),
    "table_eff_by_main": TableRule({"col_series": LABEL, **_axis("time", *RATIOS), "col_mark": MARKS}),
    "table_eff_funnel": _counters(("no_planning", "estimated_late", "scope_change", "order_undetermined", "eligible")),
    "table_eff_exclusions": _counters(("order_not_checkable", "scope_unknown", "nothing_ran", "dev_by_main", "unmeasured",
                                       "missing_cost", "missing_tokens", "zero_estimate"), ("zero_ratio", *PAIRS),
                                      "table_eff_exclusions_public"),
    "table_eff_issues": REMOVED,
    "table_rework": TableRule({"col_axis": LABEL, **DISTRIBUTION}),
    "table_gp2": TableRule(DISTRIBUTION),
    "table_effort_shares": TableRule({"col_role": LABEL, "col_series": LABEL, **_shares(), "col_mark": MARKS},
                                     _roles(REVIEWER_ROLES), substitute=True),
    # The sum of a role is a published share times a total: it is not shown.
    "table_effort_amounts": TableRule({"col_role": LABEL, "col_amount": LABEL, "col_sum": DROP, **DISTRIBUTION},
                                      _roles(REVIEWER_ROLES), substitute=True),
    "table_effort_counters": _counters(("no_telemetry", "nothing_ran", "dev_by_main", "missing_transcripts",
                                        "incomplete_transcripts", "complete", "unpriced", "effort_unknown")),
    "table_planning": TableRule({"col_amount": LABEL, "col_series": LABEL, "col_n": COUNT, **_values(
        "col_n", "col_planning_median", "col_planning_quartiles", "col_planning_share", "col_planning_share_quartiles",
        "col_planning_month"), "col_mark": MARKS}),
    "table_planning_counters": _counters(("planning_measured", "planning_partly_measured")),
    "table_escapes": ESCAPES,
    "table_escapes_immature": ESCAPES,
    # `counted` is the numerator of M1, and the other reasons add up to the linked defects with it.
    "table_escape_counters": _counters(("no_cycle_block", "qa_applicable", "qa_not_recorded", "without_qa",
                                        "not_exported", "not_tracked"), DEFECT_REASONS, "table_escape_counters_public"),
    "table_gp3": TableRule({"col_role": LABEL, "col_series": LABEL, "col_n": COUNT, **_values("col_n", "col_gp3", "col_gp3_share"),
                            "col_mark": MARKS}, Rows("col_role", frozenset({Raw(QA), Text("scope_all")}))),
    "table_m5": REMOVED,
    # The origins add up to M6b: only QA is shown, and M6b without its counts.
    "table_m6": TableRule({"col_origin": LABEL, "col_series": LABEL, "col_n": COUNT, **_values("col_n", "col_m6", "col_m6_raised"),
                           "col_mark": MARKS},
                          Rows("col_origin", frozenset({Raw(QA)}), frozenset({Text("scope_reviewer_origin"), Text("scope_specialized")}))),
    "table_m6b": TableRule({"col_role": LABEL, "col_series": LABEL, "col_n": COUNT, "col_applied": DROP, "col_decided": DROP,
                            "col_undecided": DROP, **_values("col_n", "col_m6b"), "col_mark": MARKS}, _all_roles(FINDING_ROLES)),
    "table_m7": TableRule({"col_role": LABEL, "col_series": LABEL, "col_n": COUNT,
                           **dict.fromkeys(("col_m7_critical", "col_m7_high", "col_m7_medium", "col_m7_low"), DROP),
                           **_values("col_n", "col_m7_total"), "col_mark": MARKS}, _all_roles(REVIEWER_ROLES)),
    "table_gp4": TableRule({"col_role": LABEL, "col_series": LABEL, "col_n": COUNT,
                            **_values("col_n", "col_wrong", "col_decided", "col_undecided", "col_gp4"), "col_mark": MARKS},
                           _all_roles(REVIEWER_ROLES)),
    # The QA defects that are not test bugs are of the issues with QA alone, which can be fewer than 20.
    "table_finding_counters": _counters(("findings_without_invocation",), ("class_conflict", "qa_other_defects")),
    "table_m9": TableRule({"col_series": LABEL, "col_n": COUNT, **_values("col_n", "col_m9", "col_m9_median", "col_m9_share"),
                           "col_mark": MARKS}),
    "table_record_counters": _counters(("comments_malformed", "comments_edited", "blocks_conflict",
                                        "executions_without_record")),
    "table_lead": TableRule(DISTRIBUTION),
    "table_approval": TableRule(DISTRIBUTION),
    "table_outside": TableRule(DISTRIBUTION),
    "table_flow_counters": _counters(("no_doing", "negative_lead", "measured", "mixed_clock", "no_interval")),
    "table_trend_eff": TableRule({"col_month": LABEL, "col_series": LABEL, **_axis("time", "median"),
                                  **_axis("cost", "median"), **_axis("tokens", "median"), "col_mark": MARKS},
                                 params=(TREND_BLOCK,), month="col_month"),
    # Only mature months are in it.
    "table_trend_escapes": TableRule({"col_month": LABEL, **_escapes(mature=False), "col_mark": Marked(gp1="col_m4")},
                                     params=(TREND_BLOCK,), month="col_month"),
    # The other reasons count the issues of every month, those below 20 too.
    "table_cohort": _counters(("cohort",), ("canceled", "no_homologation_date", "other_month"), "table_cohort_public"),
    "table_measurement": _counters(("open_issues", "invocations_unpriced", "invocations_incomplete")),
    "table_links": REMOVED,
}
TEXTS: dict[type, Mapping[str, Kept | None]] = {Heading: HEADINGS, Line: LINES}


# The projection


def public_document(blocks: Sequence[Block], scope: Scope, empty: Sequence[Block]) -> list[Block]:
    """<blocks> is the internal document of the own issues, with the trend of the months of <scope> that show rows
    only; <empty> the one of an empty extraction with the same month, day and seed, whose rows replace those of a table
    left without any by a removed role."""
    substitutes = {block.caption: block for block in empty if isinstance(block, Table)}

    return [shown for block in blocks for shown in _projected(block, scope, substitutes)]


def _rule(rules: Mapping[str, object], key: str) -> object:
    if key not in rules:
        raise NoPublicRule(key)

    return rules[key]


def _projected(block: Block, scope: Scope, substitutes: Mapping[str, Table]) -> list[Block]:
    if isinstance(block, Table):
        rule = _rule(TABLES, block.caption)

        return [] if rule is REMOVED else [_table(block, rule, scope, substitutes)]

    if type(block) not in TEXTS:
        raise NoPublicRule(type(block).__name__)

    rule = _rule(TEXTS[type(block)], block.key)

    return [] if rule is REMOVED else _text(block, rule)


def _check_params(params: Mapping[str, object], allowed: Sequence[str]) -> None:
    if not set(params) <= set(allowed):
        raise NoPublicRule("params")


def _count(cell: object) -> int:
    if not isinstance(cell, Number) or not isinstance(cell.value, int):
        raise NoPublicRule("count")

    return cell.value


def _text(block: Heading | Line, rule: Kept) -> list[Block]:
    _check_params(block.params, rule.params)

    if rule.n is not None and _count(block.params[rule.n]) < MIN_N:
        return [] if rule.below is None else [dataclasses.replace(block, key=rule.below, params={})]

    return [dataclasses.replace(block, key=rule.key or block.key)]


def _table(table: Table, rule: TableRule, scope: Scope, substitutes: Mapping[str, Table]) -> Table:
    _check_params(table.params, rule.params)

    if not set(table.columns) <= set(rule.columns):
        raise NoPublicRule(table.caption)

    rows = _kept(table, rule)

    if rule.substitute and not rows:
        rows = _kept(substitutes[table.caption], rule)

    columns = tuple(column for column in table.columns if rule.columns[column] != DROP)

    return Table(rule.key or table.caption, columns, tuple(_cells(rows, rule, scope)), table.params)


def _kept(table: Table, rule: TableRule) -> list[dict[str, Cell]]:
    rows = [dict(zip(table.columns, row)) for row in table.rows]

    return rows if rule.rows is None else [row for row in rows if _is_kept(row[rule.rows.column], rule.rows)]


def _is_kept(cell: Cell, rows: Rows) -> bool:
    if cell in rows.kept:
        return True

    if cell in rows.dropped:
        return False

    raise NoPublicRule(rows.column)


def _month(row: Mapping[str, Cell], rule: TableRule, scope: Scope) -> str:
    if rule.month is None:
        return scope.month

    cell = row[rule.month]

    if not isinstance(cell, Raw):
        raise NoPublicRule(rule.month)

    return cell.text


def _exists(row: Mapping[str, Cell], rule: TableRule, scope: Scope) -> bool:
    """The rows of a month exist when it has 20 own issues or more, and then every count of the row is shown. A row of
    another month in the trend stops the run: the blocks of the trend would depend on that month."""
    exists = _month(row, rule, scope) in scope.shown

    if rule.month is not None and not exists:
        raise NoPublicRule(rule.month)

    return exists


def _is_shown(value: Value, row: Mapping[str, Cell], scope: Scope) -> bool:
    return min(_count(row[n]) for n in value.ns) >= MIN_N and (scope.mature or not value.mature)


def _gp1_rows(rows: Sequence[Mapping[str, Cell]], rule: TableRule, scope: Scope, exists: Sequence[bool]) -> set[int]:
    """The rows that keep the G-P1 mark: shown with the value it compares, like the row before them."""
    gp1 = next((kind.gp1 for kind in rule.columns.values() if isinstance(kind, Marked) and kind.gp1), None)

    if gp1 is None:
        return set()

    shown = [exists[index] and _is_shown(rule.columns[gp1], row, scope) for index, row in enumerate(rows)]

    return {index for index in range(1, len(rows)) if shown[index] and shown[index - 1]}


def _cells(rows: Sequence[Mapping[str, Cell]], rule: TableRule, scope: Scope) -> Iterator[tuple[Cell, ...]]:
    exists = [_exists(row, rule, scope) for row in rows]
    gp1 = _gp1_rows(rows, rule, scope, exists)

    for index, row in enumerate(rows):
        if exists[index]:
            yield tuple(_cell(rule.columns[column], cell, row, scope, index in gp1)
                        for column, cell in row.items() if rule.columns[column] != DROP)


def _label(cell: Cell) -> Cell:
    if not isinstance(cell, (Raw, Text)):
        raise NoPublicRule("label")

    return cell


def _marks(cell: Cell, keeps_gp1: bool) -> Marks:
    if not isinstance(cell, Marks) or not set(cell.keys) <= {*KEPT_MARKS, SMALL, GP1}:
        raise NoPublicRule("marks")

    return Marks(tuple(key for key in cell.keys if key in KEPT_MARKS or (key == GP1 and keeps_gp1)))


def _cell(kind: Column, cell: Cell, row: Mapping[str, Cell], scope: Scope, keeps_gp1: bool) -> Cell:
    if kind == LABEL:
        return _label(cell)

    if kind == COUNT:
        _count(cell)

        return cell

    if isinstance(kind, Value):
        return cell if _is_shown(kind, row, scope) else SUPPRESSED

    if isinstance(kind, Marked):
        return _marks(cell, keeps_gp1)

    raise NoPublicRule("column")
