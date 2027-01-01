"""R2 of the review of the first four pull requests: what a layout says about addresses.

A layout lets the checker leave a store out where it cannot be the one that a load sees. That is sound only if the
condition in the layout question means the same as the test that leaves the store out, for every distance there is.
"""

import itertools
import random

import pytest

from invexalign.model.contract import WITNESS
from invexalign.proof.aliasing import Layout, addresses, find_layout, settle, split
from invexalign.proof.rules import Obligation
from invexalign.smt.smtlib import Assertion
from invexalign.smt.solver import SAT, UNSAT, Budget
from invexalign.smt.terms import TRUE, add, and_, bv, eq, evaluate, ite, low, ne, not_, select, store, sub, ule, ult, var

TOP = 2**64
#: The least and the greatest signed 64-bit number.
FIRST, LAST = -(2**63), 2**63 - 1
P, Q = var("P", 64), var("Q", 64)
HEAP = var("M", "Heap")
TWO = [[0, 0], [1, 0]]


# ---------------------------------------------------- one way to write it down

GOOD = {"places": [[0, 0], [0, -8], [1, 0], [2, 0], [1, 4]], "gaps": [[0, 1, FIRST, -1], [0, 1, 1, LAST], [0, 2, 0, 0], [1, 2, -3, 3]]}
BAD = {
    "the end of the review": ({"places": TWO, "gaps": [[0, 1, 0, TOP]]}, "18446744073709551616 is not a signed 64-bit distance"),
    "one past the last distance": ({"places": TWO, "gaps": [[0, 1, 0, LAST + 1]]}, "9223372036854775808 is not a signed"),
    "one before the first distance": ({"places": TWO, "gaps": [[0, 1, FIRST - 1, 0]]}, "-9223372036854775809 is not a signed"),
    "an unsigned distance": ({"places": TWO, "gaps": [[0, 1, TOP - 4, TOP - 1]]}, "is not a signed"),
    "an offset that is too large": ({"places": [[0, 0], [0, LAST + 1]], "gaps": []}, "is not a signed"),
    "an offset that is too small": ({"places": [[0, 0], [0, FIRST - 1]], "gaps": []}, "is not a signed"),
    "a reversed gap": ({"places": TWO, "gaps": [[0, 1, 4, 0]]}, "the gap from 4 to 0 is empty"),
    "a boolean end": ({"places": TWO, "gaps": [[0, 1, 0, True]]}, "whole numbers"),
    "a boolean group": ({"places": [[0, 0], [True, 0]], "gaps": []}, "whole numbers"),
    "a fraction": ({"places": TWO, "gaps": [[0, 1, 0, 1.5]]}, "whole numbers"),
    "a whole number written as a fraction": ({"places": TWO, "gaps": [[0, 1, 0.0, 0]]}, "whole numbers"),
    "a number in quotes": ({"places": TWO, "gaps": [[0, 1, 0, "0"]]}, "whole numbers"),
    "an offset in quotes": ({"places": [[0, 0], [1, "0"]], "gaps": []}, "whole numbers"),
    "nothing for an end": ({"places": TWO, "gaps": [[0, 1, 0, None]]}, "whole numbers"),
    "a group that is not there": ({"places": TWO, "gaps": [[0, 2, 0, 0]]}, "between two groups"),
    "a group with a negative number": ({"places": TWO, "gaps": [[-1, 1, 0, 0]]}, "between two groups"),
    "a group and itself": ({"places": TWO, "gaps": [[1, 1, 1, 1]]}, "between two groups"),
    "the later group first": ({"places": TWO, "gaps": [[1, 0, 0, 0]]}, "between two groups"),
    "a number left out": ({"places": [[0, 0], [2, 0]], "gaps": []}, "numbered in order"),
    "no first group": ({"places": [[1, 0], [0, 0]], "gaps": []}, "numbered in order"),
    "a group that starts elsewhere": ({"places": [[0, 0], [1, 4]], "gaps": []}, "at offset 0"),
    "gaps that overlap": ({"places": TWO, "gaps": [[0, 1, 0, 4], [0, 1, 4, 8]]}, "do not overlap"),
    "gaps out of order": ({"places": TWO, "gaps": [[0, 1, 4, 8], [0, 1, 0, 0]]}, "in order"),
    "the same gap twice": ({"places": TWO, "gaps": [[0, 1, 0, 0], [0, 1, 0, 0]]}, "do not overlap"),
    "a gap with three numbers": ({"places": TWO, "gaps": [[0, 1, 0]]}, "a gap is four"),
    "a place with three numbers": ({"places": [[0, 0, 0]], "gaps": []}, "a place is two numbers"),
    "a gap that is a table": ({"places": TWO, "gaps": [{"0": 1}]}, "a gap is four"),
    "no gaps at all": ({"places": TWO}, "places and gaps"),
    "something else besides": ({"places": TWO, "gaps": [], "trust me": True}, "places and gaps"),
    "a list": ([TWO, []], "places and gaps"),
    "nothing": (None, "places and gaps"),
}


