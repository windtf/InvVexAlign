"""B and C of the third review, for a series whose packed files are on another branch: the 64 runs of ``m4``.

Two things are new there. Some proofs have an open claim: the functions are equal, and nobody could prove that every access stays in
the memory of the contract. An edited record must not close such a claim. And no checkout has the packed files. So a record can speak
of a run whose evidence nobody here has seen, and a check can find the evidence of one comparison and not of the next one.

The clones and the repository that is GitHub to them are those of ``test_r12_elsewhere.py``.
"""

import json
import os
import pathlib
import subprocess
import sys

import disposable
import pytest
from disposable import LEDGERS
from records import digest
from test_r12 import commands
from test_r12_elsewhere import BRANCH, COMMIT, DIFFERENCE, FIXED, HALF, SERIES, asked, checkout, fresh, git, github, line_of, nowhere, run_of  # noqa: F401

pytest_plugins = ["telling"]


def decided(made, comparison):
    """What ``candidate.standing`` says about one comparison: the run that counts, and the row of its only run."""
    code = f"found = candidate.standing({SERIES!r}, only=[{comparison!r}]); print(json.dumps([found['decisions'][{comparison!r}], found['attempts']]))"
    done = made.do(sys.executable, "-c", f"import sys; sys.path.insert(0, 'parity'); import candidate, json; {code}")
    assert done.status == 0, done
    decision, [row] = json.loads(done.lines[-1])
    return done, decision["counts"], row


def reported(made, one):
    """The line about a run in both files of the report. The old files are gone before, so that nothing old can pass for the result."""
    page, data = made.root / "docs" / "parity.md", made.root / "parity" / "report.json"
    page.unlink()
    data.unlink()
    done = made.do(sys.executable, "parity/report.py")
    [text] = [line for line in page.read_text().splitlines() if line.startswith(f"| `{one}` |")]
    return done, text, line_of(made, one)


def record_of(made):
    [path] = (made.root / "parity" / "validated").glob(f"{SERIES}-*.json")
    return path


#: What anybody reads about a run, wherever it comes from.
WORTH = ("state", "verdict", "claims", "open", "obligations")


def test_b2_no_record_closes_an_open_claim(tell, fresh, github):  # noqa: F811
    """The record says that the accesses are safe, too. The packed file has six open questions about that."""
    made = fresh(github)
    one = run_of(made, HALF)
    checked = asked(made, HALF, "--record")
    path = record_of(made)
    original = path.read_bytes()
    made.commit("What a check has found")
    usual, usually = decided(made, HALF), reported(made, one)
    data = json.loads(original)
    answer = data["attempts"][one]["answer"]
    was = {name: answer[name] for name in ("claims", "open")}
    answer.update(claims=sorted([*answer["claims"], "safety"]), open={})
    path.write_text(json.dumps(data, indent=1) + "\n")
    changed = digest(path)
    made.commit("Somebody edited a saved answer")
    seen, seeing = decided(made, HALF), reported(made, one)
    path.write_bytes(original)
    made.commit("The original answer")
    restored, restoring = decided(made, HALF), reported(made, one)
    tell(
        row="B2",
        changed={"file": path.name, "about": one, "was": was, "is": {name: answer[name] for name in was}, "digests": [disposable.sha256(original), changed]},
        fixed=f"{FIXED}, the packed file, the ledger, the inventory",
        control="the same with the original record, before and after",
        **commands(checked, seen[0], seeing[0]),
        expected="the run counts with what it shows: equivalence and termination, and six open questions about safety",
        reached={
            "the decision": [{name: row.get(name) for name in WORTH} for _, _, row in (usual, seen, restored)],
            "the report": [{name: row.get(name) for name in WORTH} for _, _, row in (usually, seeing, restoring)],
        },
    )
    assert checked.status == 0 and list(was["open"]) == ["safety"] and "safety" not in was["claims"], checked.said
    assert usual[1] == restored[1] == one and {name: usual[2][name] for name in was} == was
    for (_, before, row), (_, after, now) in ((usual, seen), (usually, seeing)):
        assert before == after and {name: now.get(name) for name in WORTH} == {name: row.get(name) for name in WORTH}, "it repeats the changed record"
    assert (restored[1:], restoring[1:]) == (usual[1:], usually[1:])
    assert any(one in line and "safety" in line for line in seeing[0].lines) and one not in usually[0].said, seeing[0].said


