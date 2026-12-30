"""A of the third review: a saved run that contradicts the witness that it stands in.

A witness has one row for every engine that ran each of the two functions. The reviewed code was content with one row on
each side that fits, and it held the others only against engines that ran again. So a row could say that it agrees and give
another result, and nobody noticed. Every test here starts from a genuine witness, changes one thing in the file and makes the
manifest fit. The programs, the case and the solver stay as they are. A1 to A5 are rows of the review.
"""

import dataclasses
import json
import os
import shutil
import subprocess
import sys

import evidence
import oracle
import pytest
from records import ROOT, digest, ran
from test_r11 import one as an_input
from test_r11 import pair

from invexalign import tracing
from invexalign.bundle import damaged
from invexalign.confirm import AGREES, DISAGREES, SIDES, SKIPPED
from invexalign.engines import replay_on
from invexalign.outcome import Outcome, Settings
from invexalign.traces import observe
from invexalign.verify import DIFFERENT, UNDECIDED, judge

pytest_plugins = ["telling"]
pytestmark = pytest.mark.skipif(oracle.runner("x86_64") != [], reason="this needs an x86-64 processor")
HERE = ROOT / "tests" / "witness"
CASE = ROOT / "tests" / "contradiction" / "next-number.toml"
#: The reviewer's own script, byte for byte.
SCRIPT, SHA256 = HERE / "check_saved_evidence.py", "9607bc737942a0b16cbee0c649203dabdda405c62783e6b50877f65dd744f7f3"
WITNESS = "counterexample.json"
FIXED = "both programs, the case file, the input, the outputs of both sides, the first difference, every other row, every label, and the manifest fits"
CONTROL = "test_a1_the_intact_witness_is_confirmed"
SIDE = pytest.mark.parametrize("side", SIDES)
INDEPENDENT = ("unicorn", "native")
#: The five commands of the review, in its order, and how each of them ends for the intact witness.
COMMANDS = {
    "recheck, lifted again": 0,
    "recheck, lifted again, on this processor": 0,
    "replay": 0,
    "replay, on this processor": 0,
    "recheck without any engine": 2,
}


def commands(folder, case=CASE):
    """Run the five commands of the review, each as a new process."""
    check, again = ("recheck", folder, "--case", case), ("replay", folder / WITNESS)
    return {
        "recheck, lifted again": ran(*check, "--regenerate"),
        "recheck, lifted again, on this processor": ran(*check, "--regenerate", "--native"),
        "replay": ran(*again),
        "replay, on this processor": ran(*again, "--native"),
        "recheck without any engine": ran(*check, clean=True),
    }


def read(folder, name=WITNESS):
    return json.loads((folder / name).read_text())


def about(folder, case=CASE):
    """What a witness is about. None of the tests changes any of it."""
    saved = read(folder)
    return {
        "case": {case.relative_to(ROOT).as_posix(): digest(case)},
        "programs": {side: saved[side]["sha256"] for side in SIDES},
        "input": saved["inputs"],
        "outputs": {side: saved[side]["output"] for side in SIDES},
        "first difference": saved["first difference"],
        "manifest of the evidence": digest(folder / "manifest.json"),
    }


def told(done):
    """What the commands said, for the record."""
    return {name: {"command": one.command, "exit status": one.status, "said": one.said.splitlines()} for name, one in done.items()}


def row_of(saved, engine, side):
    [row] = [row for row in saved["replayed on"] if (row["engine"], row["side"]) == (engine, side)]
    return row


@pytest.fixture(scope="module")
def genuine(tmp_path_factory):
    """A real difference with its evidence, from the command itself."""
    folder = tmp_path_factory.mktemp("genuine") / "bundle"
    made = ran("verify", CASE, "--out", folder, "--native")
    assert made.status == 1 and made.said.count(DIFFERENT) == 1, made.said
    return folder


@pytest.fixture
def edited(genuine, tmp_path):
    """Copies of the genuine evidence with one change in the witness, and a manifest that fits."""

    def make(change, name="bundle"):
        folder = tmp_path / name
        shutil.copytree(genuine, folder)
        evidence.edit(WITNESS, change)(folder)
        evidence.reseal(folder)
        # The files are as they are listed, so nothing but the meaning of the change can speak against this copy.
        assert damaged(folder) == [] and digest(folder / WITNESS) != digest(genuine / WITNESS)
        return folder

    return make


