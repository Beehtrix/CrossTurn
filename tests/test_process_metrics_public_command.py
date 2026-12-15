"""Tests of `pm_report.py --public` (issue #105): the files of each mode, the isolation between the modes, the errors,
and the own projects as the only input of the public files and of the summary."""

from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from unittest import mock

from process_metrics_public_support import (
    CATALOGS,
    CLIENT,
    NOISES,
    OWN,
    PublicTestCase,
    Rows,
    crowd,
    escaped_defect,
    group,
    member,
    unlinked,
)
from process_metrics_report_support import (
    AS_OF,
    EXTRACTOR_DIR,
    LANGUAGES,
    MONTH,
    escaped,
    finding,
    issue,
)

sys.path.insert(0, str(EXTRACTOR_DIR))

import pm_dataset  # noqa: E402
import pm_public  # noqa: E402
import pm_report  # noqa: E402
from pm_render import render  # noqa: E402

SECRET = "leaked-value"
PUBLIC = {language: f"report-{MONTH}.public.{language}.md" for language in LANGUAGES}
INTERNAL = {language: f"report-{MONTH}.{language}.md" for language in LANGUAGES}
LATER = "2027-01-05T00:00:00Z"


def second_fails() -> Callable[..., tuple[int, str]]:
    """A `tempfile.mkstemp` whose second call fails, as with a full disk."""
    real, calls = tempfile.mkstemp, []

    def mkstemp(*args: object, **kwargs: object) -> tuple[int, str]:
        calls.append(args)

        if len(calls) == 2:
            raise OSError(SECRET)

        return real(*args, **kwargs)

    return mkstemp


def crowded(*noises: Rows) -> Rows:
    found = crowd()

    for noise in noises:
        found += noise

    return found


class PublicCommandTestCase(PublicTestCase):
    def public_argv(self, **changed: str) -> list[object]:
        return [*self.argv(**changed), "--public"]

    def texts(self, names: dict[str, str]) -> dict[str, str]:
        return {language: (self.out / name).read_text(encoding="utf-8") for language, name in names.items()}

    def public_report(self, rows: Rows) -> dict[str, str]:
        """{language: text} of a public run that must work."""
        rows.extraction().write(self.csv)
        self.assertEqual(self.run_main(*self.public_argv()), 0, self.stderr)

        return self.texts(PUBLIC)

    def files(self) -> dict[str, tuple[bytes, int]]:
        """{name: (content, modification time)} of the output directory."""
        return {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in self.out.iterdir()}

    def aged(self) -> dict[str, tuple[bytes, int]]:
        """The files of the output directory, with an earlier modification time that a new write would change."""
        for path in self.out.iterdir():
            os.utime(path, ns=(1_000_000_000, 1_000_000_000))

        return self.files()


class FilesTests(PublicCommandTestCase):
    def test_ac1_writes_one_private_public_file_per_language_and_the_own_summary(self) -> None:
        texts = self.public_report(crowded(*NOISES.values()))
        self.assertEqual(sorted(path.name for path in self.out.iterdir()), sorted(PUBLIC.values()))
        self.assertEqual({(self.out / name).stat().st_mode & 0o777 for name in PUBLIC.values()}, {0o600})
        own = pm_public.own_subset(pm_dataset.load_dataset(self.csv))
        self.assertEqual(self.stdout, f"files: 2\nissues: {len(own.issues)}\ncohort: 23\nmonths: 1\n")
        self.assertEqual(len(own.issues), 25)

        for language, catalog in CATALOGS.items():
            self.assertIn(catalog["title_public"].format(month=MONTH), texts[language])

    def test_ac3_each_mode_leaves_the_files_of_the_other_alone(self) -> None:
        crowd().extraction().write(self.csv)
        self.assertEqual(self.run_main(*self.argv()), 0, self.stderr)
        internal = self.aged()
        self.assertEqual(self.run_main(*self.public_argv()), 0, self.stderr)
        self.assertEqual({name: self.files()[name] for name in internal}, internal)
        self.assertEqual(set(self.files()), {*INTERNAL.values(), *PUBLIC.values()})

        both = self.aged()
        self.assertEqual(self.run_main(*self.argv()), 0, self.stderr)
        self.assertEqual({name: self.files()[name] for name in PUBLIC.values()},
                         {name: both[name] for name in PUBLIC.values()})
        self.assertNotEqual({name: self.files()[name] for name in INTERNAL.values()},
                            {name: both[name] for name in INTERNAL.values()})

    def test_ac4_the_internal_report_is_the_whole_extraction_and_points_to_the_public_mode(self) -> None:
        everything = crowded(*NOISES.values())
        everything.extraction().write(self.csv)
        self.assertEqual(self.run_main(*self.argv()), 0, self.stderr)
        document = pm_report.build_document(pm_dataset.load_dataset(self.csv), MONTH, AS_OF, 84)
        self.assertEqual(self.texts(INTERNAL), {language: render(document, CATALOGS[language]) for language in LANGUAGES})

        for language, old in (("en", "There is no public mode yet"), ("pt-BR", "Ainda não há modo público")):
            self.assertIn(CATALOGS[language]["line_internal"], self.texts(INTERNAL)[language])
            self.assertIn("`--public`", CATALOGS[language]["line_internal"])
            self.assertNotIn(old, self.texts(INTERNAL)[language])

    def test_ac2_runs_optimized_and_is_deterministic(self) -> None:
        """The real intervals, in a process of its own, with and without `-OO`."""
        group(20).extraction().write(self.csv)
        texts = []

        for flags in ((), ("-OO",)):
            for path in self.out.iterdir():
                path.unlink()

            result = subprocess.run([sys.executable, *flags, str(EXTRACTOR_DIR / "pm_report.py"),
                                     *map(str, self.public_argv())], capture_output=True, text=True, timeout=300,
                                    check=False)
            self.assertEqual((result.returncode, result.stderr), (0, ""))
            texts.append(self.texts(PUBLIC))

        self.assertEqual(texts[0], texts[1])
        self.assertNotIn(CATALOGS["en"]["line_public_nothing"], texts[0]["en"])


