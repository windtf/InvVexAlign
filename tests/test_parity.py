"""The imported benchmarks are the 59 of the paper, unchanged and accounted for."""

import copy
import hashlib
import io
import json
import lzma
import pathlib
import tarfile

import importer
import manifest
import pytest
import report

PARITY = pathlib.Path(manifest.__file__).parent
SAVED = json.loads(manifest.MANIFEST.read_text())
CASES = SAVED["cases"]


def test_the_manifest_follows_from_the_files():
    fresh = manifest.manifest()
    assert manifest.problems(fresh) == []
    assert fresh == SAVED


def test_the_gates_ask_for_the_right_comparisons():
    public = {name for name, case in CASES.items() if "B" in case["gates"]}
    required = {name for name, case in CASES.items() if case["required"]}
    assert (len(CASES), len(public), len(required)) == (59, 20, 58)
    assert CASES.keys() - required == {"s351-gcc"}
    # Written out here, so that a change of benchmarks.json alone cannot move the goal.
    gcc = {"s000", "s1112", "s121", "s1221", "s1251", "s1351", "s173", "s2244", "vpv", "vpvpv", "vpvtv", "vtv", "vtvtv"}
    llvm = {"s000", "s121", "s1221", "s1351"}
    assert public == {"paper_example", "strlen", "aplas17"} | {f"{k}-gcc" for k in gcc} | {f"{k}-llvm" for k in llvm}


def test_every_kernel_agrees_with_the_run_that_the_authors_archived():
    runs = [CASES[name][side]["archived run"] for name in importer.pairs() for side in ("left", "right")]
    assert len(runs) == 112
    assert not any("problem" in run for run in runs)
    # Where the authors' source had not yet grown, the code lies where it lay for them.
    assert {run["in the archived layout"]["moved by"] for run in runs} == {"0x0"}
    assert not any("problem" in run["in the archived layout"] for run in runs)


def test_the_provenance_says_how_much_is_known():
    kinds = {name: image["provenance"] for name, image in SAVED["images"].items()}
    assert {name for name, kind in kinds.items() if kind == manifest.RECIPE} == {"paper_example-gcc-O1", "aplas17-gcc-O0", "aplas17-gcc-O1"}
    assert {kind for kind in kinds.values()} == {manifest.RECIPE, manifest.VALIDATED}
    # The compiler in the authors' image today gives other code for one function of one example.
    theirs = {CASES[name][side]["function"]: CASES[name][side]["authors' image"] for name in ("paper_example", "strlen") for side in ("left", "right")}
    assert {function for function, found in theirs.items() if not found["same code"]} == {"bitflip"}
    assert "first difference" in theirs["bitflip"]


def spoil(change):
    data = copy.deepcopy(SAVED)
    change(data["cases"])
    return manifest.problems(data)


@pytest.mark.parametrize(
    "change, problem",
    [
        (lambda c: c.pop("s351-gcc"), "not the 59"),
        (lambda c: c.update({"s999-gcc": c["s000-gcc"]}), "not the 59"),
        (lambda c: c["s000-gcc"]["left"]["archived run"].update(problem="cut"), "s000-gcc: the left side is not the archived listing"),
        (lambda c: c["s000-gcc"]["right"]["reference input"].update(problem="cut"), "s000-gcc: the right side is not the file that"),
        (lambda c: c["s000-gcc"]["left"].pop("archived run"), "s000-gcc: no archived run validates the left side"),
        (lambda c: c["s000-gcc"]["right"]["constants"][0].update({"in the authors' file": "different"}), "s000-gcc: the authors' checker is told"),
        (lambda c: c["s000-gcc"]["archived run"].update(outcome="none recorded"), "s000-gcc: the archived run and the paper disagree"),
        (lambda c: c["s000-gcc"]["right"].update({"on several numbers at once": 0}), "s000-gcc: the paper says vectorized"),
    ],
)
def test_a_record_that_does_not_hold_together_is_a_problem(change, problem):
    found = spoil(change)
    assert any(line.startswith(problem) or problem in line for line in found), found


# ------------------------------------------------------------------- the import


