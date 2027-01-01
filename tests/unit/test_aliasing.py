"""Facts about addresses make questions about memory short. Each fact is proved first, and the plain question has to give the same answer."""

import random
from collections import Counter
from dataclasses import replace
from itertools import permutations

import pytest

from invexalign.model.contract import WITNESS
from invexalign.proof import aliasing
from invexalign.proof.aliasing import Layout, addresses, find_layout, settle, split
from invexalign.proof.rules import Obligation, with_laws
from invexalign.smt import floats
from invexalign.smt.smtlib import Assertion
from invexalign.smt.solver import SAT, UNSAT, Budget
from invexalign.smt.terms import (
    FALSE,
    HEAP,
    TRUE,
    HeapValue,
    add,
    and_,
    apply,
    bv,
    bvxor,
    concat,
    eq,
    evaluate,
    extract,
    low,
    ne,
    not_,
    or_,
    postorder,
    read,
    select,
    shl,
    signed,
    store,
    ule,
    ult,
    var,
    variables,
    write,
)  # fmt: skip

P, Q, N, V, W = (var(name, 64) for name in "PQNVW")
#: What the two sides start with. Each has names of its own.
OWN = {f"{side}.{name}": var(f"{side}.{name}", 64) for side in "LR" for name in "pqnvw"}
HEAPS = {side: var(f"{side}.public", HEAP) for side in "LR"}
SAME = [eq(OWN[f"{side}.{name}"], common) for side in "LR" for name, common in zip("pqnvw", (P, Q, N, V, W), strict=True)]
SAME_MEMORY = eq(HEAPS["L"], HEAPS["R"])
SIZES = (1, 2, 4, 8, 16)


def question(known, run, goal):
    note = "part of the test"
    return Obligation("q", "output", "a test", tuple(Assertion(k, note) for k in known), tuple(Assertion(r, note) for r in run), Assertion(goal, "goal"))


def wide(side, size):
    """A value of that many bytes."""
    v, w = OWN[f"{side}.v"], OWN[f"{side}.w"]
    return low(v, 8 * size) if size <= 8 else concat(w, v)


def test_the_first_address_of_a_group_is_always_known_before_the_others():
    """A group takes its name from its first address. The questions are rewritten in the order in which the addresses were found, so it is there in time."""
    pointer = read(HEAPS["R"], OWN["R.p"], 8)
    loads = [select(HEAPS["L"], base) for base in (OWN["L.p"], add(OWN["L.q"], OWN["L.n"]), pointer)]
    zero = bv(0, 8)
    for one, *others in permutations([eq(load, zero) for load in loads]):
        asked = question([one], others[:1], others[1])
        bases = addresses([a.term for a in asked.assertions])
        _, rewritten = split(asked, Layout(tuple((0, 8 * number) for number in range(len(bases)))))
        found = {t.args[1] for a in (*rewritten.known, *rewritten.run[:1], rewritten.goal) for t in postorder(a.term) if t.op == "select"}
        assert found and all(address is bases[0] or address.args[0] is bases[0] for address in found)


# ------------------------------------------------------------- random programs


