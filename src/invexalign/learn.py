"""Guessing invariants from the states that traces pass through.

Everything here is a guess. The refinement step throws away what cannot be
proved, so a bad guess costs time and never soundness. The templates are:

* a constant distance between an address that one loop computes and one that the
  other computes, which is what makes their memory accesses comparable;
* linear relations modulo 2**64 and 2**32 between live values and inputs,
  including the ones that only fix low bits (alignment, parity);
* unsigned order between values of the same kind, and small lower bounds;
* "the upper half is zero" for 64-bit registers that hold 32-bit numbers;
* which kinds of instruction may have set the flags;
* equality of public memory.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from .contract import Fact, Party, Problem
from .graph import END, START, Exploration, Graph, Node
from .isa import FLAGS
from .machine import EXIT, PUBLIC, STACK, Load
from .modular import Relation, relations
from .terms import TRUE, Term, add, bv, eq, evaluate, extract, low, or_, read, scaled, show, signed, sub, ule, ult, var, variables, zext
from .traces import Pair

NUMBER, POINTER, FRAME = "number", "pointer", "stack pointer"
#: Code multiplies by small numbers. A relation with a larger one is a coincidence between too few test runs.
LARGEST_FACTOR = 1 << 16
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


def loop_addresses(problem: Problem, index: int) -> list[Value]:
    """Addresses that one side computes on the fly inside a loop.

    A compiler that indexes from a fixed base (``rdi + 4*rcx``) never holds the
    current pointer in a register.
    """
    party, runner = problem.parties[index], problem.runners[index]
    registers = set(party.abi.registers)
    found: dict[Term, Value] = {}
    for location in sorted(loop_locations(party)):
        for event in party.function.blocks[location].events:
            if event.region == PUBLIC and event.address.op != "var" and registers.issuperset(variables(event.address)):
                term = runner.rename(event.address)
                found[term] = Value(show(term), term)
    return list(found.values())


class Vocabulary:
    """The values worth relating at each node: inputs, live registers, stack slots."""

    def __init__(self, problem: Problem, pairs: Sequence[Pair]):
        self.problem = problem
        returns = problem.contract.returns is not None
        self._live = [live_registers(p, returns) for p in problem.parties]
        self._slots = [self._stack_slots(index, pairs) for index in (0, 1)]
        self._addresses = [loop_addresses(problem, index) for index in (0, 1)]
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

    def addresses(self, node: Node) -> tuple[list[Value], list[Value]]:
        """Each side's loop addresses, as far as their parts are live at a node."""
        sides = []
        for index, party in enumerate(self.problem.parties):
            stale = party.moving - {f"{party.label}.{name}" for name in self._live[index].get(node[index], frozenset())}
            sides.append([a for a in self._addresses[index] if not stale & variables(a.term).keys()])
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
    facts += _distances(vocabulary.addresses(node), (left, right), states)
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
    facts += _flags(values, table)
    unique = {f.term: f for f in reversed(facts) if f.term is not TRUE}
    return [f for f in reversed(unique.values()) if all(evaluate(f.term, state) for state in states)]


