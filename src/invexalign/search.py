"""Finding which moments of two runs belong together.

A candidate is a predicate ``a*x - b*y = k`` between one quantity of each side,
with or without equal public memory. It is tried at every pair of positions in
every pair of training traces, and the matches become a graph. The predicates
are only a way to propose graphs. No proof ever relies on one.

Beyond the registers the paper uses, the quantities include addresses that a
loop computes on the fly (``rdi + 4*rcx``), because a compiler that indexes from
a fixed base never holds the current pointer in a register, and the offsets
``x - base`` and ``count - x``, so that an index can match a pointer, and a
counter that runs down can match one that runs up.
"""

from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from itertools import chain, product

from .contract import Party, Problem
from .graph import Edge, Exploration, Graph, Position, align, explore, simplify
from .learn import Value, live_bits, live_registers, loop_addresses, loop_locations
from .machine import PUBLIC, Store
from .terms import evaluate, low, signed, sub, var, zext
from .traces import Pair

COEFFICIENTS = ((1, 1), (1, 2), (2, 1), (1, 4), (4, 1), (1, 8), (8, 1), (1, 16), (16, 1))
WORD = 1 << 64
#: How many predicates to look through for one that names the registers which match when memory does.
NAMES = 12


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


@dataclass
class Candidate:
    """A graph worth trying, and what became of it."""

    predicate: Predicate | None
    score: float
    graph: Graph | None = None
    history: list[dict] = field(default_factory=list)
    explored: list[tuple[Pair, Exploration]] = field(default_factory=list)
    outcome: str = "not tried"

    @property
    def usable(self) -> bool:
        return self.graph is not None and not self.outcome.startswith("rejected")

    @property
    def text(self) -> str:
        return self.predicate.text if self.predicate else "match only the two entries and the two exits"


@dataclass(frozen=True)
class Limits:
    """Bounds on the search. They can lose a candidate, never a behaviour."""

    #: Different graphs to attempt a proof for, and predicates to turn into graphs.
    candidates: int = 8
    predicates: int = 200
    edges: int = 60
    path: int = 400


# ---------------------------------------------------------------- quantities


def quantities(problem: Problem, index: int) -> list[Value]:
    """What one side offers for matching, simplest first."""
    party = problem.parties[index]
    contract = problem.contract
    loops = loop_locations(party)
    live = live_registers(party, contract.returns is not None)
    names = [r for r, bits in party.abi.registers.items() if bits == 64 and any(r in live[at] for at in loops)]
    found = [Value(f"{party.label}.{r}", var(f"{party.label}.{r}", 64)) for r in names]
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
    return [*found, *extra]


# ---------------------------------------------------------------- candidates


@dataclass
class _Table:
    """The value of each quantity at each position of one trace."""

    columns: list[list[int]]
    #: Positions inside a loop.
    looping: list[int]
    #: Whether the trace comes to one of them twice.
    round: bool


def _tabulate(problem: Problem, index: int, items: Sequence[Value], pair: Pair, loops: frozenset[str]) -> _Table:
    party = problem.parties[index]
    trace = (pair.left, pair.right)[index]
    columns: list[list[int]] = [[] for _ in items]
    for here in trace.snapshots:
        environment = dict(pair.ghosts)
        environment |= {f"{party.label}.{name}": value for name, value in here.registers.items()}
        known: dict[int, object] = {}
        for column, item in zip(columns, items, strict=True):
            column.append(evaluate(item.term, environment, known))  # type: ignore[arg-type]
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


