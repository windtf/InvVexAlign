"""Guessing invariants from the states that traces pass through.

Everything here is a guess. The refinement step throws away what cannot be
proved, so a bad guess costs time and never soundness. The templates are:

* a constant distance between an address that one loop computes and one that the
  other computes, which is what makes their memory accesses comparable;
* linear relations modulo 2**64 and 2**32 between live values and inputs,
  including the ones that only fix low bits (alignment, parity);
* unsigned order between values of the same kind, and small lower bounds;
* "the upper half is zero" for 64-bit registers that hold 32-bit numbers;
* a register or a vector lane that holds what is in memory near an address that
  a loop computes, for values that nothing else explains;
* which kinds of instruction may have set the flags;
* equality of public memory.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass

from .contract import Fact, Party, Problem, Region
from .graph import END, START, Exploration, Graph, Node
from .isa import FLAGS
from .loops import loop_locations
from .machine import ENTRY, EXIT, PUBLIC, STACK, Check
from .modular import Relation, relations
from .terms import (
    TRUE,
    Term,
    add,
    bv,
    eq,
    evaluate,
    extract,
    low,
    mask,
    or_,
    postorder,
    read,
    scaled,
    show,
    signed,
    sub,
    ule,
    ult,
    var,
    variables,
    zext,
)
from .traces import Pair

NUMBER, POINTER, FRAME = "number", "pointer", "stack pointer"
#: Code multiplies by small numbers. A relation with a larger one is a coincidence between too few test runs.
LARGEST_FACTOR = 1 << 16
LOWER_BOUNDS = (1, 2, 4, 8, 16)
#: How far from an address of the loop to look for a value in memory, and how many places to write down.
NEARBY, MEMORY_FACTS = 64, 2
PARITIES = (1, 2, 3, 4)


# ------------------------------------------------------------------ liveness


def live_bits(party: Party, returns: bool) -> dict[str, dict[str, int]]:
    """The bits of each register that still matter, for each location of a function."""
    abi = party.abi
    kept = {register: mask(bits) for register, bits in map(abi.view, (*abi.callee_saved, abi.stack_pointer, *abi.fixed))}
    if returns:
        kept[abi.result] = mask(abi.registers[abi.result])
    live: dict[str, dict[str, int]] = {EXIT: kept}
    blocks = party.function.blocks
    changed = True
    while changed:
        changed = False
        for location, block in blocks.items():
            wanted = [(term, _every_bit(term)) for event in block.events for term in event.terms]
            for leave in block.exits:
                wanted.append((leave.guard, 1))
                if "pc" in leave.registers:
                    wanted.append((leave.registers["pc"], mask(64)))
                for name, bits in live.get(leave.target, {}).items():
                    wanted.append((leave.registers.get(name, var(name, abi.registers[name])), bits))
            needed = {name: bits for name, bits in demanded(wanted).items() if name in abi.registers}
            if needed != live.get(location):
                live[location] = needed
                changed = True
    return live


def demanded(wanted: Iterable[tuple[Term, int]]) -> dict[str, int]:
    """Which bits of each variable can matter for the given bits of some terms, as a mask."""
    masks: dict[int, int] = {}
    roots = []
    for term, bits in wanted:
        masks[id(term)] = masks.get(id(term), 0) | bits
        roots.append(term)
    found: dict[str, int] = {}
    for term in reversed(list(postorder(*roots))):
        if not (here := masks.get(id(term), 0)):
            continue
        if term.op == "var":
            found[term.param] = here  # type: ignore[index]
        for argument, bits in zip(term.args, _asked_of_arguments(term, here), strict=True):
            masks[id(argument)] = masks.get(id(argument), 0) | bits
    return found


def _asked_of_arguments(term: Term, here: int) -> list[int]:
    """The bits of each argument that some bits of a term depend on."""
    everything = [mask(a.sort) if isinstance(a.sort, int) else 1 for a in term.args]
    match term.op:
        case "extract":
            return [here << term.param[1]]  # type: ignore[index]
        case "concat":
            split = term.args[1].sort
            return [here >> split, here & mask(split)]  # type: ignore[operator, arg-type]
        case "zero_extend":
            return [here & everything[0]]
        case "bvand" | "bvor" | "bvxor" | "bvnot":
            return [here for _ in term.args]
        case "ite" if isinstance(term.sort, int):
            return [1, here, here]
        case "bvadd" | "bvsub" | "bvmul" | "bvneg":  # carries only go up
            return [mask(here.bit_length()) for _ in term.args]
    return everything


def _every_bit(term: Term) -> int:
    return mask(term.sort) if isinstance(term.sort, int) else 1


def live_registers(party: Party, returns: bool) -> dict[str, frozenset[str]]:
    """Registers whose value still matters, for each location of a function."""
    return {location: frozenset(bits) for location, bits in live_bits(party, returns).items()}


# -------------------------------------------------------------------- values


@dataclass(frozen=True)
class Value:
    """A quantity that facts can talk about: 64 bits, or the width of a vector lane."""

    text: str
    term: Term


def lane_widths(party: Party) -> tuple[int, ...]:
    """The sizes of the pieces in which a function takes its vector registers apart."""
    wide = {name for name, bits in party.abi.registers.items() if bits > 64}
    pieces = (t for t in postorder(*party.function.terms) if t.op == "extract" and t.args[0].op == "var" and t.args[0].param in wide)
    return tuple(sorted({t.sort for t in pieces if t.sort in (8, 16, 32, 64)})) or (32,)  # type: ignore[type-var, arg-type]


def _lanes(party: Party, live: Mapping[str, int], width: int) -> list[tuple[str, int, Value]]:
    """The live pieces of some width in a function's vector registers, each with its register and position."""
    found = []
    for name, bits in party.abi.registers.items():
        if bits <= 64 or name not in live or f"{party.label}.{name}" not in party.moving:
            continue
        for at in range(0, bits, width):
            if live[name] >> at & mask(width):
                shown = f"{party.label}.{name.replace('ymm', 'xmm') if at < 128 else name}"
                found.append((name, at, Value(f"{shown}[{at + width - 1}:{at}]", extract(at + width - 1, at, party.now(name)))))
    return found


