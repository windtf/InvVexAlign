"""N06, and the parts of sections 6.1 and 6.3 about stack frames: pointers that wait in a frame, and registers that belong to the caller.

The programs are fixtures/src/frames.c, fixed.c and arrays.c. ``add_up_in_the_frame`` and
``sum_in_the_frame`` are compiled without optimisation, so every variable lives in the frame and
every use loads it again. On both ISAs the frame pointer is set in one block and used in others.
"""

import pytest
from building import ARM, ONCE, X86, case, verdict, words

from invexalign.alignment.verify import _planned_runs
from invexalign.execution.confirm import AGREES
from invexalign.model import isa
from invexalign.model.machine import STACK, Load, Store
from invexalign.model.traces import SMALL, TRAINING, Sample, TestPlan, plan_samples, smaller
from invexalign.proof.outcome import DIFFERENT, EQUIVALENT, UNDECIDED, Outcome, Settings
from invexalign.smt.solver import find_bitwuzla
from invexalign.smt.terms import var, variables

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
    "global lost": summing("sum_later", "sum_lost", search=ONCE),
    "global lost, AArch64": summing("sum_later", "sum_lost", ARM, search=ONCE),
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


@pytest.mark.parametrize(
    ("name", "frame", "facts"),
    [
        ("pointers in the frame", "rbp", {"R.rbp = R.rsp0 - 8", "R.stack[-8] = R.rbp0", "R.stack[0] = R.return"}),
        ("pointers in the frame, AArch64", "x29", {"R.x29 = R.sp0 - 16", "R.stack[-16] = R.x290", "R.stack[-8] = R.x300"}),
    ],
    ids=["x86-64", "AArch64"],
)  # fmt: skip
def test_pointers_wait_in_a_frame_from_one_block_to_the_next(name, frame, facts):
    """The proof has to find out where the frame pointer points, and which slot holds which pointer."""
    assert outcome(name).verdict == EQUIVALENT, outcome(name).reason
    function, found = right_of(name)
    assert facts | {"R.stack[-24] = T", "R.stack[-32] = P"} <= found
    blocks, before = function.blocks.items(), var(frame, 64)
    setting = {at for at, block in blocks for leave in block.exits if leave.registers.get(frame, before) is not before}
    using = {at for at, block in blocks for event in block.events if isinstance(event, Load | Store) and frame in variables(event.address)}
    assert setting and using - setting


@pytest.mark.parametrize("name", ["global at the end", "global by way of the frame", "global by way of the frame, AArch64"])
def test_a_global_gets_its_new_value_at_the_end(name):
    """Every round reads a constant and a variable through an index. The sum is in memory all the time, in a register, or in the frame."""
    found = outcome(name)
    assert found.verdict == EQUIVALENT, found.reason
    for party in found.problem.parties:
        assert party.function.tables, "the constants are read through an index"
        stores = [e for block in party.function.blocks.values() for e in block.events if isinstance(e, Store) and e.region != STACK]
        assert len(stores) == 1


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
    empty = Outcome(UNDECIDED, "", "", problem, settings)
    [pair] = _planned_runs(empty, [long], long.split)
    assert pair.finished and not empty.endless and pair.sample.id == f"{long.id}-small"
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