def refused(tell, genuine, folder, words, **facts):
    """All five commands turn the copy down, and say why. With the original file back in it, they accept it as before."""
    done = commands(folder)
    tell(fixed=FIXED, control=CONTROL, about=about(genuine), expected="exit status 1 from all five commands, with the reason", **facts)
    first = done["recheck, lifted again"]
    tell(command=first.command, exit_status=first.status, said=first.said.splitlines(), commands=told(done))
    for name in (WITNESS, "manifest.json"):
        shutil.copyfile(genuine / name, folder / name)
    restored = ran("recheck", folder, "--case", CASE, "--regenerate")
    tell(evidence={"manifest of the changed copy": digest(folder / "manifest.json")}, restored={"exit status": restored.status})
    assert {name: one.status for name, one in done.items()} == dict.fromkeys(COMMANDS, 1), first.said
    for name, one in done.items():
        assert all(word in one.said for word in words), f"{name}: {one.said}"
    assert restored.status == COMMANDS["recheck, lifted again"], restored.said


# ------------------------------------------------------------------------- A1


def test_a1_the_intact_witness_is_confirmed(tell, genuine):
    saved, done = read(genuine), commands(genuine)
    first = done["recheck, lifted again"]
    tell(row="A1", changed="nothing", fixed="everything", control="this test", about=about(genuine))
    tell(expected="exit status 0, 0, 0, 0 and, without an engine, 2", reached={"rows": [[r["engine"], r["side"], r["result"]] for r in saved["replayed on"]]})
    tell(command=first.command, exit_status=first.status, said=first.said.splitlines(), commands=told(done))
    # Both engines came back on both sides, and left behind what the lifted code did.
    assert [row_of(saved, engine, side)["output"] for side in SIDES for engine in INDEPENDENT] == [saved[side]["output"] for side in SIDES for _ in INDEPENDENT]
    assert {name: one.status for name, one in done.items()} == COMMANDS
    assert "confirmed on both sides" in done["recheck, lifted again, on this processor"].said
    assert "UNCONFIRMED" in done["recheck without any engine"].said


# ------------------------------------------------------------------------- A2


def moved(saved, engine, side, place):
    """Put a row before or after the other independent one on its side."""
    row = row_of(saved, engine, side)
    saved["replayed on"].remove(row)
    others = [n for n, r in enumerate(saved["replayed on"]) if r["side"] == side and r["engine"] in INDEPENDENT]
    saved["replayed on"].insert(others[0] if place == "first" else others[-1] + 1, row)


@pytest.mark.parametrize("place", ["first", "last"])
@pytest.mark.parametrize("engine", INDEPENDENT)
@SIDE
def test_a2_one_bit_of_a_saved_result(tell, genuine, edited, side, engine, place):
    seen = {}

    def change(saved):
        row = row_of(saved, engine, side)
        seen["then"] = row["output"]["return value"]
        seen["now"] = row["output"]["return value"] = hex(int(seen["then"], 16) ^ 1)
        moved(saved, engine, side, place)

    folder = edited(change)
    rows = [[r["engine"], r["side"], r["result"], r["output"]["return value"]] for r in read(folder)["replayed on"]]
    words = [engine, f"the {side} function", "return value", seen["now"], seen["then"]]
    refused(
        tell, genuine, folder, words, row="A2", changed=f"one bit of what {engine} returned for the {side} function, whose row stands {place}", reached=rows
    )


# ------------------------------------------------------------------------- A3


def other_byte(row):
    data = bytearray.fromhex(row["output"]["word"])
    then, data[2] = data[2], data[2] ^ 0x40
    row["output"]["word"] = data.hex()
    return ["byte 2 of word", f"{then:#04x}", f"{data[2]:#04x}"]


