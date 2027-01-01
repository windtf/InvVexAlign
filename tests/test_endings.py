"""Contracts that end just before the return, and tests that need help to end at all.

The original does not know what a return does. Its claim ends just before it, so it also compares code
that loses its stack pointer or its return address. A historical contract can say the same with
``ends = "before the return"``. It can also give a function some of its caller's stack to use.

A loop over a string ends only where memory has a zero, and random memory has none for a long time.
The solver finds inputs of short runs then. And where a function reads only the lower half of a
register, some tests put something above it, as a caller may.
"""

import copy
import functools
import json
import re

import pytest
from building import ARM, ROOT, X86, above_the_code, altered, described, relift

from invexalign import bundle
from invexalign.case import CaseError, MemoryPlan, from_mapping
from invexalign.confirm import AGREES
from invexalign.learn import Value, _linear
from invexalign.machine import RETURNED
from invexalign.recheck import recheck
from invexalign.replay import rerun
from invexalign.run import run
from invexalign.solver import find_bitwuzla
from invexalign.terms import var
from invexalign.verify import DIFFERENT, ENOUGH, EQUIVALENT, UNDECIDED

REGISTERS = {X86: ("rdi", "rsi", "rax", "rsp"), ARM: ("x0", "x1", "x0", "sp")}
BEFORE = {"ends": "before the return"}
#: The first 16 bytes from the stack pointer on are the return address and what the callers of these functions keep there.
ABOVE = {**BEFORE, "stack_above": 32}
BOTH = {"x86-64": (X86, X86), "AArch64": (ARM, ARM), "x86-64 and AArch64": (X86, ARM)}


def pair(left, right, on, inputs=("X",), returns=True, pointer="kept", tests=None, **contract):
    """What the case file says about two functions. The stack pointer is ``kept``, ``lost``, or ``compared``."""
    data = described((on[0], "ends.so", left), (on[1], "ends.so", right), {}, [], profile="historical")
    compared = ("SP",) if pointer == "compared" else ()
    wide = ("OUT",) if returns else ()
    data["contract"] |= {"inputs": dict.fromkeys((*inputs, *compared), 64), "results": dict.fromkeys((*wide, *compared), 64), **contract}
    if compared and ARM in on:  # or else a store could be a fault
        data["contract"]["assume"] = {"the stack is aligned": "(= ((_ extract 3 0) SP) #x0)"}
    for side, isa in zip(("left", "right"), on, strict=True):
        first, second, out, top = REGISTERS[isa]
        stack = {"SP": top} if compared else {}
        data[side]["arguments"] = dict(zip(inputs, (first, second), strict=False)) | stack
        data[side]["results"] = dict.fromkeys(wide, out) | stack
        if pointer != "kept":
            data[side]["clobbers"] = [top]
    return data | ({"tests": tests} if tests else {})


def filling(right, on, **contract):
    return pair("fill_by_index", right, on, ("P", "N"), returns=False, tests={"values": {"N": [0, 1, 2, 3, 5, 9]}}, **contract)


PROVED = {
    **{f"left on the stack, {isa}": pair("leave_on_top", "leave_by_moving", BOTH[isa], pointer="compared", **BEFORE) for isa in ("x86-64", "AArch64")},
    **{
        f"left on one stack for both, {isa}": pair("leave_on_top", "leave_by_moving", BOTH[isa], pointer="compared", frames="shared", **BEFORE)
        for isa in ("x86-64", "AArch64")
    },
    "another stack pointer that nobody compares": pair("leave_on_top", "leave_lower", BOTH["x86-64"], pointer="lost", **BEFORE),
    **{f"two ways out, {isa}": pair("twice_by_cases", "twice_and_lost", on, pointer="lost", **BEFORE) for isa, on in BOTH.items()},
    "in the caller's part of the stack": pair("keep_above", "keep", BOTH["x86-64"], **ABOVE),
    "in the caller's part of the stack, x86-64 and AArch64": pair("keep_above", "keep", BOTH["x86-64 and AArch64"], **ABOVE),
    "over the return address": pair("keep_over_the_return", "keep", BOTH["x86-64"], **ABOVE),
    "from the caller, on one stack for both": pair("read_above", "read_above_again", BOTH["x86-64"], (), frames="shared", **ABOVE),
    **{f"the first zero, {isa}": pair("find_zero", "find_zero_by_index", on, ("P",)) for isa, on in BOTH.items()},
    **{f"N bytes, {isa}": filling("fill_by_pointer", on, assume=above_the_code("P")) for isa, on in BOTH.items()},
}

