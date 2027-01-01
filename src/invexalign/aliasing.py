"""Settling which addresses are the same before asking what memory holds.

One round of an unrolled or vectorised loop writes dozens of bytes. A solver that
is given two chains of stores has to find out which store each load sees while it
compares the values, and it often runs out of time (``docs/exceptions.md``, X56).
This module splits such a question in two:

* the **layout**: under the same assumptions, these addresses lie at these
  distances from each other, and those never meet;
* the question itself, in which every load names the one store that it sees.

If the first has the answer ``unsat``, the layout holds in every state that the
question is about, and there the new form of each formula has the same value as the
old one. So the second question then has the same answer as the original.

In the second question, what is known to be equal also has one name: variables that are said
to be equal, and an operation with its operands in either order, where the question has a law that
makes them equal. If both programs then store the same formula at the same place, nothing is left
to compare. Without this, a solver can spend minutes on long sums of floating-point numbers. The
law itself stays in the question. The solver may need it for a term that is equal to one of the two
in another way, as ``x - 1`` is to ``x + -1``.

Where a layout comes from does not matter. It is read off models that the solver
returns, and a wrong one makes the first question fail.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from types import MappingProxyType

from .contract import WITNESS
from .rules import Obligation
from .smtlib import Assertion
from .solver import SAT, UNSAT, Answer, Budget, Solver
from .terms import TRUE, Term, add, and_, bv, eq, implies, not_, or_, postorder, rebuild, scaled, select, signed, store, sub, ult

WORD = 1 << 64
ZERO = bv(0, 64)
#: Distances and offsets are signed 64-bit numbers. Each distance between two addresses has exactly one.
SIGNED = range(-(1 << 63), 1 << 63)
#: How many wrong guesses to learn from.
ROUNDS = 24

#: A group of addresses, and a distance from the first one in it.
Place = tuple[int, int]
#: Two groups and a range of distances, with both ends in it.
Gap = tuple[int, int, int, int]


@dataclass(frozen=True)
class Layout:
    """Where the addresses of a question lie. Constant distances are left out: ``p + 4`` counts as ``p``.

    There is one way to write a layout down, and nothing else is a layout. So whoever reads it, a solver
    or this module, understands the same.
    """

    #: For each address, in the order of :func:`addresses`, its place.
    places: tuple[Place, ...]
    #: ``(a, b, low, high)`` says that the first address of group ``b`` minus the one of ``a`` is not in that range.
    gaps: tuple[Gap, ...] = ()
    #: Whether the second question has one name for what is known to be equal. In evidence from before this was possible, it has not.
    one_name: bool = True

    def __post_init__(self) -> None:
        if any(type(number) is not int for entry in (*self.places, *self.gaps) for number in entry):
            raise ValueError("a layout consists of whole numbers")
        groups = 0
        for group, offset in self.places:
            if not 0 <= group <= groups or (group == groups and offset != 0):
                raise ValueError("the groups of a layout are numbered in order, and each starts with its first address, at offset 0")
            groups = max(groups, group + 1)
        distances = [*(offset for _, offset in self.places), *(end for gap in self.gaps for end in gap[2:])]
        if outside := [d for d in distances if d not in SIGNED]:
            raise ValueError(f"{outside[0]} is not a signed 64-bit distance")
        for a, b, low, high in self.gaps:
            if not 0 <= a < b < groups:
                raise ValueError(f"a gap lies between two groups, the earlier one first, and not between {a} and {b}")
            if low > high:
                raise ValueError(f"the gap from {low} to {high} is empty")
        for (*before, _, end), (*after, start, _) in pairwise(self.gaps):
            if (before, end) >= (after, start):
                raise ValueError("the gaps of a layout come in order and do not overlap")

    def conditions(self, bases: Sequence[Term]) -> list[Term]:
        """What has to be true of the addresses."""
        first = self._first(bases)
        found = [eq(base, add(first[group], bv(offset, 64))) for base, (group, offset) in zip(bases, self.places, strict=True)]
        for a, b, low, high in self.gaps:
            found.append(ult(bv(high - low, 64), sub(_difference(first[b], first[a]), bv(low, 64))))
        return [term for term in found if term is not TRUE]

    def _first(self, bases: Sequence[Term]) -> dict[int, Term]:
        found: dict[int, Term] = {}
        for base, (group, _) in zip(bases, self.places, strict=True):
            found.setdefault(group, base)
        return found

    def differ(self, a: int, b: int, distance: int) -> bool:
        """Whether group ``b`` is known never to start ``distance`` bytes after ``a``.

        This is what :meth:`conditions` says about a gap the other way round, with numbers in place of
        terms: both count around the address space, from the lower end of the range.
        """
        if a > b:
            a, b, distance = b, a, -distance
        return any((a, b) == (one, other) and (distance - low) % WORD <= high - low for one, other, low, high in self.gaps)

    def to_json(self) -> dict:
        said = {"places": [list(p) for p in self.places], "gaps": [list(g) for g in self.gaps]}
        return {**said, "one name": True} if self.one_name else said

    @staticmethod
    def from_json(data: Mapping) -> Layout:
        if not isinstance(data, dict) or data.keys() - {"one name"} != {"places", "gaps"} or any(not isinstance(data[key], list) for key in ("places", "gaps")):
            raise ValueError("a layout has places and gaps")
        if any(not isinstance(p, list) or len(p) != 2 for p in data["places"]) or any(not isinstance(g, list) or len(g) != 4 for g in data["gaps"]):
            raise ValueError("a place is two numbers, and a gap is four")
        if data.get("one name", True) is not True:
            raise ValueError("a layout with one name for what is equal says so, and another one says nothing")
        return Layout(tuple(map(tuple, data["places"])), tuple(map(tuple, data["gaps"])), "one name" in data)  # type: ignore[arg-type]


def _apart(address: Term) -> tuple[Term, int]:
    """An address as a base and a constant distance from it."""
    if address.is_const:
        return ZERO, int(address.value)
    if address.op == "bvadd" and address.args[1].is_const:
        return address.args[0], int(address.args[1].value)
    return address, 0


def _difference(one: Term, other: Term) -> Term:
    """``one - other``, without what both have in common.

    Two arrays with the same index are as far apart as their first elements. A solver that has to
    find this out bit by bit can take a hundred times as long.
    """
    summands: Counter[Term] = Counter()
    distance = 0
    waiting = [(other, -1), (one, 1)]
    while waiting:
        term, sign = waiting.pop()
        if term.is_const:
            distance += sign * int(term.value)
        elif term.op in ("bvadd", "bvsub"):
            waiting += [(term.args[1], sign if term.op == "bvadd" else -sign), (term.args[0], sign)]
        else:
            summands[term] += sign
    total = ZERO
    for term, times in sorted(summands.items(), key=lambda item: item[1] < 0):
        if times:
            part = scaled(term, abs(times))
            total = sub(total, part) if times < 0 else part if total is ZERO else add(total, part)
    return add(total, bv(distance, 64))


def addresses(terms: Iterable[Term]) -> list[Term]:
    """The bases of all addresses that some terms load from or store to. Fixed addresses come first."""
    found = dict.fromkeys(_apart(t.args[1])[0] for t in postorder(*terms) if t.op in ("select", "store"))
    return sorted(found, key=lambda base: base is not ZERO)


@dataclass(frozen=True)
class Equals:
    """What a question says is equal, as far as that can be read off without a solver."""

    #: The assertions that do nothing but call two variables equal.
    said: frozenset[Assertion] = frozenset()
    #: For each such variable the one that stands for it.
    names: Mapping[Term, Term] = MappingProxyType({})
    #: Equations between two applications of a function that only differ in the order of the last two arguments.
    turned: frozenset[Term] = frozenset()

    @property
    def either_way(self) -> frozenset[Term]:
        """The applications whose last two arguments may change places."""
        return frozenset(side for equation in self.turned for side in equation.args)


def equals(assertions: Collection[Assertion]) -> Equals:
    """Inputs stand for registers and memory, and the left side for the right."""
    said = frozenset(a for a in assertions if a.term.op == "=" and all(x.op == "var" for x in a.term.args))
    together: dict[Term, list[Term]] = {}
    for one, other in (a.term.args for a in assertions if a in said):
        everyone = list(dict.fromkeys([*together.get(one, [one]), *together.get(other, [other])]))
        together.update(dict.fromkeys(everyone, everyone))
    names = {variable: min(same, key=lambda v: ("." in str(v.param), str(v.param))) for variable, same in together.items()}
    facts = {part for a in assertions for part in (a.term.args if a.term.op == "and" else (a.term,))}
    turned: set[Term] = set()
    for fact in facts:
        # One of these holds, and all but one are ruled out.
        left = [part for part in (fact.args if fact.op == "or" else (fact,)) if not_(part) not in facts]
        if len(left) == 1 and left[0].op == "=" and _turned(*left[0].args):
            turned.add(left[0])
    return Equals(said, names, frozenset(turned))


def _turned(one: Term, other: Term) -> bool:
    """Whether two terms are the same function of the same arguments, except that the last two have changed places."""
    if not one.op == other.op == "apply" or one.param != other.param or len(one.args) != len(other.args) or len(one.args) < 2:
        return False
    return one.args[:-2] == other.args[:-2] and one.args[-2:] == other.args[-1:-3:-1]


class _Resolver:
    """Rewrites terms, given the places of their addresses, a test for places that never meet, and what else is equal."""

    def __init__(self, bases: Sequence[Term], places: Sequence[Place], differ: Callable[[int, int, int], bool], equal: Equals):
        self._places = dict(zip(bases, places, strict=True))
        self._first: dict[int, Term] = {}
        for base, (group, _) in zip(bases, places, strict=True):
            self._first.setdefault(group, base)
        self._differ = differ
        self._done: dict[Term, Term] = {ZERO: ZERO, **equal.names}
        self._turned, self._either_way = equal.turned, equal.either_way
        #: The order in which the new terms came up.
        self._number: dict[Term, int] = {}
        #: The places of the rewritten addresses.
        self._where: dict[Term, Place] = {}
        self._loaded: dict[tuple[Term, Place], Term] = {}

    def __call__(self, root: Term) -> Term:
        for term in postorder(root, known=self._done):
            args = tuple(self._done[a] for a in term.args)
            if term.op == "select":
                new = self._load(args[0], self._place(term.args[1]))
            elif term.op == "store":
                new = store(args[0], self._address(self._place(term.args[1])), args[2])
            elif term.op == "=" and args[0].op == args[1].op == "select" and args[0].args[1] is args[1].args[1]:
                new = self._same_byte(args[0].args[0], args[1].args[0], args[0].args[1])
            elif term in self._turned:
                # It stays an equation. Something else may be equal to one of the two, and only the solver can tell.
                new = eq(*(rebuild(side, tuple(self._done[a] for a in side.args)) for side in term.args))
            else:
                if term in self._either_way:
                    args = (*args[:-2], *sorted(args[-2:], key=self._turn))
                new = term if all(x is y for x, y in zip(args, term.args, strict=True)) else rebuild(term, args)
            self._done[term] = new
            self._turn(new)
        return self._done[root]

    def _turn(self, term: Term) -> int:
        """When a new term first came up. Whoever asks the same question gets the same numbers."""
        return self._number.setdefault(term, len(self._number))

    def _place(self, address: Term) -> Place:
        base, distance = _apart(address)
        group, offset = self._places[base]
        return group, (offset + distance) % WORD

    def _address(self, place: Place) -> Term:
        """The one way to write the address at a place."""
        group, offset = place
        address = add(self._done[self._first[group]], bv(offset, 64))
        self._where[address] = place
        return address

    def _load(self, heap: Term, place: Place) -> Term:
        """The byte at a place, looked up as far down the stores as the layout can tell."""
        key = heap, place
        if key not in self._loaded:
            group, offset = place
            while heap.op == "store":
                other, at = self._where[heap.args[1]]
                if other == group:
                    if at == offset:
                        break
                elif not self._differ(other, group, (at - offset) % WORD):
                    break
                heap = heap.args[0]
            address = self._address(place)
            found = heap.op == "store" and self._where[heap.args[1]] == place
            self._loaded[key] = heap.args[2] if found else select(heap, address)
        return self._loaded[key]

    def _same_byte(self, one: Term, other: Term, address: Term) -> Term:
        """Whether two heaps agree at an address that may be any of those written, or none."""
        written: dict[Place, Term] = {}
        roots = []
        for heap in (one, other):
            while heap.op == "store":
                written.setdefault(self._where[heap.args[1]], heap.args[1])
                heap = heap.args[0]
            roots.append(heap)
        cells = [implies(eq(address, at), eq(self._load(one, place), self._load(other, place))) for place, at in written.items()]
        beyond = or_(eq(select(roots[0], address), select(roots[1], address)), *(eq(address, at) for at in written.values()))
        return and_(*cells, beyond)


# ------------------------------------------------------------- two questions


def compares_memory(terms: Iterable[Term]) -> bool:
    """Whether a formula compares a byte of two heaps, at least one of which was written to."""
    pairs = (t.args for t in postorder(*terms) if t.op == "=" and t.args[0].op == t.args[1].op == "select")
    return any(a.args[1] is b.args[1] and "store" in (a.args[0].op, b.args[0].op) for a, b in pairs)


def split(obligation: Obligation, layout: Layout) -> tuple[Obligation, Obligation]:
    """The question whether a layout holds, and the original question written for it.

    Two answers of ``unsat`` stand for one of ``unsat``. For an obligation that needs ``sat``, two parts say nothing.
    """
    if obligation.expect != UNSAT:
        raise ValueError(f"{obligation.id} needs {obligation.expect}, so it cannot be asked in two parts")
    terms = [a.term for a in obligation.assertions]
    bases = addresses(terms)
    if len(bases) != len(layout.places):
        raise ValueError(f"the layout is for {len(layout.places)} addresses, but {obligation.id} has {len(bases)}")
    conditions = layout.conditions(bases)
    where = replace(
        obligation,
        id=f"{obligation.id}-layout",
        purpose=f"the addresses in {obligation.id} lie where its layout says",
        goal=Assertion(not_(and_(*conditions)), "goal: some address lies elsewhere"),
    )
    equal = equals([*obligation.known, *obligation.run]) if layout.one_name else Equals()
    resolve = _Resolver(bases, layout.places, layout.differ, equal)
    # What makes two things equal stays, so the question has the same answer. Everything else then only speaks of one of them.
    known, run = (tuple(a if a in equal.said else Assertion(resolve(a.term), a.note) for a in part) for part in (obligation.known, obligation.run))
    placed = tuple(Assertion(term, f"layout: shown in {where.id}") for term in conditions)
    goal = obligation.goal and Assertion(resolve(obligation.goal.term), obligation.goal.note)
    return where, replace(obligation, known=known, run=(*run, *placed), goal=goal)


# -------------------------------------------------------------- finding one


def find_layout(obligation: Obligation, solver: Solver, budget: Budget) -> Layout | None:
    """A layout that holds in every state that a question is about, or None.

    Every guess is the strongest one that fits the models seen so far: addresses whose
    distance has been the same every time are in one group, and those that have never met
    are apart. A model that breaks the guess leads to a weaker one.
    """
    terms = [a.term for a in obligation.assertions]
    bases = addresses(terms)
    given = [*obligation.known, *obligation.run]
    equal = equals(given)
    models: list[tuple[int, ...]] = []
    layout = None
    for _ in range(ROUNDS):
        doubt = [Assertion(not_(and_(*layout.conditions(bases))))] if layout else []
        answer = solver.check([*given, *doubt], budget, want=bases)
        if answer.status == UNSAT:
            return layout
        if answer.status != SAT:
            return None
        models.append(tuple(map(int, answer.values)))
        try:
            layout = _guess(bases, terms, models, equal)
        except ValueError:  # there is no way to write this one down, so the question is asked as it is
            return None
    return None


def _guess(bases: Sequence[Term], terms: Sequence[Term], models: Sequence[Sequence[int]], equal: Equals) -> Layout:
    """The strongest layout that all the models agree with."""
    groups: dict[object, int] = {}
    first: list[int] = []
    places: list[Place] = []
    for index, base in enumerate(bases):
        # How the address moves from one model to the next. The free address of a goal goes its own way.
        moves = base if base is WITNESS else tuple((model[index] - models[0][index]) % WORD for model in models)
        group = groups.setdefault(moves, len(groups))
        if group == len(first):
            first.append(index)
        places.append((group, signed((models[0][index] - models[0][first[group]]) % WORD, 64)))
    needed: dict[tuple[int, int], set[int]] = {}

    def differ(a: int, b: int, distance: int) -> bool:
        if WITNESS in (bases[first[a]], bases[first[b]]):
            return False
        if a > b:
            a, b, distance = b, a, -distance
        if any((model[first[b]] - model[first[a]] - distance) % WORD == 0 for model in models):
            return False
        needed.setdefault((a, b), set()).add(signed(distance % WORD, 64))
        return True

    resolve = _Resolver(bases, places, differ, equal)
    for term in terms:
        resolve(term)
    return Layout(tuple(places), tuple((a, b, low, high) for (a, b), found in sorted(needed.items()) for low, high in _ranges(found)))


def _ranges(numbers: Iterable[int]) -> list[tuple[int, int]]:
    """Some whole numbers as ranges without gaps."""
    ordered = sorted(numbers)
    cuts = [0, *(i for i, (a, b) in enumerate(pairwise(ordered), start=1) if b != a + 1), len(ordered)]
    return [(ordered[a], ordered[b - 1]) for a, b in pairwise(cuts)]


@dataclass(frozen=True)
class Settled:
    """A question that was asked, and what the solver said."""

    obligation: Obligation
    text: str
    answer: Answer
    #: For a question that was rewritten, what it relies on.
    layout: Layout | None = None


#: How long to try a question as it is, if there is another way to ask it.
PLAINLY_MS = 2000


def settle(obligation: Obligation, solver: Solver, budget: Budget, proof: bool = False) -> list[Settled]:
    """Get an answer to a question, as it is or in two parts. For a ``proof``, answers from the search will not do.

    Questions that compare memory are split at once. Others are only split if there is no answer soon. A question
    without a store can need it as well: two sums of products from the same places are easy to compare once
    every load has the same name on both sides.
    """

    def plainly(budget: Budget) -> Settled:
        text = obligation.text()
        return Settled(obligation, text, solver.run_text(text, budget, proof))

    terms = [a.term for a in obligation.assertions]
    if len(addresses(terms)) < 2 or obligation.expect == SAT:
        return [plainly(budget)]
    if not compares_memory(terms):
        soon = Budget(min(budget.timeout_ms, PLAINLY_MS), budget.memory_mb)
        if (plain := plainly(soon)).answer.status in (SAT, UNSAT):
            return [plain]
    if layout := find_layout(obligation, solver, budget):
        parts = []
        for part, holds in zip(split(obligation, layout), (None, layout), strict=True):
            text = part.text()
            parts.append(Settled(part, text, solver.run_text(text, budget, proof), holds))
        if parts[0].answer.status == UNSAT and parts[1].answer.status in (SAT, UNSAT):
            return parts
    return [plainly(budget)]


__all__ = ["Equals", "Layout", "Settled", "addresses", "compares_memory", "equals", "find_layout", "settle", "split"]
