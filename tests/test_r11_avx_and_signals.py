"""R11 of the second review, for what only later versions of the tool can compare: code with AVX, and functions that a signal stops.

For code with AVX the processor is the only engine that can confirm a difference, so a conflict there leaves nobody else.
And if a fault stops one function and not the other, that is a finding of its own. It gets the same treatment: a run that
contradicts itself confirms nothing, and the input stays on record.

The faults are those of ``test_r11.py``. The machine code really runs, and then one observation changes on its way to the
code that compares it.
"""

import dataclasses
import functools
import json
import signal

import evidence
import oracle
import pytest
from records import ROOT, digest, ran
from test_r11 import FIXED, ORDERS, PLACE, SIDE, WORD, after_watching, another_result, by, conflicting, first_contradicted, full, judged, made_here, one, told

from invexalign import native
from invexalign.case import load
from invexalign.confirm import AGREES, DISAGREES, SIDES, SKIPPED, doubt, unwatched
from invexalign.engines import replay_on
from invexalign.lift import IMAGE_BASES, lift_symbol, open_binary
from invexalign.run import run
from invexalign.solver import find_bitwuzla
from invexalign.traces import FOUND, Sample, contrast, observe
from invexalign.verify import DIFFERENT, EQUIVALENT, UNDECIDED

pytest_plugins = ["telling"]
pytestmark = pytest.mark.skipif(oracle.runner("x86_64") != [] or "avx2" not in native.features(), reason="this needs an x86-64 processor with AVX2")
UNSEEN, FAULTS = "fixtures/build/x86_64/unseen.so", "fixtures/build/x86_64/faults.so"
AVX, AVX_SAME = "tests/unaligned/cases/avx.toml", "tests/unaligned/cases/avx-same.toml"
DIVIDES = "tests/contradiction/one-divides.toml"
WITH_AVX = {name: digest(ROOT / name) for name in (UNSEEN, AVX, AVX_SAME)}
WITH_SIGNALS = {name: digest(ROOT / name) for name in (FAULTS, DIVIDES)}
#: The machine code of the two functions with AVX, one instruction after the other.
BYTES = {
    "left": {"vmovd (%rdi), %xmm0": "c5f96e07", "vmovd %xmm0, %eax": "c5f97ec0", "ret": "c3"},
    "right": {
        "vmovd (%rdi), %xmm0": "c5f96e07",
        "vpcmpeqd %xmm1, %xmm1, %xmm1": "c5f176c9",
        "vpsubd %xmm1, %xmm0, %xmm0": "c5f9fac1",
        "vmovd %xmm0, %eax": "c5f97ec0",
        "ret": "c3",
    },
}
NO_AVX = "unicorn does not know AVX"

__all__ = ["after_watching"]  # a fixture


@functools.cache
def lifted(path):
    """A case, and its two functions as the lifter reads them."""
    case = load(ROOT / path)
    sides = zip((case.left, case.right), IMAGE_BASES, strict=True)
    return case, case.problem(*(lift_symbol(open_binary(side.binary, side.abi, base), side.symbol, side.abi) for side, base in sides))


def word():
    return dataclasses.replace(one(), id="one word")


def in_words(replays):
    """What each replay says, and which engine it was."""
    return {"replays": told(replays), "engines": sorted({f"{r.engine}: {r.record.get('version', r.detail)}" for r in replays})}


# ------------------------------------------------------------------- with AVX


def test_r11_6_a_difference_with_avx_is_confirmed_by_the_processor_alone(tell, tmp_path):
    case, problem = lifted(AVX)
    left, right = (party.function for party in problem.parties)
    found, mismatch, doubts = judged(case, problem, word(), ("unicorn", "native"))
    _, _, without = judged(case, problem, word(), ("unicorn",))
    made = ran("verify", AVX, "--out", tmp_path / "bundle", "--quiet", "--native")
    alone = ran("verify", AVX, "--out", tmp_path / "alone", "--quiet")
    tell(row="R11.6", changed="nothing", fixed=FIXED, control="this test", evidence=WITH_AVX)
    tell(expected="the processor confirms both sides, and without it the difference stays unconfirmed", command=made.command, exit_status=made.status)
    tell(said=[made.first, alone.first], reached={"machine code": BYTES, "needs": left.features, **in_words(found), "without it": without})
    # These bytes ran.
    assert [left.code.hex(), right.code.hex()] == ["".join(BYTES[side].values()) for side in SIDES]
    assert "AVX" in left.features and "AVX" in right.features
    assert all(r.result == SKIPPED and NO_AVX in r.detail for r in by(found, "unicorn").values())
    assert all(r.result == AGREES and r.independent and r.record["accesses"][0] == f"load 4 {PLACE:#x}" for r in by(found, "native").values())
    assert (mismatch.left, mismatch.right) == (WORD, WORD + 1) and (doubts, unwatched(found)) == ("", [])
    assert without and (made.status, made.first.split(":")[0]) == (1, DIFFERENT), made.said
    assert (alone.status, alone.first.split(":")[0]) == (2, UNDECIDED), alone.said