DIFFER = {
    **{f"another stack pointer, {isa}": (pair("leave_on_top", "leave_lower", BOTH[isa], pointer="compared", **BEFORE), "SP") for isa in ("x86-64", "AArch64")},
    **{f"one way out is wrong, {isa}": (pair("twice_by_cases", "twice_but_at_five", on, **BEFORE), "OUT") for isa, on in BOTH.items()},
    **{f"from the caller, {isa}": (pair("read_above", "read_above_again", on, (), **ABOVE), "OUT") for isa, on in BOTH.items()},
    **{f"the second zero, {isa}": (pair("find_zero", "find_zero_late", on, ("P",)), "OUT") for isa, on in BOTH.items()},
    **{f"all of N, {isa}": (filling("fill_unless_large", on), "the byte") for isa, on in BOTH.items()},
}

OPEN = {
    "after the return": (pair("leave_on_top", "leave_by_moving", BOTH["x86-64"]), "a wrong return in leave_on_top .* not back to its caller"),
    "after the return, AArch64": (pair("twice_by_cases", "twice_and_lost", BOTH["AArch64"]), "a wrong return in twice_and_lost .* not back to its caller"),
    "a stack pointer that should be kept": (pair("leave_on_top", "leave_lower", BOTH["x86-64"], **BEFORE), "restores the stack pointer"),
    "nothing above": (pair("keep_above", "keep", BOTH["x86-64"], **BEFORE), "safety failure in keep_above .* outside the stack region"),
    "nothing below": (
        pair("leave_on_top", "keep", BOTH["x86-64"], pointer="lost", stack=0, **BEFORE),
        "safety failure in leave_on_top .* outside the stack region",
    ),
}


@functools.cache
def outcome(name):
    data = PROVED.get(name) or (DIFFER.get(name) or OPEN[name])[0]
    return run(from_mapping(data, ROOT), find_bitwuzla(), jobs=3, engines=("lifted", "unicorn", "native"))


@pytest.mark.parametrize("name", PROVED)
def test_equal_up_to_the_end_of_the_claim(name):
    assert outcome(name).verdict == EQUIVALENT, outcome(name).reason


@pytest.mark.parametrize("name", DIFFER)
def test_different_at_the_end_of_the_claim(name):
    found, what = outcome(name), DIFFER[name][1]
    assert found.verdict == DIFFERENT, found.reason
    example = found.counterexample
    assert not example.doubt and example.mismatch.what.startswith(what)
    assert {r.side for r in example.replays if r.result == AGREES and r.engine != "lifted"} == {"left", "right"}


@pytest.mark.parametrize("name", OPEN)
def test_nothing_is_claimed(name):
    (_, words), found = OPEN[name], outcome(name)
    assert found.verdict == UNDECIDED and re.search(words, found.reason), found.reason


def test_a_function_without_a_frame_has_none():
    """With no bytes of stack, there once were nearly 2^64 of them."""
    data = pair("keep", "keep", BOTH["x86-64"], stack=0, **BEFORE)
    assert run(from_mapping(data, ROOT), find_bitwuzla()).verdict == EQUIVALENT
    for words in ("leave_on_top", "keep_above"):
        data = pair(words, "keep", BOTH["x86-64"], pointer="lost", stack=0, **BEFORE)
        assert run(from_mapping(data, ROOT), find_bitwuzla(), engines=("lifted",)).verdict == UNDECIDED


# ----------------------------------------------------------- tests that end


@pytest.mark.parametrize("isa", BOTH)
def test_the_solver_finds_runs_that_end(isa, tmp_path):
    """In random memory, the next zero is some billion words away. Both functions run on, and that says nothing."""
    name = f"the first zero, {isa}"
    found = outcome(name)
    asked = [p for p in found.pairs if "-asked-" in p.sample.id]
    assert found.endless and len(asked) >= ENOUGH
    assert not {p.sample.id for p in found.pairs} & {*found.endless}
    # They are not all alike: some see the zero at once, and others go round first.
    assert len({len(p.left.snapshots) for p in asked}) > 2
    bundle.write(found, from_mapping(PROVED[name], ROOT), tmp_path / "kept")
    said = json.loads((tmp_path / "kept" / "result.json").read_text())
    assert said["counters"]["tests without an end"] == found.endless


def test_a_run_that_ends_on_one_side_only_is_never_left_out():
    data = described((X86, "promises.so", "two_at_five"), (X86, "promises.so", "stuck_at_five"), {"X": 64}, [], profile="historical", returns=32)
    found = run(from_mapping(data | {"tests": {"values": {"X": [3, 4, 5]}}}, ROOT), find_bitwuzla(), engines=("lifted",))
    assert found.verdict == UNDECIDED and not found.endless
    at_five = {(p.left.status, p.right.status) for p in found.pairs if p.sample.inputs["X"] == 5}
    assert len(at_five) == 1 and at_five.pop()[0] == RETURNED and "a run did not finish in stuck_at_five" in found.reason


# ------------------------------------------------ what is above an int


@pytest.mark.parametrize("isa", BOTH)
def test_some_tests_have_something_above_an_int(isa):
    found = outcome(f"N bytes, {isa}")
    assert [item.name for item in found.problem.halved()] == ["N"]
    planned = [p.sample.inputs["N"] for p in found.pairs if "-asked-" not in p.sample.id]
    above = [n >> 32 != 0 for n in planned]
    assert any(above) and not all(above)
    assert all(n % 2**32 in (0, 1, 2, 3, 5, 9) for n in planned)
    assert not outcome("from the caller, on one stack for both").problem.halved()


