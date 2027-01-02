"""Finding which moments of two runs belong together.

A candidate is a predicate ``a*x - b*y = k`` between one quantity of each side,
with or without equal public memory. It is tried at every pair of positions in
every pair of training traces, and the matches become a graph. The predicates
are only a way to propose graphs. No proof ever relies on one.

Beyond the registers the paper uses, the quantities include addresses that a
loop computes on the fly (``rdi + 4*rcx``), because a compiler that indexes from
a fixed base never holds the current pointer in a register, and the offsets
``x - base`` and ``count - x``, so that an index can match a pointer, and a
counter that runs down can match one that runs up. Code that keeps its variables
on the stack has their values there as quantities.
"""

from __future__ import annotations

from bisect import bisect_left
from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Hashable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import islice, pairwise, product
from operator import itemgetter

from ..model.case import Given, Limits
from ..model.contract import Party, Problem
from ..model.graph import END, START, Edge, Exploration, Graph, Node, Position, align, explore, make_graph, simplify, structural_problems
from ..model.machine import ENTRY, EXIT, PUBLIC, Function, Path, Snapshot, Store
from ..model.traces import Pair
from ..proof.outcome import CHOICES, EDGES, PATHS, PREDICATES
from ..smt.terms import Term, evaluate, low, signed, sub, var, variables, zext
from .learn import Value, live_registers, loop_addresses, loose_bits, stack_slots
from .loops import loop_by_loop, loop_locations, loops, nesting

__all__ = [
    "COEFFICIENTS",
    "Candidate",
    "LoopByLoop",
    "Predicate",
    "build",
    "candidates",
    "cuts",
    "every_run",
    "every_run_seen",
    "matches",
    "predicates",
    "quantities",
    "rejection",
    "short_runs",
]

COEFFICIENTS = ((1, 1), (1, 2), (2, 1), (1, 4), (4, 1), (1, 8), (8, 1), (1, 16), (16, 1))
WORD = 1 << 64
#: How many graphs to build before choosing the one to try first.
BATCH = 12
#: How many pairs of runs to list one by one, and how many short runs of each side and pairs of them to try for a test.
LISTED, SHORT, PAIRS = 1000, 30, 150
#: How often these short runs go round a loop, unless the contract says something else.
LAPS = 4


@dataclass(frozen=True)
class Predicate:
    """``a*left - b*right = offset``, or nothing about registers at all if there is no quantity."""

    left: Value | None
    right: Value | None
    a: int
    b: int
    offset: int
    heap: bool

    @property
    def text(self) -> str:
        if self.left is None or self.right is None:
            return "public memory is equal"

        def side(times: int, quantity: Value) -> str:
            compound = " " in quantity.text
            return quantity.text if times == 1 else f"{times}*({quantity.text})" if compound else f"{times}*{quantity.text}"

        offset = signed(self.offset, 64)
        tail = "" if offset == 0 else f" + {offset}" if offset > 0 else f" - {-offset}"
        memory = " and public memory is equal" if self.heap else ""
        return f"{side(self.a, self.left)} = {side(self.b, self.right)}{tail}{memory}"


@dataclass(frozen=True)
class LoopByLoop:
    """A predicate for every pair of loops. Inside a loop within another one, the predicate of the outer one has to hold, too."""

    #: Where each loop is on the two sides, without the loops inside it, and what has to hold there.
    parts: tuple[tuple[frozenset[str], frozenset[str], tuple[Predicate, ...]], ...]

    @property
    def heap(self) -> bool:
        return any(predicate.heap for _, _, needed in self.parts for predicate in needed)

    @property
    def text(self) -> str:
        return "; ".join(f"loop {n}: {needed[-1].text}" for n, (_, _, needed) in enumerate(self.parts, 1))


@dataclass
class Candidate:
    """A graph worth trying, and what became of it."""

    predicate: Predicate | LoopByLoop | Given | None
    score: float
    #: Whether loops inside loops stay whole because the other function has none to go with them.
    outer: bool = False
    graph: Graph | None = None
    history: list[dict] = field(default_factory=list)
    explored: list[tuple[Pair, Exploration]] = field(default_factory=list)
    #: Whether the graph describes every training run.
    fits: bool = False
    outcome: str = "not tried"
    #: Which limit has kept it out, if one has.
    limited: str = ""

    @property
    def usable(self) -> bool:
        return self.graph is not None and not self.outcome.startswith("rejected")

    @property
    def uncut(self) -> bool:
        """Whether the graph nowhere cuts a loop. Then it only lists the runs that it was made from."""
        return self.graph is not None and set(self.graph.nodes) <= {START, END}

    @property
    def text(self) -> str:
        said = self.predicate.text if self.predicate else "match only the two entries and the two exits"
        return f"{said}, with inner loops as part of the paths" if self.outer else said


