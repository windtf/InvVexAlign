"""B of the third review, for one more saved answer: ``parity/transfer.json``.

It says of each case file that a proof for it is a proof of what the authors claim. That is what the solver said when somebody wrote the
file. A run needs this answer to count, and only ``transfer.py`` itself asked the solver again. So whoever edited it, and then had the
runs checked by the rules with the edited file, gave the credit of the theorem to a proof about fewer inputs.

``narrow`` is a series that was frozen, run, collected and published in a throwaway clone, like the ones of ``test_saved_answers.py``. The
case file of its only comparison leaves out a count of 15, which the authors' claim has. So the proof is right, and it is no proof of the
claim. ``control`` has the proof for the real case file. Nothing from here goes into a score.
"""

import json
import re
import sys

import disposable
import pytest
from disposable import ROOT, clone
from records import digest
from test_r12 import DIFFERENCE, PROOF, answers, commands
from test_saved_answers import CONSUMERS, SERIES, another, everything  # noqa: F401

pytest_plugins = ["telling"]

ANSWERS = "parity/transfer.json"
#: What the case file asks for, and what the one of ``narrow`` asks for instead.
UP_TO_15, UP_TO_14 = "(bvule Rdi #x000000000000000f)", "(bvule Rdi #x000000000000000e)"
#: The case names an input with a count of 15 that its contract must not leave out by accident.
WITNESS = '"a count of 15" = "(= Rdi #x000000000000000f)"\n'
#: What the authors' claim has and such a proof does not.
LOST = "ours asks for this: contract: count is at most 15. Theirs is also about other inputs, as with rdi = 0xf"


def narrow(folder):
    made = clone(ROOT, folder)
    path = made.root / "parity" / "cases" / f"{PROOF}.toml"
    text = path.read_text()
    assert text.count(UP_TO_15) == text.count(WITNESS) == 1
    path.write_text(text.replace(UP_TO_15, UP_TO_14).replace(WITNESS, ""))
    disposable.freeze(made, "narrow", [PROOF])
    ran = made.candidate("run", PROOF)
    assert "finished: EQUIVALENT, checked twice" in ran.said and ran.status == 1, ran
    disposable.publish(made, "narrow")


@pytest.fixture(scope="session")
def origin(tmp_path_factory):
    return lambda series: disposable.shared(tmp_path_factory, series, {**SERIES, "narrow": narrow}[series])


def about_the_new_file(row, case):
    """The answer about the real case file, with the digest of the new one."""
    return {**row, "case": case}


def made_up(row, case):
    """A yes with nothing behind it."""
    return {"contract": row["contract"], "case": case, "profile": row["profile"], "holds": True}


def edited(made, series, change):
    """Edit the saved answer about the case file, commit that, and have the runs checked by the rules with the new answer, as anybody would."""
    data, case = made.read(ANSWERS), digest(made.root / "parity" / "cases" / f"{PROOF}.toml")
    was = data["comparisons"][PROOF]
    data["comparisons"][PROOF] = change(was, case)
    first = made.commit("What the consumer has written")
    made.write(ANSWERS, data)
    commit = made.commit("Somebody edited a saved answer")
    assert made.git("diff", "--name-only", first, commit).splitlines() == [ANSWERS]
    checked = made.candidate("check", "--series", series, "--record")
    made.commit("What a check by these rules has found")
    return checked, {"file": ANSWERS, "about": PROOF, "was": {name: was[name] for name in ("case", "holds")}, "is": {"case": case, "holds": True}}


def counted(seen):
    """The comparisons that an audit finds settled."""
    return seen.says.get("settled", "")


@everything(CONSUMERS)
@pytest.mark.parametrize("change", [about_the_new_file, made_up])
def test_b_no_saved_answer_turns_a_smaller_proof_into_the_theorem(tell, another, change, consumer):  # noqa: F811
    made, use = another("narrow"), CONSUMERS[consumer]
    [one] = answers(made, "narrow", PROOF)
    usual = use(made, "narrow", PROOF)
    checked, changed = edited(made, "narrow", change)
    seen = use(made, "narrow", PROOF)
    tell(row="B1", changed=changed, fixed="the frozen series, the case file, the run with its evidence, the ledger, the inventory and the plan")
    tell(reached={"series": "narrow", "comparison": PROOF, "consumer": consumer}, control="the same consumer before the change")
    tell(expected="no credit for this comparison, which stays pending, and a check that names the run and what it does not show")
    tell(selected=[usual.selected, seen.selected], launched=[list(usual.launched), list(seen.launched)], **commands(usual.did, checked, seen.did))
    assert usual.selected is None and usual.pending and "1 of 1" not in counted(usual), usual.did.said
    assert seen.selected is None and seen.pending and "1 of 1" not in counted(seen), f"{one} counts, and it says nothing about a count of 15"
    [line] = [line for line in checked.lines if "asks for all that the authors claim" in line]
    assert checked.status == 1 and one in line and "transfer.json" in line and LOST in line, checked.said


