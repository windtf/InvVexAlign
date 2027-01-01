"""Functions that the processor stops, because an operand is misaligned or a division has no result.

Under a historical contract, a fault is one of the ways in which a function can end. If it stops one
of the two, it has to stop the other, with the same signal. A strict contract allows no fault at all.
In both cases, an input that stops only one of them rules out a proof. It is a finding of its own, with
the input, the signals and the places in the code. But a caller never gets two results to compare, so
the verdict stays UNKNOWN unless another input shows two different results.
"""

import functools
import json
import re
import shutil
from signal import SIGFPE, SIGSEGV

import pytest
from building import ARM, ROOT, X86, above_the_code, away_from_the_code, described, few, words

from invexalign.cli import main
from invexalign.execution.confirm import AGREES, SKIPPED
from invexalign.model.case import from_mapping
from invexalign.model.machine import FAULTED, RETURNED, UNFINISHED
from invexalign.proof import bundle
from invexalign.proof.outcome import DIFFERENT, EQUIVALENT, UNDECIDED
from invexalign.proof.recheck import recheck
from invexalign.proof.replay import rerun
from invexalign.run import run
from invexalign.smt.solver import find_bitwuzla

TWO = {"P": "rdi", "Q": "rsi"}


def pair(left, right, places, returns=None, on=(X86, X86), bits=64, **contract):
    """What the case file says about two functions that take the same inputs in registers."""
    contract |= {"returns": returns} if returns else {}
    data = described((on[0], "faults.so", left), (on[1], "faults.so", right), {}, [], profile="historical", **contract)
    data["contract"]["inputs"] = {name: 32 if place.startswith("e") else bits for name, place in places.items()}
    data["left"]["arguments"] = places
    data["right"]["arguments"] = places if on[1] == X86 else {name: f"x{n}" for n, name in enumerate(places)}
    return data


def copied(right, left="copy", **more):
    return pair(left, right, TWO, **more)


def copied_all(right, **more):
    return {**pair("copy_all", right, {**TWO, "N": "rdx"}, **more), "tests": {"values": {"N": [0, 1, 2, 3, 5, 9]}}}


def divided(right, left="divide", **more):
    return pair(left, right, {"X": "edi", "Y": "esi"}, 32, **more)


def both(right, **more):
    return pair("load_then_divide", right, {"P": "rdi", "Y": "esi"}, 32, **more)


ALIGNED = {"assume": {"P is aligned": "(= ((_ extract 3 0) P) #x0)", "Q is aligned": "(= ((_ extract 3 0) Q) #x0)", **away_from_the_code("Q")}}

#: With whether a fault can stop them.
ALIKE = {
    "two misaligned operands": (copied("copy_again", assume=away_from_the_code("Q")), True),
    "the same in a loop": (copied_all("copy_all_by_pointer", assume={**above_the_code("Q"), **few("N")}), True),
    "a division by zero": (divided("divide_wider"), True),
    "a signed quotient that does not fit": (divided("divide_signed", "divide_signed"), True),
    "one fault after the other": (both("load_then_divide_again"), True),
    "aligned by contract": (copied("copy_anything", **ALIGNED), False),
    "a function that looks first": (copied("copy_if_aligned", "copy_if_aligned", assume=away_from_the_code("Q")), False),
    "aligned by contract on both processors": (copied("copy", on=(X86, ARM), **ALIGNED), False),
    "a test for zero": (divided("divide_or_zero", "divide_or_zero"), False),
}

#: With the signal on each side.
ONE_SIDED = {
    "only the left one needs an aligned source": (copied("copy_from_anywhere", assume=away_from_the_code("Q")), SIGSEGV, 0),
    "only the right one needs an aligned target": (copied("copy", "copy_to_anywhere", assume=away_from_the_code("Q")), 0, SIGSEGV),
    "only one of them looks first": (copied("copy_if_aligned", assume=away_from_the_code("Q")), SIGSEGV, 0),
    "only one of them in a loop": (copied_all("copy_all_from_anywhere", assume={**above_the_code("Q"), **few("N")}), SIGSEGV, 0),
    "only one divides by zero": (divided("divide_or_zero"), SIGFPE, 0),
    "the other processor never stops": (copied("copy", on=(X86, ARM), assume=away_from_the_code("Q")), SIGSEGV, 0),
    "the smallest number divided by -1": (divided("divide_signed_wider", "divide_signed"), SIGFPE, 0),
    "the other fault comes first": (both("divide_then_load"), SIGSEGV, SIGFPE),
    "a divisor in memory": (pair("divide_words", "divide_words_or_zero", {"P": "rdi"}, 32), SIGFPE, 0),
}