#: What happens to a row, and what the reason has to name.
LOST = {
    "another byte": other_byte,
    "no output": lambda row: row.pop("output") and ["output"],
    "no return value": lambda row: row["output"].pop("return value") and ["return value"],
    "no buffer": lambda row: row["output"].pop("word") and ["word"],
}


@pytest.mark.parametrize("change", LOST.values(), ids=LOST)
@pytest.mark.parametrize("engine", INDEPENDENT)
@SIDE
def test_a3_a_saved_result_that_is_not_complete(tell, genuine, edited, side, engine, change):
    words = []
    folder = edited(lambda saved: words.extend(change(row_of(saved, engine, side))))
    reached = {"this row": row_of(read(folder), engine, side).get("output"), "the other engine's": [r for r in INDEPENDENT if r != engine]}
    changed = f"what {engine} left behind for the {side} function: {' '.join(words)}"
    refused(tell, genuine, folder, [engine, f"the {side} function", *words], row="A3", changed=changed, reached=reached)


@SIDE
def test_a3_what_every_row_lacks_is_missing_all_the_same(tell, genuine, edited, side):
    """The same entry is gone from the function's own output and from every row. So they all agree, and the witness still says too little."""

    def change(saved):
        for output in (saved[side]["output"], *(r["output"] for r in saved["replayed on"] if r["side"] == side)):
            del output["word"]

    folder = edited(change)
    reached = {"output": read(folder)[side]["output"]}
    refused(tell, genuine, folder, [f"the {side} function"], row="A3", changed=f"no row about the {side} function has the buffer any more", reached=reached)


# ------------------------------------------------------------------------- A4


@pytest.mark.parametrize("others", ["gone", "skipped"])
@SIDE
def test_a4_the_lifted_code_does_not_confirm_itself(tell, genuine, edited, side, others):
    def change(saved):
        for engine in INDEPENDENT:
            row = row_of(saved, engine, side)
            if others == "gone":
                saved["replayed on"].remove(row)
            else:
                kept = {name: row[name] for name in ("engine", "side", "independent")}
                row.clear()
                row |= kept | {"result": SKIPPED, "detail": "it is not installed"}
        row_of(saved, "lifted", side)["independent"] = True
        saved["still open"] = [f"no independent engine has recorded what the {side} function loads and stores"]

    folder = edited(change)
    rows = [[r["engine"], r["side"], r["result"], r["independent"]] for r in read(folder)["replayed on"]]
    changed = f"the independent engines are {others} on the {side} side, and the lifted code is called one of them"
    refused(tell, genuine, folder, ["lifted", "independent", f"the {side} function"], row="A4", changed=changed, reached=rows)


def test_a4_an_engine_that_was_really_skipped_changes_nothing(tell, tmp_path):
    """No process can have the address of this input. Unicorn can, so it covers both sides alone."""
    case, folder = HERE / "next-number-far.toml", tmp_path / "bundle"
    made = ran("verify", case, "--out", folder, "--native")
    saved, done = read(folder), commands(folder, case)
    first = done["recheck, lifted again"]
    rows = [[r["engine"], r["side"], r["result"], r["detail"]] for r in saved["replayed on"]]
    tell(row="A4", changed="nothing. The input is at an address that only Unicorn can use", fixed="everything", control="this test", reached=rows)
    tell(expected="exit status 0, 0, 0, 0 and, without an engine, 2", about=about(folder, case))
    tell(command=first.command, exit_status=first.status, said=first.said.splitlines(), commands=told(done))
    assert made.status == 1, made.said
    assert [r["result"] for r in saved["replayed on"] if r["engine"] == "native"] == [SKIPPED] * 2, rows
    assert [r["result"] for r in saved["replayed on"] if r["engine"] == "unicorn"] == [AGREES] * 2
    assert {name: one.status for name, one in done.items()} == COMMANDS


