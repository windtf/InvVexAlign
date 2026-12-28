"""Guessing invariants from the states that traces pass through.

Everything here is a guess. The refinement step throws away what cannot be
proved, so a bad guess costs time and never soundness. The templates are:

* linear relations modulo 2**64 and 2**32 between live values and inputs,
  including the ones that only fix low bits (alignment, parity);
* unsigned order between values of the same kind, and small lower bounds;
* "the upper half is zero" for 64-bit registers that hold 32-bit numbers;
* equality of public memory.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from .contract import Fact, Party, Problem
from .graph import END, START, Exploration, Graph, Node
from .machine import EXIT, STACK, Load
from .modular import Relation, relations
from .terms import TRUE, Term, add, bv, eq, evaluate, extract, low, read, scaled, signed, ule, ult, var, variables, zext
from .traces import Pair

NUMBER, POINTER, FRAME = "number", "pointer", "stack pointer"
LOWER_BOUNDS = (1, 2, 4, 8, 16)
PARITIES = (1, 2, 3, 4)


# ------------------------------------------------------------------ liveness


def live_registers(party: Party, returns: bool) -> dict[str, frozenset[str]]:
    """Registers whose value still matters, for each location of a function."""
    abi = party.abi
    kept = {abi.stack_pointer, *abi.callee_saved, *abi.fixed}
    live: dict[str, frozenset[str]] = defaultdict(frozenset)
    live[EXIT] = frozenset(kept | {abi.result} if returns else kept)
    blocks = party.function.blocks
    changed = True
    while changed:
        changed = False
        for location, block in blocks.items():
            roots: list[Term] = []
            for event in block.events:
                roots += [event.address, event.guard, event.reached]
                if isinstance(event, Load):
                    roots += [event.otherwise] if event.otherwise else []
                else:
                    roots.append(event.value)
            needed: set[str] = set()
            for leave in block.exits:
                roots += [leave.guard, *([leave.registers["pc"]] if "pc" in leave.registers else [])]
                for name in live[leave.target]:
                    if name in leave.registers:
                        roots.append(leave.registers[name])
                    else:
                        needed.add(name)
            needed |= variables(*roots).keys() & set(abi.registers)
            if needed != live[location]:
                live[location] = frozenset(needed)
                changed = True
    return dict(live)


def loop_locations(party: Party) -> frozenset[str]:
    """Locations that lie on some cycle of the control-flow graph."""
    function = party.function

    def reach(location: str) -> set[str]:
        seen: set[str] = set()
        queue = [location]
        while queue:
            for successor in function.successors(queue.pop()):
                if successor not in seen:
                    seen.add(successor)
                    queue.append(successor)
        return seen

    return frozenset(location for location in function.blocks if location in reach(location))


# -------------------------------------------------------------------- values


@dataclass(frozen=True)
class Value:
    """A 64-bit quantity that facts can talk about."""

    text: str
    term: Term


class Vocabulary:
    """The values worth relating at each node: inputs, live registers, stack slots."""

    def __init__(self, problem: Problem, pairs: Sequence[Pair]):
        self.problem = problem
        returns = problem.contract.returns is not None
        self._live = [live_registers(p, returns) for p in problem.parties]
        self._slots = [self._stack_slots(index, pairs) for index in (0, 1)]
        self.inputs = [Value(i.name, zext(var(i.name, i.bits), 64)) for i in problem.contract.inputs]
        #: Entry values of whatever the functions overwrite and must put back.
        self.saved = [v for index in (0, 1) for v in self._saved(index)]

    def _stack_slots(self, index: int, pairs: Sequence[Pair]) -> list[Value]:
        """Eight-byte stack slots that some training run wrote to, and the return address."""
        party = self.problem.parties[index]
        base, heap = party.stack0, var(f"{party.label}.{STACK}", "Heap")
        if heap.param not in party.moving:
            return []
        offsets = {0} if party.abi.return_slot else set()
        for pair in pairs:
            trace = (pair.left, pair.right)[index]
            top = pair.ghosts[base.param]  # type: ignore[index]
            for address in trace.last.memory[STACK].differences(trace.snapshots[0].memory[STACK]):
                offsets.add((address - top) // 8 * 8)  # type: ignore[operator]
        return [Value(f"{heap.param}[{o}]", read(heap, add(base, bv(o, 64)), 8)) for o in sorted(offsets)]

    def _saved(self, index: int) -> list[Value]:
        party = self.problem.parties[index]
        abi = party.abi
        names = [abi.stack_pointer, *abi.callee_saved, *([abi.link_register] if abi.link_register else [])]
        terms = [party.initially(name) for name in names if f"{party.label}.{name}" in party.moving]
        if self._slots[index]:
            terms += [party.stack0, party.return_address]
        return [Value(str(term.param), term) for term in dict.fromkeys(terms)]

    def at(self, node: Node) -> tuple[list[Value], list[Value]]:
        """Each side's own values at one node: whatever is live there and can change."""
        sides = []
        for index, party in enumerate(self.problem.parties):
            live = self._live[index].get(node[index], frozenset())
            names = [f"{party.label}.{name}" for name in party.abi.registers if name in live]
            here = [Value(name, var(name, 64)) for name in names if name in party.moving]
            sides.append(here + self._slots[index])
        return sides[0], sides[1]