def test_b5_a_record_is_no_substitute_for_evidence_that_nobody_can_get(tell, fresh, github, nowhere):  # noqa: F811
    """The record is genuine, and right. But where the packed file cannot be had, nobody can see that."""
    made = fresh(github)
    one = run_of(made, DIFFERENCE)
    checked = asked(made, DIFFERENCE, "--record")
    path = record_of(made)
    usual = decided(made, DIFFERENCE)
    elsewhere = fresh(nowhere)
    (elsewhere.root / "parity" / "validated" / path.name).write_bytes(path.read_bytes())
    elsewhere.commit("What a check somewhere else has found")
    seen, seeing = decided(elsewhere, DIFFERENCE), reported(elsewhere, one)
    tell(row="B5", changed=f"the packed files cannot be had, because {BRANCH} is not there", fixed=f"{FIXED}, and the genuine record of a check")
    tell(control="the same record where the branch is there", **commands(checked, usual[0], seen[0], seeing[0]), expected="no credit, and the reason")
    tell(reached={"the state of the run": [usual[2]["state"], seen[2]["state"], seeing[2]["state"]]}, selected=[usual[1], seen[1]])
    assert checked.status == 0 and (usual[1], usual[2]["state"]) == (one, "finished"), checked.said
    assert seen[1] is None and seen[2]["state"] == seeing[2]["state"] == "unavailable" and not seen[2].get("verdict"), seen[2]


@pytest.fixture
def lacking(github, tmp_path):  # noqa: F811
    """GitHub as it would be if the branch had never got one of the packed files. The commit has another name then, and the inventory knows it."""

    def without(made, one):
        origin, index = tmp_path / "lacking", tmp_path / "index"
        git(github, "clone", "--quiet", "--bare", "--shared", str(github), str(origin))
        around = {**os.environ, "GIT_INDEX_FILE": str(index), **disposable.AUTHOR}
        git(origin, "read-tree", COMMIT, env=around)
        git(origin, "update-index", "--index-info", input=f"0 {'0' * 64}\t{one}.tar.xz\n", env=around)
        commit = git(origin, "commit-tree", git(origin, "write-tree", env=around).strip(), "-m", "One file is missing", env=around).strip()
        git(origin, "update-ref", f"refs/heads/{BRANCH}", commit)
        made.git("remote", "set-url", "origin", pathlib.Path(origin).as_uri())
        listed, pins = made.read(f"parity/published/{SERIES}.json"), made.read("parity/frozen.json")
        listed["packs"]["commit"] = commit
        made.write(f"parity/published/{SERIES}.json", listed)
        pins["published"][SERIES] = digest(made.root / "parity" / "published" / f"{SERIES}.json")
        made.write("parity/frozen.json", pins)
        assert subprocess.run(["git", "cat-file", "-e", f"{commit}:{one}.tar.xz"], cwd=origin, capture_output=True, check=False).returncode

    return without


def test_c5_a_check_names_the_comparison_whose_file_the_branch_lacks(tell, fresh, github, lacking):  # noqa: F811
    """Two comparisons are asked for. The evidence of one is there, and that does not cover the other one."""
    made = fresh(github)
    here, gone = run_of(made, "sum1d-llvm"), run_of(made, HALF)
    whole = made.spied("check", "sum1d-llvm", HALF, "--series", SERIES)
    lacking(made, gone)
    done = made.spied("check", "sum1d-llvm", HALF, "--series", SERIES, "--record")
    alone = made.spied("check", "sum1d-llvm", "--series", SERIES)
    said = json.loads(record_of(made).read_text())
    tell(row="C5", changed=f"the branch has 63 of the 64 packed files, and not {gone}.tar.xz", fixed=f"{FIXED}, and the packed file of {here}")
    tell(control="both files are there: exit status 0", **commands(whole, done, alone), started=[whole.started, done.started])
    tell(expected="exit status 1 with the name of the comparison and of its run, and the other one is checked")
    tell(reached={"without an outcome": said.get("without an outcome"), "checked": said["checked"], "unavailable": said["unavailable"]})
    assert whole.status == 0 and len(whole.started) == 4, whole.said
    assert done.status == 1 and len(done.started) == 2 and said["checked"] == [here] and said["unavailable"] == [gone], done.said
    assert any(HALF in line and gone in line for line in done.lines), done.said
    assert alone.status == 0, alone.said


def test_c1_a_check_without_any_evidence_names_all_64_comparisons(tell, fresh, nowhere):  # noqa: F811
    made = fresh(nowhere)
    done = made.candidate("check", "--series", SERIES, "--no-fetch", "--record")
    said = json.loads(record_of(made).read_text())
    rows = {row["comparison"]: row["attempt"] for row in made.rows(SERIES).values()}
    tell(row="C1", changed="none of the 64 packed files is here", fixed=f"{FIXED}, and the ledger with 64 finished runs", control="the check of one comparison")
    tell(**commands(done), expected="exit status 1, and each of the 64 comparisons is named", reached={"checked": said["checked"]})
    assert done.status == 1 and said["checked"] == [] and len(rows) == 64, done.said
    assert {one for one, attempt in rows.items() if any(one in line and attempt in line for line in done.lines)} == set(rows), done.said


def test_the_ledger_is_the_one_that_the_review_names(fresh, nowhere):  # noqa: F811
    """Nothing here works on other files than the published ones."""
    made = fresh(nowhere)
    assert digest(made.root / LEDGERS / f"{SERIES}.json").startswith("67624afb")
