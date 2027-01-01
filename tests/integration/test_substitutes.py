"""Check that saved evidence answers the requested question about the current programs."""

import json
import re
import shutil

import pytest
from building import PLDI19, altered
from evidence import reseal

from invexalign.cli import main
from invexalign.model.case import from_mapping, load
from invexalign.proof import bundle
from invexalign.proof.outcome import EQUIVALENT
from invexalign.proof.recheck import recheck
from invexalign.run import run

ASKED, CHANGED = "sum1d-gcc", "s000-gcc"
WRONG = f"{CHANGED}-wrong-lane"


# --------------------------------------------------- right about something else


def another_program(case):
    """The function on the left is compared with itself."""
    case["right"] = case["left"]


def another_contract(case):
    """Fewer inputs. The case names one that has to stay, and the tool says so unless this goes, too."""
    case["contract"]["assume"] = {"count is at most 3": "(bvule Rdi #x0000000000000003)"}
    del case["contract"]["must_admit"]["a count of 15"]


def without_the_result(case):
    del case["contract"]["returns"]


OTHERS = {
    "another program": (another_program, "the binary on the right"),
    "another contract": (another_contract, "assume in the contract"),
    "one output less": (without_the_result, "returns in the contract"),
}


@pytest.fixture(scope="module")
def others(tmp_path_factory, bitwuzla):
    found = {}
    for name, (change, _) in OTHERS.items():
        data = load(PLDI19 / f"{ASKED}.toml").source
        change(data)
        case = from_mapping(data, PLDI19)
        outcome = run(case, bitwuzla, timeout_ms=60_000, jobs=3)
        assert outcome.verdict == EQUIVALENT, outcome.reason
        found[name] = tmp_path_factory.mktemp("other")
        bundle.write(outcome, case, found[name])
    return found


@pytest.mark.parametrize("name", OTHERS)
def test_the_files_alone_are_right_about_their_own_question(others, capsys, name):
    assert main(["recheck", str(others[name]), "--regenerate"]) == 0
    assert capsys.readouterr().out.startswith("ACCEPTED: EQUIVALENT")


@pytest.mark.parametrize("name", OTHERS)
def test_the_case_that_somebody_asked_about_tells_them_apart(others, capsys, name):
    words = f"the bundle answers another question than the case {ASKED}. What differs: "
    assert main(["recheck", str(others[name]), "--case", str(PLDI19 / f"{ASKED}.toml")]) == 1
    (line,) = [line for line in capsys.readouterr().out.splitlines() if words in line]
    assert OTHERS[name][1] in line


RELABELLED = {
    "another program": "functions/right.bin is not the binary that case.json names",
    "another contract": "the obligation entry-admits-1 is missing",
    "one output less": r"the obligation output-\S+ is missing",
}


def described_anew(folder):
    """Let the result describe the case and the functions that are in the folder now, in the words of the tool."""
    found, path = bundle.read(folder), folder / "result.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | bundle.subject(found.case, found.problem)))


def relabel(evidence, folder):
    shutil.copytree(evidence, folder)
    case = load(PLDI19 / f"{ASKED}.toml")
    (folder / "case.json").write_text(json.dumps(case.source))
    manifest = json.loads((folder / "manifest.json").read_text())
    manifest["binaries"] = {"left": case.left.sha256, "right": case.right.sha256}
    (folder / "manifest.json").write_text(json.dumps(manifest))
    described_anew(folder)
    reseal(folder)


@pytest.mark.parametrize("name", OTHERS)
def test_a_new_label_does_not_help(others, tmp_path, name, bitwuzla):
    folder = tmp_path / "bundle"
    relabel(others[name], folder)
    report = recheck(folder, bitwuzla, case=load(PLDI19 / f"{ASKED}.toml"))
    assert not report.accepted and any(re.fullmatch(RELABELLED[name], problem) for problem in report.problems), report.problems