# ---------------------------------------------------------------- quantities


Live = Mapping[str, frozenset[str]]


def _registers(party: Party, term: Term) -> frozenset[str]:
    prefix = f"{party.label}."
    return frozenset(name.removeprefix(prefix) for name in variables(term) if name.startswith(prefix) and name.removeprefix(prefix) in party.abi.registers)


def quantities(problem: Problem, index: int, pairs: Sequence[Pair] = ()) -> list[Value]:
    """What one side offers for matching, simplest first. The runs show which pieces of its stack frame it uses, and what its loops start with."""
    party = problem.parties[index]
    contract = problem.contract
    loops = loop_locations(party)
    live = live_registers(party, contract)
    names = [r for r, bits in party.abi.registers.items() if bits == 64 and any(r in live[at] for at in loops)]
    found = [Value(f"{party.label}.{r}", var(f"{party.label}.{r}", 64)) for r in names]
    found += stack_slots(problem, index, pairs)
    counters = _counters(problem, index, found, pairs)
    found += loop_addresses(problem, index)
    counts = [i for i in contract.inputs if any(var(i.name, i.bits) is r.count for r in contract.regions)]
    extra = []
    for quantity in found:
        text = f"({quantity.text})" if " " in quantity.text else quantity.text
        for base in dict.fromkeys(r.base for r in contract.regions if not r.base.is_const):
            extra.append(Value(f"{text} - {base.param}", sub(quantity.term, base)))
        extra.append(Value(f"low({quantity.text})", zext(low(quantity.term, 32), 64)))
        for item in counts:
            count = var(item.name, item.bits)
            rest = sub(count, low(quantity.term, item.bits))
            extra.append(Value(f"{item.name} - {text}", zext(rest, 64)))
    return [*found, *extra, *counters]


def _counters(problem: Problem, index: int, found: Sequence[Value], pairs: Sequence[Pair]) -> Iterator[Value]:
    """How far each value has come that has some input in it whenever a loop begins. It may count down from there."""
    party, contract = problem.parties[index], problem.contract
    parts = [loop.locations for loop in loops(party)]
    begins: list[list[dict[str, object]]] = [[] for _ in parts]
    for pair in pairs:
        trace = (pair.left, pair.right)[index].snapshots
        for before, here in pairwise(trace):
            for n, locations in enumerate(parts):
                if here.location in locations and before.location not in locations:
                    begins[n].append(_environment(party, pair, here))
    known = {r.base.param for r in contract.regions} | {r.count.param for r in contract.regions}
    for quantity, item in product(found, contract.inputs):
        if item.bits not in (32, 64) or item.name in known:
            continue
        start = low(quantity.term, item.bits)
        if any(states and all(evaluate(start, state) == state[item.name] for state in states) for states in begins):
            yield Value(f"{item.name} - {quantity.text}", zext(sub(var(item.name, item.bits), start), 64))


# ---------------------------------------------------------------- candidates


#: Positions of a trace, by something that has to be the same on the other side, and then by a value.
Groups = dict[Hashable, dict[int, list[int]]]
#: Positions of the left trace in their order, each with the right ones that go with it.
Hits = list[tuple[int, list[int]]]


@dataclass
class _Table:
    """The value of each quantity at each position of one trace."""

    columns: list[list[int | None]]
    #: Positions inside a loop.
    looping: list[int]
    #: Whether the trace comes to one of them twice.
    round: bool
    #: For each position what has to be the same on the other side, whatever predicate comes on top.
    marks: Sequence[Hashable | None] = ()
    _grouped: dict[tuple[int, int], Groups] = field(default_factory=dict)

    def grouped(self, column: int, factor: int) -> Groups:
        """The positions inside a loop by their marks, and then by a multiple of one quantity."""
        if (column, factor) not in self._grouped:
            found: Groups = {}
            for i in self.looping:
                value, mark = self.columns[column][i], self.marks[i]
                if value is not None and mark is not None:
                    found.setdefault(mark, {}).setdefault(factor * value % WORD, []).append(i)
            self._grouped[column, factor] = found
        return self._grouped[column, factor]