class ErrorTests(PublicCommandTestCase):
    def test_ac5_the_option_takes_no_value(self) -> None:
        crowd().extraction().write(self.csv)

        for extra, options in (((f"--public={SECRET}",), " (--public)"), (("--public", SECRET), ""),
                               (("--unknown", SECRET), ""), (("--public", f"--{SECRET}"), "")):
            with self.subTest(extra=extra):
                err = io.StringIO()

                with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as caught:
                    pm_report.main([*map(str, self.argv()), *extra])

                self.assertEqual(caught.exception.code, 2)
                self.assertNotIn(SECRET, err.getvalue())
                self.assertEqual(err.getvalue().splitlines()[-1], f"error: arguments: missing_or_invalid{options}")
                self.assertEqual(list(self.out.iterdir()), [])

    def test_ac6_the_errors_of_the_internal_mode_are_the_same(self) -> None:
        crowd().extraction().write(self.csv)
        cases = (
            ("error: month: invalid\n", {"month": SECRET}),
            ("error: as-of: invalid\n", {"as_of": "2026-02-30"}),
            ("error: month: after_as_of\n", {"month": "2027-01"}),
            ("error: as-of: as_of_before_data\n", {"as_of": "2026-11-12"}),
        )

        for message, changed in cases:
            for argv in (self.argv(**changed), self.public_argv(**changed)):
                with self.subTest(message=message, argv=argv[-1]):
                    self.assert_refused(message, *argv)

        self.assert_refused("error: seed: not_a_non_negative_integer\n", *self.public_argv(), "--seed=x")
        (self.csv / "findings.csv").unlink()
        self.assert_refused("error: findings.csv: missing_unreadable_or_link\n", *self.public_argv())
        argv = self.public_argv()
        argv[argv.index("--out") + 1] = self.tmp / "none"
        self.assert_refused("error: out: missing_or_not_a_directory\n", *argv)

    def test_ac6_an_existing_file_that_is_not_regular_refuses_only_its_mode(self) -> None:
        crowd().extraction().write(self.csv)

        for mine, other, argv, other_argv in ((PUBLIC, INTERNAL, self.public_argv(), self.argv()),
                                              (INTERNAL, PUBLIC, self.argv(), self.public_argv())):
            with self.subTest(refused=mine["en"]):
                (self.out / mine["en"]).mkdir()
                self.assertEqual(self.run_main(*argv), 2)
                self.assertEqual(self.stderr, "error: out: existing_output_not_a_regular_file\n")
                self.assertEqual(sorted(path.name for path in self.out.iterdir()), [mine["en"]])
                self.assertEqual(self.run_main(*other_argv), 0, self.stderr)
                self.assertEqual(sorted(path.name for path in self.out.iterdir()), sorted([mine["en"], *other.values()]))

                (self.out / mine["en"]).rmdir()

                for name in other.values():
                    (self.out / name).unlink()

    def test_ac7_a_failing_language_writes_no_public_file_and_keeps_the_internal_ones(self) -> None:
        crowd().extraction().write(self.csv)
        self.assertEqual(self.run_main(*self.argv()), 0, self.stderr)
        internal = self.aged()
        broken = {**CATALOGS["pt-BR"]}
        del broken["title_public"]

        with mock.patch.dict(pm_report.LANGUAGES, {"pt-BR": broken}):
            self.assertEqual(self.run_main(*self.public_argv()), 3)

        self.assertEqual((self.stderr, self.stdout), ("error: internal: KeyError\n", ""))
        self.assertEqual(self.files(), internal)

    def test_f1_a_failing_write_replaces_no_file_of_either_mode(self) -> None:
        """F1 of #105: both files are written to temporary files before either replaces its file."""
        crowd().extraction().write(self.csv)

        for argv in (self.argv(), self.public_argv()):
            self.assertEqual(self.run_main(*argv), 0, self.stderr)

        before = self.aged()

        for argv in (self.argv(), self.public_argv()):
            with self.subTest(public="--public" in argv), mock.patch("tempfile.mkstemp", second_fails()):
                self.assertEqual(self.run_main(*argv), 2)
                self.assertEqual((self.stderr, self.stdout), ("error: out: not_writable\n", ""))
                self.assertEqual(self.files(), before)

    def test_ac41_a_block_without_a_public_rule_writes_nothing(self) -> None:
        crowd().extraction().write(self.csv)

        with mock.patch.dict(pm_public.TABLES):
            del pm_public.TABLES["table_m9"]
            self.assertEqual(self.run_main(*self.public_argv()), 3)

        self.assertEqual((self.stderr, self.stdout, list(self.out.iterdir())), ("error: internal: NoPublicRule\n", "", []))

    def test_ac12_an_alias_with_both_kinds_is_refused_without_its_name(self) -> None:
        (crowd() + member(90, OWN, "client")).extraction().write(self.csv)
        self.assert_refused("error: issues.csv: alias_with_two_kinds\n", *self.public_argv())
        self.assertNotIn(OWN, self.stderr)

    def test_ac13_an_invalid_client_line_is_refused_as_in_the_internal_mode(self) -> None:
        clients = group(2, first=40, alias=CLIENT, kind="client")
        clients.findings.append(dict(clients.findings[0]))
        cases = {
            "repeated key": clients,
            "a row without its issue": Rows(findings=[finding(99, 1, repo_alias=CLIENT)]),
        }

        for name, noise in cases.items():
            (crowd() + noise).extraction().write(self.csv)

            with self.subTest(case=name):
                self.assertEqual(self.run_main(*self.argv()), 2)
                internal = self.stderr
                self.assert_refused(internal, *self.public_argv())

    def test_a1_a_client_line_after_the_day_of_the_export_is_refused(self) -> None:
        late = member(40, CLIENT, "client") + Rows([issue(41, CLIENT, homologated=None, repo_kind="client")],
                                                   defects=[{**escaped(41, 40, LATER), "repo_alias": CLIENT}])

        for rows in (late, Rows([issue(42, CLIENT, homologated=LATER, repo_kind="client")])):
            (crowd() + rows).extraction().write(self.csv)

            for argv in (self.argv(), self.public_argv()):
                with self.subTest(argv=argv[-1]):
                    self.assert_refused("error: as-of: as_of_before_data\n", *argv)