def test_the_contract_can_say_that_nothing_is_above_an_int():
    data = filling("fill_unless_large", BOTH["x86-64"], assume={"N is an int": "(= ((_ extract 63 31) N) (_ bv0 33))", **above_the_code("P")})
    found = run(from_mapping(data, ROOT), find_bitwuzla(), jobs=3)
    assert found.verdict == EQUIVALENT, found.reason
    assert not any(p.sample.inputs["N"] >> 31 for p in found.pairs)


def test_a_coincidence_does_not_hide_a_copy():
    """Three runs say little about five values. That the last one is always 7 more than the second one still shows."""
    values = [Value(name, var(name, 32)) for name in ("a", "b", "c", "d", "e")]
    rows = [[0x1234_5678, 0x9ABC_DEF0, 3, 0x7777_1111, 0x9ABC_DEF7], [0x0BAD_CAFE, 0x1111_2222, 5, 0x0F0F_0F0F, 0x1111_2229]]
    rows.append([0x5EED_5EED, 0xFFFF_FFFC, 9, 0x3141_5926, 3])
    assert "e = b + 7" in [fact.text for fact in _linear(values, rows, 32)]


# ------------------------------------------------------------ the evidence

KEPT = [
    "left on the stack, x86-64",
    "left on the stack, AArch64",
    "another stack pointer that nobody compares",
    "two ways out, x86-64 and AArch64",
    "in the caller's part of the stack",
    "from the caller, on one stack for both",
    "another stack pointer, x86-64",
    "another stack pointer, AArch64",
    "one way out is wrong, x86-64 and AArch64",
    "from the caller, x86-64",
]


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    folder = tmp_path_factory.mktemp("endings")

    @functools.cache
    def one(name):
        place = folder / str(KEPT.index(name))
        bundle.write(outcome(name), from_mapping(PROVED.get(name) or DIFFER[name][0], ROOT), place)
        return place

    return one


@pytest.mark.parametrize("name", [name for name in KEPT if name in PROVED])
def test_the_evidence_survives_a_full_recheck(saved, name, bitwuzla):
    report = recheck(saved(name), bitwuzla, lifter=relift)
    assert report.accepted and report.regenerated, report.problems


@pytest.mark.parametrize("name", [name for name in KEPT if name in DIFFER])
def test_a_saved_difference_can_be_run_again(saved, name):
    again = rerun(bundle.read(saved(name)), ("lifted", "unicorn", "native"))
    assert not again.problems and not again.doubt
    assert {r.side for r in again.replays if r.result == AGREES and r.independent} == {"left", "right"}


CHANGED = {
    "the claim goes further": ("two ways out, x86-64 and AArch64", lambda c: c["contract"].update(ends="after the return")),
    "less of the caller's stack": ("in the caller's part of the stack", lambda c: c["contract"].update(stack_above=0)),
    "the stack pointer is kept": ("another stack pointer that nobody compares", lambda c: c["right"].pop("clobbers")),
}


@pytest.mark.parametrize("name", CHANGED)
def test_a_changed_ending_is_found_out(saved, tmp_path, name, bitwuzla):
    which, change = CHANGED[name]
    folder = altered(saved(which), tmp_path / "changed", ("case.json", change))
    try:
        report = recheck(folder, bitwuzla)
    except bundle.BundleError:
        return
    assert not report.accepted and report.problems


# ----------------------------------------------------------- the case file

REFUSED = {
    "a strict contract that ends early": (lambda c: c.update(profile="strict"), "only a historical contract"),
    "the caller's stack after a return": (lambda c: c.update(ends="after the return", stack_above=32), "unknown setting"),
    "half a slot": (lambda c: c.update(stack_above=24), "multiple of 16"),
    "some other ending": (lambda c: c.update(ends="at the return"), "must be after the return or before the return"),
    "the caller's stack without an ending": (lambda c: (c.pop("ends"), c.update(stack_above=32)), "unknown setting"),
}


@pytest.mark.parametrize("name", REFUSED)
def test_a_wrong_ending_is_refused(name):
    alter, message = REFUSED[name]
    data = copy.deepcopy(PROVED["two ways out, x86-64"])
    alter(data["contract"])
    with pytest.raises(CaseError, match=message):
        from_mapping(data, ROOT)


def test_the_bounded_mode_refuses_such_an_ending():
    case = from_mapping(PROVED["two ways out, x86-64"], ROOT)
    found = run(case.__class__(**{**case.__dict__, "memory": MemoryPlan("bounded", 16)}), find_bitwuzla())
    assert (found.verdict, found.kind) == (UNDECIDED, "bounded") and "bounded memory mode" in found.reason