def _tabulate(problem: Problem, index: int, items: Sequence[Value], pair: Pair, loops: frozenset[str]) -> _Table:
    party = problem.parties[index]
    trace = (pair.left, pair.right)[index]
    columns: list[list[int | None]] = [[] for _ in items]
    live = live_registers(party, problem.contract)
    required = [_registers(party, item.term) for item in items]
    for here in trace.snapshots:
        environment, known = _environment(party, pair, here), {}
        for column, item, registers in zip(columns, items, required, strict=True):
            if registers <= live[here.location]:
                value = evaluate(item.term, environment, known)
                assert isinstance(value, int)
                column.append(value)
            else:
                column.append(None)
    visits = [s.location for s in trace.snapshots if s.location in loops]
    return _Table(columns, [i for i, s in enumerate(trace.snapshots) if s.location in loops], len(set(visits)) < len(visits))


def _representatives(pairs: Sequence[Pair], limit: int = 24) -> list[Pair]:
    """A few pairs for each combination of paths. Other data adds little here."""
    chosen: dict[tuple, int] = {}
    kept = []
    for pair in pairs:
        chosen[pair.paths] = chosen.get(pair.paths, 0) + 1
        if chosen[pair.paths] <= 2:
            kept.append(pair)
    kept.sort(key=lambda p: len(p.left.snapshots) + len(p.right.snapshots))
    return kept[-limit:]


def predicates(problem: Problem, pairs: Sequence[Pair], memory: bool, inside: _Inside | None = None) -> list[tuple[float, Predicate]]:
    """All predicates that match something in every pair that goes round both loops, best first.

    If no pair does, one that comes past both loops will do. ``memory`` says whether
    public memory has to be equal too. ``inside`` restricts them to one loop on each side.

    The score rewards a long chain of matches that moves forward on both sides,
    covers much of both loops, and leaves few stray matches beside it. Matches that
    use up one run while the other is still halfway have the wrong ratio.
    """
    where = (inside.left, inside.right) if inside else tuple(loop_locations(p) for p in problem.parties)
    if not where[0] or not where[1]:
        return []
    items = [quantities(problem, index, pairs) for index in (0, 1)]
    chosen = _representatives(_lessons(problem, pairs) if memory else pairs)
    tables = [(p, *(_tabulate(problem, n, items[n], p, where[n]) for n in (0, 1))) for p in chosen]
    tables = [t for t in tables if t[1].round and t[2].round] or [t for t in tables if t[1].looping and t[2].looping]
    if not tables:
        return []
    # Short runs leave the fewest offsets to look for in the long ones.
    tables.sort(key=lambda t: len(t[1].looping) * len(t[2].looping))
    order = {q.text: n for side in items for n, q in enumerate(side)}

    def key(entry: tuple[float, Predicate]) -> tuple:
        score, p = entry
        distance = abs(signed(p.offset, 64))
        assert p.left is not None and p.right is not None
        return -round(score, 6), distance, p.a * p.b, order[p.left.text] + order[p.right.text], p.text

    left, right = _useful(items[0], [t[1] for t in tables]), _useful(items[1], [t[2] for t in tables])
    live = [live_registers(party, problem.contract) for party in problem.parties]
    for pair, ours, theirs in tables:
        ours.marks, theirs.marks = _marks(problem, inside.needed if inside else (), pair, memory, live)
    found = []
    for x, y, (a, b) in product(left, right, COEFFICIENTS):
        for offset, hits in _hits([(ours.grouped(x, a), theirs.grouped(y, b)) for _, ours, theirs in tables]).items():
            found.append((_score(hits, tables), Predicate(items[0][x], items[1][y], a, b, offset, memory)))
    return sorted(found, key=key)


#: Finds all predicates for given loops, best first, with or without a claim about memory.
Ranked = Callable[..., list[tuple[float, "Predicate"]]]


@dataclass(frozen=True)
class _Inside:
    """One loop on each side, without the loops inside it, and what holds of the loops around it."""

    left: frozenset[str]
    right: frozenset[str]
    needed: tuple[Predicate, ...] = ()


