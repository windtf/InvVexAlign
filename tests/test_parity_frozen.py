"""What was reviewed, and what the tool did before this work, stays as it was."""

import json
import re
import subprocess
import sys

import baseline
import contracts
import frozen
import pytest
import suite


def test_the_reviewed_state_is_the_one_in_the_history():
    try:
        frozen.history(frozen.PINS["revisions"]["before"]["id"], "cases")
    except LookupError:
        pytest.fail("the history of the repository is not complete. Fetch it with git fetch --unshallow")
    assert frozen.problems() == []


def test_a_changed_pin_is_noticed(monkeypatch):
    path = next(iter(frozen.PINS["files"]))
    files = {**frozen.PINS["files"], path: "0" * 64, "parity/none.py": "0" * 64}
    monkeypatch.setattr(frozen, "PINS", {**frozen.PINS, "files": files})
    assert frozen.problems() == [f"{path} in the copy is not the reviewed file", "the copy has no parity/none.py"]


def test_a_revision_that_is_not_there_is_a_problem(monkeypatch):
    before = {**frozen.PINS["revisions"]["before"], "id": "0" * 40}
    monkeypatch.setattr(frozen, "PINS", {**frozen.PINS, "revisions": {**frozen.PINS["revisions"], "before": before}})
    assert len(found := frozen.problems()) == 1
    assert found[0].startswith("the history has no revision")


# ------------------------------------------------ the old tool on the 59 comparisons


OLD = json.loads(baseline.RESULTS.read_text())


def test_the_old_tool_has_a_record_for_each_comparison():
    assert OLD["revision"] == frozen.PINS["revisions"]["before"]["id"]
    assert OLD["seconds per query"] == 20
    assert list(OLD["cases"]) == contracts.names()
    for name, row in OLD["cases"].items():
        assert row["contract"] == {"version": contracts.contract(name).version, "sha256": contracts.contract(name).digest}


def test_a_verdict_about_another_contract_is_never_the_outcome():
    proved = [name for name, row in OLD["cases"].items() if row["outcome"] == "EQUIVALENT"]
    assert proved == ["paper_example"]
    for name, row in OLD["cases"].items():
        if name != "paper_example":
            assert row["outcome"] == baseline.UNREPRESENTABLE
            assert row["the old tool says"], "how the old tool turned the exact contract down"
            assert row["diagnosis on another contract"]["contract"]


def test_the_old_tool_still_says_what_is_recorded():
    """The running example and the closest that the old tool comes to one of the others, from the source of that time."""
    found = subprocess.run([sys.executable, baseline.__file__, "--check", "paper_example", "s000-gcc"], capture_output=True, text=True, check=False)
    assert found.returncode == 0, found.stdout + found.stderr
    assert re.search(r"paper_example +EQUIVALENT +all \d+ obligations hold", found.stdout)
    assert re.search(r"s000-gcc +contract_unrepresentable", found.stdout)


def test_only_the_time_and_the_number_of_questions_may_change():
    row = {"outcome": "EQUIVALENT", "reason": "all 88 obligations hold", "seconds": 9.2, "diagnosis": {"seconds": 1.1, "reason": "at +0x3f"}}
    busy = {**row, "reason": "all 91 obligations hold", "seconds": 60.0, "diagnosis": {"seconds": 7.0, "reason": "at +0x3f"}}
    assert baseline.essence(busy) == baseline.essence(row)
    for other in ({"outcome": "UNKNOWN"}, {"reason": "all but 3 obligations hold"}, {"diagnosis": {"reason": "at +0x40"}}):
        assert baseline.essence({**row, **other}) != baseline.essence(row)


LATE = {"outcome": "UNKNOWN", "reason": "no answer for frame-e4-L (time limit of 20000 ms): along e4, L changes no public byte outside the buffer"}


@pytest.mark.parametrize(
    ("said", "runs", "right"),
    [
        (["as before"], 1, True),
        (["late", "as before"], 2, True),
        (["late", "late", "as before"], 3, True),
        (["late", "late", "late", "as before"], 3, False),  # It is never run a fourth time.
        (["unknown", "as before"], 1, False),  # The solver said unknown, and there was time left.
        (["refuted", "as before"], 1, False),
        (["late", "refuted", "as before"], 2, False),
    ],
)
def test_only_a_question_without_time_is_asked_again(monkeypatch, capsys, said, runs, right):
    saved = OLD["cases"]["paper_example"]
    rows = {
        "as before": {**saved, "seconds": 1.0},
        "late": {**saved, **LATE},
        "unknown": {**saved, **LATE, "reason": "no answer for frame-e4-L (solver gave up): along e4, L changes no public byte"},
        "refuted": {**saved, "outcome": "DIFFERENT", "reason": "the results differ"},
    }
    asked = []

    def run(names):
        asked.append(names)
        return {"paper_example": rows[said[len(asked) - 1]]}, {}

    monkeypatch.setattr(baseline, "run", run)
    monkeypatch.setattr(baseline, "old_source", lambda folder: None)
    monkeypatch.setattr(sys, "argv", ["baseline.py", "--check", "paper_example"])
    assert baseline.main() == (0 if right else 1)
    assert asked == [["paper_example"]] * runs
    assert ("other than recorded: paper_example" in capsys.readouterr().out) == (not right)


def test_a_diagnosis_without_time_is_late_as_well():
    saved = OLD["cases"]["s000-gcc"]
    assert saved["outcome"] == baseline.UNREPRESENTABLE
    diagnosis = {**saved["diagnosis on another contract"], "reason": LATE["reason"], "verdict": "UNKNOWN"}
    assert baseline.late({**saved, "diagnosis on another contract": diagnosis}, saved)
    assert not baseline.late({**saved, "seconds": 9.0}, saved)


# --------------------------------------------------------- the project's own 40 cases


def test_a_missing_run_is_not_a_refusal(tmp_path):
    folder = tmp_path / "case"
    with pytest.raises(suite.MissingRun, match="neither a result nor a refusal"):
        suite.outcome(folder)
    folder.mkdir()
    with pytest.raises(suite.MissingRun, match="neither a result nor a refusal"):
        suite.outcome(folder)
    (folder / "refused.json").write_text("{}")
    with pytest.raises(suite.MissingRun, match="gives no reason"):
        suite.outcome(folder)
    (folder / "refused.json").write_text('{"reason": "the binary has another hash"}')
    assert suite.outcome(folder) == {"verdict": "refused"}
    (folder / "result.json").write_text("{}")
    with pytest.raises(suite.MissingRun, match="both a result and a refusal"):
        suite.outcome(folder)


def test_a_run_that_is_missing_or_different_is_a_regression(tmp_path):
    result = {"verdict": "EQUIVALENT", "kind": "", "claims": [{"claim": "termination", "status": "proved"}]}
    for name in ("kept", "lost", "weaker"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "result.json").write_text(json.dumps(result))
    saved = {name: suite.outcome(tmp_path / name) for name in ("kept", "lost", "weaker")}
    assert suite.compare(saved, tmp_path) == []
    (tmp_path / "lost").rename(tmp_path / "elsewhere")
    result["claims"][0]["status"] = "open"
    (tmp_path / "weaker" / "result.json").write_text(json.dumps(result))
    missing, weaker = suite.compare(saved, tmp_path)
    assert missing.startswith("lost is missing: ")
    assert weaker.startswith("weaker was ")


def test_all_forty_outcomes_are_saved():
    saved = json.loads(suite.RECORD.read_text())
    assert len(saved) == 40
    assert set(saved) == {path.stem for path in (suite.ROOT / "cases").glob("*.toml")}
