"""T12: the boundary of the contract, and what it says at each end."""

import itertools

import pytest
import toy

from invexalign.contract import WITNESS, Region
from invexalign.contract import _apart as separate
from invexalign.isa import AAPCS64, SYSV, find
from invexalign.machine import RETURNED, STACK, Access
from invexalign.smtlib import Assertion
from invexalign.solver import SAT, UNSAT, Budget
from invexalign.terms import TRUE, add, bv, eq, evaluate, not_, or_, ule, var, zext
from invexalign.traces import FOUND, Sample, observe

TOP = 2**64


def allowed(bitwuzla, base, count):
    problem = toy.problem()
    fixed = [Assertion(eq(toy.B_, bv(base, 64))), Assertion(eq(toy.N_, bv(count, 32)))]
    return bitwuzla.check([*problem.assumptions(), *fixed], Budget()).status


@pytest.mark.parametrize(
    ("base", "count", "answer"),
    [
        (0x1000, 5, SAT),
        (0x1002, 5, UNSAT),  # not aligned
        (TOP - 24, 5, SAT),  # ends four bytes below the top
        (TOP - 20, 5, UNSAT),  # ends exactly at 2**64, which the contract excludes
        (TOP - 16, 5, UNSAT),  # wraps
        (TOP - 4, 0, SAT),  # an empty buffer may sit anywhere aligned
        (0x100000000, 2**32 - 1, SAT),  # 16 GiB, no unrolling bound anywhere
        (TOP - 4 * (2**32 - 1), 2**32 - 1, UNSAT),
        (TOP - 4 * (2**32 - 1) - 4, 2**32 - 1, SAT),
    ],
)  # fmt: skip
def test_which_buffers_the_contract_allows(bitwuzla, base, count, answer):
    assert allowed(bitwuzla, base, count) == answer


@pytest.mark.parametrize(("base", "runs"), [(TOP - 24, True), (TOP - 20, False), (TOP - 16, False), (0x1002, False)])
def test_concrete_runs_respect_the_same_boundary(base, runs):
    pair = observe(toy.problem(), Sample("edge", FOUND, {"B": base, "N": 5}, {"buffer": bytes(20)}), 100)
    assert (pair is not None) == runs
    if runs:
        assert pair.left.status == pair.right.status == RETURNED


def test_extent_arithmetic_is_done_in_65_bits():
    region = Region("buffer", base=toy.B_, count=toy.N_, stride=4, align=4)
    values = {"B": TOP - 8, "N": 4}
    assert region.width == 65
    assert [evaluate(b, values) for b in region.bounds()] == [TOP - 8, TOP + 8]
    a = var("a", 64)
    inside = region.contains(a, 4)
    assert evaluate(inside, values | {"a": TOP - 4}) and not evaluate(inside, values | {"a": 0})


@pytest.mark.parametrize("stride", [1, 3, 4, 6, 8, 4096])
def test_every_stride_covers_exactly_its_bytes(stride):
    region = Region("buffer", base=toy.B_, count=toy.N_, stride=stride, align=1)
    for count in (0, 1, 7):
        values = {"B": 1000, "N": count}
        inside = [k for k in range(900, 1000 + 7 * stride + 50) if evaluate(region.contains(WITNESS, 1), values | {"k": k})]
        assert inside == list(range(1000, 1000 + count * stride))


def test_regions_and_ranges_that_touch_do_not_overlap():
    region = Region("buffer", base=toy.B_, count=toy.N_, stride=4, align=4)
    start, stop = var("s", 64), var("t", 64)
    clear = region.avoids(start, stop)

    def check(count, a, b):
        return evaluate(clear, {"B": 100, "N": count, "s": a, "t": b})

    assert check(5, 80, 100) and check(5, 120, 130)
    assert not check(5, 80, 101) and not check(5, 119, 130) and not check(5, 104, 108) and not check(5, 0, 999)
    assert check(0, 0, 999)


def two_regions():
    """One of 4-byte items and one of 6-byte items, with a 32-bit and a 64-bit count."""
    one = Region("p", base=var("P", 64), count=var("M", 32), stride=4, align=1)
    return one, Region("q", base=var("Q", 64), count=var("K", 64), stride=6, align=1)