def _distances(addresses: tuple[list[Value], list[Value]], values: tuple[list[Value], list[Value]], states: Sequence[Mapping[str, object]]) -> list[Fact]:
    """Pairs of one address from each side that stay a fixed distance apart."""
    facts = []
    pairs = [(a, b) for a in addresses[0] for b in (*addresses[1], *values[1])] + [(a, b) for a in values[0] for b in addresses[1]]
    for a, b in pairs:
        apart = {(evaluate(a.term, s) - evaluate(b.term, s)) % (1 << 64) for s in states}  # type: ignore[operator]
        if len(apart) == 1:
            distance = signed(apart.pop(), 64)
            sides = [sum_of([(1, a)], max(-distance, 0), 64), sum_of([(1, b)], max(distance, 0), 64)]
            facts.append(Fact("distance", eq(sides[0][1], sides[1][1]), f"{sides[0][0]} = {sides[1][0]}"))
    return facts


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
    """Write a relation as an equation for its last value, if it determines it.

    That form reads best, and lets a solver put the right side in for the left.
    """
    bits = relation.bits
    constant, *coefficients = (signed(c, bits) if bits > 1 else c for c in relation.coefficients)
    parts = [(c, v) for c, v in zip(coefficients, values, strict=True) if c]
    if not parts or max(abs(c) for c, _ in parts) > LARGEST_FACTOR:
        return None
    last, value = parts[-1]
    if bits == 1 and len(parts) == 1:
        return _parity(value, constant)
    rest = [(-c, v) for c, v in parts[:-1]]
    if last == 1 and (any(c > 0 for c, _ in rest) or not rest):
        text, total = sum_of(rest, -constant, bits)
        term, words = eq(low(value.term, bits), total), f"{value.text} = {text}"
    else:
        text, total = sum_of(parts, constant, bits)
        term, words = eq(total, bv(0, bits)), f"{text} = 0"
    if all(v.term.sort == bits for _, v in parts):
        return Fact("linear", term, words)
    return Fact("congruence", term, f"{words} (mod {2**bits if bits < 11 else f'2^{bits}'})")


def _parity(value: Value, odd: int) -> Fact:
    return Fact("congruence", eq(low(value.term, 1), bv(odd, 1)), f"{value.text} is {'odd' if odd else 'even'}")


def sum_of(parts: Sequence[tuple[int, Value]], constant: int, bits: int) -> tuple[str, Term]:
    """A weighted sum modulo ``2**bits``, with the positive terms first."""
    total, text = bv(0, bits), ""
    for coefficient, value in sorted(parts, key=lambda part: part[0] < 0):
        term = scaled(low(value.term, bits), abs(coefficient))
        word = value.text if abs(coefficient) == 1 else f"{abs(coefficient)}*{value.text}"
        total = add(total, term) if coefficient > 0 else sub(total, term)
        text += f" + {word}" if coefficient > 0 else f" - {word}"
    if constant or not text:
        total = add(total, bv(constant, bits)) if constant >= 0 else sub(total, bv(-constant, bits))
        text += f" - {-constant}" if constant < 0 else f" + {constant}"
    return text.removeprefix(" + ").replace(" - ", "-", 1) if text.startswith(" - ") else text.removeprefix(" + "), total


def _single(problem: Problem, values: Sequence[Value], kinds: Sequence[str], table: Sequence[Sequence[object]]) -> list[Fact]:
    """Low bits and lower bounds of one value at a time."""
    facts = []
    for column, value in enumerate(values):
        samples = [row[column] for row in table]
        for bits in PARITIES:
            residue = samples[0] & ((1 << bits) - 1) if samples else 0  # type: ignore[operator]
            if samples and all(s & ((1 << bits) - 1) == residue for s in samples):  # type: ignore[operator]
                fact = Fact("congruence", eq(low(value.term, bits), bv(residue, bits)), f"{value.text} = {residue} (mod {1 << bits})")
                facts.append(fact if bits > 1 else _parity(value, residue))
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


def _flags(values: Sequence[Value], table: Sequence[Sequence[object]]) -> list[Fact]:
    """Which kinds of instruction may have set the flags, where it is not always the same one."""
    facts = []
    for column, value in enumerate(values):
        kinds = sorted({row[column] for row in table})  # type: ignore[type-var]
        if value.text.endswith(f".{FLAGS[0]}") and len(kinds) > 1:
            which = or_(*(eq(value.term, bv(kind, 64)) for kind in kinds))  # type: ignore[arg-type]
            facts.append(Fact("flags", which, f"{value.text} is {' or '.join(map(str, kinds))}"))
    return facts


def states_at_nodes(graph: Graph, explored: Sequence[tuple[Pair, Exploration]], labels: tuple[str, str]) -> dict[Node, list[dict[str, object]]]:
    """The concrete pairs of states that the traces reach at each inner node."""
    states: dict[Node, list[dict[str, object]]] = {n: [] for n in graph.nodes if n not in (START, END)}
    for pair, exploration in explored:
        for node, (i, j) in exploration.visits:
            if node in states:
                states[node].append(pair.environment(labels, i, j))
    return states