#: Rows that no run can leave behind, and what the reason has to name. Each change is made in the native row of one side.
STRANGE = {
    "an engine that nobody knows": (lambda row: row.update(engine="processor"), ["'processor'"]),
    "a side that nobody knows": (lambda row: row.update(side="middle"), ["'middle'"]),
    "a result that nobody knows": (lambda row: row.update(result="agreed"), ["'agreed'"]),
    "an independent engine that is called dependent": (lambda row: row.update(independent=False), ["False for 'independent'"]),
    "a number in place of the answer": (lambda row: row.update(independent=1), ["1 for 'independent'"]),
    "skipped, with a result": (lambda row: row.update(result=SKIPPED), ["skipped"]),
    "skipped, with what it loads": (lambda row: (row.update(result=SKIPPED), row.pop("output")), ["skipped", "'accesses'"]),
    "a conflict next to the word that it agrees": (lambda row: row.update(conflict={"between": "two runs"}), ["contradicts itself"]),
    "another program": (lambda row: row.update(program="0" * 64), ["another program"]),
    "no word about the program": (lambda row: row.pop("program"), ["nothing for 'program'"]),
    "other machine code": (lambda row: row.update({"machine code": "0" * 64}), ["another machine code"]),
}
PARTS = ("engine", "side", "result", "independent", "output", "conflict", "program", "machine code")


@pytest.mark.parametrize(("change", "words"), STRANGE.values(), ids=STRANGE)
@SIDE
def test_a4_a_row_that_no_run_can_leave_behind(tell, genuine, edited, side, change, words):
    """The rows of the other engines are in order, and there is one on each side. So only the strange row can speak against the witness."""
    folder = edited(lambda saved: change(row_of(saved, "native", side)))
    rows = zip(read(folder)["replayed on"], read(genuine)["replayed on"], strict=True)
    [row] = [now for now, then in rows if json.dumps(now) != json.dumps(then)]  # for Python, 1 is True
    reached = {name: value for name, value in row.items() if name in PARTS}
    refused(tell, genuine, folder, words, row="A4", changed=f"the native row of the {side} function", reached=reached)


# ------------------------------------------------------------------------- A5


def doubled(folder, side, change=lambda saved: None):
    """Add the same input under another name, with a conflict, as an honest writer would have listed it."""
    saved = read(folder)
    row = row_of(saved, "native", side)
    row |= {"result": DISAGREES, "detail": "rax was 0x1 the first time and 0x0 the second time"}
    row["conflict"] = {"between": "a run that nobody watched, and a watched one", "difference": row["detail"], "first": {}, "second": {}}
    because = f"native contradicts itself about the {side} function: {row['detail']}"
    saved |= {"test": "another-name", "confirmed": False, "not confirmed because": because, "replay": "aligncheck replay unconfirmed-1.json"}
    del saved["still open"]
    change(saved)
    (folder / "unconfirmed-1.json").write_text(json.dumps(saved, indent=1) + "\n")
    listed = {"file": "unconfirmed-1.json", "test": "another-name", "conflict": True, "because": because}
    evidence.edit("result.json", lambda result: result.update(unconfirmed=[listed]))(folder)
    evidence.reseal(folder)


def said_twice(saved):
    """The same memory, written down in another way: a byte that follows from the rule for all others is listed, too."""
    place = int(saved["inputs"]["P"], 16) + 64
    saved["further bytes"] = {"public": {hex(place): "00"}}


def another_rule(saved):
    """The contract lets nobody look outside the buffer, so the rule for the bytes there makes no other input."""
    saved["every other byte"] = {"rule": "7", "number": 7}


@pytest.mark.parametrize("written", [lambda saved: None, said_twice, another_rule], ids=["the same words", "one byte twice", "another rule outside"])
@SIDE
def test_a5_another_name_does_not_make_another_input(tell, genuine, tmp_path, side, written):
    folder = tmp_path / "bundle"
    shutil.copytree(genuine, folder)
    doubled(folder, side, written)
    assert damaged(folder) == []
    done = commands(folder)
    first = done["recheck, lifted again"]
    same = {name: [read(folder, file)[name] for file in (WITNESS, "unconfirmed-1.json")] for name in ("test", "inputs", "contents")}
    tell(row="A5", changed=f"the same input is there under another name, with a conflict about the {side} function", fixed=f"the witness itself, {FIXED}")
    tell(expected="exit status 1 from all five commands, and the conflict is named", control="test_a5_another_input_still_decides", about=about(genuine))
    tell(reached=same, command=first.command, exit_status=first.status, said=first.said.splitlines(), commands=told(done))
    assert {name: one.status for name, one in done.items()} == dict.fromkeys(COMMANDS, 1), first.said
    for one in done.values():
        assert "unconfirmed-1.json" in one.said and f"native contradicts itself about the {side} function" in one.said, one.said


