"""Functions that the processor stops, because an operand is misaligned or a division has no result.

Under a historical contract, a fault is one of the ways in which a function can end. If it stops one
of the two, it has to stop the other, with the same signal. A strict contract allows no fault at all.
In both cases, an input that stops only one of them shows that they differ.
"""

import copy
import functools
import json
import re
import shutil
from signal import SIGFPE, SIGSEGV

import pytest
from building import ARM, ROOT, X86, described, words

from invexalign import bundle
from invexalign.case import from_mapping
from invexalign.confirm import AGREES, SKIPPED
from invexalign.machine import FAULTED, RETURNED
from invexalign.recheck import recheck
from invexalign.replay import rerun
from invexalign.run import run
from invexalign.solver import find_bitwuzla
from invexalign.verify import DIFFERENT, EQUIVALENT, UNDECIDED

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


ALIGNED = {"assume": {"P is aligned": "(= ((_ extract 3 0) P) #x0)", "Q is aligned": "(= ((_ extract 3 0) Q) #x0)"}}

#: With whether a fault can stop them.
ALIKE = {
    "two misaligned operands": (copied("copy_again"), True),
    "the same in a loop": (copied_all("copy_all_by_pointer"), True),
    "a division by zero": (divided("divide_wider"), True),
    "a signed quotient that does not fit": (divided("divide_signed", "divide_signed"), True),
    "one fault after the other": (both("load_then_divide_again"), True),
    "aligned by contract": (copied("copy_anything", **ALIGNED), False),
    "a function that looks first": (copied("copy_if_aligned", "copy_if_aligned"), False),
    "aligned by contract on both processors": (copied("copy", on=(X86, ARM), **ALIGNED), False),
    "a test for zero": (divided("divide_or_zero", "divide_or_zero"), False),
}

#: With the signal on each side.
DIFFER = {
    "only the left one needs an aligned source": (copied("copy_from_anywhere"), SIGSEGV, 0),
    "only the right one needs an aligned target": (copied("copy", "copy_to_anywhere"), 0, SIGSEGV),
    "only one of them looks first": (copied("copy_if_aligned"), SIGSEGV, 0),
    "only one of them in a loop": (copied_all("copy_all_from_anywhere"), SIGSEGV, 0),
    "only one divides by zero": (divided("divide_or_zero"), SIGFPE, 0),
    "the other processor never stops": (copied("copy", on=(X86, ARM)), SIGSEGV, 0),
    "the smallest number divided by -1": (divided("divide_signed_wider", "divide_signed"), SIGFPE, 0),
    "the other fault comes first": (both("divide_then_load"), SIGSEGV, SIGFPE),
}

#: They stop alike, and otherwise differ in the result.
OTHERWISE = {
    "the bytes after those": copied("copy_the_next"),
    "the remainder": divided("remainder"),
}


@functools.cache
def outcome(name):
    data = OTHERWISE.get(name) or (ALIKE.get(name) or DIFFER.get(name))[0]
    return run(from_mapping(data, ROOT), find_bitwuzla(), jobs=3, engines=("lifted", "unicorn", "native"))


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


@pytest.mark.parametrize("name", DIFFER)
def test_a_fault_on_one_side_is_a_difference(name):
    found, (_, left, right) = outcome(name), DIFFER[name]
    assert found.verdict == DIFFERENT, found.reason
    example = found.counterexample
    assert (example.mismatch.what, example.mismatch.left, example.mismatch.right) == ("signal", left, right) and not example.doubt
    said = {0: "returns", SIGFPE: "is stopped by SIGFPE", SIGSEGV: "is stopped by SIGSEGV"}
    assert found.reason.endswith(f"the left function {said[left]} and the right one {said[right]}")
    seen = {(r.engine, r.side): r.result for r in example.replays}
    for side, signal in (("left", left), ("right", right)):
        # The emulator finds a division without a result, but takes any address. No process can use the first page.
        assert seen["unicorn", side] == (SKIPPED if signal == SIGSEGV else AGREES)
        assert seen["native", side] == AGREES or (signal == 0 and seen["native", side] == SKIPPED)


@pytest.mark.parametrize("name", OTHERWISE)
def test_an_equal_fault_hides_no_other_difference(name):
    found = outcome(name)
    assert found.verdict == DIFFERENT and found.counterexample.mismatch.what != "signal"


def test_a_fault_in_every_test_is_no_proof():
    found = run(from_mapping(pair("always_stopped", "always_stopped", {"X": "edi"}, 32), ROOT), find_bitwuzla(), jobs=3)
    assert found.verdict == UNDECIDED and "a fault stops both functions in every test" in found.reason


@pytest.mark.parametrize(
    "name, right, said", [("both", "copy_again", "a 16-byte access has to be aligned"), ("one", "copy_anything", "the left function is stopped by SIGSEGV")]
)
def test_a_strict_contract_allows_no_fault(name, right, said):
    places = [words("source", "P", 4), words("target", "Q", 4)]
    data = described((X86, "faults.so", "copy"), (X86, "faults.so", right), {"P": 64, "Q": 64}, places, {"residues": [4, 0]})
    found = run(from_mapping(data, ROOT), find_bitwuzla(), jobs=3, engines=("lifted", "unicorn", "native"))
    assert found.verdict == (UNDECIDED if name == "both" else DIFFERENT) and said in found.reason, found.reason


# ------------------------------------------------------------------ evidence


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    folder = tmp_path_factory.mktemp("faults")
    for name in ("a division by zero", "the other fault comes first"):
        found, data = outcome(name), (ALIKE.get(name) or DIFFER.get(name))[0]
        bundle.write(found, from_mapping(data, ROOT), folder / name.replace(" ", "-"))
    return folder


def test_the_evidence_says_what_a_fault_means(saved):
    result = json.loads((saved / "a-division-by-zero" / "result.json").read_text())
    assert any("stops a function. That has to happen to both or to neither" in line for line in result["assumptions"])
    assert [c["status"] for c in result["claims"]] == ["proved", "not proved", "not proved"]
    events = [e for b in json.loads((saved / "a-division-by-zero" / "functions" / "left.json").read_text())["blocks"].values() for e in b["events"]]
    assert [e["signal"] for e in events if e["kind"] == "check"] == ["SIGFPE"]


def test_the_evidence_passes_a_full_recheck(saved, bitwuzla):
    assert recheck(saved / "a-division-by-zero", bitwuzla, jobs=3).accepted


def test_a_saved_fault_is_found_again(saved):
    folder = saved / "the-other-fault-comes-first"
    data = json.loads((folder / "counterexample.json").read_text())
    assert data["left"]["output"] == {"stopped by": "SIGSEGV", "at": "+0x0"}
    assert data["right"]["output"]["stopped by"] == "SIGFPE" and data["first difference"] == {"what": "signal", "address": None, "left": "0xb", "right": "0x8"}
    again = rerun(bundle.read(folder), ("lifted", "unicorn", "native"))
    assert not again.problems and not again.doubt


def test_an_altered_ending_is_noticed(saved, tmp_path):
    folder = tmp_path / "altered"
    shutil.copytree(saved / "the-other-fault-comes-first", folder)
    path = folder / "counterexample.json"
    data = json.loads(path.read_text())
    for side, change in (("left", {"at": "+0x4"}), ("right", {"stopped by": "SIGSEGV"})):
        other = copy.deepcopy(data)
        other[side]["output"] |= change
        path.write_text(json.dumps(other))
        found = rerun(bundle.read(folder), ("lifted",))
        assert any(re.search(f"the {side} function leaves something else", p) for p in found.problems)