CODE = [(".f:", ".f:"), ("movl $0x0, %eax", "pxor %xmm0, %xmm0"), ("retq", "retq")]
BLANK = ("", "")
#: A run in the layout of the authors' tool. Its columns are as wide as the longest row.
LOG = "\n".join(
    [
        "VERSION: abc",
        *(f"{left:19}{right:18}" for left, right in [("Target", "Rewrite"), BLANK, *CODE, BLANK]),
        "[benchmark] STARTTIME=Mon Dec 28 12:54:01 2026",
        "COLLECTING DATA...",
        " ===== PROOF COMPLETE =====",
        "STATE (0, 0)",
        "    to (1, 2) via target: 0  1  rewrite: 0  2",
        "STATE (1, 2)",
        "    to (1, 2) via target: 1  1  rewrite: 2",
        "Equivalent: yes",
    ]
)


def test_a_log_is_read_for_its_listing_and_its_ending():
    found = importer.read_log(LOG.splitlines())
    assert found["left"] == [".f:", "movl $0x0, %eax", "retq"]
    # The date of the run reaches into the column of the second program, and is not a part of it.
    assert found["right"] == [".f:", "pxor %xmm0, %xmm0", "retq"]
    assert found["started"] == "Mon Dec 28 12:54:01 2026"
    assert (found["outcome"], found["automaton"]) == ("Equivalent: yes", {"nodes": 2, "edges": 2})


def artifact(folder, members, monkeypatch, pinned=True):
    """An archive of runs in the authors' layout, and the importer told to expect exactly this one."""
    folder.mkdir()
    with tarfile.open(folder / importer.TRACES, "w:xz") as runs:
        for name, text in members:
            entry = tarfile.TarInfo(name)
            entry.size = len(text)
            runs.addfile(entry, io.BytesIO(text))
    if pinned:
        digest = hashlib.sha256((folder / importer.TRACES).read_bytes()).hexdigest()
        monkeypatch.setattr(importer, "TRACES_SHA256", digest)
    return folder


def test_an_archive_with_other_bytes_is_not_opened(tmp_path, monkeypatch):
    place = artifact(tmp_path / "artifact", [("pldi19-traces/s000_baseline_gcc", LOG.encode())], monkeypatch, pinned=False)
    with pytest.raises(SystemExit, match=f"expected {importer.TRACES_SHA256}"):
        importer.archive(place, tmp_path)


@pytest.mark.parametrize("member", ["pldi19-traces/../s000_baseline_gcc", "pldi19-traces/s999_baseline_gcc", "/tmp/s000_baseline_gcc"])
def test_an_unexpected_member_stops_the_import(tmp_path, monkeypatch, member):
    place = artifact(tmp_path / "artifact", [(member, LOG.encode())], monkeypatch)
    with pytest.raises(SystemExit, match="unexpected member"):
        importer.archive(place, tmp_path)


def test_a_run_that_is_exchanged_or_missing_stops_the_import(tmp_path, monkeypatch):
    place = artifact(tmp_path / "artifact", [("pldi19-traces/s000_baseline_gcc", LOG.encode())], monkeypatch)
    with pytest.raises(SystemExit, match="is not the run that was imported before"):
        importer.archive(place, tmp_path)
    monkeypatch.setattr(importer, "INDEX", tmp_path / "none.json")
    (tmp_path / "again").mkdir()
    with pytest.raises(SystemExit, match="the archive has no run of s000-llvm, "):
        importer.archive(place, tmp_path / "again")


def test_the_tests_of_the_examples_are_there():
    index = json.loads((PARITY / "tests" / "index.json").read_text())
    for name in importer.TESTS:
        contents = lzma.decompress((PARITY / "tests" / f"{name}.jsonl.xz").read_bytes())
        assert hashlib.sha256(contents).hexdigest() == index[name]["sha256"]
        found = importer.load_tests(name)
        assert len(found) == index[name]["tests"] > 0
        assert any(test["memory"] for test in found)


# ------------------------------------------------------------------- the report


def test_the_report_is_up_to_date():
    assert report.stale() == []