#: They return on some input and leave different results. With whether a fault ends them differently on another one.
OTHERWISE = {
    "the bytes after those": (copied("copy_the_next"), False),
    "the remainder": (divided("remainder"), False),
    "the remainder and a test for zero": (divided("remainder", "divide_or_zero"), True),
}


def described_as(name):
    return next(table[name][0] for table in (ALIKE, ONE_SIDED, OTHERWISE) if name in table)


def compared(data):
    return run(from_mapping(data, ROOT), find_bitwuzla(), jobs=3, engines=("lifted", "unicorn", "native"))


@functools.cache
def outcome(name):
    return compared(described_as(name))


@pytest.mark.parametrize("name", ALIKE)
def test_they_end_alike(name):
    found, (_, stops) = outcome(name), ALIKE[name]
    assert found.verdict == EQUIVALENT, found.reason
    # The proof covers inputs that a fault stops. Then it cannot say that nothing faults, or that both functions return.
    assert any(not c.holds for c in found.attempt.checked if c.obligation.kind == "trap") == stops
    assert found.attempt.terminates == (not stops)
    if stops:
        assert not found.attempt.safe
        assert "unless R does, too" in " ".join(c.obligation.purpose for c in found.attempt.checked)
    assert all({p.left.status, p.right.status} in ({RETURNED}, {FAULTED}) for p in found.pairs)


@pytest.mark.parametrize("name", ONE_SIDED)
def test_a_fault_on_one_side_decides_nothing(name):
    found, (_, left, right) = outcome(name), ONE_SIDED[name]
    assert found.verdict == UNDECIDED, found.reason
    said = {0: "returns", SIGFPE: "is stopped by SIGFPE at .*", SIGSEGV: "is stopped by SIGSEGV at .*"}
    assert re.search(f"^with .* the left function {said[left]} and the right one {said[right]}", found.reason)
    # It took more than one run to get there: many inputs stop neither of the two, and on these they agree.
    assert sum(p.left.status == p.right.status == RETURNED for p in found.pairs) > 8


@pytest.mark.parametrize("name", ONE_SIDED)
def test_but_it_is_kept_as_a_finding(name):
    found, (_, left, right) = outcome(name), ONE_SIDED[name]
    assert found.counterexample is None and found.kind == "fault" and not found.contrast.doubt
    example, faults = found.contrast, (found.contrast.mismatch.left, found.contrast.mismatch.right)
    assert [fault.signal if fault else 0 for fault in faults] == [left, right]
    for fault, trace in zip(faults, (example.pair.left, example.pair.right), strict=True):
        assert fault == trace.fault and (fault is None or trace.last.location in fault.at or fault.at.startswith("+0x"))
    seen = {(r.engine, r.side): r.result for r in example.replays}
    for side, signal in (("left", left), ("right", right)):
        # The emulator finds a division without a result, but takes any address. No process can use the first page.
        assert seen["unicorn", side] == (SKIPPED if signal == SIGSEGV else AGREES)
        assert seen["native", side] == AGREES or (signal == 0 and seen["native", side] == SKIPPED)


@pytest.mark.parametrize("name", OTHERWISE)
def test_a_fault_hides_no_difference_on_another_input(name):
    found = outcome(name)
    assert found.verdict == DIFFERENT, found.reason
    pair = found.counterexample.pair
    assert pair.left.status == pair.right.status == RETURNED and not found.counterexample.doubt


@functools.cache
def endless():
    """The left function is stopped at once, and the right one goes on for as long as anybody watches."""
    data = copied_all("copy_all_from_anywhere")
    data["tests"] = {"values": {"P": [0x10001], "Q": [0x20000], "N": [1 << 60]}, "limit": 200}
    return compared(data)


def test_a_run_without_an_end_is_no_difference_to_a_fault():
    """Nobody knows whether the run that goes on would end in the same way."""
    found = endless()
    assert {(p.left.status, p.right.status) for p in found.pairs} == {(FAULTED, UNFINISHED), (RETURNED, RETURNED)}
    assert (found.verdict, found.counterexample) == (UNDECIDED, None), found.reason


@pytest.mark.parametrize("name", [*ALIKE, *OTHERWISE, "a run without an end"])
def test_there_is_a_finding_only_where_a_fault_tells_them_apart(name):
    found = endless() if name == "a run without an end" else outcome(name)
    assert (found.contrast is not None) == (name in OTHERWISE and OTHERWISE[name][1])
    assert found is not endless() or found.kind == "budget"