def test_a_layout_reads_back_as_it_was():
    layout = Layout.from_json(GOOD)
    assert layout.to_json() == GOOD and Layout.from_json(layout.to_json()) == layout


@pytest.mark.parametrize("name", BAD)
def test_nothing_else_is_a_layout(name):
    data, reason = BAD[name]
    with pytest.raises(ValueError, match=reason):
        Layout.from_json(data)


# ------------------------------------- the solver and the simplifier agree

ENDS = (FIRST, FIRST + 1, -5, -1, 0, 1, 4, LAST - 1, LAST)
NEAR = sorted({(end + step) % TOP for end in ENDS for step in (-1, 0, 1)})


def question(*known, run=(), goal=None, expect=UNSAT):
    """An obligation about nothing in particular."""
    known, run = (tuple(Assertion(t) for t in part) for part in (known, run))
    return Obligation("q", "output", "a question", known, run, goal and Assertion(goal), expect)


@pytest.mark.parametrize(("low_end", "high_end"), [(a, b) for a, b in itertools.product(ENDS, repeat=2) if a <= b])
def test_a_gap_means_the_same_to_both(low_end, high_end):
    """The condition for the solver, worked out for numbers, against the test that leaves stores out."""
    layout = Layout(((0, 0), (1, 0)), ((0, 1, low_end, high_end),))
    condition = and_(*layout.conditions([P, Q]))
    for distance in NEAR:
        for first in (0, 12, TOP - 3):
            apart = not evaluate(condition, {"P": first, "Q": (first + distance) % TOP})
            assert apart == (low_end <= (distance + 2**63) % TOP - 2**63 <= high_end)
            assert apart == layout.differ(0, 1, distance) == layout.differ(1, 0, -distance) == layout.differ(0, 1, distance - TOP)


def test_the_solver_reads_the_condition_in_the_same_way(bitwuzla):
    """The same at a few places, without our own arithmetic."""
    for low_end, high_end, distance in ((0, 0, 0), (0, 0, 1), (FIRST, FIRST, FIRST), (LAST, LAST, FIRST), (-1, 1, TOP - 1), (-1, 1, 2), (FIRST, LAST, 77)):
        layout = Layout(((0, 0), (1, 0)), ((0, 1, low_end, high_end),))
        asked = [Assertion(t) for t in (*layout.conditions([P, Q]), eq(Q, add(P, bv(distance, 64))))]
        assert bitwuzla.check(asked, Budget()).status == (UNSAT if layout.differ(0, 1, distance) else SAT)


def test_no_gap_can_hold_every_distance(bitwuzla):
    """The condition is false then, so its question is satisfiable whenever the contract is."""
    layout = Layout(((0, 0), (1, 0)), ((0, 1, FIRST, LAST),))
    where, _ = split(question(goal=ne(select(store(HEAP, P, bv(1, 8)), Q), bv(1, 8))), layout)
    assert bitwuzla.run_text(where.text(), Budget()).status == SAT