def _hits(tables: Sequence[tuple[Groups, Groups]]) -> dict[int, list[Hits]]:
    """The differences between a value on the left and one on the right that occur in every trace with any positions to compare.

    Each comes with the positions where it does, trace by trace. Whatever the first traces have ruled out is not
    looked for in later ones, so a long trace costs no more than what it has to say.
    """
    common: dict[int, list[Hits]] | None = None
    skipped = 0
    for left, right in tables:
        if not (marks := [mark for mark in left if mark in right]):
            if common is not None:
                common = {offset: [*before, []] for offset, before in common.items()}
            else:
                skipped += 1
            continue
        found: dict[int, Hits] = defaultdict(list)
        for mark in marks:
            theirs = right[mark]
            for value, here in left[mark].items():
                if common is not None and len(common) < len(theirs):
                    choices = [(offset, there) for offset in common if (there := theirs.get((value - offset) % WORD))]
                else:
                    choices = [((value - other) % WORD, there) for other, there in theirs.items()]
                for offset, there in choices if common is None else [c for c in choices if c[0] in common]:
                    found[offset] += [(i, there) for i in here]
        if common is None:
            common = {offset: [[]] * skipped + [rows] for offset, rows in found.items()}
        else:
            common = {offset: [*before, found[offset]] for offset, before in common.items() if offset in found}
        if not common:
            break
    return {offset: [sorted(rows, key=itemgetter(0)) for rows in hits] for offset, hits in (common or {}).items()}


def _useful(items: Sequence[Value], tables: Sequence[_Table]) -> list[int]:
    """Quantities that change during a loop. One that is always a fixed distance from another adds nothing."""
    seen: set[tuple] = set()
    kept = []
    for n in range(len(items)):
        values = [[t.columns[n][i] for i in t.looping] for t in tables]
        if not any(len(set(here) - {None}) > 1 for here in values):
            continue
        first = next(v for here in values for v in here if v is not None)
        shape = tuple(tuple((v - first) % WORD if v is not None else None for v in here) for here in values)
        if shape not in seen:
            seen.add(shape)
            kept.append(n)
    return kept


def _score(hits: Sequence[Hits], tables: Sequence[tuple[Pair, _Table, _Table]]) -> float:
    matched, chained = sum(len(there) for rows in hits for _, there in rows), sum(map(_longest_chain, hits))
    parts = []
    for side in (0, 1):
        loops = [t[side + 1].looping for t in tables]
        ends = [([i for i, _ in rows] if side == 0 else [j for _, there in rows for j in (there[0], there[-1])]) for rows in hits]
        reached = sum(_reach(rows, looping) for rows, looping in zip(ends, loops, strict=True))
        parts.append((chained / sum(map(len, loops)), reached / len(loops)))
    return chained / matched * (parts[0][0] + parts[1][0]) / 2 * min(parts[0][1], parts[1][1])


def _reach(rows: Sequence[int], looping: Sequence[int]) -> float:
    """How much of a run's time in loops lies between the first and the last of these positions."""
    return (max(rows) - min(rows) + 1) / (looping[-1] - looping[0] + 1) if rows else 1.0


def _longest_chain(rows: Hits) -> int:
    """How many right positions one can pass in their order, on the way through the left ones."""
    ends: list[int] = []
    before: Sequence[int] = ()
    for _, there in rows:
        if there is not before:  # the same ones again would change nothing
            for j in there:
                at = bisect_left(ends, j)
                ends[at : at + 1] = [j]
        before = there
    return len(ends)


# -------------------------------------------------------------------- graphs


def _marks(
    problem: Problem, needed: Sequence[Predicate], pair: Pair, memory: bool = False, live: Sequence[Live] | None = None
) -> tuple[list[Hashable | None], list[Hashable | None]]:
    """For each position of each trace what has to be the same on both sides for all of some predicates to hold there."""
    sides: list[list[Hashable | None]] = []
    heap = memory or any(p.heap for p in needed)
    for index, (party, trace) in enumerate(zip(problem.parties, (pair.left, pair.right), strict=True)):
        terms = [(p.right, p.b, p.offset) if index else (p.left, p.a, 0) for p in needed if p.left is not None]
        required = frozenset().union(*(_registers(party, q.term) for q, _, _ in terms if q is not None))
        marks: list[Hashable | None] = []
        for at, here in enumerate(trace.snapshots):
            if live is not None and not required <= live[index][here.location]:
                marks.append(None)
                continue
            environment = _environment(party, pair, here) if terms else {}
            values = [(factor * evaluate(quantity.term, environment) + offset) % WORD for quantity, factor, offset in terms]  # type: ignore[operator, union-attr]
            marks.append((pair.memories[index][at] if heap else 0, *values))
        sides.append(marks)
    return sides[0], sides[1]


