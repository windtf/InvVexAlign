"""Evidence about one question that somebody passes off as evidence about another (N11).

Nothing here is a clumsy forgery. The tool made each piece itself, the solver gave the answers, and
every digest fits. A check of the files alone accepts it, and it is right: they do answer the question
that is written in them. Only something from outside can tell that it is the wrong one, either the case
that somebody asked about, or the programs that the case names. The judge uses both.
"""

import json
import re
import shutil

import candidate
import judge
import pytest
import series
from building import altered
from test_parity_cases import toml, written
from test_parity_forged import Forger

import cases
from invexalign import bundle
from invexalign.case import load
from invexalign.cli import main
from invexalign.recheck import recheck
from invexalign.run import run
from invexalign.verify import EQUIVALENT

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


#: What the evidence is about, how the checker says that this is another question, and which part of the case the judge names.
OTHERS = {
    "another program": (another_program, "the binary on the right", "right / sha256"),
    "another contract": (another_contract, "assume in the contract", "contract / assume"),
    "one output less": (without_the_result, "returns in the contract", "contract / returns"),
}


@pytest.fixture(scope="module")
def genuine(tmp_path_factory):
    """A run of the real comparison, which counts."""
    work = tmp_path_factory.mktemp("candidate")
    return candidate.attempt(ASKED, "standard", candidate.chosen(series.TRIAL), candidate.Places(work=work), lambda _: None)


@pytest.fixture(scope="module")
def others(tmp_path_factory):
    """The evidence for each of the other questions, as the tool leaves it behind."""
    found = {}
    for name, (change, _, _) in OTHERS.items():
        case, folder = written(ASKED), tmp_path_factory.mktemp("other")
        change(case)
        (folder / "case.toml").write_text(toml(case))
        assert main(["verify", str(folder / "case.toml"), "--out", str(folder / "bundle"), "--timeout", "60", "--jobs", "3"]) == 0
        found[name] = folder / "bundle"
    return found


@pytest.mark.parametrize("name", OTHERS)
def test_the_files_alone_are_right_about_their_own_question(others, capsys, name):
    assert main(["recheck", str(others[name]), "--regenerate"]) == 0
    assert capsys.readouterr().out.startswith("ACCEPTED: EQUIVALENT")


@pytest.mark.parametrize("name", OTHERS)
def test_the_case_that_somebody_asked_about_tells_them_apart(others, capsys, name):
    words = f"the bundle answers another question than the case {ASKED}. What differs: "
    assert main(["recheck", str(others[name]), "--case", str(cases.CASES / f"{ASKED}.toml")]) == 1
    (line,) = [line for line in capsys.readouterr().out.splitlines() if words in line]
    assert OTHERS[name][1] in line


def passed_off(genuine, evidence, target):
    """The attempt at the real comparison, with other evidence in its place. All digests, numbers and logs fit it."""
    shutil.copytree(genuine, target / "attempts" / genuine.name)
    forger = Forger(target / "attempts" / genuine.name)
    shutil.rmtree(forger.bundle)
    shutil.copytree(evidence, forger.bundle)
    return forger


def judged(forger):
    """What the judge says about a forged attempt, and whether the comparison counts as settled."""
    work, frozen = forger.folder.parents[1], candidate.chosen(series.TRIAL)
    answer = candidate.judged(forger.folder, frozen, candidate.Places(work=work))
    assert candidate.decision(ASKED, frozen, [(forger.folder.name, "standard", answer)])["counts"] == (
        forger.folder.name if judge.counts(answer, frozen["comparisons"][ASKED]) else None
    )
    return answer


def test_the_real_evidence_counts_when_it_goes_the_same_way(genuine, tmp_path):
    forger = passed_off(genuine, genuine / "bundle", tmp_path)
    forger.fit()
    answer = judged(forger)
    assert (answer["state"], answer["verdict"]) == (judge.FINISHED, EQUIVALENT), answer
    assert judge.counts(answer, candidate.chosen(series.TRIAL)["comparisons"][ASKED])


@pytest.mark.parametrize("name", OTHERS)
def test_the_judge_does_not_take_it_for_the_comparison(genuine, others, tmp_path, name):
    forger = passed_off(genuine, others[name], tmp_path)
    forger.fit()
    answer = judged(forger)
    assert answer["state"] == judge.INVALID and "verdict" not in answer
    assert answer["reason"].startswith("the evidence is about another case, or about one with other settings: ") and OTHERS[name][2] in answer["reason"]


#: With the right case in it, the evidence says that it is about the comparison. Then the proof does not fit what it says.
RELABELLED = {
    "another program": "functions/right.bin is not the binary that case.json names",
    "another contract": "the obligation entry-admits-1 is missing",
    "one output less": r"the obligation output-\S+ is missing",
}


def described_anew(folder):
    """Let the result describe the case and the functions that are in the folder now, in the words of the tool."""
    found, path = bundle.read(folder), folder / "result.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | bundle.subject(found.case, found.problem)))