# ----------------------------------------------- the two functions of the review


def order_of_a_store_and_a_load():
    """Q is the second byte of the buffer. One side stores 0 there and loads it, the other loads first."""
    b, q = var("B", 64), var("Q", 64)
    second = add(b, bv(1, 64))
    left = select(store(HEAP, second, bv(0, 8)), q)
    return question(eq(q, second), goal=ne(left, select(HEAP, q)))


GAPS = {
    "none": ((), (UNSAT, SAT)),
    "where they are": (((0, 1, 0, 0),), (UNSAT, SAT)),  # q - b is 1, so distance 0 is indeed impossible
    "where the store is": (((0, 1, 1, 1),), (SAT, UNSAT)),
    "from there to the last distance": (((0, 1, 1, LAST),), (SAT, UNSAT)),
    "from the first distance on": (((0, 1, FIRST, 1),), (SAT, UNSAT)),
    "every distance": (((0, 1, FIRST, LAST),), (SAT, UNSAT)),
    "every distance but that one": (((0, 1, FIRST, 0), (0, 1, 2, LAST)), (UNSAT, SAT)),
}


@pytest.mark.parametrize("name", GAPS)
def test_a_store_that_the_load_sees_is_never_left_out(bitwuzla, name):
    gaps, answers = GAPS[name]
    asked = order_of_a_store_and_a_load()
    assert bitwuzla.run_text(asked.text(), Budget()).status == SAT
    assert [str(b.param) for b in addresses([a.term for a in asked.assertions])] == ["B", "Q"]
    parts = split(asked, Layout(((0, 0), (1, 0)), gaps))
    assert tuple(bitwuzla.run_text(part.text(), Budget()).status for part in parts) == answers


def test_the_gap_of_the_review_is_no_layout_at_all():
    """Its width is 2**64, which is 0 for the solver. The simplifier took it for every distance there is."""
    with pytest.raises(ValueError, match="is not a signed 64-bit distance"):
        Layout(((0, 0), (1, 0)), ((0, 1, 0, TOP),))


# ---------------------------------------------------- against the plain question


def random_question(draw):
    """Two short programs with loads and stores at addresses that may be equal, overlap, or lie at both ends of memory.

    Often the second does the same as the first in another order.
    """
    bases = [P, Q, var("R", 64)]
    places = [add(draw.choice(bases), bv(draw.choice((0, 1, 2, 4, -1, 2**63)), 64)) for _ in range(5)]
    steps = [_step(draw, places) for _ in range(draw.randint(1, 3))]
    others = draw.sample(steps, len(steps)) if draw.random() < 0.6 else [_step(draw, places) for _ in range(2)]
    heaps, sums = zip(_run(steps), _run(others), strict=True)
    facts = [
        eq(Q, add(P, bv(draw.choice((0, 1, 2, 3, TOP - 1, 2**63)), 64))),
        and_(*(ult(bv(16, 64), sub(sub(one, other), bv(-8, 64))) for one, other in itertools.combinations(bases, 2))),
        ule(bv(TOP - 4, 64), P),
        TRUE,
    ]
    wrong = ne(*sums) if draw.random() < 0.4 else ne(select(heaps[0], WITNESS), select(heaps[1], WITNESS))
    return question(*draw.sample(facts, 2), goal=wrong)


def _step(draw, places):
    """Load a byte, or store one, perhaps only under a condition."""
    if draw.random() < 0.3:
        return "load", draw.choice(places), None, TRUE
    guard = eq(var(draw.choice("gh"), 1), bv(1, 1)) if draw.random() < 0.3 else TRUE
    return "store", draw.choice(places), draw.choice((bv(draw.randrange(4), 8), var("x", 8), low(draw.choice(places), 8))), guard