def matches(problem: Problem, predicate: Predicate, pair: Pair) -> Iterator[Position]:
    """Every pair of trace positions where a predicate holds."""
    return _agreed(problem, (predicate,), pair)


def places(problem: Problem, outer: bool) -> tuple[frozenset[str], frozenset[str]]:
    """Where a graph may cut the loops of each side.

    If one function has a loop inside a loop and the other one has not, then ``outer`` leaves the inner one whole.
    It becomes part of the paths, with each number of rounds that the tests show. The proof still has to say that
    there are no others.
    """
    depths = [nesting(party) for party in problem.parties]
    least = min(max(depth.values(), default=0) for depth in depths)
    left, right = (frozenset(at for at, deep in depth.items() if not outer or deep <= least) for depth in depths)
    return left, right


def _agreed(problem: Problem, needed: Sequence[Predicate], pair: Pair, live: Sequence[Live] | None = None) -> Iterator[Position]:
    """Every pair of trace positions where all of some predicates hold."""
    ours, theirs = _marks(problem, needed, pair, live=live)
    where: dict[Hashable, list[int]] = {}
    for j, mark in enumerate(theirs):
        if mark is not None:
            where.setdefault(mark, []).append(j)
    return ((i, j) for i, mark in enumerate(ours) for j in where.get(mark, ()))


def cuts(problem: Problem, predicate: Predicate | LoopByLoop | Given, pair: Pair, left: Collection[str], right: Collection[str]) -> Iterator[Position]:
    """The matches at which a graph may be cut: those inside a loop on both sides.

    A graph has to cut loops, and both sides have to move in each of them. So no other position is
    of use. There a register may still hold anything, and a match would only be an accident.
    """
    live = [live_registers(party, problem.contract) for party in problem.parties]
    if isinstance(predicate, Given):
        yield from _where_it_holds(problem, predicate, pair, left, right, live)
        return
    for ours, theirs, needed in predicate.parts if isinstance(predicate, LoopByLoop) else ((left, right, (predicate,)),):
        for i, j in _agreed(problem, needed, pair, live):
            if pair.left.snapshots[i].location in ours and pair.right.snapshots[j].location in theirs:
                yield i, j


def _where_it_holds(problem: Problem, given: Given, pair: Pair, left: Collection[str], right: Collection[str], live: Sequence[Live]) -> Iterator[Position]:
    """The pairs of positions in loops where a condition that somebody supplied is true."""
    states = []
    for party, trace, where, side in zip(problem.parties, (pair.left, pair.right), (left, right), live, strict=True):
        required = _registers(party, given.term)
        valid = {at for at in where if required <= side[at]}
        states.append([(at, _environment(party, pair, here)) for at, here in enumerate(trace.snapshots) if here.location in valid])
    for (i, ours), (j, theirs) in product(*states):
        if (not given.heap or pair.memories[0][i] == pair.memories[1][j]) and evaluate(given.term, {**ours, **theirs}):
            yield i, j


def _environment(party: Party, pair: Pair, here: Snapshot) -> dict[str, object]:
    """The state of one side at some moment, with the values that both have from the start."""
    return {**pair.ghosts, **{f"{party.label}.{name}": value for name, value in (*here.registers.items(), *here.memory.items())}}


def _lessons(problem: Problem, pairs: Sequence[Pair]) -> list[Pair]:
    """The pairs from which a predicate about memory can learn.

    A run over nothing but zeros may never change its memory, and then equal memory
    does not mean that two moments belong together. Such a run is left out if
    another one takes the same paths and does better.
    """
    telling = {p.paths for p in pairs if _telling(problem, p)}
    return [p for p in pairs if p.paths not in telling or _telling(problem, p)]


def _telling(problem: Problem, pair: Pair) -> bool:
    """Whether memory is different after every round of a loop."""
    for party, trace, memory in zip(problem.parties, (pair.left, pair.right), pair.memories, strict=True):
        loops, before = loop_locations(party), {}
        for here, number in zip(trace.snapshots, memory, strict=True):
            if here.location in loops:
                if before.get(here.location) == number:
                    return False
                before[here.location] = number
    return True