def test_the_right_program_next_to_a_proof_about_another_is_read_again(others, tmp_path, capsys):
    folder = tmp_path / "bundle"
    relabel(others["another program"], folder)
    path = PLDI19 / f"{ASKED}.toml"
    shutil.copyfile(load(path).right.binary, folder / "functions" / "right.bin")
    reseal(folder)
    command = ["recheck", str(folder), "--case", str(path)]
    assert main(command) == 0
    assert main([*command, "--regenerate"]) == 1
    assert "lifting the right binary again gives different block semantics" in capsys.readouterr().out


@pytest.fixture(scope="module")
def before(bitwuzla, tmp_path_factory):
    """A proof for two programs, from before somebody changed the one on the right."""
    case = load(PLDI19 / f"{CHANGED}.toml")
    outcome = run(case, bitwuzla, jobs=3)
    assert outcome.verdict == EQUIVALENT, outcome.reason
    folder = tmp_path_factory.mktemp("before") / "bundle"
    bundle.write(outcome, case, folder)
    return folder


def with_the_new_program(before, target):
    """The same proof under the name of the new comparison, with the new program and its digests."""
    shutil.copytree(before, target)
    new = load(PLDI19 / f"{WRONG}.toml")
    shutil.copyfile(new.right.binary, target / "functions" / "right.bin")
    (target / "case.json").write_text(json.dumps(new.source))
    described_anew(target)
    manifest = json.loads((target / "manifest.json").read_text())
    manifest |= {"case": new.name, "binaries": {side: getattr(new, side).sha256 for side in ("left", "right")}}
    manifest["files"] |= {name: bundle.digest(target / name) for name in ("functions/right.bin", "case.json", "result.json")}
    (target / "manifest.json").write_text(json.dumps(manifest))
    return target


def test_an_old_proof_does_not_hold_for_a_changed_program(before, bitwuzla, tmp_path, capsys):
    """The change makes the two functions different. The case fits, the digests fit, and all the questions belong to the saved semantics."""
    folder, asked = with_the_new_program(before, tmp_path / "bundle"), ["--case", str(PLDI19 / f"{WRONG}.toml")]
    assert main(["recheck", str(folder), *asked]) == 0  # Nothing in the files is wrong, so this shows why a second check is needed.
    assert capsys.readouterr().out.startswith("ACCEPTED: EQUIVALENT")
    assert main(["recheck", str(folder), *asked, "--regenerate"]) == 1
    assert "lifting the right binary again gives different block semantics: another code" in capsys.readouterr().out


def test_an_old_graph_does_not_fit_new_semantics(before, bitwuzla, tmp_path):
    """Somebody lifts the new program as well, and keeps the graph, the facts, the questions and the answers."""
    folder = with_the_new_program(before, tmp_path / "bundle")
    outcome = run(load(PLDI19 / f"{WRONG}.toml"), bitwuzla, jobs=3)
    fresh = outcome.problem.parties[1].function.to_json()
    changed = altered(folder, tmp_path / "changed", ("functions/right.json", lambda saved: (saved.clear(), saved.update(json.loads(json.dumps(fresh))))))
    report = recheck(changed, bitwuzla)
    assert not report.accepted and "the graph checks in the index are not the ones that this graph passes" in report.problems, report.problems
    assert any(re.fullmatch(r"e\d+: \S+ does not lead to \S+ in the right function", problem) for problem in report.problems)


def test_an_old_result_does_not_go_with_a_new_program(before, tmp_path, capsys):
    """Only the file with the program changes, and somebody seals the folder again."""
    folder = tmp_path / "bundle"
    shutil.copytree(before, folder)
    shutil.copyfile(load(PLDI19 / f"{WRONG}.toml").right.binary, folder / "functions" / "right.bin")
    manifest = json.loads((folder / "manifest.json").read_text())
    manifest["files"]["functions/right.bin"] = bundle.digest(folder / "functions" / "right.bin")
    (folder / "manifest.json").write_text(json.dumps(manifest))
    assert main(["recheck", str(folder)]) == 1
    assert "functions/right.bin is not the binary that case.json names" in capsys.readouterr().out