def _run(steps):
    """The heap afterwards, and the sum of the loaded bytes."""
    heap, total = HEAP, bv(0, 8)
    for kind, place, value, guard in steps:
        if kind == "load":
            total = add(total, select(heap, place))
        else:
            heap = ite(guard, store(heap, place, value), heap)
    return heap, total


def random_layout(draw, asked):
    """Something that is a layout, true or not."""
    bases = addresses([a.term for a in asked.assertions])
    places, groups = [], 0
    for _ in bases:
        group = draw.randint(0, groups)
        places.append((group, 0 if group == groups else draw.choice((0, 1, 4, -1, FIRST, LAST))))
        groups = max(groups, group + 1)
    gaps = []
    for a, b in itertools.combinations(range(groups), 2):
        ends = sorted(draw.sample((FIRST, FIRST + 1, -4, -1, 0, 1, 4, LAST - 1, LAST), 2 * draw.randint(0, 2)))
        gaps += [(a, b, *pair) for pair in zip(ends[::2], ends[1::2], strict=True)]
    return Layout(tuple(places), tuple(gaps))


@pytest.mark.parametrize("seed", range(6))
def test_two_unsat_parts_never_stand_for_a_satisfiable_question(bitwuzla, seed):
    """Any layout at all, also a wrong one. If its question is unsat, the second part has the answer of the plain question."""
    draw = random.Random(f"layout {seed}")
    seen = set()
    for _ in range(12):
        asked = random_question(draw)
        plain = bitwuzla.run_text(asked.text(), Budget()).status
        found = find_layout(asked, bitwuzla, Budget())
        for layout in (*([found] if found else []), random_layout(draw, asked), random_layout(draw, asked)):
            where, placed = (bitwuzla.run_text(part.text(), Budget()).status for part in split(asked, layout))
            assert {plain, where, placed} <= {SAT, UNSAT}
            if where == UNSAT:
                assert placed == plain, (asked.text(), layout)
            seen.add((plain, where, placed))
    assert {plain for plain, where, _ in seen if where == UNSAT} == {SAT, UNSAT}  # both kinds are among them


# ---------------------------------------------------------- where it is of use


def test_a_layout_is_still_used_where_it_helps(bitwuzla):
    """Two stores in another order. The question compares memory, so it is asked in two parts, and both are unsat."""
    far, one, two = ult(bv(1, 64), sub(Q, P)), var("x", 8), var("y", 8)
    left, right = store(store(HEAP, P, one), Q, two), store(store(HEAP, Q, two), P, one)
    asked = question(far, goal=ne(select(left, WITNESS), select(right, WITNESS)))
    parts = settle(asked, bitwuzla, Budget())
    assert [p.answer.status for p in parts] == [UNSAT, UNSAT]
    assert parts[0].layout is None and parts[1].layout.gaps
    assert parts[1].text != asked.text()


def test_a_question_that_needs_sat_is_never_asked_in_two_parts(bitwuzla):
    """Otherwise a contract would count as possible because some layout of it is."""
    heaps = select(store(HEAP, P, bv(1, 8)), WITNESS), select(store(HEAP, Q, bv(1, 8)), WITNESS)
    asked = question(goal=ne(*heaps), expect=SAT)
    [answer] = settle(asked, bitwuzla, Budget())
    assert (answer.answer.status, answer.layout, answer.text) == (SAT, None, asked.text())
    with pytest.raises(ValueError, match="cannot be asked in two parts"):
        split(asked, Layout.from_json({"places": [[0, 0], [1, 0], [2, 0]], "gaps": []}))


def test_a_layout_for_other_addresses_is_refused():
    asked = question(goal=not_(eq(select(HEAP, P), bv(0, 8))))
    with pytest.raises(ValueError, match="the layout is for 2 addresses, but q has 1"):
        split(asked, Layout.from_json({"places": TWO, "gaps": []}))
