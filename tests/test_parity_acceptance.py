"""Every condition of the contract is in the matrix, and only a test that ran and passed counts for one."""

import re
import subprocess
import sys
import xml.etree.ElementTree as ElementTree

import acceptance
import pytest

MATRIX = acceptance.conditions()


def test_every_check_exists():
    assert acceptance.dangling(MATRIX, acceptance.collected(), acceptance.targets()) == []


def test_the_ids_that_the_contract_itself_gives_are_all_there():
    own = [f"P{n:02}" for n in range(1, 7)] + [f"V{n:02}" for n in range(1, 7)] + [f"T{n:02}" for n in range(1, 13)]
    own += [f"N{n:02}" for n in range(1, 16)] + [f"E{n:02}" for n in range(1, 5)]
    # The numbered lists: section, and how many items it has.
    for section, count in {"3.2": 6, "3.4": 7, "4.2": 5, "5.2": 5, "6.1": 5, "8.1": 7, "9.2": 5, "10.1": 5}.items():
        own += [f"{section}.{n}" for n in range(1, count + 1)]
    assert [name for name in own if name not in MATRIX] == []
    # Each of the seven rows of the table on libraries, and each of the seven traps.
    assert sum(name.startswith("5.1-") for name in MATRIX) == 7
    assert sum(name.startswith("4.3-") for name in MATRIX) == 8


def test_each_gate_and_each_milestone_has_conditions():
    assert {entry.gate for entry in MATRIX.values()} == set(acceptance.GATES)
    assert {entry.due for entry in MATRIX.values()} == set(acceptance.MILESTONES)


XML = """<testsuites><testsuite>
<testcase classname="tests.test_a" name="test_good"/>
<testcase classname="tests.test_a" name="test_many[1]"/>
<testcase classname="tests.test_a" name="test_many[2]"/>
<testcase classname="tests.test_a" name="test_partly[1]"/>
<testcase classname="tests.test_a" name="test_partly[2]"><failure message="no"/></testcase>
<testcase classname="tests.test_a" name="test_skipped"><skipped message="no engine"/></testcase>
<testcase classname="tests.test_a" name="test_known"><skipped type="pytest.xfail"/></testcase>
<testcase classname="tests.test_b" name="test_other"/>
</testsuite></testsuites>"""


@pytest.fixture
def outcomes(tmp_path):
    (tmp_path / "one.xml").write_text(XML)
    return acceptance.results([tmp_path / "one.xml"])


def condition(*checks, missing=""):
    return acceptance.Condition("X", "R", "M1", "something", checks, missing)


@pytest.mark.parametrize(
    "checks, reason",
    [
        (["tests/test_a.py::test_good"], None),
        (["tests/test_a.py::test_many"], None),
        (["tests/test_a.py::test_many[2]", "tests/test_b.py"], None),
        ([], "nothing checks it yet"),
        (["tests/test_a.py::test_gone"], "did not run"),
        (["tests/test_a.py::test_good", "tests/test_a.py::test_gone"], "did not run"),
        (["tests/test_a.py::test_partly"], "1 of 2 failed"),
        (["tests/test_a.py::test_skipped"], "1 of 1 skipped"),
        (["tests/test_a.py::test_known"], "1 of 1 skipped"),
        (["tests/test_a.py"], "of 7 skipped"),
        (["make mutants"], "did not run"),
    ],
)
def test_only_a_check_that_ran_and_passed_counts(outcomes, checks, reason):
    found = acceptance.open_because(condition(*checks), outcomes)
    if reason is None:
        assert found == []
    else:
        assert len(found) == 1
        assert reason in found[0]


KNOWN = frozenset(
    f"tests/{name}"
    for name in (
        "test_a.py::test_good",
        "test_a.py::test_many[1]",
        "test_a.py::test_many[2]",
        "test_a.py::test_partly[1]",
        "test_a.py::test_partly[2]",
        "test_a.py::test_skipped",
        "test_a.py::test_known",
        "test_b.py::test_other",
    )
)
SMALL_FILE = frozenset({"tests/test_a.py::test_good", "tests/test_a.py::test_other"})


def saved(path, tests):
    """What pytest writes with ``--junitxml`` when these tests pass."""
    suite = ElementTree.Element("testsuite")
    for test in tests:
        file, _, name = test.partition("::")
        ElementTree.SubElement(suite, "testcase", classname=file.removesuffix(".py").replace("/", "."), name=name)
    ElementTree.ElementTree(suite).write(path)
    return path


def all_passed(*tests):
    return dict.fromkeys(tests, "passed")


@pytest.mark.parametrize(
    "check, known, ran, reason",
    [
        ("tests/test_a.py::test_many", KNOWN, ["tests/test_a.py::test_many[1]"], "1 of 2 did not run"),
        ("tests/test_a.py", SMALL_FILE, ["tests/test_a.py::test_good"], "1 of 2 did not run"),
        ("tests/test_a.py::test_many[2]", KNOWN, ["tests/test_a.py::test_many[1]"], "1 of 1 did not run"),
        ("tests/test_a.py::test_many", KNOWN, ["tests/test_b.py::test_other"], "2 of 2 did not run"),
    ],
)
def test_a_part_of_a_check_does_not_count_for_the_whole(tmp_path, check, known, ran, reason):
    outcomes = acceptance.results([saved(tmp_path / "part.xml", ran)])
    assert outcomes == all_passed(*ran)
    assert acceptance.open_because(condition(check), outcomes, known) == [f"{check}: {reason}"]