def loop_addresses(problem: Problem, index: int, *, plain: bool = False) -> list[Value]:
    """Addresses that one side computes on the fly inside a loop.

    A compiler that indexes from a fixed base (``rdi + 4*rcx``) never holds the
    current pointer in a register. With ``plain``, addresses that are just the
    value of a register count too.
    """
    party, runner = problem.parties[index], problem.runners[index]
    registers = set(party.abi.registers)
    found: dict[Term, Value] = {}
    for location in sorted(loop_locations(party)):
        for event in party.function.blocks[location].events:
            if isinstance(event, Check) or event.region != PUBLIC:
                continue
            if (plain or event.address.op != "var") and registers.issuperset(variables(event.address)):
                term = runner.rename(event.address)
                found[term] = Value(show(term), term)
    return list(found.values())


class Vocabulary:
    """The values worth relating at each node: inputs, live registers, stack slots."""

    def __init__(self, problem: Problem, pairs: Sequence[Pair]):
        self.problem = problem
        returns = problem.contract.returns is not None
        self._live = [live_bits(p, returns) for p in problem.parties]
        self._widths = [lane_widths(p) for p in problem.parties]
        self._slots = [self._stack_slots(index, pairs) for index in (0, 1)]
        self._addresses = [loop_addresses(problem, index) for index in (0, 1)]
        # An input that neither function reads explains nothing.
        sides = list(zip(problem.parties, self._live, strict=True))
        needed = {i.name for i in problem.contract.inputs if any(p.abi.view(p.arguments[i.name])[0] in live[ENTRY] for p, live in sides)}
        self.inputs = [Value(i.name, zext(var(i.name, i.bits), 64)) for i in problem.contract.inputs if i.name in needed]
        #: Entry values of whatever the functions overwrite and must put back.
        self.saved = [v for index in (0, 1) for v in self._saved(index)]
        #: Every address that some loop reads or writes, also those that are just a register.
        self._places = [loop_addresses(problem, index, plain=True) for index in (0, 1)]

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
        # What a function puts back is worth tracking only while it is in another register or on the stack.
        names = [register for register, bits in party.kept.values() if bits == 64 and abi.registers[register] == 64]
        terms = [party.initially(name) for name in names if f"{party.label}.{name}" in party.moving]
        if self._slots[index]:
            terms += [party.stack0, party.return_address]
        return [Value(str(term.param), term) for term in dict.fromkeys(terms)]

    def at(self, node: Node) -> tuple[list[Value], list[Value]]:
        """Each side's own values at one node: whatever is live there and can change."""
        sides = []
        for index, party in enumerate(self.problem.parties):
            live = self._live[index].get(node[index], {})
            names = [name for name, bits in party.abi.registers.items() if name in live and bits == 64]
            here = [Value(f"{party.label}.{name}", party.now(name)) for name in names if f"{party.label}.{name}" in party.moving]
            sides.append(here + self._slots[index])
        return sides[0], sides[1]

    def lanes(self, node: Node, width: int) -> list[Value]:
        """The live pieces of that width in the vector registers of both sides."""
        sides = [(p, live, at) for p, live, at, widths in zip(self.problem.parties, self._live, node, self._widths, strict=True) if width in widths]
        return [value for party, live, at in sides for _, _, value in _lanes(party, live.get(at, {}), width)]

    def places(self, node: Node) -> list[Value]:
        """The addresses of both sides' loops, as far as their parts are live at a node."""
        left, right = self._current(self._places, node)
        return [*left, *right]

    def addresses(self, node: Node) -> tuple[list[Value], list[Value]]:
        """Each side's loop addresses, as far as their parts are live at a node."""
        return self._current(self._addresses, node)

    def _current(self, addresses: Sequence[Sequence[Value]], node: Node) -> tuple[list[Value], list[Value]]:
        sides = []
        for index, party in enumerate(self.problem.parties):
            stale = party.moving - {f"{party.label}.{name}" for name in self._live[index].get(node[index], {})}
            sides.append([a for a in addresses[index] if not stale & variables(a.term).keys()])
        return sides[0], sides[1]


