"""An input on which the functions differ, and which no engine can run, because no process can use its address.

It is no evidence. Nothing has confirmed it, and nothing speaks against it. So the verdict needs another input, and if
engines confirm that one, nobody has to explain the first. That is not so if an engine saw something else on it (R11).
"""

import building
import evidence
import pytest
from building import X86

from invexalign.cli import main
from invexalign.execution.confirm import AGREES, DISAGREES, SKIPPED, Replay, unseen
from invexalign.proof import bundle
from invexalign.proof.outcome import DIFFERENT, UNDECIDED
from invexalign.proof.recheck import recheck

#: The upper one is no address that a process can have. Bits 47 to 63 of an address have to be alike.
UPPER, USABLE = 0x9000000000000000, 0x10000
ENGINES = ("lifted", "unicorn")


def described(*places, **contract):
    """Two functions that load a word at P, wherever that is, with these places to try, in this order."""
    pair = (X86, "unseen.so", "one_word"), (X86, "unseen.so", "the_next_number")
    return building.case(*pair, {"P": 64}, [], returns=32, profile="historical", tests={"values": {"P": list(places)}}, **contract)


def made(folder, solver, *places, **contract):
    case = described(*places, **contract)
    outcome = building.run(case, solver, jobs=1, engines=ENGINES)
    bundle.write(outcome, case, folder / "bundle")
    return outcome


def test_the_verdict_rests_on_an_input_that_engines_could_run(bitwuzla, tmp_path, capsys):
    outcome = made(tmp_path, bitwuzla, UPPER, USABLE)
    [first] = outcome.unconfirmed
    assert outcome.verdict == DIFFERENT and outcome.counterexample.pair.sample.inputs["P"] != UPPER == first.pair.sample.inputs["P"]
    assert f"unicorn cannot use the address {UPPER:#x}" in first.doubt
    # The other input stays in the evidence, with the reason, and whoever checks it learns of it. Nobody has to explain it.
    report = recheck(tmp_path / "bundle", bitwuzla, jobs=1, engines=ENGINES)
    [said] = report.unseen
    assert report.accepted and not report.doubt and not [line for line in report.open if "the input" in line]
    assert said.startswith(f"the functions differ on the input {first.pair.sample.id} as well, but no independent engine has run the left function")
    assert said.endswith("(unconfirmed-1.json)") and report.to_json()["not run"] == [said]
    assert main(["recheck", str(tmp_path / "bundle"), "--regenerate", "--jobs", "1"]) == 0
    assert f"NOT RUN: {said}" in capsys.readouterr().out


def test_without_another_input_the_question_stays_open(bitwuzla, tmp_path):
    """The contract allows no other place here, so there is nothing that an engine could run."""
    outcome = made(tmp_path, bitwuzla, UPPER, assume={"the place": f"(= P #x{UPPER:016x})"})
    assert outcome.verdict == UNDECIDED and all(e.pair.sample.inputs["P"] == UPPER for e in outcome.unconfirmed)
    assert "no independent engine has run the left function" in outcome.reason


def test_a_conflict_on_record_still_needs_an_explanation(bitwuzla, tmp_path):
    """Nothing can run this input today. But the record says that an engine contradicted itself on it then."""
    made(tmp_path, bitwuzla, UPPER, USABLE)
    folder = tmp_path / "bundle"

    def left(saved):
        return next(row for row in saved["replayed on"] if (row["engine"], row["side"]) == ("unicorn", "left"))

    # The same engine did run the function on the other input, and its row says which program that was.
    ran = left(bundle.load_json(folder / "counterexample.json"))

    def change(saved):
        row = left(saved)
        assert row["result"] == SKIPPED
        row |= {name: ran[name] for name in ("program", "entry point", "machine code")}
        row |= {"result": DISAGREES, "detail": "rax was 1 the first time and 2 the second time"}
        row["conflict"] = {"between": "two earlier runs", "difference": row["detail"], "first": {}, "second": {}}

    evidence.edit("unconfirmed-1.json", change)(folder)
    evidence.edit("result.json", lambda result: result["unconfirmed"][0].update(conflict=True))(folder)
    evidence.reseal(folder)
    report = recheck(folder, bitwuzla, jobs=1, engines=ENGINES)
    [said] = [line for line in report.open if "the input" in line]
    assert report.accepted and report.unseen == [] and "when this was recorded, unicorn contradicts itself about the left function" in said


def replay(side, result, independent=True, **record):
    return Replay("unicorn", side, result, independent=independent, record=record)


@pytest.mark.parametrize(
    ("replays", "wanted"),
    [
        ([], True),
        ([replay("left", SKIPPED), replay("right", SKIPPED)], True),
        ([replay("left", AGREES), replay("right", SKIPPED)], True),
        ([replay("left", AGREES, independent=False), replay("right", AGREES)], True),
        ([replay("left", AGREES), replay("right", AGREES)], False),
        ([replay("left", SKIPPED), replay("right", DISAGREES)], False),
        ([replay("left", SKIPPED), replay("right", SKIPPED, conflict="two endings")], False),
    ],
    ids=["no engine", "both skipped", "one skipped", "only the lifted code", "both ran", "a disagreement", "a contradiction"],
)
def test_only_a_missing_run_needs_no_explanation(replays, wanted):
    assert unseen(replays) is wanted
