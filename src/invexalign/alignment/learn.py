"""Guessing invariants from the states that traces pass through.

Everything here is a guess. The refinement step throws away what cannot be
proved, so a bad guess costs time and never soundness. The templates are:

* a constant distance between an address that one loop computes and one that the
  other computes, which is what makes their memory accesses comparable;
* linear relations modulo 2**64 and 2**32 between live values and inputs,
  including the ones that only fix low bits (alignment, parity);
* unsigned order between values of the same kind, small lower bounds, and an upper
  bound that is a power of two;
* the same for signed numbers, where a test has seen one below zero, and that such a
  number stays on one side of its first value, which the inputs give;
* "the upper half is zero" for 64-bit registers that hold 32-bit numbers;
* a register or a vector lane that holds what is in memory near an address that
  a loop computes, for values that nothing else explains;
* which kinds of instruction may have set the flags;
* what the last branches on the way to a node decided, as far as the state there
  still shows it: a loop that found a byte different from zero and went on still
  has the address of that byte;
* equality of public memory, or equality but for a few bytes that one function
  has written already and the other has not.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import cache, reduce
from itertools import count, product
from operator import or_ as or_bits
from typing import Never, cast

from ..model.contract import MEMORY, Contract, Fact, Input, Party, Problem, Region
from ..model.graph import END, START, Exploration, Graph, Node
from ..model.isa import FLAG_WORD, FLAGS
from ..model.machine import ENTRY, EXIT, PUBLIC, STACK, Access, Call, Layout, Load, Path, Runner, State, Store, was_open
from ..model.traces import Pair
from ..smt.terms import (
    HEAP,
    TRUE,
    HeapValue,
    Term,
    add,
    bv,
    concat,
    demanded,
    eq,
    evaluate,
    extract,
    low,
    lshr,
    mask,
    or_,
    postorder,
    read,
    rebuild,
    scaled,
    show,
    signed,
    sle,
    slt,
    sub,
    substitute,
    ule,
    ult,
    var,
    variables,
    write,
    zext,
)
from .loops import loop_locations
from .modular import Relation, relations

__all__ = ["Value", "Vocabulary", "candidate_facts", "facts_about_ends", "live_bits", "live_registers", "loop_addresses", "stack_slots", "states_at_nodes"]

NUMBER, POINTER, FRAME = "number", "pointer", "stack pointer"
#: Code multiplies by small numbers. A relation with a larger one is a coincidence between too few test runs.
LARGEST_FACTOR = 1 << 16
LOWER_BOUNDS = (1, 2, 4, 8, 16)
#: The largest value that a test shows is worth proposing as a limit only if it is below this.
SMALL = 64
#: How far from an address of the loop to look for a value in memory, and how many places to write down.
NEARBY, MEMORY_FACTS = 64, 2
#: How many bytes one function may be ahead of the other in writing to memory.
PENDING = 64
#: How many of the last branches on each side to remember, and how many operations a condition may have.
BRANCHES, LARGEST_CONDITION = 4, 200
PARITIES = (1, 2, 3, 4)


# ------------------------------------------------------------------ liveness


def live_bits(party: Party, contract: Contract) -> dict[str, dict[str, int]]:
    """The bits of each register that still matter, for each location of a function."""
    abi = party.abi
    kept = {register: mask(bits) for register, bits in map(abi.view, (*abi.callee_saved, abi.stack_pointer, *abi.fixed))}
    for place in map(party.leaves, contract.outputs):
        whole = abi.registers.get(place.register) == 64
        kept[place.register] = mask(64) if whole else kept.get(place.register, 0) | place.put(0, mask(place.width))
    for name, bits in contract.asked(party.label).items():
        if name in (*abi.registers, FLAG_WORD):
            kept[name] = kept.get(name, 0) | bits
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
                    wanted.append((leave.registers[name] if name in leave.registers else var(name, abi.registers[name]), bits))
            needed = {name: bits for name, bits in demanded(wanted).items() if name in abi.registers}
            if needed != live.get(location):
                live[location] = needed
                changed = True
    return live


def _every_bit(term: Term) -> int:
    return mask(term.sort) if isinstance(term.sort, int) else 1


def live_registers(party: Party, contract: Contract) -> dict[str, frozenset[str]]:
    """Registers whose value still matters, for each location of a function."""
    return {location: frozenset(bits) for location, bits in live_bits(party, contract).items()}


# -------------------------------------------------------------------- values


@dataclass(frozen=True)
class Value:
    """A quantity that facts can talk about: 64 bits, or the width of a vector lane."""

    text: str
    term: Term


def _whole(item: Input) -> list[Value]:
    """An input as numbers of 64 bits. A vector has more than one."""
    term = var(item.name, item.bits)
    if item.bits <= 64:
        return [Value(item.name, zext(term, 64))]
    return [Value(f"{item.name}[{at + 63}:{at}]", extract(at + 63, at, term)) for at in range(0, item.bits, 64)]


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
            if not isinstance(event, Load | Store) or event.region != PUBLIC:
                continue
            if (plain or event.address.op != "var") and registers.issuperset(variables(event.address)):
                term = runner.rename(event.address)
                found[term] = Value(show(term), term)
    return list(found.values())


class _FreshCalls:
    def __init__(self) -> None:
        self._numbers = count()

    def symbolic(self, runner: Runner, path: Path, call: Call, state: State) -> Mapping[str, Term]:
        prefix = f"open.call.{next(self._numbers)}"
        sorts = {name: result.sort for name, result in call.results.items()}
        sorts.update(dict.fromkeys(call.forgets, HEAP))
        return {name: runner.symbol(f"{prefix}.{name}", sort) for name, sort in sorts.items()}

    def concrete(self, call: Call, number: int, registers: Mapping[str, int], memory: Mapping[str, HeapValue], layout: Layout) -> Never:
        raise NotImplementedError("Stack slot inspection only runs on symbols.")


def _stack_accesses(problem: Problem, index: int) -> dict[str, list[Access]]:
    party = problem.parties[index]
    runner = problem.runners[index] if party.calls is None else Runner(party.function, party.label, party.abi.registers, _FreshCalls())
    outputs = STACK in problem.contract.asked(party.label)
    wanted = (Load, Store) if outputs else Load
    available = {f"{party.label}.{name}" for name in (*party.abi.registers, *party.function.memories)}
    accesses: dict[str, list[Access]] = defaultdict(list)
    for at, block in party.function.blocks.items():
        if not any(isinstance(event, wanted) and event.region == STACK for event in block.events):
            continue
        for access in runner.visit((at,)).accesses:
            if access.region == STACK and (access.kind == "load" or outputs) and available.issuperset(variables(access.condition, access.address)):
                accesses[at].append(access)
    return accesses


def stack_slots(problem: Problem, index: int, pairs: Sequence[Pair]) -> list[Value]:
    """Fixed stack loads, any stack outputs and the return address."""
    party = problem.parties[index]
    base, heap = party.stack0, var(f"{party.label}.{STACK}", "Heap")
    if heap.param not in party.moving:
        return []
    places = {(0, party.abi.return_slot)} if party.abi.return_slot and not problem.contract.before_return else set()
    accesses = _stack_accesses(problem, index)
    loads: dict[tuple[str, int, int], int | None] = {}
    for pair in pairs:
        top = cast(int, pair.ghosts[str(base.param)])
        for here in (pair.left, pair.right)[index].snapshots:
            if here.location not in accesses:
                continue
            state = {f"{party.label}.{name}": value for name, value in (*here.registers.items(), *here.memory.items())}
            known: dict[int, object] = {}
            for access in accesses[here.location]:
                if not evaluate(access.condition, state, known):
                    continue
                address = cast(int, evaluate(access.address, state, known))
                offset = signed((address - top) % 2**64, 64)
                if access.kind == "store":
                    places.add((offset, access.size))
                else:
                    site = here.location, access.event, access.size
                    if loads.setdefault(site, offset) != offset:
                        loads[site] = None
    places.update((offset, size) for (_, _, size), offset in loads.items() if offset is not None)
    words = {(start + i, min(size - i, 8)) for start, size in places for i in range(0, size, 8)}
    found = []
    for offset, size in sorted(words):
        text = f"{heap.param}[{offset}]" if size == 8 else f"{heap.param}[{offset}, {size} bytes]"
        found.append(Value(text, zext(read(heap, add(base, bv(offset, 64)), size), 64)))
    return found


class Vocabulary:
    """The values worth relating at each node: inputs, live registers, stack slots."""

    def __init__(self, problem: Problem, pairs: Sequence[Pair], *, data: bool = True):
        self.problem = problem
        self.data = data
        self._live = [live_bits(p, problem.contract) for p in problem.parties]
        self._widths = [lane_widths(p) for p in problem.parties] if data else [(), ()]
        self._slots = [stack_slots(problem, index, pairs) for index in (0, 1)]
        self._addresses = [loop_addresses(problem, index) for index in (0, 1)]
        # An input that neither function reads explains nothing.
        sides = list(zip(problem.parties, self._live, strict=True))
        needed = [i for i in problem.contract.passed if any(p.entry_name(p.carries(i)) in live[ENTRY] for p, live in sides)]
        self.inputs = [value for item in needed for value in _whole(item)]
        varied = [i for i in problem.halved() if i in needed and any(p.sample.inputs[i.name] >> 32 for p in pairs)]
        self.inputs += [Value(_half(i.name), zext(low(var(i.name, i.bits), 32), 64)) for i in varied]
        #: Entry values of whatever the functions overwrite and must put back.
        self.saved = [v for index in (0, 1) for v in self._saved(index)]
        #: Every address that some loop reads or writes, also those that are just a register.
        self._places = [loop_addresses(problem, index, plain=True) for index in (0, 1)] if data else [[], []]

    def _saved(self, index: int) -> list[Value]:
        party = self.problem.parties[index]
        abi = party.abi
        # What a function puts back is worth tracking only while it is in another register or on the stack.
        names = [place.register for place in party.found.values() if place.width == abi.registers[place.register] == 64]
        terms = [party.initially(name) for name in names if f"{party.label}.{name}" in party.moving]
        if self._slots[index]:
            terms += [party.stack0, *(() if self.problem.contract.before_return else (party.return_address,))]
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
    live = live_bits(party, problem.contract)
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


def candidate_facts(problem: Problem, vocabulary: Vocabulary, graph: Graph, node: Node, states: Sequence[Mapping[str, object]]) -> list[Fact]:
    """Everything the templates can say about a node of a graph that all its states satisfy."""
    left, right = vocabulary.at(node)
    pending = _pending(problem, vocabulary.places(node), states) if vocabulary.data else []
    words = _words(problem, pending)
    left, right = [*left, *words[0]], [*right, *words[1]]
    values = [*vocabulary.inputs, *left, *right]
    everything = [*vocabulary.saved, *values]
    full_table = _table(everything, states)
    table = [row[len(vocabulary.saved) :] for row in full_table]
    facts = [problem.heaps_equal(), *_equal_but_for(problem, pending)] if vocabulary.data else []
    facts += _distances(vocabulary.addresses(node), (left, right), states)
    wide = vocabulary.lanes(node, 64)
    lanes = _table(wide, states)
    facts += _linear([*everything, *wide], [[*row, *more] for row, more in zip(full_table, lanes, strict=True)], 64)
    kinds = _kinds(problem, values, states, table)
    numbers = [i for i, kind in enumerate(kinds) if kind == NUMBER]
    halves = [Value(_half(values[i].text), low(values[i].term, 32)) for i in numbers]
    half_table = [[row[i] & 0xFFFFFFFF for i in numbers] for row in table]  # type: ignore[operator]
    for width in (32, 16, 8):
        narrow = vocabulary.lanes(node, width)
        if width == 32 or narrow:
            lanes = _table(narrow, states)
            parts = halves if width == 32 else [Value(_half(values[i].text, width), low(values[i].term, width)) for i in numbers]
            rows = [[*(x & mask(width) for x in row), *more] for row, more in zip(half_table, lanes, strict=True)]
            facts += _linear([*parts, *narrow], rows, width)
            if vocabulary.data:
                facts += _in_memory(problem, vocabulary.places(node), _unexplained([*parts, *narrow], rows, facts), states)
    for i, value in enumerate(values):
        if kinds[i] == NUMBER and all(row[i] < 1 << 32 for row in table):  # type: ignore[operator]
            facts.append(Fact("range", eq(extract(63, 32, value.term), bv(0, 32)), f"{value.text} < 2^32"))
    # An equation says all there is to say about a value that is the same as an earlier one. And where the
    # upper half of a value is zero, there is nothing to say about the lower one that is not about both.
    new = [n for i in _different(full_table) if (n := i - len(vocabulary.saved)) >= 0]
    wide = {i for i in new if any(row[i] >> 32 for row in table)}  # type: ignore[operator]
    places = [(n, i) for n, i in enumerate(numbers) if i in new]
    facts += _single(values, kinds, table, new)
    for column in new:
        if kinds[column] == FRAME:
            facts += _frame_bounds(problem, values[column], states, [cast(int, row[column]) for row in table])
    facts += _single(halves, [NUMBER] * len(halves), half_table, [n for n, i in places if i in wide])
    facts += _order(values, kinds, table, [(i, j) for i in new for j in new])
    facts += _order(halves, [NUMBER] * len(halves), half_table, [(n, m) for n, i in places for m, j in places if i in wide or j in wide])
    first = _on_arrival(problem, graph, node)
    # A half with a sign, unless the whole value is the same number with the same sign.
    odd = [n for n, i in places if any(signed(row[i], 64) != signed(row[i] & mask(32), 32) for row in table)]  # type: ignore[arg-type, operator]
    if signs := [*_with_sign(values, table, [i for i in new if kinds[i] == NUMBER], first), *_with_sign(halves, half_table, odd, first)]:
        # Then the end of a loop may be given by more than a sum, too, such as half of the length.
        explained = {fact.text.split(" = ")[0] for fact in facts if fact.kind == "linear"}
        still = [value for i, value in enumerate(values) if i in new and kinds[i] == NUMBER and value.text not in explained]
        facts += [Fact("first", eq(value.term, start), f"{value.text} = {show(start)}") for value in still if (start := first(value.term))]
    facts += signs
    facts += _flags(values, table)
    facts += _decided(problem, graph, node)
    unique = {f.term: f for f in reversed(facts) if f.term is not TRUE}
    kept = list(reversed(unique.values()))
    for state in states:
        known: dict[int, object] = {}
        kept = [f for f in kept if evaluate(f.term, state, known)]
    return kept


def facts_about_ends(problem: Problem, vocabulary: Vocabulary, node: Node, states: Sequence[Mapping[str, object]]) -> list[Fact]:
    """Which addresses never pass the end of a region, and which numbers are never above its size in bytes.

    An index is compared with the number of items like any other two values. This is for one that counts
    bytes. Such facts are seldom needed, and hard on the solver, so they wait until a proof fails without them.
    """
    limits: list[tuple[str, Value]] = []
    for region in problem.contract.regions:
        if not (region.base.is_const and region.count.is_const):
            size = scaled(zext(region.count, 64), region.stride)
            text = str(region.count.value if region.count.is_const else region.count.param)
            limits += [(POINTER, Value(f"the end of {region.name}", add(region.base, size)))]
            limits += [(NUMBER, Value(f"{region.stride}*{text}", size))] if region.stride > 1 and not region.count.is_const else []
    left, right = vocabulary.at(node)
    values = [*vocabulary.inputs, *left, *right]
    table = _table(values, states)
    kinds = _kinds(problem, values, states, table)
    columns = [n for n in _different(table) if n >= len(vocabulary.inputs)]
    facts = []
    for kind, limit in limits:
        ends: list = [evaluate(limit.term, state) for state in states]
        for column in columns:
            distances = [end - row[column] for row, end in zip(table, ends, strict=True)] if kinds[column] == kind else [-1]
            if min(distances) >= 0:
                facts.append(Fact("order", ule(values[column].term, limit.term), f"{values[column].text} <= {limit.text}"))
                facts += _apart(values[column], limit, min(distances))
    return [*facts, *_about_the_rest(problem, [values[column] for column in columns if kinds[column] == POINTER], states)]


def _about_the_rest(problem: Problem, places: Sequence[Value], states: Sequence[Mapping[str, object]]) -> Iterator[Fact]:
    """What the contract promises about a region of any size, said about the part from some address on.

    If a buffer has a zero in it and none came up so far, there is one in the rest. This is only a guess, as all of
    these facts are, so a proof has to show that it stays true.
    """
    for region in problem.contract.regions:
        size = region.stride.bit_length() - 1
        if region.base.op != "var" or region.count.op != "var" or region.stride != 1 << size:
            continue
        end = add(region.base, scaled(zext(region.count, 64), region.stride))
        promises = [(text, term) for text, term in problem.contract.assume if {region.base.param, region.count.param} <= variables(term).keys()]
        for (text, term), place in product(promises, places):
            left = low(lshr(sub(end, place.term), bv(size, 64)), region.count.sort)  # type: ignore[arg-type]
            said = substitute(term, {region.base.param: place.term, region.count.param: left, MEMORY: _own_heap(problem, place)})
            if all(evaluate(said, state) for state in states):
                yield Fact("rest", said, f"from {place.text} to the end of {region.name}: {text}")


def _table(values: Sequence[Value], states: Sequence[Mapping[str, object]]) -> list[list[object]]:
    """What each value is in each state."""
    found = []
    for state in states:
        known: dict[int, object] = {}
        found.append([evaluate(v.term, state, known) for v in values])
    return found


def _decided(problem: Problem, graph: Graph, node: Node) -> list[Fact]:
    """What the last branches on the way to a node decided, in terms of the state there."""
    found = {}
    for edge in graph.edges:
        if edge.target == node:
            for runner, path in zip(problem.runners, (edge.left, edge.right), strict=True):
                guards, state = runner.after(path)
                after = runner.environment(state)
                for guard in guards[-BRANCHES:]:
                    for part in guard.args if guard.op == "and" else (guard,):
                        if part is TRUE or sum(1 for _ in postorder(part)) > LARGEST_CONDITION:
                            continue
                        if (now := _seen_after(part, after)) is not None:
                            found[now] = Fact("branch", now, show(now))
    return list(found.values())


def _seen_after(condition: Term, after: Mapping[str, Term]) -> Term | None:
    """A condition on a state, in terms of the state that some steps have led to, or None if that no longer shows it.

    ``after`` says what each variable of the first state has become. A value that the processor's manual leaves open was
    a new one on the way, and nothing holds it now.
    """
    # Where each old value is now. A register that was only moved on by a constant still gives its old value away.
    # The lower half of a register comes second, for values that are nowhere else.
    places: dict[Term, Term] = {}
    halves: dict[Term, Term] = {}
    for name, value in sorted(after.items(), key=lambda item: item[1].param != item[0]):
        here = var(f"{name}'", value.sort)
        inner = [(halves, value.args[0], low(here, value.args[0].sort))] if value.op == "zero_extend" else []  # type: ignore[arg-type]
        for known, old, part in ((places, value, here), *inner):
            if not old.is_const:
                known.setdefault(old, part)
            if old.op == "bvadd" and old.args[1].is_const:
                known.setdefault(old.args[0], sub(part, old.args[1]))

    def rebuilt(term: Term, now: Callable[[Term], Term | None]) -> Term | None:
        if term.op == "var" and (term.param in after or was_open(term)):
            return None
        parts = [now(part) for part in term.args]
        return None if None in parts else rebuild(term, tuple(parts)) if parts else term  # type: ignore[arg-type]

    @cache
    def exactly(term: Term) -> Term | None:
        return places[term] if term in places else rebuilt(term, exactly)

    @cache
    def now(term: Term) -> Term | None:
        return exactly(term) or halves.get(term) or rebuilt(term, now)

    found = now(condition)
    return found if found is None else substitute(found, {f"{name}'": var(name, value.sort) for name, value in after.items()})


@dataclass(frozen=True)
class Piece:
    """A few bytes at a fixed distance from some address."""

    address: Value
    size: int


def _pending(problem: Problem, places: Sequence[Value], states: Sequence[Mapping[str, object]]) -> list[Piece]:
    """Where the two public memories differ, if that is always the same few bytes from some address on.

    One function may keep a value in a register that the other one has already written.
    """
    ours, theirs = (heap.param for heap in problem.heaps)
    differing = [state[ours].differences(state[theirs]) for state in states]  # type: ignore[attr-defined, index]
    if not any(differing):
        return []
    sizes = {e.size for p in problem.parties for at in loop_locations(p) for e in p.function.blocks[at].events if isinstance(e, Store) and e.region == PUBLIC}
    size = min((n for n in sizes if n <= 8), default=8)
    for place in (None, *places):
        offsets: set[int] = set()
        for state, addresses in zip(states, differing, strict=True):
            base = evaluate(place.term, state) if place else 0
            offsets |= {signed((a - base) % 2**64, 64) // size for a in addresses}  # type: ignore[operator]
            if len(offsets) * size > PENDING:
                break
        else:
            chosen = [sum_of([(1, place)] if place else [], offset * size, 64) for offset in sorted(offsets)]
            return [Piece(Value(text if place else hex(int(text)), term), size) for text, term in chosen]
    return []


def _equal_but_for(problem: Problem, pending: Sequence[Piece]) -> Iterator[Fact]:
    """Memory is equal but for some pieces, about which the fact says nothing."""
    left, right = problem.heaps
    if pending:
        other = right
        for piece in pending:
            other = write(other, piece.address.term, read(left, piece.address.term, piece.size))
        where = ", ".join(f"[{piece.address.text}]" for piece in pending)
        text = f"public memory is equal, but for {pending[0].size} bytes at {where}"
        yield Fact("heap", eq(left, other), text)


def _words(problem: Problem, pending: Sequence[Piece]) -> tuple[list[Value], list[Value]]:
    """What each side has at those places."""
    left, right = (
        [Value(f"{heap.param}[{piece.address.text}, {piece.size} bytes]", zext(read(heap, piece.address.term, piece.size), 64)) for piece in pending]
        for heap in problem.heaps
    )
    return left, right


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
            top, (below, above) = state[party.stack0.param], problem.frame(party)  # type: ignore[index]
            return top + below, top + above  # type: ignore[operator, return-value]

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


def _frame_bounds(problem: Problem, value: Value, states: Sequence[Mapping[str, object]], addresses: Sequence[int]) -> Iterator[Fact]:
    for party in problem.parties:
        top = party.stack0
        distances = [signed((cast(int, state[str(top.param)]) - address) % 2**64, 64) for state, address in zip(states, addresses, strict=True)]
        lo, hi = min(distances), max(distances)
        below, above = problem.frame(party)
        if below <= -hi < -lo <= above:
            distance = sub(top, value.term)
            text = f"{top.param} - {value.text}"
            compare = ule if lo >= 0 else sle
            yield Fact("range", compare(bv(lo, 64), distance), f"{lo} <= {text}")
            yield Fact("range", compare(distance, bv(hi, 64)), f"{text} <= {hi}")
            return


def _linear(values: Sequence[Value], table: Sequence[Sequence[object]], width: int) -> list[Fact]:
    rows = [[1, *row] for row in {tuple(row): None for row in table}]
    found = (*relations(rows, len(values) + 1, width), *_copies(rows, width))
    return [f for r in found if (f := _relation(values, r)) is not None]


def _copies(rows: Sequence[Sequence[object]], width: int) -> Iterator[Relation]:
    """Each value that changes and always is at the same distance from an earlier one.

    With more values than runs, any value is some sum of the ones before it, by coincidence. Such a sum then stands
    where this simple relation would have been.
    """
    first: dict[tuple[int, ...], int] = {}
    for column, samples in enumerate(zip(*rows, strict=True)):
        steps = tuple((sample - samples[0]) & mask(width) for sample in samples)
        if any(steps) and (earlier := first.setdefault(steps, column)) != column:
            factors = {0: rows[0][earlier] - samples[0], earlier: -1, column: 1}  # type: ignore[operator]
            yield Relation(tuple(factors.get(i, 0) & mask(width) for i in range(len(rows[0]))), width)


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


def _single(values: Sequence[Value], kinds: Sequence[str], table: Sequence[Sequence[object]], columns: Iterable[int]) -> list[Fact]:
    """Low bits and bounds of one value at a time."""
    facts = []
    for column in columns:
        value, samples = values[column], [row[column] for row in table]
        for bits in PARITIES:
            residue = samples[0] & ((1 << bits) - 1)  # type: ignore[operator]
            if all(s & ((1 << bits) - 1) == residue for s in samples):  # type: ignore[operator]
                fact = Fact("congruence", eq(low(value.term, bits), bv(residue, bits)), f"{value.text} = {residue} (mod {1 << bits})")
                facts.append(fact if bits > 1 else _parity(value, residue))
        if kinds[column] == NUMBER:
            width = value.term.sort
            for bound in LOWER_BOUNDS:
                if min(samples) >= bound:  # type: ignore[type-var]
                    facts.append(Fact("range", ule(bv(bound, width), value.term), f"{value.text} >= {bound}"))  # type: ignore[arg-type]
            # The largest one if it is small, as after a division, and the power of two next above, as after a shift.
            most: int = max(samples)  # type: ignore[assignment, type-var]
            above = 1 << (most - 1).bit_length() if most else 1
            for bound in sorted({most, above} if 0 < most < SMALL else {above}):
                if bound >> 32 == 0:
                    facts.append(Fact("range", ule(value.term, bv(bound, width)), f"{value.text} <= {bound if bound < 1024 else hex(bound)}"))  # type: ignore[arg-type]
    return facts


def _different(table: Sequence[Sequence[object]]) -> list[int]:
    """The columns of a table that are not the same as an earlier one."""
    return list({column: n for n, column in reversed(list(enumerate(zip(*table, strict=True))))}.values())[::-1]


def _order(values: Sequence[Value], kinds: Sequence[str], table: Sequence[Sequence[object]], pairs: Iterable[tuple[int, int]]) -> list[Fact]:
    """Which values are never above which others, among the given pairs of them."""
    facts = []
    for i, j in pairs:
        if i == j or kinds[i] != kinds[j] or kinds[i] == FRAME:
            continue
        a, b = values[i], values[j]
        gaps = [row[j] - row[i] for row in table]  # type: ignore[operator]
        if min(gaps) > 0:
            facts.append(Fact("order", ult(a.term, b.term), f"{a.text} < {b.text}"))
        elif min(gaps) == 0:
            facts.append(Fact("order", ule(a.term, b.term), f"{a.text} <= {b.text}"))
        else:
            continue
        facts += _apart(a, b, min(gaps))
        facts += _close(a, b, max(gaps), max(_step(row[column] for row in table) for column in (i, j)))  # type: ignore[misc]
    return facts


def _on_arrival(problem: Problem, graph: Graph, node: Node) -> Callable[[Term], Term | None]:
    """What something is when a run comes to a node for the first time, in terms of the inputs, if that is the same on every way there."""
    inputs = {item.name for item in problem.contract.inputs}
    given: dict[str, Term] = {}
    for party in problem.parties:
        for item in problem.contract.passed:
            place = party.carries(item)
            name = party.entry_name(place)
            whole = given.get(f"{party.label}.{name}", party.now(name))
            above, end = whole.sort, place.low + place.width
            parts = [extract(above - 1, end, whole)] if end < above else []  # type: ignore[operator]
            parts += [low(var(item.name, item.bits), place.width), *([low(whole, place.low)] if place.low else [])]
            given[f"{party.label}.{name}"] = concat(*parts)
    ways = []
    for edge in graph.edges:
        if edge.target == node and edge.source != node:
            after: dict[str, Term] = {}
            for runner, path in zip(problem.runners, (edge.left, edge.right), strict=True):
                after |= runner.environment(runner.after(path)[1])
            ways.append(after if edge.source == START else {})

    def first(term: Term) -> Term | None:
        found = {substitute(substitute(term, way), given) for way in ways}
        return next(iter(found)) if len(found) == 1 and all(inputs >= variables(value).keys() for value in found) else None

    return first


def _with_sign(values: Sequence[Value], table: Sequence[Sequence[object]], columns: Sequence[int], first: Callable[[Term], Term | None]) -> list[Fact]:
    """Order and bounds of numbers that are below zero at times. Without their sign, a comparison says little about them.

    An index that starts at zero never goes below it. For one that starts below zero, only the inputs say how far that is.
    So it is compared with its ``first`` value.
    """
    facts = []
    seen = {i: [signed(row[i], values[i].term.sort) for row in table] for i in columns}  # type: ignore[arg-type]
    below = {i for i in columns if min(seen[i]) < 0}
    for i in sorted(below):
        if (start := first(values[i].term)) not in (None, values[i].term):
            facts.append(Fact("order", sle(start, values[i].term), f"{show(start)} <= {values[i].text} (signed)"))  # type: ignore[arg-type]
            facts.append(Fact("order", sle(values[i].term, start), f"{values[i].text} <= {show(start)} (signed)"))  # type: ignore[arg-type]
    for i in sorted(below):
        value, least, most = values[i], min(seen[i]), max(seen[i])
        width: int = value.term.sort  # type: ignore[assignment]
        if most < 0:
            facts.append(Fact("range", slt(value.term, bv(0, width)), f"{value.text} < 0 (signed)"))
        limits = [("<=", -bound) for bound in LOWER_BOUNDS[1:] if most <= -bound]
        limits += [("<=", bound) for bound in _round(most)] + [(">=", -bound) for bound in _round(-least)]
        for sign, limit in limits:
            if abs(limit) < 1 << min(width - 1, 33):
                a, b = (value.term, bv(limit & mask(width), width))[:: 1 if sign == "<=" else -1]
                facts.append(Fact("range", sle(a, b), f"{value.text} {sign} {limit if abs(limit) < 1024 else hex(limit)} (signed)"))
    for i, j in product(columns, repeat=2):
        gaps = [b - a for a, b in zip(seen[i], seen[j], strict=True)]
        if i == j or not {i, j} & below or min(gaps) < 0:
            continue
        a, b = values[i], values[j]  # type: ignore[assignment]
        compare, sign = (slt, "<") if min(gaps) else (sle, "<=")
        facts.append(Fact("order", compare(a.term, b.term), f"{a.text} {sign} {b.text} (signed)"))  # type: ignore[attr-defined]
        facts += _apart(a, b, min(gaps))  # type: ignore[arg-type]
        facts += _close(a, b, max(gaps), max(_step(row[column] for row in table) for column in (i, j)))  # type: ignore[arg-type, misc]
    return facts


def _round(most: int) -> list[int]:
    """What to propose as a limit for a number that a test has seen: itself if it is small, and the next power of two above."""
    if most <= 0:
        return []
    return sorted({most, 1 << (most - 1).bit_length()} if most < SMALL else {1 << (most - 1).bit_length()})


def _apart(a: Value, b: Value, least: int) -> list[Fact]:
    """How far one value stays below another at least, as at the top of a loop that takes several items per round."""
    if not 1 < least < 2 * SMALL:
        return []
    gap = 1 << least.bit_length() - 1
    return [Fact("order", ule(bv(gap, a.term.sort), sub(b.term, a.term)), f"{b.text} - {a.text} >= {gap}")]  # type: ignore[arg-type]


def _close(a: Value, b: Value, most: int, step: int) -> list[Fact]:
    """How far one value stays below another at most, as after a loop that takes several items per round.

    What is left over is less than one round, and so is the distance to the next multiple of four below. A few
    tests may not show the largest distance. If one of the values moves in steps, the step says what it can be.
    """
    bounds = {bound for bound in (most, step - 1) if 0 < most <= bound < SMALL and (bound + 1).bit_count() == 1}
    return [Fact("order", ule(sub(b.term, a.term), bv(bound, a.term.sort)), f"{b.text} - {a.text} <= {bound}") for bound in sorted(bounds)]  # type: ignore[arg-type]


def _step(samples: Iterable[int]) -> int:
    """The largest power of two that divides all differences between some numbers, or 1 if they are all the same."""
    first, *others = samples
    different = reduce(or_bits, (first ^ other for other in others), 0)
    return different & -different or 1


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