def predicates(problem: Problem, pairs: Sequence[Pair], memory: Sequence[bool] = (True, False)) -> list[tuple[float, Predicate]]:
    """All predicates that match something in every pair that goes round both loops, best first.

    If no pair does, one that comes past both loops will do. ``memory`` says whether
    public memory has to be equal too. Those predicates come first: equal memory is
    good evidence that two moments belong together, and there are far fewer of them.

    The score rewards a long chain of matches that moves forward on both sides,
    covers much of both loops, and leaves few stray matches beside it.
    """
    loops = [loop_locations(p) for p in problem.parties]
    if not loops[0] or not loops[1]:
        return []
    items = [quantities(problem, 0), quantities(problem, 1)]
    chosen = _representatives(pairs)
    tables = [(p, *(_tabulate(problem, n, items[n], p, loops[n]) for n in (0, 1))) for p in chosen]
    tables = [t for t in tables if t[1].round and t[2].round] or [t for t in tables if t[1].looping and t[2].looping]
    heaps = {id(p): p.memories for p, _, _ in tables}
    order = {q.text: n for side in items for n, q in enumerate(side)}

    def key(entry: tuple[float, Predicate]) -> tuple:
        score, p = entry
        distance = abs(signed(p.offset, 64))
        assert p.left is not None and p.right is not None
        return -round(score, 6), distance, p.a * p.b, order[p.left.text] + order[p.right.text], p.text

    left, right = _useful(items[0], [t[1] for t in tables]), _useful(items[1], [t[2] for t in tables])
    found: list[tuple[float, Predicate]] = []
    for heap in memory:
        moments = [_moments(*heaps[id(p)], ours, theirs, heap) for p, ours, theirs in tables]
        here = []
        for x, y, (a, b) in product(left, right, COEFFICIENTS):
            for offset in _offsets(tables, moments, x, y, a, b):
                predicate = Predicate(items[0][x], items[1][y], a, b, offset, heap)
                if (score := _score(predicate, x, y, tables, heaps)) > 0:
                    here.append((score, predicate))
        found += sorted(here, key=key)
    return found


#: For each position of the left trace, the positions of the right trace that it may go with.
Moments = list[tuple[int, Sequence[int]]]


def _moments(ours: Sequence[int], theirs: Sequence[int], left: _Table, right: _Table, heap: bool) -> Moments:
    """The pairs of positions inside loops, or only those with equal memory."""
    if not heap:
        return [(i, right.looping) for i in left.looping]
    where: dict[int, list[int]] = defaultdict(list)
    for j in right.looping:
        where[theirs[j]].append(j)
    return [(i, where[ours[i]]) for i in left.looping if ours[i] in where]


def _offsets(tables: Sequence[tuple[Pair, _Table, _Table]], moments: Sequence[Moments], x: int, y: int, a: int, b: int) -> set[int]:
    """The values of ``a*x - b*y`` that occur in every trace with any moments to compare."""
    common: set[int] | None = None
    for (_, left, right), here in zip(tables, moments, strict=True):
        if not here:
            continue
        ours, theirs = left.columns[x], right.columns[y]
        found = {(a * ours[i] - b * theirs[j]) % WORD for i, those in here for j in those}
        common = found if common is None else common & found
        if not common:
            break
    return common or set()


def _useful(items: Sequence[Value], tables: Sequence[_Table]) -> list[int]:
    """Quantities that change during a loop. One that is always a fixed distance from another adds nothing."""
    seen: set[tuple] = set()
    kept = []
    for n in range(len(items)):
        values = [[t.columns[n][i] for i in t.looping] for t in tables]
        first = values[0][0]
        shape = tuple(tuple((v - first) % WORD for v in here) for here in values)
        if any(len(set(here)) > 1 for here in values) and shape not in seen:
            seen.add(shape)
            kept.append(n)
    return kept


def _score(predicate: Predicate, x: int, y: int, tables: Sequence[tuple[Pair, _Table, _Table]], memory: dict) -> float:
    matched = chained = lefts = rights = 0
    for pair, left, right in tables:
        ours, theirs = memory[id(pair)]
        where: dict[tuple, list[int]] = {}
        for j in right.looping:
            value = (predicate.b * right.columns[y][j] + predicate.offset) % WORD
            where.setdefault((value, theirs[j] if predicate.heap else 0), []).append(j)
        hits = [j for i in left.looping for j in where.get((predicate.a * left.columns[x][i] % WORD, ours[i] if predicate.heap else 0), ())]
        matched += len(hits)
        chained += _longest_chain(hits)
        lefts += len(left.looping)
        rights += len(right.looping)
    return chained / matched * (chained / lefts + chained / rights) / 2 if matched else 0.0


def _longest_chain(rows: Iterable[int]) -> int:
    """Length of the longest strictly increasing subsequence."""
    ends: list[int] = []
    for row in rows:
        at = bisect_left(ends, row)
        ends[at : at + 1] = [row]
    return len(ends)


# -------------------------------------------------------------------- graphs


def matches(problem: Problem, predicate: Predicate, pair: Pair) -> Iterator[Position]:
    """Every pair of positions where a predicate holds."""
    whole: frozenset[str] = frozenset()
    left, right = [0] * len(pair.left.snapshots), [0] * len(pair.right.snapshots)
    if predicate.left is not None and predicate.right is not None:
        left = _tabulate(problem, 0, [predicate.left], pair, whole).columns[0]
        right = _tabulate(problem, 1, [predicate.right], pair, whole).columns[0]
    ours, theirs = pair.memories if predicate.heap else ([0] * len(left), [0] * len(right))
    where: dict[tuple, list[int]] = {}
    for j, value in enumerate(right):
        where.setdefault(((predicate.b * value + predicate.offset) % WORD, theirs[j]), []).append(j)
    for i, value in enumerate(left):
        for j in where.get((predicate.a * value % WORD, ours[i]), ()):
            yield i, j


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


