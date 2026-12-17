"""Synthetic extractions with own and client projects for the tests of the public monthly report (issue #105), and
the public document built from them as the command builds it. Everything is generated in temporary directories."""

from __future__ import annotations

import functools
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from unittest import mock

from process_metrics_report_support import (
    AS_OF,
    EXTRACTOR_DIR,
    MODEL,
    MONTH,
    OTHER_MODEL,
    Document,
    Extraction,
    ReportTestCase,
    bug,
    effort,
    escaped,
    estimate,
    finding,
    invocation,
    issue,
    not_run,
)

sys.path.insert(0, str(EXTRACTOR_DIR))

import pm_catalog_en  # noqa: E402
import pm_catalog_pt  # noqa: E402
import pm_dataset  # noqa: E402
import pm_document  # noqa: E402
import pm_public  # noqa: E402
import pm_report  # noqa: E402
import pm_shared  # noqa: E402
from pm_document import Table, WithInterval  # noqa: E402
from pm_records import FINDING_ROLES  # noqa: E402
from pm_render import render  # noqa: E402

OWN = "zqownalias"
CLIENT = "zqclientalias"
# A client alias that sorts before the own one.
EARLY = "aaclientalias"
EARLIER = "2026-10"
ROLES = ("dev", "reviewer", "qa")
HIDDEN = ("security-reviewer", "privacy-reviewer")
EVERY_ROLE = ("dev", "reviewer", "db-reviewer", *HIDDEN, "qa")
CATALOGS = {"en": pm_catalog_en.CATALOG, "pt-BR": pm_catalog_pt.CATALOG}
# Texts that are the same in both languages, as in the internal report.
SHARED_TEXTS = {"col_n", "col_n_m4", "col_n_m1", "col_quartiles", "col_tokens", "col_tokens_n", "col_tokens_quartiles",
                "col_undecided", "col_issue"}
# The intervals of a few resamples: the same for the same inputs, and quick.
FAST = functools.partial(pm_shared.bootstrap_interval, resamples=40)
EMPTY = pm_dataset.Dataset((), (), Counter())
SUPPRESSED = pm_document.Text("suppressed")
ESCAPE_VALUES = ("col_m4", "col_m4b", "col_recurrences", "col_m1")


@dataclass
class Rows:
    """The rows of the five files, to add up before they become an extraction."""

    issues: list = field(default_factory=list)
    roles: list = field(default_factory=list)
    findings: list = field(default_factory=list)
    defects: list = field(default_factory=list)
    runs: list = field(default_factory=list)

    def __add__(self, other: Rows) -> Rows:
        return Rows(*(mine + theirs for mine, theirs in zip(self.parts, other.parts)))

    @property
    def parts(self) -> tuple[list, ...]:
        return self.issues, self.roles, self.findings, self.defects, self.runs

    def extraction(self) -> Extraction:
        return Extraction(*self.parts)


def member(number: int, alias: str = OWN, kind: str = "own", month: str = MONTH, model: str = MODEL,
           roles: Sequence[str] = ROLES, ratio: float = 1.0, bugs: int = 1, **cells: object) -> Rows:
    """An eligible issue of <month>: each role estimated and measured once, with an improvement and a defect of each
    role that finds, <bugs> test bugs when QA ran, and the invocations of its series."""
    day = f"{month}-10"
    found = Rows(
        [issue(number, alias, homologated=f"{day}T14:00:00Z", first_doing_at=f"{day}T10:00:00Z", repo_kind=kind,
               cycles=2, records_valid=9, records_rejected=1, **cells)],
        [effort(number, role, alias=alias, minutes=10 * ratio, usd=ratio, tokens=(10, 20, 30, 40), checks_run=4,
                checks_blocked=number % 2, **estimate(10, 1, 100, ratio, ratio, ratio)) for role in roles],
    )

    for ordinal, role in enumerate([role for role in roles if role in FINDING_ROLES], start=1):
        found.findings += [
            finding(number, 2 * ordinal, role, "improvement", repo_alias=alias, resolution="applied"),
            finding(number, 2 * ordinal + 1, role, severity="high", repo_alias=alias, resolution="rejected", reason="wrong"),
        ]

    if "qa" in roles:
        found.findings += [bug(number, 100 + ordinal, repo_alias=alias, resolution="applied") for ordinal in range(bugs)]

    found.runs = [invocation(number, role, f"{day}T10:00:00.000Z", f"{day}T11:00:00Z", repo_alias=alias, model_id=model)
                  for role in roles]

    return found