def test_r11_1_equal_functions_with_avx_show_no_difference(tell):
    case, problem = lifted(AVX_SAME)
    found, mismatch, _ = judged(case, problem, word(), ("unicorn", "native"))
    outcome = run(case, find_bitwuzla(), jobs=2, engines=("lifted", "native"))
    tell(row="R11.1", changed="nothing", fixed=FIXED, expected="no difference, and EQUIVALENT", control="this test", evidence=WITH_AVX)
    tell(reached={**in_words(found), "first difference": mismatch and mismatch.what}, said=[f"{outcome.verdict}: {outcome.reason}"])
    assert mismatch is None and all(r.result == AGREES for r in by(found, "native").values())
    assert outcome.verdict == EQUIVALENT, outcome.reason


@pytest.mark.parametrize("engines", ORDERS.values(), ids=ORDERS)
@SIDE
def test_r11_2_with_avx_nobody_else_can_confirm_it(tell, after_watching, side, engines):
    """Unicorn cannot run this code, so the input stays in doubt in every order of the engines."""
    case, problem = lifted(AVX)
    _, _, before = judged(case, problem, word(), engines)
    changed, untouched = after_watching(problem, side, another_result)
    found, mismatch, doubts = judged(case, problem, word(), engines)
    tell(row="R11.2", changed=changed, fixed=FIXED, expected=f"the {side} side is in conflict, and the input is not confirmed", evidence=WITH_AVX)
    tell(control="test_r11_6_a_difference_with_avx_is_confirmed_by_the_processor_alone")
    tell(reached={"engines": engines, "doubt without the fault": before, **in_words(found), "doubt": doubts})
    assert before == "" and mismatch is not None and [entry["side"] for entry in changed] == [side] and untouched == [SIDES[side == "left"]]
    assert {s: r.result for s, r in by(found, "native").items()} == {side: DISAGREES, SIDES[side == "left"]: AGREES}
    assert f"native contradicts itself about the {side} function" in doubts


@SIDE
def test_r11_3_the_upper_half_of_a_register(tell, after_watching, side):
    """Only the upper 128 bits of ymm5 are not the same after the two runs. Neither function uses this register."""
    case, problem = lifted(AVX)

    def upper_half(end):
        return dataclasses.replace(end, registers={**end.registers, "ymm5": end.registers["ymm5"] ^ 1 << 200})

    _, _, before = judged(case, problem, word(), ("native",))
    changed, _ = after_watching(problem, side, upper_half)
    found, _, doubts = judged(case, problem, word(), ("native",))
    tell(row="R11.3", changed=changed, fixed=FIXED, expected=f"the {side} side is in conflict, with both values of ymm5", evidence=WITH_AVX)
    tell(reached={"doubt without the fault": before, **in_words(found), "doubt": doubts}, control="the same replay without the fault")
    assert before == "" and [list(entry["is"]["registers"]) for entry in changed] == [["ymm5"]]
    conflict = conflicting(found, side)
    assert conflict["difference"].startswith("ymm5 was ") and conflict["first"]["registers"]["ymm5"] != conflict["second"]["registers"]["ymm5"]
    assert f"native contradicts itself about the {side} function" in doubts


def in_doubt(folder):
    """What a run says about an input that its own replays contradict. The reviewed code writes nothing."""
    file = folder / "unconfirmed-1.json"
    return json.loads(file.read_text()) if file.exists() else None