@pytest.mark.parametrize(
    "check, known",
    [("tests/test_a.py::test_many", KNOWN), ("tests/test_a.py::test_many[2]", KNOWN), ("tests/test_a.py", SMALL_FILE), ("tests/test_b.py", KNOWN)],
)
def test_a_check_holds_when_all_of_its_tests_passed(check, known):
    assert acceptance.open_because(condition(check), all_passed(*known), known) == []


def test_a_test_that_is_missing_hides_no_failure(outcomes):
    del outcomes["tests/test_a.py::test_good"]
    found = acceptance.open_because(condition("tests/test_a.py"), outcomes, KNOWN)
    assert found == ["tests/test_a.py: 1 of 7 failed, 2 of 7 skipped, 1 of 7 did not run"]


@pytest.mark.parametrize("known", [None, KNOWN])
def test_a_failure_counts_even_if_pytest_no_longer_finds_the_test(known):
    ended = {**all_passed(*KNOWN), "tests/test_b.py::test_removed": "failed"}
    assert acceptance.open_because(condition("tests/test_b.py"), ended, known) == ["tests/test_b.py: 1 of 2 failed"]


@pytest.mark.parametrize("check", ["make mutants", "tests/test_a.py::test_gone"])
def test_a_check_that_matches_no_known_test_did_not_run(outcomes, check):
    assert acceptance.open_because(condition(check), outcomes, KNOWN) == [f"{check} did not run"]


@pytest.fixture
def command(monkeypatch, capsys, tmp_path):
    """Run the program on a matrix with one condition about ``test_many``, where pytest finds the tests in ``KNOWN``."""
    matrix = {"X": condition("tests/test_a.py::test_many")}
    monkeypatch.setattr(acceptance, "conditions", lambda: matrix)
    monkeypatch.setattr(acceptance, "collected", lambda: set(KNOWN))

    def run(*names):
        files = [saved(tmp_path / f"{number}.xml", [f"tests/test_a.py::{name}"]) for number, name in enumerate(names)]
        monkeypatch.setattr(sys, "argv", ["acceptance.py", "--gate", "R", *map(str, files)])
        return acceptance.main(), capsys.readouterr().out

    return run


def test_the_program_does_not_accept_a_part_of_the_tests(command):
    status, said = command("test_many[1]")
    assert status == 1 and "1 of 2 did not run" in said and "0 of 1 conditions hold" in said


def test_the_program_puts_the_parts_of_several_runs_together(command):
    status, said = command("test_many[1]", "test_many[2]")
    assert status == 0 and "1 of 1 conditions hold" in said


def test_without_results_everything_is_open_and_nobody_asks_pytest(command, monkeypatch):
    monkeypatch.setattr(acceptance, "collected", lambda: pytest.fail("this takes seconds, and no answer depends on it"))
    status, said = command()
    assert status == 1 and "0 of 1 conditions hold" in said


def test_the_options_of_a_user_do_not_shorten_the_list_of_all_tests(monkeypatch):
    """With ``-k`` in the environment, a part of the tests would look like all of them."""
    seen = {}

    def run(command, **options):
        seen.update(options["env"])
        return subprocess.CompletedProcess(command, 0, "tests/test_a.py::test_good\n", "")

    monkeypatch.setenv("PYTEST_ADDOPTS", "-k good")
    monkeypatch.setattr(acceptance.subprocess, "run", run)
    assert acceptance.collected() == {"tests/test_a.py::test_good"}
    assert "PYTEST_ADDOPTS" not in seen and "PATH" in seen


def test_what_is_known_to_be_missing_keeps_a_condition_open(outcomes):
    (reason,) = acceptance.open_because(condition("tests/test_a.py::test_good", missing="vector registers"), outcomes)
    assert reason == "not shown yet: vector registers"


def test_a_failure_outweighs_a_pass_in_another_run(tmp_path, outcomes):
    (tmp_path / "two.xml").write_text(XML.replace('name="test_partly[2]"><failure message="no"/></testcase>', 'name="test_partly[2]"/>'))
    again = acceptance.results([tmp_path / "two.xml", tmp_path / "one.xml"])
    assert again["tests/test_a.py::test_partly[2]"] == "failed"


def test_a_check_that_does_not_exist_is_reported():
    matrix = {"X": condition("tests/test_a.py::test_gone", "make nothing", "tests/test_a.py::test_good")}
    found = acceptance.dangling(matrix, {"tests/test_a.py::test_good[1]"}, {"make all"})
    assert found == ["X names tests/test_a.py::test_gone, which does not exist", "X names make nothing, which does not exist"]


@pytest.mark.parametrize(
    "old, new, reason",
    [
        ('gate = "R"', 'gate = "Q"', "needs a gate"),
        ('due = "M1"', 'due = "M9"', "needs a gate"),
        ("checks = [", "passed = true\nchecks = [", "unknown field passed"),
        ("schema = 1", "schema = 2", "has schema 2"),
        ('[conditions."1.1-record"]', '[conditions."1.1-matrix"]', "Cannot declare"),
    ],
)
def test_a_matrix_that_is_not_well_formed_is_refused(old, new, reason):
    text = acceptance.MATRIX.read_text()
    assert old in text
    with pytest.raises(ValueError, match=re.escape(reason)):
        acceptance.conditions(text.replace(old, new, 1))
