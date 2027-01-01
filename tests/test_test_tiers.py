"""``make test-fast`` leaves out the slow tests, ``make test`` leaves out nothing, and only the second one can settle a condition."""

import json
import os
import re
import subprocess
import sys
import tomllib
from collections import Counter, defaultdict

import acceptance
import pytest
from records import ROOT
from test_parity_acceptance import MATRIX, saved

TIERS = ("forensic", "instructions", "report", "slow")
WITHOUT_ANY_TIER = " and ".join(f"not {tier}" for tier in TIERS)
REPORT_TEST = "tests/test_parity_report.py::test_the_report_is_up_to_date"
LEFT_OUT = ("test_instructions", "test_saved_answers", "test_r12", "test_requested_scope", "test_matrix")
KEPT = (
    "test_machine",
    "test_terms",
    "test_semantics",
    "test_recheck",
    "test_parity_acceptance",
    "test_parity_checker",
    "test_review",
    "test_layout",
    "test_parity_contracts",
    "test_test_tiers",
)
COLLECT_TWICE = """
import json, pathlib, sys
import pytest

class Collected:
    def pytest_collection_finish(self, session):
        self.tiers = {item.nodeid: sorted({mark.name for mark in item.iter_markers()} & set(tiers)) for item in session.items}

without_xdist_which_registers_its_own_marker = ["-p", "no:xdist"]
strict_about_markers = ["-W", "error::pytest.PytestUnknownMarkWarning", *without_xdist_which_registers_its_own_marker]

def collect(*options):
    seen = Collected()
    status = pytest.main(["--collect-only", "-q", "-o", "addopts=", *strict_about_markers, *options], plugins=[seen])
    if status:
        sys.exit(int(status))
    return seen.tiers

target, fast, *tiers = sys.argv[1:]
pathlib.Path(target).write_text(json.dumps([collect(), collect("-m", fast)]))
"""


def recipe(target):
    """The command of a target in the Makefile."""
    [command] = re.findall(rf"^{target}: setup\n\t(.+)$", (ROOT / "Makefile").read_text(), re.MULTILINE)
    return command


def file_of(test):
    return test.partition("::")[0].removeprefix("tests/").removesuffix(".py")


@pytest.fixture(scope="module")
def collection(tmp_path_factory):
    """All tests, and those that ``make test-fast`` selects. One process collects both, because the imports take most of the time."""
    [expression] = re.findall(r'-m "([^"]+)"', recipe("test-fast"))
    target = tmp_path_factory.mktemp("tiers") / "collected.json"
    around = {name: value for name, value in os.environ.items() if name != "PYTEST_ADDOPTS"}
    command = [sys.executable, "-c", COLLECT_TWICE, str(target), expression, *TIERS]
    done = subprocess.run(command, cwd=ROOT, env=around, capture_output=True, text=True)
    said = done.stdout + done.stderr
    assert done.returncode == 0 and "PytestUnknownMarkWarning" not in said, said[-3000:]
    return json.loads(target.read_text())


@pytest.fixture(scope="module")
def everything(collection):
    """Every test with its tiers."""
    return collection[0]


@pytest.fixture(scope="module")
def fast(collection):
    return collection[1]


def test_only_the_fast_target_selects_tests():
    assert recipe("test") == "$(BIN)/python -m pytest -n $(JOBS) --dist loadgroup --junitxml=runs/tests.xml"
    assert recipe("test-fast") == f'$(BIN)/python -m pytest -n $(JOBS) --dist loadgroup -m "{WITHOUT_ANY_TIER}"'
    settings = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["pytest"]["ini_options"]
    assert settings["addopts"] == "-q"


def test_a_plain_run_has_every_tier(everything):
    sizes = Counter(tier for tiers in everything.values() for tier in tiers)
    assert set(sizes) == set(TIERS), sizes
    assert [test for test, tiers in everything.items() if "report" in tiers] == [REPORT_TEST]


def test_the_fast_tests_are_exactly_those_without_a_tier(everything, fast):
    assert set(fast) == {test for test, tiers in everything.items() if not tiers}


def test_the_slow_files_are_left_out_as_a_whole(everything, fast):
    files = {file_of(test) for test in fast}
    assert set(LEFT_OUT) <= {file_of(test) for test in everything}
    assert files.isdisjoint(LEFT_OUT)
    assert REPORT_TEST in everything and REPORT_TEST not in fast


@pytest.mark.parametrize("file", KEPT)
def test_the_core_files_are_fast_as_a_whole(everything, fast, file):
    tests = {test for test in everything if file_of(test) == file}
    assert tests and tests <= set(fast)


def test_the_fast_tests_are_many_and_less_than_half(everything, fast):
    assert 1000 <= len(fast) < len(everything) / 2


@pytest.fixture(scope="module")
def outcomes_of_a_fast_run(fast, tmp_path_factory):
    outcomes = acceptance.results([saved(tmp_path_factory.mktemp("results") / "fast.xml", fast)])
    assert outcomes == dict.fromkeys(fast, "passed")
    return outcomes


@pytest.fixture(scope="module")
def tests_of(everything):
    """The tests that each condition of the matrix asks for: one test, a function with all its parameters, or a whole file."""
    selected = defaultdict(set)
    for test in everything:
        for check in (test, test.partition("[")[0], test.partition("::")[0]):
            selected[check].add(test)
    return {entry: set().union(*(selected.get(check, ()) for check in entry.checks)) for entry in MATRIX.values()}


def stays_open(entry, outcomes, everything):
    return any("did not run" in reason for reason in acceptance.open_because(entry, outcomes, everything))


@pytest.mark.parametrize("tier", TIERS)
def test_a_fast_run_settles_no_condition_that_needs_another_tier(everything, tests_of, outcomes_of_a_fast_run, tier):
    needing_it = [entry for entry, tests in tests_of.items() if any(tier in everything[test] for test in tests)]
    assert needing_it
    assert [entry.id for entry in needing_it if not stays_open(entry, outcomes_of_a_fast_run, everything)] == []


def test_every_condition_stays_open_when_one_of_its_tests_did_not_run(everything, tests_of):
    all_passed = dict.fromkeys(everything, "passed")
    testable = {entry: min(tests) for entry, tests in tests_of.items() if tests}
    assert testable
    for entry, missing in testable.items():
        del all_passed[missing]
        assert stays_open(entry, all_passed, everything), entry.id
        all_passed[missing] = "passed"