@SIDE
def test_r11_6_with_avx_another_input_decides(tell, tmp_path, side):
    """The first input meets the fault. The second one is confirmed on the processor, and the first one stays on record."""
    folder, log = tmp_path / "bundle", tmp_path / "log"
    made = ran("verify", AVX, "--out", folder, "--native", contradict=f"{side} first", log=log)
    check = ran("recheck", folder, "--case", ROOT / AVX, "--regenerate", "--native")
    [fault], good, bad = made.changed, json.loads((folder / "counterexample.json").read_text()), in_doubt(folder)
    ran_on = [(r["engine"], r["side"], r["result"]) for r in good["replayed on"]]
    tell(row="R11.6", changed=made.changed, fixed=FIXED, expected="DIFFERENT, on another input, and the one with the conflict stays on record")
    tell(command=made.command, exit_status=made.status, said=made.said.splitlines(), evidence=WITH_AVX)
    tell(control="test_r11_6_a_difference_with_avx_is_confirmed_by_the_processor_alone")
    tell(reached={"input with the fault": fault["input"], "input that decides": good["inputs"], "it ran on": ran_on, "machine code": BYTES})
    tell(check={"command": check.command, "exit status": check.status, "said": check.said.splitlines()})
    assert (fault["process"], fault["side"], made.status) == (made.process, side, 1)
    assert good["inputs"]["P"] != fault["input"]["rdi"], "the difference rests on the input with the conflict"
    assert good["confirmed"] and bad["inputs"]["P"] == fault["input"]["rdi"]
    assert {row for row in ran_on if row[2] == AGREES} == {(engine, s, AGREES) for engine in ("lifted", "native") for s in SIDES}
    assert not bad["confirmed"] and [(r["engine"], r["side"]) for r in bad["replayed on"] if r["result"] == DISAGREES] == [("native", side)]
    assert check.status == 0 and "STILL OPEN: the functions differ on the input" in check.said and "unconfirmed-1.json" in check.said, check.said


# --------------------------------------------------------- stopped by a signal


def by_zero():
    """On this input, the processor stops the first function with SIGFPE, and the second returns 0."""
    return Sample("by zero", FOUND, {"X": 7, "Y": 0}, seed="signals")


def examined(case, problem, sample, engines):
    """The same as ``judged``, for a fault that ends only one of the two."""
    found = replay_on(engines, (case.left.binary, case.right.binary))(problem, sample)
    shows = contrast(problem, observe(problem, sample, 1000))
    return found, shows, doubt(problem, sample, shows, found)


def without_its_signal(end):
    return dataclasses.replace(end, signal=0, at=0, trap=-1, missing=0)


#: Where the function ``divide`` divides, counted from its start.
DIVISION = 4
#: What the watched run of the function says that a signal has stopped.
OTHERWISE = {
    "it returned": (without_its_signal, "it was ended by signal 8 at {at}, exception 0 the first time, and it returned the second time"),
    "somewhere else": (
        lambda end: dataclasses.replace(end, at=end.at + 2),
        "it was ended by signal 8 at {at}, exception 0 the first time, and it was ended by signal 8 at {next}, exception 0 the second time",
    ),
    "another signal": (
        lambda end: dataclasses.replace(end, signal=int(signal.SIGSEGV), trap=13),
        "it was ended by signal 8 at {at}, exception 0 the first time, and it was ended by signal 11 at {at}, exception 13 the second time",
    ),
}


@pytest.mark.parametrize("name", OTHERWISE)
def test_r11_3_a_signal_the_first_time_and_something_else_the_second(tell, after_watching, name):
    case, problem = lifted(DIVIDES)
    good, shows, before = examined(case, problem, by_zero(), ("unicorn", "native"))
    change, words = OTHERWISE[name]
    changed, untouched = after_watching(problem, "left", change, ended=8)
    found, _, doubts = examined(case, problem, by_zero(), ("unicorn", "native"))
    tell(row="R11.3", changed=changed, fixed=FIXED, expected="the left side is in conflict, with both endings, and the finding is not confirmed")
    tell(reached={"finding": str(shows), "doubt without the fault": before, **in_words(found), "doubt": doubts}, evidence=WITH_SIGNALS)
    tell(control="the same replay without the fault")
    assert before == "" and str(shows) and all(r.result == AGREES for r in good) and (len(changed), untouched) == (1, ["right"])
    # Before it divides, the function touches no memory.
    without_accesses = [r for r in found if r.record.get("accesses") == []]
    assert [(r.engine, r.side, r.result) for r in without_accesses] == [("unicorn", "left", AGREES)]
    conflict = conflicting([r for r in found if r not in without_accesses], "left")
    at = problem.parties[0].function.address + DIVISION
    assert conflict["difference"] == words.format(at=hex(at), next=hex(at + 2))
    assert (conflict["first"]["signal"], conflict["first"]["where"]) == (8, f"at {at:#x}, exception 0")
    assert "native contradicts itself about the left function" in doubts