def loose_bits(problem: Problem, index: int, pairs: Sequence[Pair], most: int = 100) -> dict[str, int]:
    """How many live vector bits nothing accounts for, at each location of a loop.

    A proof has to say something about every lane that is still needed. That is easy
    while the lane keeps its value, follows a counter, or can be found in memory.
    """
    party = problem.parties[index]
    live = live_bits(party, problem.contract.returns is not None)
    states: dict[str, list[dict[str, object]]] = {at: [] for at in loop_locations(party) if _lanes(party, live[at], 8)}
    values: dict[tuple[str, str], list[set[int]]] = defaultdict(list)
    for pair in pairs:
        seen: dict[tuple[str, str], set[int]] = defaultdict(set)
        for here in (pair.left, pair.right)[index].snapshots:
            if here.location not in states:
                continue
            for name in live[here.location]:
                seen[here.location, name].add(here.registers[name])
            if len(states[here.location]) < most:
                own = {f"{party.label}.{name}": value for name, value in (*here.registers.items(), *here.memory.items())}
                states[here.location].append({**pair.ghosts, **own})
        for key, found in seen.items():
            values[key].append(found)
    places = loop_addresses(problem, index, plain=True)
    loose = {}
    for at, rows in states.items():
        changing = {name: bits for name, bits in live[at].items() if any(len(found) > 1 for found in values[at, name])}
        stale = party.moving - {f"{party.label}.{name}" for name in live[at]}
        near = [p for p in places if not stale & variables(p.term).keys()]
        counters = [party.now(name) for name, bits in party.abi.registers.items() if bits == 64 and name in changing]
        left = dict(changing)
        for width in lane_widths(party):
            lanes = _lanes(party, changing, width)
            table = [[1, *(evaluate(c, state) & mask(width) for c in counters), *(evaluate(lane.term, state) for _, _, lane in lanes)] for state in rows]  # type: ignore[operator]
            explained = {last for r in relations(table, 1 + len(counters) + len(lanes), width) if r.bits == width and (last := _last(r)) is not None}
            for column, (name, start, lane) in enumerate(lanes, start=1 + len(counters)):
                if column in explained or _where_in_memory(problem, near, lane, rows):
                    left[name] &= ~(mask(width) << start)
        loose[at] = sum(bits.bit_count() for name, bits in left.items() if party.abi.registers[name] > 64)
    return loose


def _last(relation: Relation) -> int | None:
    """The column that a relation gives a value for, if it does."""
    column = max(i for i, c in enumerate(relation.coefficients) if c)
    return column if relation.coefficients[column] == 1 else None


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
    wide = vocabulary.lanes(node, 64)
    lanes = [[evaluate(lane.term, state) for lane in wide] for state in states]
    facts += _linear([*everything, *wide], [[*row, *more] for row, more in zip(full_table, lanes, strict=True)], 64)
    kinds = _kinds(problem, values, states, table)
    numbers = [i for i, kind in enumerate(kinds) if kind == NUMBER]
    halves = [Value(_half(values[i].text), low(values[i].term, 32)) for i in numbers]
    half_table = [[row[i] & 0xFFFFFFFF for i in numbers] for row in table]  # type: ignore[operator]
    for width in (32, 16, 8):
        narrow = vocabulary.lanes(node, width)
        if width == 32 or narrow:
            lanes = [[evaluate(lane.term, state) for lane in narrow] for state in states]
            parts = halves if width == 32 else [Value(_half(values[i].text, width), low(values[i].term, width)) for i in numbers]
            rows = [[*(x & mask(width) for x in row), *more] for row, more in zip(half_table, lanes, strict=True)]
            facts += _linear([*parts, *narrow], rows, width)
            facts += _in_memory(problem, vocabulary.places(node), _unexplained([*parts, *narrow], rows, facts), states)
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