def build(candidate: Candidate, problem: Problem, pairs: Sequence[Pair], limits: Limits, loose: Sequence[Mapping[str, int]]) -> Candidate:
    """Turn a predicate into a simplified graph that accepts the training pairs.

    ``loose`` says for each side how much there is at each location that a proof
    would find hard to describe. Such locations are the first to go. The predicate of an
    outer loop holds before an inner loop and after it. So what also counts there is
    how much the two sides have in common.
    """
    predicate = candidate.predicate
    left, right = places(problem, candidate.outer)
    edges: set[Edge] = set()
    states: dict[Node, list[tuple[Pair, Position]]] = defaultdict(list)
    for pair in _lessons(problem, pairs) if predicate is not None and predicate.heap else pairs:
        points = list(cuts(problem, predicate, pair, left, right)) if predicate else []
        for i, j in points if isinstance(predicate, LoopByLoop) else ():
            states[pair.left.snapshots[i].location, pair.right.snapshots[j].location].append((pair, (i, j)))
        for edge, _, _ in align(*pair.paths, points):
            edges.add(edge)
        if len(edges) > 20 * limits.edges:
            candidate.outcome, candidate.limited = f"rejected: more than {20 * limits.edges} different edges", EDGES
            return candidate
    runs = list(dict.fromkeys(p.paths for p in pairs))
    alone = _alone(problem, states)

    def weight(node: Node) -> int:
        return sum(side.get(at, 0) for at, side in zip(node, loose, strict=True)) + alone.get(node, 0)

    while True:
        simplified = simplify(edges, runs, 20 * limits.edges, weight)
        candidate.graph = simplified.graph
        candidate.history += simplified.history
        found = {paths: explore(simplified.graph, *paths) for paths in runs}
        # Joining two edges that no run takes one after the other can leave an edge that no run takes.
        edges = {edge for exploration in found.values() for edge, _, _ in exploration.moves}
        if len(edges) == len(simplified.graph.edges):
            break
        candidate.history.append({"step": "drop edges that no run takes", "edges": len(simplified.graph.edges) - len(edges)})
    if len(simplified.graph.edges) > limits.edges:
        candidate.outcome, candidate.limited = f"rejected: {len(simplified.graph.edges)} edges after simplification, limit {limits.edges}", EDGES
    elif any(max(e.steps) > limits.path for e in simplified.graph.edges):
        candidate.outcome, candidate.limited = f"rejected: a path longer than {limits.path} blocks", PATHS
    else:
        candidate.explored = [(p, found[p.paths]) for p in pairs]
        problem_found = rejection(simplified.graph, candidate.explored)
        candidate.fits = problem_found is None
        candidate.outcome = "accepts the training runs" if candidate.fits else f"rejected: {problem_found}"
    return candidate


def _alone(problem: Problem, states: Mapping[Node, Sequence[tuple[Pair, Position]]], most: int = 100) -> dict[Node, int]:
    """For each pair of locations, how many bits of live registers there have a value of their own.

    That is one that no register of the other side has and that is neither an input nor always the same.
    """
    live = [live_registers(party, problem.contract) for party in problem.parties]
    found = {}
    for node, moments in states.items():
        columns: list[dict[str, tuple[object, ...]]] = []
        for index, (party, at) in enumerate(zip(problem.parties, node, strict=True)):
            rows = [(pair.left, pair.right)[index].snapshots[position[index]].registers for pair, position in moments[:most]]
            names = [name for name, bits in party.abi.registers.items() if bits == 64 and name in live[index][at]]
            columns.append({name: tuple(row[name] for row in rows) for name in names})
        inputs = {tuple(pair.ghosts[item.name] for pair, _ in moments[:most]) for item in problem.contract.inputs}
        known = [inputs | set(columns[1 - index].values()) for index in (0, 1)]
        found[node] = sum(64 for index in (0, 1) for values in columns[index].values() if len(set(values)) > 1 and values not in known[index])
    return found


def rejection(graph: Graph, explored: Iterable[tuple[Pair, Exploration]]) -> str | None:
    """Why a graph does not describe some pair of runs, if it does not."""
    for pair, exploration in explored:
        if exploration.stuck:
            node, (i, j) = exploration.stuck
            return f"{pair.sample.id} gets stuck at {graph.node_name(node)}, rows {i} and {j}"
        if not exploration.accepted:
            return f"no walk consumes both runs of {pair.sample.id}"
    return None