def group(count: int, first: int = 1, **cells: object) -> Rows:
    found = Rows()

    for number in range(first, first + count):
        found += member(number, **cells)

    return found


def escaped_defect(number: int, origin: int, alias: str = OWN, kind: str = "own",
                   opened: str = f"{MONTH}-20T00:00:00Z") -> Rows:
    """A labelled defect, an open issue of its own, linked to the issue it escaped from."""
    defect = {**escaped(number, origin, opened), "repo_alias": alias}

    return Rows([issue(number, alias, homologated=None, repo_kind=kind)], defects=[defect])


def unlinked() -> Rows:
    """Invocations without an issue of the files, the own alias included."""
    return Rows(runs=[
        *(invocation(None, link=link) for link in ("no_line", "unconfigured_repository", "ambiguous_repository")),
        invocation(77, link="issue_not_loaded", repo_alias=OWN), invocation(78, link="issue_not_loaded", repo_alias=CLIENT),
    ])


def own_rows() -> Rows:
    """Own issues of two months, a test bug and an escaped defect."""
    return group(3, month=EARLIER) + group(2, first=10) + escaped_defect(30, 10)


# Each one is added to own_rows(): what the public report must never see.
NOISES = {
    "client in the same month and series": group(3, first=40, alias=CLIENT, kind="client"),
    "client as the only issue of an earlier month": member(50, CLIENT, "client", month="2026-09"),
    "client alias that sorts first": group(2, first=60, alias=EARLY, kind="client"),
    "escaped defect of a client": member(70, CLIENT, "client") + escaped_defect(71, 70, CLIENT, "client"),
    "invocations without an issue of the files": unlinked(),
}



def crowd(count: int = 21) -> Rows:
    """<count> own issues of the month and two of another series, with every kind of reviewer (the two hidden roles
    included), a role planned and not run, an unplanned one, and escaped defects."""
    found = group(count, roles=EVERY_ROLE) + group(2, first=200, model=OTHER_MODEL, roles=EVERY_ROLE)
    found.roles += [{**not_run(1, "api-reviewer"), "repo_alias": OWN},
                    effort(2, "ux-reviewer", alias=OWN, planned="unplanned")]

    return found + escaped_defect(300, 1) + escaped_defect(301, 2)


def without_qa(rows: Rows, *numbers: int) -> Rows:
    """The same rows, where QA did not record an invocation in the issues <numbers>."""
    for row in rows.roles:
        if row["role"] == "qa" and row["issue_number"] in numbers:
            row["invocations"] = 0

    return rows


def project(own: pm_dataset.Dataset, month: str = MONTH, as_of: str = AS_OF, seed: int = 84) -> list:
    """The public document of an own subset, as the command builds it."""
    return pm_report.build_public_document(own, month, as_of, seed)


def value(cell: object) -> object:
    return cell.estimate.value if isinstance(cell, WithInterval) else cell.value


def tables(document: Document) -> list[Table]:
    return [block for block in document.blocks if isinstance(block, Table)]


def table_rows(document: Document, caption: str) -> list[dict]:
    """The rows of every table with the caption, by column."""
    return [dict(zip(table.columns, row)) for table in document.tables(caption) for row in table.rows]


def is_suppressed(row: dict, columns: Sequence[str]) -> set[bool]:
    return {row[column] == SUPPRESSED for column in columns}


class PublicTestCase(ReportTestCase):
    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch.object(pm_document, "bootstrap_interval", FAST)
        patcher.start()
        self.addCleanup(patcher.stop)

    def own(self, rows: Rows) -> pm_dataset.Dataset:
        return pm_public.own_subset(self.dataset(rows.extraction()))

    def internal(self, rows: Rows, month: str = MONTH, as_of: str = AS_OF) -> Document:
        return Document(pm_report.build_document(self.own(rows), month, as_of, 84))

    def public(self, rows: Rows, month: str = MONTH, as_of: str = AS_OF, seed: int = 84) -> Document:
        return Document(project(self.own(rows), month, as_of, seed))

    def texts(self, rows: Rows, month: str = MONTH, as_of: str = AS_OF, seed: int = 84) -> dict[str, str]:
        blocks = project(self.own(rows), month, as_of, seed)

        return {language: render(blocks, catalog) for language, catalog in CATALOGS.items()}