class OwnOnlyTests(PublicCommandTestCase):
    def test_ac9_ac10_client_and_unlinked_rows_change_no_byte_and_no_summary_line(self) -> None:
        expected = self.public_report(crowd())
        summary = self.stdout
        changed_clients = group(3, first=40, alias=CLIENT, kind="client", ratio=3.0)

        for name, noise in {**NOISES, "changed client rows": changed_clients}.items():
            with self.subTest(noise=name):
                self.assertEqual(self.public_report(crowd() + noise), expected)
                self.assertEqual(self.stdout, summary)

    def test_ac8_no_client_issue_reaches_the_computation(self) -> None:
        crowded(*NOISES.values()).extraction().write(self.csv)
        built = []
        original = pm_report.build_document

        def spy(dataset: pm_dataset.Dataset, *args: object, **kwargs: object) -> list:
            built.append(dataset)

            return original(dataset, *args, **kwargs)

        with mock.patch.object(pm_report, "build_document", spy):
            self.assertEqual(self.run_main(*self.public_argv()), 0, self.stderr)

        self.assertEqual(len(built), 2)
        self.assertEqual({issue.key[0] for dataset in built for issue in dataset.issues}, {OWN})
        self.assertEqual({pm_dataset.key_of(row)[0] for dataset in built for row in dataset.escaped}, {OWN})
        self.assertEqual([sum(dataset.links.values()) for dataset in built], [0, 0])

    def test_ac11_only_clients_give_the_files_of_an_empty_extraction(self) -> None:
        empty = self.public_report(Rows())
        clients = group(21, alias=CLIENT, kind="client") + escaped_defect(90, 1, CLIENT, "client") + unlinked()
        self.assertEqual(self.public_report(clients), empty)
        self.assertEqual(self.stdout, "files: 2\nissues: 0\ncohort: 0\nmonths: 0\n")
