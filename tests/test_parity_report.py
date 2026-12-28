"""The report says what the records say, and tells a run that is missing from one that failed."""

import json
import re

import checker
import contracts
import pytest
import report

REAL = checker.ledger()


@pytest.fixture
def ledger(monkeypatch):
    """Lets a test decide what the ledger of the authors' checker holds."""

    def use(rows):
        monkeypatch.setattr(checker, "ledger", lambda: {"schema": 1, "summary": checker.summary(rows), "attempts": rows})
        return report.data()

    return use


def main_run(name, **facts):
    """The real run of the running example, passed off as one of another case."""
    row = next(r for r in REAL["attempts"] if r["case"] == "paper_example" and r["series"] == "main")
    fresh = {**row, "case": name, "attempt": f"20270101T000000Z-{name}-main", "inputs": checker.digests(name), **facts}
    return {key: value for key, value in fresh.items() if value is not None}


def test_every_comparison_has_one_row_with_the_same_facts_on_the_page():
    found = report.data()
    page = report.page(found)
    assert [row["id"] for row in found["rows"]] == contracts.names()
    for row in found["rows"]:
        (line,) = re.findall(rf"^\| {re.escape(row['id'])}(?: \\\*)? \|.*$", page, re.MULTILINE)
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        assert cells[1] == row["paper"]
        assert cells[2].startswith("proved") == (row["reference"].get("answer") == "equivalent")
        assert (cells[2] == "not run yet") == (row["reference"]["state"] == "not_run")
        assert (cells[3] == "proved") == (row["before"]["outcome"] == "EQUIVALENT")


def test_nothing_attempted_is_not_the_same_as_nothing_proved(ledger):
    found = ledger([])
    assert found["reference"] == {"attempted": 0, "proved": [], "pending": contracts.names()}
    assert "0 of 59 attempted, 0 proved, 59 pending" in report.page(found)
    failed = ledger([main_run("s000-gcc", state="timed_out", answer=None)])
    assert failed["reference"] == {"attempted": 1, "proved": [], "pending": [name for name in contracts.names() if name != "s000-gcc"]}
    assert "1 of 59 attempted, 0 proved, 58 pending" in report.page(failed)
    assert "| s000-gcc \\* | proved | no answer in time, 9 s |" in report.page(failed)


@pytest.mark.parametrize("facts", [{"state": "invalid_evidence"}, {"state": "blocked_before_start"}, {"series": "larger"}, {"state": "interrupted"}])
def test_a_run_that_does_not_count_leaves_the_cell_pending_and_stays_visible(ledger, facts):
    row = main_run("s000-gcc", **facts)
    found = ledger([row])
    assert "s000-gcc" in found["reference"]["pending"]
    (cell,) = [entry for entry in found["rows"] if entry["id"] == "s000-gcc"]
    assert cell["reference"] == report.NOT_RUN
    assert cell["reference attempts"] == [row["attempt"]]
    assert f"`{row['attempt']}`" in report.page(found)


def test_the_present_tool_has_not_been_run_and_the_page_says_so():
    found = report.data()
    assert found["now"] == {"attempted": 0, "proved": 0, "pending": 59}
    assert "**InvVexAlign now:** 0 of 59 attempted, 59 pending." in report.page(found)
    assert all(row["now"] == report.NOT_RUN and row["now attempts"] == [] for row in found["rows"])


def test_an_answer_to_another_question_is_never_shown_as_the_answer():
    for row in report.data()["rows"]:
        if row["before"]["outcome"] != "EQUIVALENT":
            assert row["before"]["outcome"] == "contract_unrepresentable"
            assert report._before(row).startswith("cannot state it: ")


def test_a_stale_file_is_noticed(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "texts", lambda: {report.PAGE: report.PAGE.read_text(), report.DATA: json.dumps({"schema": 2})})
    assert report.stale() == ["parity/report.json"]