def test_a_fault_in_every_test_is_no_proof():
    found = run(from_mapping(pair("always_stopped", "always_stopped", {"X": "edi"}, 32), ROOT), find_bitwuzla(), jobs=3)
    assert found.verdict == UNDECIDED and "a fault stops both functions in every test" in found.reason


@functools.cache
def under_a_strict_contract(right):
    places = [words("source", "P", 4), words("target", "Q", 4)]
    return compared(described((X86, "faults.so", "copy"), (X86, "faults.so", right), {"P": 64, "Q": 64}, places, {"residues": [4, 0]}))


@pytest.mark.parametrize("right, said", [("copy_again", "a 16-byte access has to be aligned"), ("copy_anything", "safety failure in copy with")])
def test_a_strict_contract_allows_no_fault(right, said):
    found = under_a_strict_contract(right)
    assert found.verdict == UNDECIDED and found.kind == "safety" and said in found.reason, found.reason


def test_a_strict_contract_keeps_the_finding_too():
    assert under_a_strict_contract("copy_again").contrast is None  # both are stopped
    found = under_a_strict_contract("copy_anything").contrast
    assert not found.doubt and (found.mismatch.left.signal, found.mismatch.right) == (SIGSEGV, None)


# ------------------------------------------------------------------ evidence


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    folder = tmp_path_factory.mktemp("faults")
    for name in ("a division by zero", "the other fault comes first", "the remainder and a test for zero", "a divisor in memory"):
        bundle.write(outcome(name), from_mapping(described_as(name), ROOT), folder / name.replace(" ", "-"))
    return folder


def test_the_evidence_says_what_a_fault_means(saved):
    result = json.loads((saved / "a-division-by-zero" / "result.json").read_text())
    assert any("stops a function. That has to happen to both or to neither" in line for line in result["assumptions"])
    assert [c["status"] for c in result["claims"]] == ["proved", "not proved", "not proved"]
    events = [e for b in json.loads((saved / "a-division-by-zero" / "functions" / "left.json").read_text())["blocks"].values() for e in b["events"]]
    assert [e["signal"] for e in events if e["kind"] == "check"] == ["SIGFPE"]


def test_the_evidence_passes_a_full_recheck(saved, bitwuzla):
    assert recheck(saved / "a-division-by-zero", bitwuzla, jobs=3).accepted


def test_a_saved_fault_is_found_again(saved, capsys):
    folder = saved / "the-other-fault-comes-first"
    data = json.loads((folder / "fault.json").read_text())
    assert data["left"]["output"] == {"stopped by": "SIGSEGV", "at": "+0x0"}
    assert data["right"]["output"]["stopped by"] == "SIGFPE" and data["confirmed"]
    assert data["contrast"] == "the left function is stopped by SIGSEGV at +0x0 and the right one is stopped by SIGFPE at +0x7"
    again = rerun(bundle.read(folder), ("lifted", "unicorn", "native"), "fault.json")
    assert not again.problems and not again.doubt
    assert again.open == ["no independent engine has recorded what the left function loads and stores"]
    assert main(["replay", str(folder / "fault.json"), "--native"]) == 0
    tail = [f"reproduced: {data['contrast']}", *(f"still open: {line}" for line in again.open)]
    assert capsys.readouterr().out.splitlines()[-len(tail) :] == tail


def test_the_evidence_lists_every_load_up_to_the_fault(saved):
    data = json.loads((saved / "a-divisor-in-memory" / "fault.json").read_text())
    said, place = {(r["engine"], r["side"]): r for r in data["replayed on"]}, int(data["inputs"]["P"], 16)
    first, second = f"load 4 {place:#x}", f"load 4 {place + 4:#x}"
    back = {side: f"load 8 {int(data[side]['registers at entry']['rsp'], 16):#x}" for side in ("left", "right")}
    assert [said["unicorn", side]["accesses"] for side in ("left", "right")] == [[first, second], [second, back["right"]]]
    assert all("accesses" not in said["native", side] for side in ("left", "right"))
    assert data["still open"] == []


