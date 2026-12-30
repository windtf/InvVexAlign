"""N06, and the parts of sections 6.1 and 6.3 about stack frames: pointers that wait in a frame, and registers that belong to the caller.

The programs are fixtures/src/frames.c, fixed.c and arrays.c. ``add_up_in_the_frame`` and
``sum_in_the_frame`` are compiled without optimisation, so every variable lives in the frame and
every use loads it again. On both ISAs the frame pointer is set in one block and used in others.
"""

import pytest
from building import ARM, X86, case, verdict, words

from invexalign import isa
from invexalign.confirm import AGREES
from invexalign.outcome import Settings
from invexalign.solver import find_bitwuzla
from invexalign.traces import SMALL, TRAINING, Sample, TestPlan, plan_samples, smaller
from invexalign.verify import DIFFERENT, EQUIVALENT, UNDECIDED, _planned_runs

LAST = 0x500050
PLACES = [{"name": name, "address": at, "count": 4, "stride": 4, "align": 4} for name, at in (("before", 0x500020), ("after", 0x500040), ("last", LAST))]
FEW = {"values": {"N": [0, 1, 2, 3, 4, 5, 6, 8, 9, 13]}}


def summing(left, right, on=X86, **more):
    return lambda: case((X86, "fixed", left), (on, "fixed", right), {"N": 32}, PLACES, **{"tests": FEW, **more})


def adding(right, on, file="frames.so"):
    inputs, regions = {"T": 64, "P": 64, "N": 32}, [words("p", "P", "N"), words("total", "T", 1)]
    return lambda: case((X86, "arrays.so", "add_up"), (on, file, right), inputs, regions)


def twice(right, on=X86):
    return lambda: case((X86, "frames.so", "twice"), (on, "frames.so", right), {"X": 64}, [], returns=64)


CASES = {
    "pointers in the frame": adding("add_up_in_the_frame", X86),
    "pointers in the frame, AArch64": adding("add_up_in_the_frame", ARM),
    "global at the end": summing("sum_in_place", "sum_later"),
    "global by way of the frame": summing("sum_later", "sum_in_the_frame"),
    "global by way of the frame, AArch64": summing("sum_in_place", "sum_in_the_frame", ARM),
    "global lost": summing("sum_later", "sum_lost"),
    "global lost, AArch64": summing("sum_later", "sum_lost", ARM),
    "saved": twice("twice_and_a_saved_register"),
    "saved, AArch64": twice("twice_and_a_saved_register", ARM),
    "another register": twice("twice_with_another_register"),
    "another register, AArch64": twice("twice_with_another_register", ARM),
    "rbx lost": twice("twice_and_a_lost_register"),
    "x19 lost": twice("twice_and_a_lost_register", ARM),
    "d8 lost": twice("twice_without_d8", ARM),
}


def outcome(name):
    return verdict(CASES[name])


def right_of(name):
    """The function on the right, and the text of all facts that hold at some place in both programs."""
    found = outcome(name)
    return found.problem.parties[1].function, {fact.text for facts in found.attempt.refined.invariants.values() for fact in facts}


# ---------------------------------------------------------------- frames


@pytest.mark.parametrize("name", ["global lost", "global lost, AArch64"])
def test_a_lost_update_of_a_global_is_found(name):
    found = outcome(name)
    assert found.verdict == DIFFERENT, found.reason
    example = found.counterexample
    assert example.mismatch.address in range(LAST, LAST + 4) and "of last" in example.mismatch.what
    assert example.pair.sample.inputs["N"] >= 4
    assert not example.doubt and {r.engine for r in example.replays if r.result == AGREES} >= {"unicorn"}


# -------------------------------------------- registers that belong to the caller


@pytest.mark.parametrize("name", ["saved", "saved, AArch64"])
def test_a_register_that_was_saved_is_intact(name):
    found = outcome(name)
    assert found.verdict == EQUIVALENT, found.reason
    register = "x19" if "AArch64" in name else "rbx"
    [proved] = [c for c in found.attempt.checked if f"R preserves {register}" in c.obligation.purpose]
    assert proved.holds


@pytest.mark.parametrize(("name", "register"), [("rbx lost", "rbx"), ("x19 lost", "x19"), ("d8 lost", "d8")])
def test_a_register_that_the_caller_relies_on_has_to_survive(name, register):
    """The results agree, so this is no difference. But the claim that was asked for does not hold either."""
    found = outcome(name)
    assert (found.verdict, found.kind) == (UNDECIDED, "output")
    assert f"R preserves {register}" in found.reason
    assert [c.obligation.purpose.rpartition(": ")[2] for c in found.attempt.failures] == [f"R preserves {register}"]


@pytest.mark.parametrize("name", ["another register", "another register, AArch64"])
def test_a_register_that_nobody_relies_on_may_change(name):
    """All of xmm8 on Linux, and on AArch64 the upper half of v8, whose lower half has to survive."""
    found = outcome(name)
    assert found.verdict == EQUIVALENT, found.reason
    right = found.problem.parties[1]
    assert {"another register": "ymm8", "another register, AArch64": "q8"}[name] in right.function.used
    kept = [c for c in found.attempt.checked if "R preserves d8" in c.obligation.purpose]
    assert len(kept) == (right.abi.isa == ARM)


def test_the_registers_of_the_caller_are_those_of_the_calling_conventions():
    """Section 3.2.1 of the System V supplement for x86-64, and sections 6.1.1 and 6.1.2 of the AArch64 one."""
    assert set(isa.SYSV.callee_saved) == {"rbx", "rbp", "r12", "r13", "r14", "r15"}
    assert set(isa.AAPCS64.callee_saved) == {*(f"x{n}" for n in range(19, 30)), *(f"d{n}" for n in range(8, 16))}


# --------------------------------------------------- tests that take too long


def test_a_test_that_takes_too_long_gives_way_to_a_smaller_one():
    """Left to itself, the plan takes corner cases and random numbers, and most of them are four billion rounds or so."""
    problem = outcome("global at the end").problem
    settings = Settings(find_bitwuzla())
    long = next(s for s in plan_samples(problem, settings.plan) if s.inputs["N"] >= 1 << 31)
    [pair] = _planned_runs(problem, [long], settings)
    assert pair.finished and pair.sample.id == f"{long.id}-small"
    assert pair.sample.inputs == {"N": long.inputs["N"] % SMALL} and pair.sample.contents == long.contents


def test_what_the_plan_itself_chose_does_not_change():
    problem = outcome("global at the end").problem
    sample = Sample("a", TRAINING, {"N": 1 << 31})
    assert [s.inputs["N"] for s in smaller(problem, TestPlan(), sample)] == [(1 << 31) % SMALL]
    assert list(smaller(problem, TestPlan(values={"N": (1 << 31,)}), sample)) == []


def test_where_a_region_lies_and_how_long_it_is_do_not_change():
    problem = outcome("pointers in the frame").problem
    sample = Sample("a", TRAINING, {"T": 1 << 40, "P": 1 << 41, "N": 1 << 31})
    assert list(smaller(problem, TestPlan(), sample)) == []