def _loops_store(party: Party) -> bool:
    """Whether some loop writes to public memory."""
    blocks = (party.function.blocks[at] for at in loop_locations(party))
    return any(isinstance(e, Store) and e.region == PUBLIC for block in blocks for e in block.events)


def _proposals(
    problem: Problem, training: Sequence[Pair], limits: Limits, given: Given | None, left_out: Counter[str], memory: dict, heap: bool = True
) -> Iterator[Candidate]:
    """A graph for every predicate worth trying.

    If both functions write to memory in their loops, equal memory alone already says
    much about which moments belong together, whichever registers the loops use.

    If the contract itself leaves only so many runs, the list of them comes first. A graph
    that nowhere cuts a loop is such a list, too, but only of the runs it was made from.
    That is ``every_run_seen``, and nothing that a predicate has to find.

    If only one of the functions has loops inside loops, each predicate gives a second graph,
    which leaves these whole.
    """
    if problem.contract.rounds is not None:
        yield every_run(problem)
    if not training:
        return
    ways = (False, True) if places(problem, True) != places(problem, False) else (False,)
    loose = [loose_bits(problem, index, training) for index in (0, 1)]

    def built_once(candidate: Candidate) -> Candidate:
        """The graph of a predicate. If an earlier step has built it and its limits did not get in the way, that one will do."""
        name = candidate.predicate, candidate.outer
        if name not in memory or memory[name].limited:
            memory[name] = build(candidate, problem, training, limits, loose)
        return memory[name]

    if given is not None:
        yield from (built_once(Candidate(given, 0.0, outer)) for outer in ways)
        return
    plain = [Candidate(Predicate(None, None, 1, 1, 0, True), 0.0)] if heap and all(_loops_store(p) for p in problem.parties) else []
    for number, batch in enumerate(_batches(problem, training, limits, left_out, memory, heap)):
        chosen = (*batch, *(plain if number == 0 else ()))
        built = [built_once(Candidate(c.predicate, c.score, outer)) for outer in ways for c in chosen]
        # The graph that takes the least to write down is the one that found the most in common.
        for candidate in sorted(built, key=lambda c: c.graph.size if c.usable and c.graph else 0):
            if candidate.usable and candidate.uncut:
                candidate.outcome = "rejected: it cuts no loop, so it only lists the runs, and that is tried without a predicate"
            yield candidate


def every_run_seen(problem: Problem, training: Sequence[Pair], limits: Limits) -> Candidate:
    """The graph that lists the training runs and matches nothing but their ends. It is enough if there are no other runs."""
    return build(Candidate(None, 0.0), problem, training, limits, [loose_bits(problem, index, training) for index in (0, 1)])


def every_run(problem: Problem) -> Candidate:
    """The graph of all pairs of runs, for a contract that limits how often they enter a block."""
    rounds = problem.contract.rounds
    assert rounds is not None
    candidate = Candidate(None, 0.0)
    left, right = (_runs(party.function, rounds) for party in problem.parties)
    if len(left) * len(right) > LISTED:
        candidate.outcome = f"rejected: more than {LISTED} pairs of runs"
    else:
        candidate.graph = make_graph(Edge(u, v) for u, v in product(left, right))
        candidate.outcome = "lists all pairs of runs"
    return candidate


def short_runs(problem: Problem, needed: bool = False) -> Graph:
    """Pairs of runs in which to look for a test.

    They are ``needed`` if most other runs have no end. They also are if the contract promises something about whole runs.
    """
    if not (needed or problem.contract.left_out):
        return Graph(())
    rounds = problem.contract.rounds or (LAPS if needed else 2)
    runs = (sorted(_runs(party.function, rounds), key=len)[:SHORT] for party in problem.parties)
    pairs = sorted(product(*runs), key=lambda pair: len(pair[0]) + len(pair[1]))
    return make_graph(Edge(u, v) for u, v in pairs[:PAIRS])


def _runs(function: Function, rounds: int) -> list[Path]:
    """Every way from entry to return that enters no block more often than that."""
    found: list[Path] = []
    waiting: list[Path] = [(ENTRY,)]
    while waiting and len(found) <= LISTED:
        path = waiting.pop()
        if path[-1] == EXIT:
            found.append(path)
        waiting += [(*path, after) for after in function.successors(path[-1]) if path.count(after) < rounds]
    return found


