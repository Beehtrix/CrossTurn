#!/usr/bin/env python3
"""Writes the monthly report of one extraction, in English and in Portuguese, with the same numbers: the internal one,
or with --public the version to publish, of the own projects only (see pm_public.py).

    python3 process-metrics/pm_report.py --input DIR --out DIR --month YYYY-MM --as-of YYYY-MM-DD [--seed N] [--public]

Reads only the five CSV files of <input> and the price table, and never uses the network, the clock or a model. Both
directories must exist outside any Git repository. Everything is checked and both files rendered before anything is
written, and both are written before either replaces its file; the same inputs give byte-identical files. A run writes
the files of its own mode only. The output and the errors hold only counts, file names, ordinals and categories. See
docs/process-metrics.md.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import re
import sys
import tempfile
from collections import Counter
from collections.abc import Collection, Mapping
from pathlib import Path

from pm_catalog_en import CATALOG as ENGLISH
from pm_catalog_pt import CATALOG as PORTUGUESE
from pm_cli import Parser, run
from pm_cohort import COHORT_REASONS, cohort_months, cohort_of, cohort_reason, is_mature, matures_on, next_month, tally
from pm_dataset import INPUT, Dataset, check_as_of, load_dataset
from pm_document import Block, Context, Heading, Line, Number, counters
from pm_efficiency import efficiency_blocks, eligible_efficiencies
from pm_effort import cost_table, effort_blocks
from pm_files import InputError, check_directory, check_output_directory
from pm_flow import flow_blocks
from pm_public import check_kinds, own_subset, public_document, scope_of
from pm_quality import MonthQuality, gp5_line, month_quality, quality_blocks, warnings
from pm_render import render
from pm_runs import LINKS
from pm_shared import RESAMPLES, is_iso_date
from pm_trend import MonthRows, month_efficiencies, trend_blocks

OUT = "out"
LANGUAGES = {"en": ENGLISH, "pt-BR": PORTUGUESE}
DEFAULT_SEED = "84"
SEED = re.compile(r"[0-9]{1,18}")
# The last month leaves room for the dates after it.
MONTH = re.compile(r"(?!0000|9999)[0-9]{4}-(?:0[1-9]|1[0-2])")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
FIXED_NOTES = ("note_unit", "note_not_measured", "note_statistics", "note_series", "note_toolkit", "note_usd")
LIMITATIONS = ("note_no_control", "note_declared", "note_selection", "note_labelling", "note_skipped", "note_people", "note_pseudonymous")


def report_files(month: str, public: bool = False) -> dict[str, str]:
    """{language: file name} of the mode."""
    mode = ".public" if public else ""

    return {language: f"report-{month}{mode}.{language}.md" for language in LANGUAGES}


def _opening(dataset: Dataset, month: str, as_of: str, seed: int) -> list[Block]:
    cohort = cohort_of(dataset, month)
    blocks: list[Block] = [
        Heading("title", {"month": month}, level=1),
        Line("label_line"),
        Line("line_internal"),
        Line("line_period", {"month": month, "as_of": as_of}),
    ]

    if as_of < next_month(month).isoformat():
        blocks.append(Line("line_in_progress"))

    if not is_mature(month, as_of):
        blocks.append(Line("line_immature", {"date": matures_on(month).isoformat()}))

    return [
        *blocks,
        Line("line_cohort", {"n": Number(len(cohort))}),
        Line("line_seed", {"seed": str(seed), "resamples": str(RESAMPLES)}),
        gp5_line(cohort),
        *(Line(note) for note in FIXED_NOTES),
    ]


def _coverage(dataset: Dataset, month: str) -> list[Block]:
    cohort = cohort_of(dataset, month)
    runs = [run for issue in cohort for run in issue.runs]

    return [
        Heading("heading_coverage"),
        counters("table_cohort", tally(COHORT_REASONS, (cohort_reason(issue, month) for issue in dataset.issues))),
        counters("table_measurement", [
            ("open_issues", sum(issue.row["closed_at"] is None for issue in cohort)),
            ("invocations_unpriced", sum(run["cost_usd_eq"] is None for run in runs)),
            ("invocations_incomplete", sum(run["incomplete"] for run in runs)),
        ]),
        counters("table_links", [(link, dataset.links[link]) for link in LINKS]),
    ]


def _trend(trend: list[MonthRows], qualities: list[MonthQuality], months: Collection[str], as_of: str) -> list[Block]:
    """The trend of <months>: its blocks and its G-P1 warnings are made of those months alone."""
    shown = [quality for quality in qualities if quality.month in months]

    return trend_blocks([rows for rows in trend if rows[0] in months], shown, warnings(shown, as_of), as_of)


def build_document(
    dataset: Dataset, month: str, as_of: str, seed: int, trend_months: Collection[str] | None = None
) -> list[Block]:
    """The whole report, computed once for every language. The month of the report is the last one of the trend, even
    without issues; with <trend_months>, the trend has only those months."""
    context = Context(seed, month)
    cohort = cohort_of(dataset, month)
    months = sorted({*cohort_months(dataset, month), month})
    trend = month_efficiencies(seed, dataset, months)
    qualities = month_quality(seed, dataset, months)
    warned = warnings(qualities, as_of)
    efficiencies = eligible_efficiencies(cohort)
    costs = cost_table(context, cohort)

    return [
        *_opening(dataset, month, as_of, seed),
        *efficiency_blocks(context, cohort, efficiencies, trend[-1][1]),
        costs,
        *effort_blocks(context, cohort, costs),
        *quality_blocks(context, dataset, cohort, qualities[-1].rows, warned, as_of),
        *flow_blocks(context, cohort),
        *_trend(trend, qualities, months if trend_months is None else trend_months, as_of),
        *_coverage(dataset, month),
        Heading("heading_limitations"),
        *(Line(note) for note in LIMITATIONS),
    ]


def build_public_document(own: Dataset, month: str, as_of: str, seed: int) -> list[Block]:
    """The internal document of the own projects through the public rules, with the trend of the months that show rows
    only, so that a month below 20 changes neither its blocks nor their order. The document of no data gives the rows
    of the tables that the rules leave empty."""
    scope = scope_of(own, month, as_of)
    document = build_document(own, month, as_of, seed, trend_months=scope.shown)
    empty = build_document(Dataset((), (), Counter()), month, as_of, seed)

    return public_document(document, scope, empty)


def _checked_month(month: str, as_of: str) -> None:
    if not MONTH.fullmatch(month):
        raise InputError("month", "invalid")

    if not DATE.fullmatch(as_of) or not is_iso_date(as_of):
        raise InputError("as-of", "invalid")

    if month > as_of[:len(month)]:
        raise InputError("month", "after_as_of")


def _loaded(source: Path, as_of: str, public: bool) -> Dataset:
    """The data of the mode, checked: the only place that sees the whole extraction. The public mode keeps the own
    projects, after the checks of the internal one."""
    dataset = load_dataset(source)
    check_as_of(dataset, as_of)

    if not public:
        return dataset

    check_kinds(dataset)

    return own_subset(dataset)


def write_all(out: Path, texts: Mapping[str, str]) -> None:
    """Writes every file to a temporary file next to it, with mode 0600, and only then renames them over the files: a
    failure before the first rename replaces no file, and only one between two renames replaces some of them."""
    temporaries: list[tuple[str, str]] = []

    try:
        for name, text in texts.items():
            handle, temporary = tempfile.mkstemp(prefix=f".{name}.", dir=out)
            temporaries.append((name, temporary))

            with os.fdopen(handle, "w", encoding="utf-8", newline="") as stream:
                stream.write(text)

        for name, temporary in temporaries:
            os.replace(temporary, out / name)
    except BaseException:
        for _, temporary in temporaries:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(temporary)

        raise


def report(source: Path, out: Path, month: str, as_of: str, seed: str, public: bool = False) -> list[str]:
    """Writes the two files of the mode and returns the summary lines."""
    _checked_month(month, as_of)

    if not SEED.fullmatch(seed):
        raise InputError("seed", "not_a_non_negative_integer")

    names = report_files(month, public)
    check_directory(source, INPUT)
    check_directory(out, OUT)
    check_output_directory(out, tuple(names.values()), OUT)
    dataset = _loaded(source, as_of, public)
    build = build_public_document if public else build_document
    document = build(dataset, month, as_of, int(seed))
    rendered = {names[language]: render(document, catalog) for language, catalog in LANGUAGES.items()}

    try:
        write_all(out, rendered)
    except OSError:
        raise InputError(OUT, "not_writable") from None

    return [
        f"files: {len(rendered)}",
        f"issues: {len(dataset.issues)}",
        f"cohort: {len(cohort_of(dataset, month))}",
        f"months: {len(cohort_months(dataset, month))}",
    ]


# A literal: `python -OO` strips docstrings.
DESCRIPTION = "Writes the internal or the public monthly process report of one extraction, in English and in Portuguese."


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = Parser(prog="pm_report.py", description=DESCRIPTION)
    parser.add_argument("--input", type=Path, required=True, help="directory with the five CSV files of one extraction")
    parser.add_argument("--out", type=Path, required=True, help="output directory")
    parser.add_argument("--month", required=True, help="the month of the report, YYYY-MM")
    parser.add_argument("--as-of", required=True, help="the UTC day of the export, YYYY-MM-DD")
    parser.add_argument("--seed", default=DEFAULT_SEED, help="seed of the bootstrap intervals (default: %(default)s)")
    parser.add_argument("--public", action="store_true",
                        help="write the version to publish instead: own projects only, small groups suppressed")

    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    return run(lambda: report(args.input, args.out, args.month, args.as_of, args.seed, args.public))


if __name__ == "__main__":
    sys.exit(main())
