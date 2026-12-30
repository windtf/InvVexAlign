"""The page about the review says what the runs on the old and the new code showed."""

import re
import subprocess
import sys

import pytest
import review

PAGE = (review.ROOT / "docs" / "review.md").read_text()
PLAN, RECORD = review.plan(), review.record()
SECTIONS = {part.split(":", 1)[0]: part for part in PAGE.split("\n## ")[1:]}


def test_each_finding_has_a_plan_a_record_and_a_section():
    assert list(PLAN) == list(RECORD) == list(SECTIONS)


@pytest.mark.parametrize("name", PLAN)
def test_the_section_says_what_the_record_says(name):
    finding, ends = PLAN[name], RECORD[name]["on the old code"]
    failed = [test for test, end in ends.items() if end != review.PASSED]
    assert RECORD[name]["before"] == finding["before"]
    assert review.complaints(finding, ends, dict.fromkeys(ends, review.PASSED)) == []
    section = " ".join(SECTIONS[name].split())
    assert section.startswith(f"{name}: {finding['title']}")
    assert f"On `{finding['before'][:8]}`, {len(failed)} of {len(ends)} tests fail." in section
    # A later branch can have had the same fault when it was reviewed.
    others = RECORD[name].get("also", {})
    assert list(others) == finding.get("also", [])
    for commit, there in others.items():
        assert review.complaints(finding, there, dict.fromkeys(there, review.PASSED)) == []
        assert f"On `{commit[:8]}`, {sum(end != review.PASSED for end in there.values())} of {len(there)} tests fail" in section
    assert f"make review FINDING={name}" in section
    assert "at" not in finding or f"On `{finding['at'][:8]}` all pass." in section
    for commit in finding["repaired"]:
        assert f"`{commit[:7]}`" in section
    for control in finding["control"]:
        assert control.partition("::")[2] in section


@pytest.mark.parametrize("name", PLAN)
def test_the_commits_are_in_the_history(name):
    finding = PLAN[name]
    for commit in (finding["before"], *finding.get("also", []), *finding["repaired"], *([finding["at"]] if "at" in finding else [])):
        known = subprocess.run(["git", "-C", str(review.ROOT), "merge-base", "--is-ancestor", commit, "HEAD"], check=False)
        assert known.returncode == 0, f"{commit} is not in the history of this branch"


@pytest.mark.parametrize("name", PLAN)
def test_the_tests_of_the_record_are_still_there(name):
    files = {}
    for test in RECORD[name]["on the old code"]:
        path, _, called = test.partition("::")
        if path not in files:
            files[path] = text(path, PLAN[name].get("at"))
        assert re.search(rf"^def {called.partition('[')[0]}\(", files[path], re.MULTILINE), test


def text(path, commit):
    """A file as it is today, or as it was in a commit."""
    if commit is None:
        return (review.ROOT / path).read_text()
    return subprocess.run(["git", "-C", str(review.ROOT), "show", f"{commit}:{path}"], capture_output=True, text=True, check=True).stdout


def test_what_is_no_evidence():
    finding = {"control": ["t.py::genuine"]}
    before = {"t.py::genuine": "passed", "t.py::fault[1]": "failure: accepted", "t.py::other": "passed"}
    after = dict.fromkeys(before, "passed")
    assert review.complaints(finding, before, after) == []
    [only] = review.complaints(finding, dict.fromkeys(before, "passed"), after)
    assert only == "every test passes on the old code, too"
    [only] = review.complaints(finding, before, {**after, "t.py::fault[1]": "failure: accepted"})
    assert only == "t.py::fault[1] does not pass with the repair: failure: accepted"
    [only] = review.complaints(finding, {**before, "t.py::genuine": "error: no module"}, after)
    assert only == "the control t.py::genuine fails on the old code: error: no module"
    [only] = review.complaints({"control": ["t.py::gen"]}, before, after)
    assert only == "the control t.py::gen did not run"
    [only] = review.complaints(finding, before, {**after, "t.py::new": "passed"})
    assert only == "t.py::new ran on one side only"


def test_only_the_end_of_a_test_is_compared_with_the_record():
    saved = {"on the old code": {"t.py::a": "failure: in /tmp/1", "t.py::b": "passed"}}
    assert review.differences({"t.py::a": "failure: in /tmp/2", "t.py::b": "passed"}, saved) == []
    assert review.differences({"t.py::a": "passed", "t.py::b": "passed"}, saved) == ["t.py::a ends in another way than recorded"]
    assert review.differences({"t.py::a": "failure: in /tmp/2"}, saved) == ["t.py::b ends in another way than recorded"]


def test_the_old_commits_get_what_they_need_of_a_newer_python(tmp_path, monkeypatch):
    """Without it their search would stop with a TypeError, and the tests would fail for that and not for the finding."""
    needy, all_of_them = review.NEED_BATCHED, set()
    for finding in review.plan().values():
        all_of_them |= {finding["before"], *finding.get("also", []), finding.get("at", finding["before"])}
    calls = ["git", "-C", str(review.ROOT), "grep", "-q", "-E", r"batched\(.*strict="]
    assert {commit for commit in all_of_them if subprocess.run([*calls, commit, "--", "src"], check=False).returncode == 0} == {*needy}
    monkeypatch.setattr(review.sys, "version_info", (3, 12, 3))
    assert [review.added(commit) for commit in needy] == [{review.ADDED: review.BATCHED}] * 3 and review.added("0" * 64) == {}
    monkeypatch.setattr(review.sys, "version_info", (3, 13, 0))
    assert [review.added(commit) for commit in needy] == [{}] * 3
    (tmp_path / "sitecustomize.py").write_text(review.BATCHED)
    asked = "from itertools import batched; print(list(batched('abc', 2, strict=False)), list(batched('ab', 2, strict=True)))"
    done = subprocess.run([sys.executable, "-c", asked], env={"PYTHONPATH": str(tmp_path)}, capture_output=True, text=True, check=True)
    assert done.stdout.strip() == "[('a', 'b'), ('c',)] [('a', 'b')]"