# --------------------------------------------------------------------- facts


def candidate_facts(problem: Problem, vocabulary: Vocabulary, node: Node, states: Sequence[Mapping[str, object]]) -> list[Fact]:
    """Everything the templates can say about a node that all its states satisfy."""
    left, right = vocabulary.at(node)
    values = [*vocabulary.inputs, *left, *right]
    everything = [*vocabulary.saved, *values]
    full_table = [[evaluate(v.term, state) for v in everything] for state in states]
    table = [row[len(vocabulary.saved) :] for row in full_table]
    facts = [problem.heaps_equal()]
    facts += _linear(everything, full_table, 64)
    kinds = _kinds(problem, values, states, table)
    numbers = [i for i, kind in enumerate(kinds) if kind == NUMBER]
    halves = [Value(_half(values[i].text), low(values[i].term, 32)) for i in numbers]
    half_table = [[row[i] & 0xFFFFFFFF for i in numbers] for row in table]  # type: ignore[operator]
    facts += _linear(halves, half_table, 32)
    facts += _single(problem, values, kinds, table)
    facts += _single(problem, halves, [NUMBER] * len(halves), half_table)
    for i, value in enumerate(values):
        if kinds[i] == NUMBER and all(row[i] < 1 << 32 for row in table):  # type: ignore[operator]
            facts.append(Fact("range", eq(extract(63, 32, value.term), bv(0, 32)), f"{value.text} < 2^32"))
    facts += _order(values, kinds, table)
    facts += _order(halves, [NUMBER] * len(halves), half_table)
    unique = {f.term: f for f in reversed(facts) if f.term is not TRUE}
    return [f for f in reversed(unique.values()) if all(evaluate(f.term, state) for state in states)]


def _half(text: str) -> str:
    return f"low({text})"


def _kinds(problem: Problem, values: Sequence[Value], states: Sequence[Mapping[str, object]], table: Sequence[Sequence[object]]) -> list[str]:
    """Tell addresses from numbers, by where the samples lie."""
    region = problem.contract.region

    def near(column: int, anchor: Callable[[Mapping[str, object]], tuple[int, int]]) -> bool:
        for state, row in zip(states, table, strict=True):
            first, last = anchor(state)
            if not first - 64 <= row[column] <= last + 64:  # type: ignore[operator]
                return False
        return bool(states)

    def buffer(state: Mapping[str, object]) -> tuple[int, int]:
        assert region is not None
        first, last = (evaluate(b, state) for b in region.bounds())
        return first, last  # type: ignore[return-value]

    def frame(party: Party) -> Callable[[Mapping[str, object]], tuple[int, int]]:
        def bounds(state: Mapping[str, object]) -> tuple[int, int]:
            top = state[party.stack0.param]  # type: ignore[index]
            return top - problem.contract.stack, top  # type: ignore[operator, return-value]

        return bounds

    kinds = []
    for column in range(len(values)):
        if region is not None and near(column, buffer):
            kinds.append(POINTER)
        elif any(near(column, frame(p)) for p in problem.parties):
            kinds.append(FRAME)
        else:
            kinds.append(NUMBER)
    return kinds


