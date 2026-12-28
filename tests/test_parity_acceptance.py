"""Every condition of the contract is in the matrix, and only a test that ran and passed counts for one."""

import re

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