def test_two_regions_are_apart_if_and_only_if_they_share_no_byte():
    """Counted byte by byte, also where a region goes past the last address and on from the first."""
    one, other = two_regions()
    apart, wrong = separate(one, other), []
    for (p, m), (q, k) in itertools.product(itertools.product((0, 5, 90, 100, 101, 124, TOP - 8, TOP - 1), (0, 1, 6)), repeat=2):
        bytes_ = [{(base + i) % TOP for i in range(count * stride)} for base, count, stride in ((p, m, 4), (q, k, 6))]
        if evaluate(apart, {"P": p, "M": m, "Q": q, "K": k}) != (not bytes_[0] & bytes_[1]):
            wrong.append((p, m, q, k))
    assert wrong == []


def test_two_regions_are_apart_if_one_ends_before_the_other_begins(bitwuzla):
    """Shown for all addresses and counts, wherever neither region wraps around. Ends are computed with room to spare."""
    one, other = two_regions()
    (start, end), (first, last) = one.bounds(), other.bounds()
    width = max(one.width, other.width)
    within = [Assertion(ule(e, bv(TOP, e.sort))) for e in (end, last)]
    ordered = or_(ule(zext(end, width), zext(first, width)), ule(zext(last, width), zext(start, width)))
    empty = or_(eq(one.count, bv(0, 32)), eq(other.count, bv(0, 64)))
    differs = not_(eq(separate(one, other), or_(ordered, empty)))
    assert bitwuzla.check([*within, Assertion(differs)], Budget()).status == UNSAT
    # The same question has an answer as soon as wrapping around is allowed.
    assert bitwuzla.check([Assertion(differs)], Budget()).status == SAT


# ------------------------------------------------------------------------ ABI


def test_the_two_calling_conventions():
    assert (SYSV.result, SYSV.return_slot, SYSV.stack_residue, SYSV.link_register) == ("rax", 8, 8, None)
    assert (AAPCS64.result, AAPCS64.return_slot, AAPCS64.stack_residue, AAPCS64.link_register) == ("x0", 0, 0, "x30")
    assert set(SYSV.callee_saved) == {"rbx", "rbp", "r12", "r13", "r14", "r15"}
    assert set(AAPCS64.callee_saved) == {f"x{n}" for n in range(19, 30)} | {f"d{n}" for n in range(8, 16)}
    assert SYSV.view("esi") == ("rsi", 32) and SYSV.view("r9d") == ("r9", 32) and SYSV.view("rdi") == ("rdi", 64)
    assert AAPCS64.view("w1") == ("x1", 32)
    assert SYSV.view("xmm3") == ("ymm3", 128) and AAPCS64.view("d8") == ("q8", 64) and AAPCS64.view("s0") == ("q0", 32)
    with pytest.raises(ValueError, match="not a register"):
        SYSV.view("zmm0")
    with pytest.raises(ValueError, match="no support for ABI"):
        find("x86_64", "win64")


def test_nothing_is_assumed_about_the_upper_half_of_a_32_bit_argument(bitwuzla):
    problem = toy.problem()
    entry = [Assertion(f.term) for f in (*problem.everywhere, *problem.at_entry)]
    junk = Assertion(eq(var("L.n", 64), bv(0xDEADBEEF00000002, 64)))
    clean = Assertion(eq(var("R.n", 64), bv(2, 64)))
    assert bitwuzla.check([*problem.assumptions(), *entry, junk, clean], Budget()).status == SAT


@pytest.mark.parametrize("stack", [0, 16, 4096])
def test_a_frame_ends_where_the_contract_says(stack):
    """An access that is larger than the frame is outside of it, also if the contract gives a function no stack at all."""
    problem = toy.problem(stack=stack)
    party = problem.parties[0]
    slot = party.abi.return_slot
    for kind, size in itertools.product(("load", "store"), (1, 2, 4, 8, 16, 32)):
        top = slot if kind == "load" else 0  # a function may read its return address, but not write it
        for offset in sorted({*range(-stack - 40, 8 - stack), *range(-40, 40)}):
            access = Access(0, "+0x0", kind, STACK, add(party.stack0, bv(offset, 64)), size, TRUE)
            inside = -stack <= offset and offset + size <= top
            for rule in (problem.in_frame, problem.permits):
                assert evaluate(rule(party, access), {party.stack0.param: 0x7FFF_0000_1000}) == inside, (rule.__name__, kind, size, offset)