def _unexplained(values: Sequence[Value], table: Sequence[Sequence[int]], facts: Sequence[Fact]) -> list[Value]:
    """The values that change and that no equation mentions so far."""
    known = {id(term) for fact in facts if fact.kind in ("linear", "distance") for term in postorder(fact.term)}
    found = []
    for column, value in enumerate(values):
        whole = value.term.args[0] if value.term.op == "extract" and value.term.args[0].sort == 64 else value.term
        if id(value.term) not in known and id(whole) not in known and len({row[column] for row in table}) > 1:
            found.append(value)
    return found


def _in_memory(problem: Problem, places: Sequence[Value], values: Sequence[Value], states: Sequence[Mapping[str, object]]) -> list[Fact]:
    """Values that are the same as what memory holds at a fixed distance from some address."""
    facts = []
    inputs = {i.name for i in problem.contract.inputs}
    for value in values:
        if inputs.issuperset(variables(value.term)):
            continue
        heap = _own_heap(problem, value)
        for place, distance in _where_in_memory(problem, places, value, states)[:MEMORY_FACTS]:
            text, address = sum_of([(1, place)], distance, 64)
            facts.append(Fact("memory", eq(value.term, read(heap, address, value.term.sort // 8)), f"{value.text} = {heap.param}[{text}]"))  # type: ignore[operator]
    return facts


def _own_heap(problem: Problem, value: Value) -> Term:
    """The public memory of the function that a value belongs to."""
    party = next(p for p in problem.parties if any(name.startswith(f"{p.label}.") for name in variables(value.term)))
    return var(f"{party.label}.{PUBLIC}", "Heap")


def _where_in_memory(problem: Problem, places: Sequence[Value], value: Value, states: Sequence[Mapping[str, object]]) -> list[tuple[Value, int]]:
    """The places, with a distance from each, where memory holds a value in every state. Close ones come first."""
    size, heap = value.term.sort // 8, _own_heap(problem, value).param  # type: ignore[operator]
    choices = [(place, distance) for distance in sorted(range(-NEARBY, NEARBY + 1, size), key=abs) for place in places]
    for state in states:
        if not choices:
            break
        wanted = evaluate(value.term, state).to_bytes(size, "little")  # type: ignore[union-attr]
        memory, at = state[heap], {place.text: evaluate(place.term, state) for place in places}  # type: ignore[index]
        choices = [(p, d) for p, d in choices if all(memory[(at[p.text] + d + i) % 2**64] == byte for i, byte in enumerate(wanted))]  # type: ignore[index, operator]
    return choices


def _half(text: str, width: int = 32) -> str:
    return f"low({text})" if width == 32 else f"low{width}({text})"


def _kinds(problem: Problem, values: Sequence[Value], states: Sequence[Mapping[str, object]], table: Sequence[Sequence[object]]) -> list[str]:
    """Tell addresses from numbers, by where the samples lie."""
    regions = problem.contract.regions

    def near(column: int, anchor: Callable[[Mapping[str, object]], tuple[int, int]]) -> bool:
        for state, row in zip(states, table, strict=True):
            first, last = anchor(state)
            if not first - 64 <= row[column] <= last + 64:  # type: ignore[operator]
                return False
        return bool(states)

    def inside(region: Region) -> Callable[[Mapping[str, object]], tuple[int, int]]:
        return lambda state: tuple(evaluate(b, state) for b in region.bounds())  # type: ignore[return-value]

    def frame(party: Party) -> Callable[[Mapping[str, object]], tuple[int, int]]:
        def bounds(state: Mapping[str, object]) -> tuple[int, int]:
            top = state[party.stack0.param]  # type: ignore[index]
            return top - problem.contract.stack, top  # type: ignore[operator, return-value]

        return bounds

    kinds = []
    for column in range(len(values)):
        if any(near(column, inside(r)) for r in regions):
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