def _live_bits(problem: Problem, index: int) -> dict[str, int]:
    """How much vector state matters at each location. A proof has to say something about all of it."""
    party = problem.parties[index]
    wide = {name for name, bits in party.abi.registers.items() if bits > 64}
    live = live_bits(party, problem.contract.returns is not None)
    return defaultdict(int, {at: sum(bits.bit_count() for name, bits in found.items() if name in wide) for at, found in live.items()})


def build(problem: Problem, predicate: Predicate | None, pairs: Sequence[Pair], limits: Limits) -> Candidate:
    """Turn one predicate into a simplified graph that accepts the training pairs."""
    candidate = Candidate(predicate, 0.0)
    state = [_live_bits(problem, index) for index in (0, 1)]
    edges: set[Edge] = set()
    for pair in _lessons(problem, pairs) if predicate is not None and predicate.heap else pairs:
        points = matches(problem, predicate, pair) if predicate else ()
        for edge, _, _ in align(*pair.paths, points):
            edges.add(edge)
        if len(edges) > 20 * limits.edges:
            candidate.outcome = f"rejected: more than {20 * limits.edges} different edges"
            return candidate
    simplified = simplify(edges, [p.paths for p in pairs], weight=lambda node: sum(live[node[i]] for i, live in enumerate(state)))
    candidate.graph, candidate.history = simplified.graph, simplified.history
    if len(simplified.graph.edges) > limits.edges:
        candidate.outcome = f"rejected: {len(simplified.graph.edges)} edges after simplification, limit {limits.edges}"
    elif any(max(e.steps) > limits.path for e in simplified.graph.edges):
        candidate.outcome = f"rejected: a path longer than {limits.path} blocks"
    else:
        candidate.explored = [(p, explore(simplified.graph, *p.paths)) for p in pairs]
        problem_found = rejection(simplified.graph, candidate.explored)
        candidate.outcome = f"rejected: {problem_found}" if problem_found else "accepts the training runs"
    return candidate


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


def _proposals(problem: Problem, training: Sequence[Pair], limits: Limits) -> Iterator[Candidate]:
    """A graph for every predicate worth trying.

    If both functions write to memory in their loops, equal memory alone says most
    about which moments belong together, whichever registers the loops use. If some
    registers match at the same moments, the predicate that names them reads better.
    """
    named = predicates(problem, training, (True,))[: limits.predicates]
    if all(_loops_store(p) for p in problem.parties):
        plain = build(problem, Predicate(None, None, 1, 1, 0, True), training, limits)
        if plain.usable:
            for number, (score, predicate) in enumerate(named[:NAMES]):
                same = build(problem, predicate, training, limits)
                if same.usable and same.graph == plain.graph:
                    same.score, plain = score, same
                    del named[number]
                    break
        yield plain
    for score, predicate in chain(named, _later(problem, training, limits), [(0.0, None)]):
        candidate = build(problem, predicate, training, limits)
        candidate.score = score
        yield candidate


def _later(problem: Problem, training: Sequence[Pair], limits: Limits) -> Iterator[tuple[float, Predicate]]:
    """The predicates that ignore memory. There are many, so they are only worked out when they are needed."""
    yield from predicates(problem, training, (False,))[: limits.predicates]


def candidates(problem: Problem, training: Sequence[Pair], held_out: Sequence[Pair], limits: Limits) -> Iterator[Candidate]:
    """Graphs in the order they should be tried, including the rejected ones."""
    seen: dict[tuple[Edge, ...], str] = {}
    for candidate in _proposals(problem, training, limits):
        if candidate.graph is not None and candidate.usable:
            if candidate.graph.edges in seen:
                candidate.outcome = f"rejected: same graph as {seen[candidate.graph.edges]}"
            else:
                seen[candidate.graph.edges] = candidate.text
                fresh = [(p, explore(candidate.graph, *p.paths)) for p in held_out]
                if missing := rejection(candidate.graph, fresh):
                    candidate.outcome = f"rejected by a held-out run: {missing}"
        yield candidate