@pytest.mark.parametrize(
    "name, verdict, files",
    [("the-other-fault-comes-first", UNDECIDED, {"fault.json"}), ("the-remainder-and-a-test-for-zero", DIFFERENT, {"counterexample.json", "fault.json"})],
)
def test_the_finding_stands_next_to_the_verdict(saved, bitwuzla, name, verdict, files):
    folder = saved / name
    result, data = (json.loads((folder / file).read_text()) for file in ("result.json", "fault.json"))
    assert result["verdict"] == verdict and files == {"counterexample.json", "fault.json"} & {p.name for p in folder.iterdir()}
    assert result["findings"] == [{"kind": "signal contrast", "file": "fault.json", "what": data["contrast"], "confirmed": True}]
    assert [c["status"] for c in result["claims"]] == ["refuted" if verdict == DIFFERENT else "not proved", "not proved", "not proved"]
    report = recheck(folder, bitwuzla, jobs=3, engines=("lifted", "unicorn", "native"))
    assert report.accepted and report.verdict == verdict and report.contrast == data["contrast"] and not report.contrast_doubt


# ----------------------------------------------------------------- damaged


def resealed(folder, **files):
    """Change some files of a bundle, and make the digests fit."""
    for name, change in files.items():
        path = folder / f"{name}.json"
        data = json.loads(path.read_text())
        change(data)
        path.write_text(json.dumps(data))
    sealed = json.loads((folder / "manifest.json").read_text())
    here = (p for p in folder.rglob("*") if p.is_file() and p.name != "manifest.json")
    sealed["files"] = {p.relative_to(folder).as_posix(): bundle.digest(p) for p in here}
    (folder / "manifest.json").write_text(json.dumps(sealed))
    return folder


@pytest.fixture
def duplicate(saved, tmp_path):
    return lambda name="the-other-fault-comes-first": shutil.copytree(saved / name, tmp_path / name)


def test_a_fault_on_one_side_cannot_be_passed_off_as_a_difference(duplicate, bitwuzla):
    """This is what the tool itself used to write."""
    folder = duplicate()
    (folder / "fault.json").rename(folder / "counterexample.json")

    def as_a_difference(data):
        said = data.pop("contrast")
        assert "SIGSEGV" in said and "SIGFPE" in said
        data["first difference"] = {"what": "signal", "address": None, "left": "0xb", "right": "0x8"}

    def verdict(data):
        del data["findings"]
        data["verdict"], data["claims"][0]["status"] = DIFFERENT, "refuted"

    report = recheck(resealed(folder, counterexample=as_a_difference, result=verdict), bitwuzla, jobs=3)
    [problem] = report.problems
    assert problem.startswith("there are no two results on this input, because the left function is stopped by SIGSEGV")


def moved(data):
    """The same places for both functions, and P lies at a multiple of sixteen."""
    data["inputs"]["P"] = "0x100"
    for side in ("left", "right"):
        data[side]["registers at entry"]["rdi"] = "0x100"


@pytest.mark.parametrize(
    "change, said",
    [
        (lambda data: data["left"]["output"].update({"at": "+0x4"}), "the left function leaves something else"),
        (lambda data: data["right"]["output"].update({"stopped by": "SIGSEGV"}), "the right function leaves something else"),
        (moved, "the lifted functions do not differ on this input"),
        (lambda data: data["left"]["registers at entry"].update({"rdi": "0x100"}), "sample .* was set up wrongly: L.rdi = P does not hold"),
    ],
    ids=["another place", "another signal", "an input that stops nobody", "a register that is not the input"],
)
def test_an_altered_fault_is_noticed(duplicate, bitwuzla, change, said):
    report = recheck(resealed(duplicate(), fault=change), bitwuzla, jobs=3)
    assert not report.accepted and re.search(said, " ".join(report.problems)), report.problems


@pytest.mark.parametrize(
    "files",
    [
        {"result": lambda data: data.pop("findings")},
        {"result": lambda data: data["findings"][0].update({"confirmed": False})},
        {"fault": lambda data: data.update({"contrast": "the left function returns and the right one is stopped by SIGFPE at +0x7"})},
    ],
    ids=["not mentioned", "called unconfirmed", "told otherwise"],
)
def test_the_result_has_to_say_what_the_file_says(duplicate, bitwuzla, files):
    report = recheck(resealed(duplicate(), **files), bitwuzla, jobs=3)
    assert [p.partition("ValueError: ")[2] for p in report.problems] == ["the findings in result.json are not what fault.json says"]


def test_a_proof_cannot_have_such_a_finding(duplicate, bitwuzla):
    folder = duplicate("a-division-by-zero")
    fault = duplicate() / "fault.json"
    shutil.copyfile(fault, folder / "fault.json")
    found = bundle.findings(json.loads(fault.read_text())["contrast"], True)
    report = recheck(resealed(folder, result=lambda data: data.update({"findings": found})), bitwuzla, jobs=3)
    assert "the verdict is EQUIVALENT, but there is a fault.json" in report.problems