@SIDE
def test_a5_another_input_still_decides(tell, tmp_path, side):
    """A run whose first input meets a conflict, and whose second one shows the difference. Both are on record."""
    folder = tmp_path / "bundle"
    made = ran("verify", CASE, "--out", folder, "--native", contradict=f"{side} first", log=tmp_path / "log")
    done = commands(folder)
    first = done["recheck, lifted again"]
    inputs = {file: read(folder, file)["inputs"] for file in (WITNESS, "unconfirmed-1.json")}
    tell(row="A5", changed=made.changed, fixed="everything else", control="this test", reached=inputs, about=about(folder))
    tell(expected="the second input decides, and the first one stays visible", command=first.command, exit_status=first.status)
    tell(said=first.said.splitlines(), commands=told(done))
    assert made.status == 1 and inputs[WITNESS] != inputs["unconfirmed-1.json"], made.said
    assert {name: one.status for name, one in done.items()} == COMMANDS
    for name in ("recheck, lifted again", "recheck, lifted again, on this processor", "recheck without any engine"):
        assert "STILL OPEN: the functions differ on the input" in done[name].said and "unconfirmed-1.json" in done[name].said


def test_a5_the_tool_does_not_try_an_input_again_under_another_name(tell, monkeypatch, bitwuzla):
    """The first watched run on the right side meets a conflict. The same input under another name would go well, and that explains nothing."""
    case, problem = pair("next-number")
    follow, returned = tracing.follow, []

    def contradicting_once(*arguments, **options):
        end, steps = follow(*arguments, **options)
        returned.append(hex(end.registers["rax"]))
        return (dataclasses.replace(end, registers={**end.registers, "rax": end.registers["rax"] ^ 1}) if len(returned) == 2 else end), steps

    monkeypatch.setattr(tracing, "follow", contradicting_once)
    replay = replay_on(("lifted", "native"), (case.left.binary, case.right.binary))
    ends = {}
    for what, second in (("the same input", an_input()), ("another input", dataclasses.replace(an_input(), inputs={"P": 0x20000}))):
        returned.clear()
        tests = [an_input(), dataclasses.replace(second, id="another-name")]
        outcome = Outcome(UNDECIDED, "", "", problem, Settings(bitwuzla))
        judge(outcome, [observe(problem, sample, 1 << 20) for sample in tests], replay)
        others = [(example.pair.sample.id, example.doubt) for example in outcome.unconfirmed]
        ends[what] = [outcome.verdict, outcome.counterexample.pair.sample.id, others, list(returned)]
    tell(row="A5", changed="the first watched run on the right side returns another number", fixed="both programs, the lifted functions, every other run")
    tell(expected="UNKNOWN for the same input under two names, and DIFFERENT for two inputs", control="another input", reached=ends)
    assert ends["the same input"][:2] == [UNDECIDED, "one"], ends
    assert ends["another input"][:2] == [DIFFERENT, "another-name"] and "contradicts itself" in ends["another input"][2][0][1], ends


# -------------------------------------------------------- the script of the review


def test_the_script_of_the_review_finds_no_fault(tell):
    assert digest(SCRIPT) == SHA256
    command = [sys.executable, "-BS", str(SCRIPT), "--replay-only"]
    done = subprocess.run(command, cwd=ROOT, env={"PATH": os.environ["PATH"]}, capture_output=True, text=True, check=False)
    said = (done.stdout + done.stderr).splitlines()
    tell(row="appendix", changed="what the script itself changes", fixed="everything else", expected="exit status 0", control="inside the script", said=said)
    tell(command="python3 -BS tests/witness/check_saved_evidence.py --replay-only", exit_status=done.returncode)
    assert done.returncode == 0 and said[-1] == "PASS R11 contradictory saved output rejected", said