def _linear(values: Sequence[Value], table: Sequence[Sequence[object]], width: int) -> list[Fact]:
    rows = [[1, *row] for row in {tuple(row): None for row in table}]
    return [f for r in relations(rows, len(values) + 1, width) if (f := _relation(values, r)) is not None]


def _relation(values: Sequence[Value], relation: Relation) -> Fact | None:
    """Write a relation with positive coefficients on both sides of an equation."""
    bits = relation.bits
    constant, *coefficients = (signed(c, bits) if bits > 1 else c for c in relation.coefficients)
    sides: tuple[list[tuple[int, Value]], list[tuple[int, Value]]] = ([], [])
    for coefficient, value in zip(coefficients, values, strict=True):
        if coefficient:
            sides[coefficient < 0].append((abs(coefficient), value))
    if not sides[0] and not sides[1]:
        return None
    if not sides[0]:
        sides, constant = (sides[1], sides[0]), -constant
    # Keep the constant on the side where it is positive.
    totals = [sum_of(side, constant if (constant > 0) == (n == 0) else 0, bits) for n, side in enumerate(sides)]
    term = eq(totals[0][1], totals[1][1])
    if all(v.term.sort == bits for _, v in (*sides[0], *sides[1])):
        return Fact("linear", term, f"{totals[0][0]} = {totals[1][0]}")
    return Fact("congruence", term, f"{totals[0][0]} = {totals[1][0]} (mod {2**bits if bits < 11 else f'2^{bits}'})")


def sum_of(parts: Sequence[tuple[int, Value]], constant: int, bits: int) -> tuple[str, Term]:
    total: Term | None = None
    words = []
    for coefficient, value in parts:
        term = low(value.term, bits)
        if coefficient > 1:
            term = scaled(term, coefficient)
        total = term if total is None else add(total, term)
        words.append(value.text if coefficient == 1 else f"{coefficient}*{value.text}")
    if constant or total is None:
        amount = bv(abs(constant), bits)
        total = amount if total is None else add(total, amount)
        words.append(str(abs(constant)))
    return " + ".join(words), total


def _single(problem: Problem, values: Sequence[Value], kinds: Sequence[str], table: Sequence[Sequence[object]]) -> list[Fact]:
    """Low bits and lower bounds of one value at a time."""
    facts = []
    for column, value in enumerate(values):
        samples = [row[column] for row in table]
        for bits in PARITIES:
            residue = samples[0] & ((1 << bits) - 1) if samples else 0  # type: ignore[operator]
            if samples and all(s & ((1 << bits) - 1) == residue for s in samples):  # type: ignore[operator]
                text = f"{value.text} is even" if (bits, residue) == (1, 0) else f"{value.text} = {residue} (mod {1 << bits})"
                facts.append(Fact("congruence", eq(low(value.term, bits), bv(residue, bits)), text))
        if kinds[column] == NUMBER and samples:
            width = value.term.sort
            for bound in LOWER_BOUNDS:
                if min(samples) >= bound:  # type: ignore[type-var]
                    facts.append(Fact("range", ule(bv(bound, width), value.term), f"{value.text} >= {bound}"))  # type: ignore[arg-type]
    return facts


def _order(values: Sequence[Value], kinds: Sequence[str], table: Sequence[Sequence[object]]) -> list[Fact]:
    facts = []
    for i, a in enumerate(values):
        for j, b in enumerate(values):
            if i == j or kinds[i] != kinds[j] or kinds[i] == FRAME:
                continue
            if all(row[i] < row[j] for row in table):  # type: ignore[operator]
                facts.append(Fact("order", ult(a.term, b.term), f"{a.text} < {b.text}"))
            elif all(row[i] <= row[j] for row in table):  # type: ignore[operator]
                facts.append(Fact("order", ule(a.term, b.term), f"{a.text} <= {b.text}"))
    return facts


def states_at_nodes(graph: Graph, explored: Sequence[tuple[Pair, Exploration]], labels: tuple[str, str]) -> dict[Node, list[dict[str, object]]]:
    """The concrete pairs of states that the traces reach at each inner node."""
    states: dict[Node, list[dict[str, object]]] = {n: [] for n in graph.nodes if n not in (START, END)}
    for pair, exploration in explored:
        for node, (i, j) in exploration.visits:
            if node in states:
                states[node].append(pair.environment(labels, i, j))
    return states