@SIDE
def test_r11_6_another_input_shows_the_fault(tell, tmp_path, side):
    """No input gives two results, so the verdict is UNKNOWN. The finding about the signal rests on an input without a conflict."""
    folder, log = tmp_path / "bundle", tmp_path / "log"
    made = ran("verify", DIVIDES, "--out", folder, "--native", contradict=f"{side} first", log=log)
    [met], good = made.changed, json.loads((folder / "fault.json").read_text())
    bad, listed = in_doubt(folder), json.loads((folder / "result.json").read_text()).get("unconfirmed")
    check = ran("recheck", folder, "--case", ROOT / DIVIDES, "--regenerate", "--native")
    again, failed = (ran("replay", folder / name, "--native") for name in ("fault.json", "unconfirmed-1.json"))
    tell(row="R11.6", changed=made.changed, fixed=FIXED, expected="the finding rests on another input, and the one with the conflict stays on record")
    tell(command=made.command, exit_status=made.status, said=made.said.splitlines(), evidence=WITH_SIGNALS, control=NOTHING_ELSE)
    tell(reached={"input with the fault": met["input"], "input of the finding": good["inputs"], "listed": listed})
    tell(check={"command": check.command, "exit status": check.status, "said": check.said.splitlines()})
    tell(replays={"of the finding": [again.status, *again.said.splitlines()], "of the input in doubt": [failed.status, *failed.said.splitlines()]})
    # Each argument is the lower half of a register.
    given = {name: hex(int(met["input"][register], 16) & 0xFFFFFFFF) for name, register in (("X", "rdi"), ("Y", "rsi"))}
    assert (made.status, made.first.split(":")[0], met["process"], met["side"]) == (2, UNDECIDED, made.process, side), made.said
    assert good["inputs"] != given, "the finding rests on the input with the conflict"
    assert good["confirmed"] and good["contrast"] and bad["inputs"] == given
    assert not bad["confirmed"] and [(r["engine"], r["side"]) for r in bad["replayed on"] if r["result"] == DISAGREES] == [("native", side)]
    assert [(row["file"], row["conflict"]) for row in listed] == [("unconfirmed-1.json", True)]
    told_open = f"STILL OPEN: on the input {bad['test']} {bad['contrast']}, but"
    assert check.status == 0 and told_open in check.said and "Confirmed on both sides" in check.said, check.said
    assert (again.status, failed.status) == (0, 2) and "when this was recorded, native contradicts itself" in failed.said, failed.said


#: The control of the test above.
NOTHING_ELSE = "test_r11_1_a_fault_on_one_side_is_confirmed"


def test_r11_1_a_fault_on_one_side_is_confirmed(tell, tmp_path):
    folder = tmp_path / "bundle"
    made = ran("verify", DIVIDES, "--out", folder, "--native")
    # The reviewed code writes no such list, and the test about inputs in doubt says what it leaves out.
    good, listed = json.loads((folder / "fault.json").read_text()), json.loads((folder / "result.json").read_text()).get("unconfirmed", [])
    ran_on = [(r["engine"], r["side"], r["result"]) for r in good["replayed on"]]
    tell(row="R11.1", changed="nothing", fixed=FIXED, expected="UNKNOWN, with a finding that both engines confirm", control="this test")
    tell(command=made.command, exit_status=made.status, said=made.said.splitlines(), reached={"it ran on": ran_on}, evidence=WITH_SIGNALS)
    assert made.status == 2 and good["confirmed"] and [result for _, _, result in ran_on] == [AGREES] * 6 and listed == []
    assert not (folder / "unconfirmed-1.json").exists()


def test_r11_6_a_difference_has_to_say_which_inputs_stayed_in_doubt(tell, tmp_path):
    """Evidence of the present format without this list is refused. The formats before it had no place for the list, and nobody can see it there."""
    folder = tmp_path / "bundle"
    made, faulty, good = first_contradicted(folder, "left", tmp_path / "log")
    tell(row="R11.6", command=made.command, exit_status=made.status, said=made.said.splitlines())
    assert made.status == 1 and good["inputs"]["P"] != faulty, "the difference rests on the input with the conflict"
    (folder / "unconfirmed-1.json").unlink()
    evidence.edit("result.json", lambda result: result.pop("unconfirmed"))(folder)
    evidence.reseal(folder)
    silent = full(folder)
    evidence.edit("result.json", lambda result: result.update(unconfirmed=[]))(folder)
    evidence.reseal(folder)
    nothing = full(folder)
    tell(row="R11.6", changed="the input in doubt and the list that names it are gone, and the manifest fits", fixed="everything else in the evidence")
    tell(command=silent.command, exit_status=silent.status, said=silent.said.splitlines(), expected="refused, because the list is not there")
    tell(control="the same evidence with an empty list", reached={"with an empty list": [nothing.status, *nothing.said.splitlines()]})
    tell(evidence=made_here(folder))
    assert silent.status not in (0, 2) and "unconfirmed" in silent.said, silent.said
    assert nothing.status == 0, nothing.said