def relabel(genuine, forger):
    """Put the case of the real comparison into the evidence, and everything that follows from it."""
    shutil.copyfile(genuine / "bundle" / "case.json", forger.bundle / "case.json")
    real = json.loads((genuine / "bundle" / "manifest.json").read_text())
    forger.edit("bundle/manifest.json", lambda manifest: manifest.update(case=real["case"], binaries=real["binaries"]))
    described_anew(forger.bundle)


@pytest.mark.parametrize("name", OTHERS)
def test_a_new_label_does_not_help(genuine, others, tmp_path, name):
    forger = passed_off(genuine, others[name], tmp_path)
    relabel(genuine, forger)
    forger.fit()
    answer = judged(forger)
    assert answer["state"] == judge.INVALID and re.fullmatch(f"the check without packages says: {RELABELLED[name]}", answer["reason"]), answer


def test_the_right_program_next_to_a_proof_about_another_is_read_again(genuine, others, tmp_path):
    """Now the files agree with each other and with the case. But the saved semantics are those of the other program."""
    forger = passed_off(genuine, others["another program"], tmp_path)
    relabel(genuine, forger)
    shutil.copyfile(genuine / "bundle" / "functions" / "right.bin", forger.bundle / "functions" / "right.bin")
    forger.fit()
    assert main(["recheck", str(forger.bundle), "--case", str(cases.CASES / f"{ASKED}.toml")]) == 0
    answer = judged(forger)
    assert answer["state"] == judge.INVALID, answer
    assert answer["reason"].startswith("the check from the programs says: lifting the right binary again gives different block semantics: "), answer


# --------------------------------------------------------- right about the past


@pytest.fixture(scope="module")
def before(bitwuzla, tmp_path_factory):
    """A proof for two programs, from before somebody changed the one on the right."""
    case = load(cases.CASES / f"{CHANGED}.toml")
    outcome = run(case, bitwuzla, jobs=3)
    assert outcome.verdict == EQUIVALENT, outcome.reason
    folder = tmp_path_factory.mktemp("before") / "bundle"
    bundle.write(outcome, case, folder)
    return folder


def with_the_new_program(before, target):
    """The same proof under the name of the new comparison, with the new program and its digests."""
    shutil.copytree(before, target)
    new = load(cases.CASES / f"{WRONG}.toml")
    shutil.copyfile(new.right.binary, target / "functions" / "right.bin")
    (target / "case.json").write_text(json.dumps(written(WRONG)))
    described_anew(target)
    manifest = json.loads((target / "manifest.json").read_text())
    manifest |= {"case": new.name, "binaries": {side: getattr(new, side).sha256 for side in ("left", "right")}}
    manifest["files"] |= {name: bundle.digest(target / name) for name in ("functions/right.bin", "case.json", "result.json")}
    (target / "manifest.json").write_text(json.dumps(manifest))
    return target


def test_an_old_proof_does_not_hold_for_a_changed_program(before, bitwuzla, tmp_path, capsys):
    """The change makes the two functions different. The case fits, the digests fit, and all the questions belong to the saved semantics."""
    folder, asked = with_the_new_program(before, tmp_path / "bundle"), ["--case", str(cases.CASES / f"{WRONG}.toml")]
    assert main(["recheck", str(folder), *asked]) == 0  # Nothing in the files is wrong, so this shows why a second check is needed.
    assert capsys.readouterr().out.startswith("ACCEPTED: EQUIVALENT")
    assert main(["recheck", str(folder), *asked, "--regenerate"]) == 1
    assert "lifting the right binary again gives different block semantics: another code" in capsys.readouterr().out


def test_an_old_graph_does_not_fit_new_semantics(before, bitwuzla, tmp_path):
    """Somebody lifts the new program as well, and keeps the graph, the facts, the questions and the answers."""
    folder = with_the_new_program(before, tmp_path / "bundle")
    outcome = run(load(cases.CASES / f"{WRONG}.toml"), bitwuzla, jobs=3)
    fresh = outcome.problem.parties[1].function.to_json()
    changed = altered(folder, tmp_path / "changed", ("functions/right.json", lambda saved: (saved.clear(), saved.update(json.loads(json.dumps(fresh))))))
    report = recheck(changed, bitwuzla)
    assert not report.accepted and "the graph checks in the index are not the ones that this graph passes" in report.problems, report.problems
    assert any(re.fullmatch(r"e\d+: \S+ does not lead to \S+ in the right function", problem) for problem in report.problems)


def test_an_old_result_does_not_go_with_a_new_program(before, tmp_path, capsys):
    """Only the file with the program changes, and somebody seals the folder again."""
    folder = tmp_path / "bundle"
    shutil.copytree(before, folder)
    shutil.copyfile(load(cases.CASES / f"{WRONG}.toml").right.binary, folder / "functions" / "right.bin")
    manifest = json.loads((folder / "manifest.json").read_text())
    manifest["files"]["functions/right.bin"] = bundle.digest(folder / "functions" / "right.bin")
    (folder / "manifest.json").write_text(json.dumps(manifest))
    assert main(["recheck", str(folder)]) == 1
    assert "functions/right.bin is not the binary that case.json names" in capsys.readouterr().out