class Program:
    """Some stores and loads that one side makes in one order, and the other in another order or in other pieces."""

    def __init__(self, seed):
        self.draw = draw = random.Random(seed)
        #: What is known about the two arrays.
        distance = bv(draw.randrange(-20, 40), 64)
        self.about = draw.choice([
            [], [eq(Q, add(P, distance))], [ule(P, Q), ule(Q, add(P, bv(12, 64)))],
            [ult(P, bv(1 << 62, 64)), ule(add(P, bv(64, 64)), Q), ult(Q, bv(1 << 63, 64)), ult(N, bv(8, 64))],
        ])  # fmt: skip
        self.steps = [self._step() for _ in range(draw.randrange(2, 5))]
        #: How the right side differs: not at all, in the order of its stores, or in the value of one.
        self.change = draw.choice(["nothing", "order", "value"])
        #: Whether the left side is one store ahead when the question begins.
        self.ahead = draw.random() < 0.4

    def _step(self):
        draw = self.draw
        size = draw.choice(SIZES)
        # A number that is loaded, changed and put back needs to fit into a register.
        return {
            "size": size, "array": draw.choice("pq"), "offset": draw.randrange(0, 24), "index": draw.random() < 0.4, "guarded": draw.random() < 0.3,
            "loads": size <= 8 and draw.random() < 0.5, "halves": size > 1 and draw.random() < 0.4,
        }  # fmt: skip

    def _address(self, side, step, array=None):
        address = add(OWN[f"{side}.{array or step['array']}"], bv(step["offset"], 64))
        return add(address, shl(OWN[f"{side}.n"], bv(2, 64))) if step["index"] else address

    def _run(self, side, heap, steps, wrong=None):
        for number, step in steps:
            address, size = self._address(side, step), step["size"]
            value = wide(side, size)
            if step["loads"]:
                value = bvxor(value, read(heap, self._address(side, step, "q" if step["array"] == "p" else "p"), size))
            if number == wrong:
                value = bvxor(value, bv(1, 8 * size))
            guard = ult(OWN[f"{side}.n"], bv(5, 64)) if step["guarded"] else TRUE
            if step["halves"] and side == "R":
                half = 4 * size
                heap = write(heap, address, extract(half - 1, 0, value), guard)
                heap = write(heap, add(address, bv(size // 2, 64)), extract(2 * half - 1, half, value), guard)
            else:
                heap = write(heap, address, value, guard)
        return heap

    def obligation(self):
        left, right = list(enumerate(self.steps)), list(enumerate(self.steps))
        if self.change == "order":
            self.draw.shuffle(right)
        wrong = self.draw.randrange(len(self.steps)) if self.change == "value" else None
        memory = SAME_MEMORY
        if self.ahead and not self.steps[0]["loads"]:
            # The left side has already made its first store. The right side still has to.
            memory, left = eq(HEAPS["L"], self._run("L", HEAPS["R"], left[:1])), left[1:]
        heaps = self._run("L", HEAPS["L"], left), self._run("R", HEAPS["R"], right, wrong)
        return question([*SAME, memory, *self.about], [], ne(*(select(heap, WITNESS) for heap in heaps)))


def test_the_plain_question_has_the_same_answer(bitwuzla):
    """Overlaps in part, unknown distances, guards, stores of 16 bytes, stores in two halves, and a side that is one store ahead."""
    seen = Counter()
    for seed in range(40):
        program = Program(seed)
        asked = program.obligation()
        plain = bitwuzla.check(asked.assertions, Budget()).status
        assert plain in (SAT, UNSAT), seed
        *layout, last = settle(asked, bitwuzla, Budget())
        assert last.answer.status == plain and [part.answer.status for part in layout] in ([], [UNSAT]), seed
        seen[plain, program.change, bool(layout)] += 1
    # Sometimes there is no layout, because there are too many ways for the arrays to overlap. Then the plain question is all there is.
    assert {(status, change) for status, change, short in seen if short} == {(UNSAT, "nothing"), (UNSAT, "order"), (SAT, "order"), (SAT, "value")}
    assert sum(times for (*_, short), times in seen.items() if short) >= 30


def true_layout(asked, environment, draw):
    """A layout that holds for one choice of all the values, and perhaps for no other."""
    bases = addresses(a.term for a in asked.assertions)
    at = [evaluate(base, environment) for base in bases]
    groups = [0] * len(bases) if draw.random() < 0.3 else [draw.randrange(3) for _ in bases]
    names = {group: n for n, group in enumerate(dict.fromkeys(groups))}
    groups = [names[group] for group in groups]
    first = {group: at[groups.index(group)] for group in groups}
    places = tuple((group, signed((place - first[group]) % (1 << 64), 64)) for group, place in zip(groups, at, strict=True))
    gaps = []
    for a in first:
        for b in (b for b in first if a < b):
            distance = signed((first[b] - first[a]) % (1 << 64), 64)
            gaps += [(a, b, low_, high) for low_, high in ((-(1 << 63), distance - 1), (distance + 1, (1 << 63) - 1)) if low_ <= high]
    return Layout(places, tuple(gaps))


def numbers(draw):
    """A choice of all values, with both arrays and the address of the goal close together."""
    p, scramble = draw.randrange(1 << 64), draw.randrange(1, 1 << 16, 2)
    common = {"P": p, "Q": (p + draw.randrange(-30, 30)) % (1 << 64), "N": draw.randrange(8), "V": draw.getrandbits(64), "W": draw.getrandbits(64)}
    own = {f"{side}.{name.lower()}": value for side in "LR" for name, value in common.items()}
    memory = HeapValue({}, lambda address: (address * scramble >> 5) & 0xFF)
    return {**common, **own, "k": (p + draw.randrange(-40, 60)) % (1 << 64), "R.public": memory}


@pytest.mark.parametrize("seed", range(8))
def test_wherever_a_layout_holds_both_questions_have_the_same_value(seed):
    """No solver has a say here: every part of a question is worked out for given numbers, before and after."""
    draw = random.Random(seed)
    checked = 0
    for number in range(40):
        asked = Program(1000 * seed + number).obligation()
        for _ in range(5):
            environment = numbers(draw)
            memory = next(a.term for a in asked.known if HEAPS["L"] in postorder(a.term))
            environment["L.public"] = evaluate(next(side for side in memory.args if side is not HEAPS["L"]), environment)
            layout = true_layout(asked, environment, draw)
            where, rewritten = split(asked, layout)
            assert evaluate(where.goal.term, environment) is False
            for old, new in zip(asked.assertions, [a for a in rewritten.assertions if not a.note.startswith("layout")], strict=True):
                assert evaluate(old.term, environment) == evaluate(new.term, environment)
                checked += old.term is not new.term
    assert checked > 200


# ------------------------------------------------------ facts have to be proved


def stores(known):
    """One byte at Q after one at P, and the other way round."""
    left, right = (HEAPS[side] for side in "LR")
    for array, value in ((P, 1), (Q, 2)):
        left = store(left, array, bv(value, 8))
    for array, value in ((Q, 2), (P, 1)):
        right = store(right, array, bv(value, 8))
    return question([SAME_MEMORY, *known], [], ne(select(left, WITNESS), select(right, WITNESS)))


def test_two_arrays_are_only_apart_if_the_question_says_so(bitwuzla):
    """Nobody takes the word of a name, or of the places where some runs have found the arrays."""
    for known, expected in (([], SAT), ([ne(P, Q)], UNSAT), ([ult(P, Q)], UNSAT), ([ule(P, Q)], SAT)):
        *_, last = settle(stores(known), bitwuzla, Budget())
        assert last.answer.status == expected
    # A layout that says they are apart does not hold, and that is a question of its own.
    apart = Layout(((0, 0), (1, 0), (2, 0)), ((0, 1, -5, 5),))
    where, rewritten = split(stores([]), apart)
    assert bitwuzla.run_text(where.text(), Budget()).status == SAT
    assert bitwuzla.run_text(rewritten.text(), Budget()).status == UNSAT  # so without the first question, this would have been a mistake


@pytest.mark.parametrize("guess", ["none", "wrong"])
def test_without_a_proof_of_the_layout_the_plain_question_counts(bitwuzla, monkeypatch, guess):
    wrong = Layout(((0, 0), (1, 0), (2, 0)), ((0, 1, -5, 5),))
    monkeypatch.setattr(aliasing, "find_layout", lambda *_: wrong if guess == "wrong" else None)
    (only,) = settle(stores([]), bitwuzla, Budget())
    assert only.layout is None and only.answer.status == SAT
    assert only.text == stores([]).text()


def test_a_guard_can_be_the_reason_why_two_addresses_differ(bitwuzla):
    """Under the first condition the loop is still running, so the store does not touch what lies behind the end."""
    i, n = OWN["L.n"], N
    small = [ult(n, bv(100, 64))]
    element, end = add(P, shl(i, bv(2, 64))), add(P, shl(n, bv(2, 64)))
    changed = write(HEAPS["L"], element, low(V, 32))
    goal = ne(read(changed, end, 4), read(HEAPS["L"], end, 4))
    for guard, expected in ((ult(i, n), UNSAT), (ule(i, n), SAT)):
        asked = question(small, [guard], goal)
        layout = find_layout(asked, bitwuzla, Budget())
        where, rewritten = split(asked, layout)
        assert [bitwuzla.run_text(part.text(), Budget()).status for part in (where, rewritten)] == [UNSAT, expected]
        # The fact is about states in which the guard holds. Without it, the layout is not proved.
        alone = replace(where, run=())
        assert expected == SAT or bitwuzla.run_text(alone.text(), Budget()).status == SAT


# ---------------------------------------------- one name for what is equal


def sums(known=(), swapped=True):
    """``a[k] = v*w + a[k]``, and the same with the operands of both operations in the other order."""
    mode = {side: low(var(f"{side}.sseround", 64), 2) for side in "LR"}
    ends = {}
    for side in "LR":
        v, w, place = low(OWN[f"{side}.v"], 32), low(OWN[f"{side}.w"], 32), OWN[f"{side}.p"]
        before = read(HEAPS[side], place, 4)
        other = swapped and side == "R"
        product = apply("x86.mul32", mode[side], *((w, v) if other else (v, w)))
        total = apply("x86.add32", mode[side], *((before, product) if other else (product, before)))
        ends[side] = select(write(HEAPS[side], place, total), WITNESS)
    rounding = eq(var("L.sseround", 64), var("R.sseround", 64))
    return with_laws(question([*SAME, SAME_MEMORY, rounding, *known], [], ne(ends["L"], ends["R"])))


def at_most_one_nan():
    """What the contract of the original grants for each addition and multiplication."""
    found = []
    for term in floats.commutative(*(a.term for a in sums().assertions)):
        _, a, b = term.args
        found.append(floats.at_most_one_nan(a, b))
    return found


def test_equal_sums_in_equal_places_leave_nothing_to_compare(bitwuzla):
    asked = sums(at_most_one_nan())
    layout = find_layout(asked, bitwuzla, Budget())
    _, rewritten = split(asked, layout)
    assert rewritten.goal.term is FALSE
    # What the names rest on is still there to read, and nothing else speaks of the right side.
    said = [a.term for a in rewritten.known if a.term in (*SAME, SAME_MEMORY)]
    assert said == [*SAME, SAME_MEMORY]
    others = variables(*(a.term for a in rewritten.assertions if a.term not in said and not a.note.startswith("layout")))
    assert not [name for name in others if name.startswith("R.") and name != "R.sseround"]


def less_one(added):
    """``a[k] = v*w - n`` on one side and ``a[k] = v*w + q`` on the other, where n is 1.0 and q is ``added``."""
    one, other = (low(var(f"{side}.{name}", 64), 32) for side, name in (("L", "n"), ("R", "q")))
    facts = [eq(low(N, 32), bv(0x3F800000, 32)), eq(low(Q, 32), bv(added, 32)), *SAME, SAME_MEMORY]
    mode, ends = bv(0, 2), {}
    for side, operation, number in (("L", "x86.sub32", one), ("R", "x86.add32", other)):
        product = apply("x86.mul32", mode, low(OWN[f"{side}.v"], 32), low(OWN[f"{side}.w"], 32))
        ends[side] = select(write(HEAPS[side], OWN[f"{side}.p"], apply(operation, mode, product, number)), WITNESS)
        if operation == "x86.add32":
            facts.append(floats.at_most_one_nan(product, number))
    return with_laws(question(facts, [], ne(ends["L"], ends["R"])))


@pytest.mark.parametrize(("added", "expected"), [(0xBF800000, UNSAT), (0xBF800001, SAT)])
def test_a_law_that_gives_a_name_stays_for_the_solver(bitwuzla, added, expected):
    """One compiler writes ``x - 1``, and another one ``x + -1``.

    A law says that ``x - 1`` is ``x + -(1)``, and that sum is in neither program. So only the solver can see that it is the
    other one. If the question has ``-1 + x`` for that, it needs the law about the order of two summands as well.
    """
    asked = less_one(added)
    layout = find_layout(asked, bitwuzla, Budget())
    where, rewritten = split(asked, layout)
    assert rewritten.goal.term is not FALSE
    assert [bitwuzla.run_text(part.text(), Budget()).status for part in (where, rewritten, asked)] == [UNSAT, expected, expected]


def test_two_nans_keep_the_order_of_the_operands(bitwuzla):
    """If two numbers may both be NaNs, their order decides which one comes out. Then the two sums have two names."""
    asked = sums()
    layout = find_layout(asked, bitwuzla, Budget())
    where, rewritten = split(asked, layout)
    assert rewritten.goal.term is not FALSE
    assert [bitwuzla.run_text(part.text(), Budget()).status for part in (where, rewritten)] == [UNSAT, SAT]
    # The assumption has to be about these very operands. One about others changes nothing.
    other = floats.at_most_one_nan(low(V, 32), low(N, 32))
    _, rewritten = split(sums([other]), layout)
    assert rewritten.goal.term is not FALSE


def test_only_a_law_in_the_question_lets_operands_change_places():
    """A subtraction has the same shape as a sum, and no such law."""
    a, b = low(V, 32), low(W, 32)
    mode = bv(0, 2)
    minus = [apply("x86.sub32", mode, *pair) for pair in ((a, b), (b, a))]
    assert not aliasing.equals([Assertion(ne(*minus))]).either_way
    plus = [apply("x86.add32", mode, *pair) for pair in ((a, b), (b, a))]
    guard = eq(N, bv(0, 64))
    law = Assertion(or_(guard, eq(*plus)))
    assert not aliasing.equals([law]).either_way
    assert not aliasing.equals([law, Assertion(guard)]).either_way
    assert aliasing.equals([law, Assertion(not_(guard))]).either_way == aliasing.equals([law, Assertion(and_(ult(P, Q), not_(guard)))]).either_way == {*plus}


def test_names_follow_chains_and_prefer_inputs():
    x, y, z = (var(name, 64) for name in ("R.rax", "L.rbx", "L.rax"))
    found = aliasing.equals([Assertion(eq(x, y)), Assertion(eq(z, x)), Assertion(eq(OWN["L.p"], P)), Assertion(eq(OWN["R.q"], add(Q, bv(1, 64))))])
    assert found.names == {x: z, y: z, z: z, OWN["L.p"]: P, P: P}
    assert len(found.said) == 3


def test_saved_layouts_read_back_and_older_ones_keep_their_meaning(bitwuzla):
    """In evidence from before equal things had one name, the second question names both memories."""
    asked = sums(at_most_one_nan())
    layout = find_layout(asked, bitwuzla, Budget())
    assert Layout.from_json(layout.to_json()) == layout
    older = {key: value for key, value in layout.to_json().items() if key != "one name"}
    assert Layout.from_json(older).to_json() == older  # A recheck compares what the evidence says with what it should say.
    _, rewritten = split(asked, Layout.from_json(older))
    assert {"L.public", "R.public"} <= variables(rewritten.goal.term).keys()
    assert bitwuzla.run_text(rewritten.text(), Budget()).status == UNSAT
    for broken, why in (
        ({"places": [[0]], "gaps": []}, "a place is two numbers"),
        ({"places": [[0, 0], [1, 0]], "gaps": [[0, 1, 5, 4]]}, "the gap from 5 to 4 is empty"),
        ({**older, "one name": "yes"}, "says so, and another one says nothing"),
        ({**older, "one name": False}, "says so, and another one says nothing"),
    ):
        with pytest.raises(ValueError, match=why):
            Layout.from_json(broken)
    with pytest.raises(ValueError, match="the layout is for 1 addresses"):
        split(asked, Layout(((0, 0),)))