def _batches(problem: Problem, training: Sequence[Pair], limits: Limits, left_out: Counter[str], memory: dict, heap: bool = True) -> Iterator[list[Candidate]]:
    """The best predicates with a claim about memory, then one for each loop, then the best without, then the next best with one, and so on.

    There are many without, so nobody looks for them before the first batch has failed.
    """

    def ranked(heap: bool, inside: _Inside | None = None) -> list[tuple[float, Predicate]]:
        """All predicates, best first. They only depend on the runs, so the next step need not look for them again."""
        if (heap, inside) not in memory:
            memory[heap, inside] = predicates(problem, training, heap, inside)
        return memory[heap, inside]

    heaps = (True, False) if heap else (False,)
    waiting = [
        _best(ranked, limits, left_out, heaps[0]),
        _loop_by_loop(problem, ranked, limits, left_out, heaps),
        *(_best(ranked, limits, left_out, each) for each in heaps[1:]),
    ]
    while waiting:
        for source in tuple(waiting):
            if batch := list(islice(source, BATCH)):
                yield batch
            else:
                waiting.remove(source)


def _best(ranked: Ranked, limits: Limits, left_out: Counter[str], heap: bool) -> Iterator[Candidate]:
    found = ranked(heap)
    yield from (Candidate(predicate, score) for score, predicate in found[: limits.predicates])
    left_out[PREDICATES] += max(0, len(found) - limits.predicates)


def _loop_by_loop(problem: Problem, ranked: Ranked, limits: Limits, left_out: Counter[str], heaps: Sequence[bool] = (True, False)) -> Iterator[Candidate]:
    """Every pair of loops with a predicate of its own, for two functions whose loops go together.

    The best ones come first, and then those that take the next best one for some loop. Each step away from the best counts.
    """
    pairs = list(loop_by_loop(*problem.parties))
    if len(pairs) < 2:
        return
    for heap in heaps:

        def best(n: int, needed: tuple[Predicate, ...], heap: bool = heap) -> list[tuple[float, Predicate]]:
            left, right, _ = pairs[n]
            return ranked(heap, _Inside(left, right, needed))

        def extend(parts: tuple, score: float, steps: int, best: Callable = best) -> Iterator[Candidate]:
            """Every choice for the rest of the loops that is that many steps away from the best one."""
            if len(parts) == len(pairs):
                if steps == 0:
                    yield Candidate(LoopByLoop(parts), score)
                return
            left, right, around = pairs[len(parts)]
            needed = parts[around][2] if around is not None else ()
            found = best(len(parts), needed)
            left_out[CHOICES] += max(0, len(found) - limits.choices) if steps == 0 else 0
            for step, (value, predicate) in enumerate(found[: min(steps + 1, limits.choices)]):
                yield from extend((*parts, (left, right, (*needed, predicate))), min(score, value), steps - step)

        for steps in range(limits.choices):
            yield from islice(extend((), 1.0, steps), limits.predicates)


def candidates(
    problem: Problem, training: Sequence[Pair], held_out: Sequence[Pair], limits: Limits, given: Given | None = None,
    left_out: Counter[str] | None = None, memory: dict | None = None, heap: bool = True,
) -> Iterator[Candidate]:  # fmt: skip
    """Graphs in the order they should be tried, including the rejected ones.

    ``left_out`` counts what the limits kept from being one. ``memory`` is for another search with the same runs and the same or larger limits.
    With ``heap=False``, generated predicates ignore public memory. A supplied ``given`` keeps its own setting.
    """
    seen: dict[tuple[Edge, ...], str] = {}
    for candidate in _proposals(problem, training, limits, given, Counter() if left_out is None else left_out, {} if memory is None else memory, heap):
        if candidate.graph is not None and candidate.usable:
            if candidate.graph.edges in seen:
                candidate.outcome = f"rejected: same graph as {seen[candidate.graph.edges]}"
            else:
                seen[candidate.graph.edges] = candidate.text
                fresh = [(p, explore(candidate.graph, *p.paths)) for p in held_out]
                if void := structural_problems(candidate.graph, *(party.function for party in problem.parties)):
                    candidate.outcome = f"rejected: {void[0]}"
                elif missing := rejection(candidate.graph, fresh):
                    candidate.outcome = f"rejected by a held-out run: {missing}"
                else:  # now that these runs have judged the graph, the facts at its nodes may learn from them, too
                    known = {pair.sample.id for pair, _ in candidate.explored}  # an earlier step may have come this far
                    candidate.explored += [(pair, exploration) for pair, exploration in fresh if pair.sample.id not in known]
        yield candidate