@everything(CONSUMERS)
def test_b_the_solver_says_yes_again_for_the_real_case_file(tell, another, consumer):  # noqa: F811
    """The control. The same edit takes away everything but the yes, and here the yes is right."""
    made, use = another("control"), CONSUMERS[consumer]
    one = answers(made, "control", PROOF)[-1]
    usual = use(made, "control", PROOF)
    checked, changed = edited(made, "control", made_up)
    seen = use(made, "control", PROOF)
    tell(row="B5", changed=changed, fixed="everything else", control="the same consumer before the change", expected="the same run counts")
    tell(reached={"series": "control", "comparison": PROOF, "consumer": consumer}, **commands(usual.did, checked, seen.did))
    tell(selected=[usual.selected, seen.selected], launched=[list(usual.launched), list(seen.launched)])
    assert checked.status == 0, checked.said
    if consumer == "the audit":
        assert counted(usual) == counted(seen) and "2 of 2" in counted(seen), seen.did.said
    else:
        assert (usual.selected, usual.pending, usual.launched) == (seen.selected, seen.pending, seen.launched) == (one, False, ()), seen.did.said


#: Asks for every decision about a series, and lists the files that this process opened for it.
WATCHED = """
import json, os, pathlib, sys
here, seen = pathlib.Path.cwd(), set()
sys.addaudithook(lambda event, about: seen.add(os.fspath(about[0])) if event == "open" and isinstance(about[0], (str, os.PathLike)) else None)
sys.path.insert(0, "parity")
import candidate
counted = {name: row["counts"] for name, row in candidate.standing(sys.argv[1])["decisions"].items() if row["counts"]}
paths = {pathlib.Path(os.path.abspath(path)) for path in set(seen)}
print(json.dumps([counted, sorted(path.relative_to(here).as_posix() for path in paths if path.is_relative_to(here) and path.is_file())]))
"""
#: What the files are that a decision about ``control`` may read, besides the programs. Only the last ones say how something came out.
GROUNDS = {
    "what the runs had to be": r"parity/(series|published)/control\.json|parity/(frozen\.json|plan\.toml)|requirements\.lock",
    "what the comparisons are": r"parity/(benchmarks|paper|toolchain)\.json|parity/(contracts|mutants|further)\.toml"
    r"|parity/(cases|strict|wider|binaries|sources)/.+",
    "the runs": r"parity/attempts/candidate/(control\.(json|launches)|\w+-[\w-]+-control\.tar\.xz)",
    "saved answers": r"parity/validated/control-\w+\.json|parity/transfer\.json",
}


def test_b_a_decision_reads_no_other_saved_answer(tell, another):  # noqa: F811
    """There are two, and each has tests that no yes in it gives credit: the record of the checks in B1 to B5, and the claims in the tests above."""
    made = another("control")
    done = made.do(sys.executable, "-c", WATCHED, "control")
    assert done.status == 0, done.said
    counted, opened = json.loads(done.lines[-1])
    files = [path for path in opened if not path.endswith((".py", ".pyc"))]
    found = {what: [path for path in files if re.fullmatch(pattern, path)] for what, pattern in GROUNDS.items()}
    others = sorted(set(files) - {path for paths in found.values() for path in paths})
    tell(row="B", changed="nothing", fixed="everything", control="both comparisons count", expected="two saved answers, and no file that nobody has named")
    tell(command=done.command.partition(" -c ")[0], exit_status=done.status, reached={**found, "others": others}, selected=counted)
    assert counted.keys() == {PROOF, DIFFERENCE}
    assert others == [], "nobody has said yet whether what it says there is a saved answer"
    assert [path.split("/")[1] for path in found["saved answers"]] == ["transfer.json", "validated"]
    assert all(found.values()), found


def test_b_the_record_of_a_check_says_whether_the_claim_follows(tell, another):  # noqa: F811
    """Anybody can read there what the solver said about each proof. A difference has no such line, because the paper says nothing about it."""
    said = {}
    for series in ("control", "narrow"):
        made = another(series)
        [path] = (made.root / "parity" / "validated").glob(f"{series}-*.json")
        rows = json.loads(path.read_text())["attempts"].values()
        said[series] = [row["answer"].get("authors' claim") for row in rows if row["answer"].get("verdict") == "EQUIVALENT"]
        said[f"{series}, without a proof"] = sorted({"authors' claim" in row["answer"] for row in rows if row["answer"].get("verdict") != "EQUIVALENT"})
    tell(row="B", changed="nothing", fixed="everything", control="the real case file", reached=said, expected="follows, and what is lost")
    assert said == {
        "control": ["follows"],
        "control, without a proof": [False],
        "narrow": [f"the proof shows less than the authors claim: {LOST}"],
        "narrow, without a proof": [],
    }
