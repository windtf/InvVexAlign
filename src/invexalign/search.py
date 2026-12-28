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
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field

from .contract import Problem
from .graph import Edge, Exploration, Graph, Position, align, explore, simplify
from .learn import live_registers, loop_locations
from .machine import PUBLIC
from .terms import Term, evaluate, low, show, signed, sub, var, variables, zext
from .traces import Pair

COEFFICIENTS = ((1, 1), (1, 2), (2, 1), (1, 4), (4, 1), (1, 8), (8, 1), (1, 16), (16, 1))
WORD = 1 << 64


@dataclass(frozen=True)
class Quantity:
    """Something one side computes, as a function of its registers."""

    text: str
    term: Term


@dataclass(frozen=True)
class Predicate:
    left: Quantity
    right: Quantity
    a: int
    b: int
    offset: int
    heap: bool

    @property
    def text(self) -> str:
        def side(times: int, quantity: Quantity) -> str:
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


def quantities(problem: Problem, index: int) -> list[Quantity]:
    """What one side offers for matching, simplest first."""
    party = problem.parties[index]
    contract = problem.contract
    loops = loop_locations(party)
    live = live_registers(party, contract.returns is not None)
    names = [r for r in party.abi.registers if any(r in live[at] for at in loops)]
    prefix = {r: var(f"{party.label}.{r}", 64) for r in party.abi.registers}
    found = [Quantity(f"{party.label}.{r}", prefix[r]) for r in names]
    for location in sorted(loops):
        for event in party.function.blocks[location].events:
            used = variables(event.address)
            if event.region == PUBLIC and event.address.op != "var" and used.keys() <= prefix.keys():
                runner = problem.runners[index]
                term = runner.rename(event.address)
                found.append(Quantity(show(term).removeprefix("(").removesuffix(")"), term))
    counts = [i for i in contract.inputs if contract.region is not None and var(i.name, i.bits) is contract.region.count]
    extra = []
    for quantity in found:
        text = f"({quantity.text})" if " " in quantity.text else quantity.text
        if contract.region is not None:
            base = contract.region.base
            extra.append(Quantity(f"{text} - {base.param}", sub(quantity.term, base)))
        extra.append(Quantity(f"low({quantity.text})", zext(low(quantity.term, 32), 64)))
        for item in counts:
            count = var(item.name, item.bits)
            rest = sub(count, low(quantity.term, item.bits))
            extra.append(Quantity(f"{item.name} - {text}", zext(rest, 64)))
    return [*found, *extra]


# ---------------------------------------------------------------- candidates


@dataclass
class _Table:
    """The value of each quantity at each position of one trace."""

    columns: list[list[int]]
    #: Positions inside a loop.
    looping: list[int]


def _tabulate(problem: Problem, index: int, items: Sequence[Quantity], pair: Pair, loops: frozenset[str]) -> _Table:
    party = problem.parties[index]
    trace = (pair.left, pair.right)[index]
    columns: list[list[int]] = [[] for _ in items]
    for here in trace.snapshots:
        environment = dict(pair.ghosts)
        environment |= {f"{party.label}.{name}": value for name, value in here.registers.items()}
        known: dict[int, object] = {}
        for column, item in zip(columns, items, strict=True):
            column.append(evaluate(item.term, environment, known))  # type: ignore[arg-type]
    return _Table(columns, [i for i, s in enumerate(trace.snapshots) if s.location in loops])


def _memory_ids(pair: Pair) -> tuple[list[int], list[int]]:
    """Number the public heaps of a pair so that equal heaps get equal numbers."""
    numbers: dict[tuple, int] = {}
    result = []
    for trace in (pair.left, pair.right):
        ids = []
        for here in trace.snapshots:
            heap = here.memory[PUBLIC]
            key = tuple(sorted((a, b) for a, b in heap.contents().items() if b != heap.background))
            ids.append(numbers.setdefault(key, len(numbers)))
        result.append(ids)
    return result[0], result[1]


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


def predicates(problem: Problem, pairs: Sequence[Pair]) -> list[tuple[float, Predicate]]:
    """All predicates that match something in every pair with loops, best first.

    The score rewards a long chain of matches that moves forward on both sides,
    covers much of both loops, and leaves few stray matches beside it.
    """
    loops = [loop_locations(p) for p in problem.parties]
    if not loops[0] or not loops[1]:
        return []
    items = [quantities(problem, 0), quantities(problem, 1)]
    chosen = _representatives(pairs)
    tables = [(p, *(_tabulate(problem, n, items[n], p, loops[n]) for n in (0, 1))) for p in chosen]
    tables = [t for t in tables if t[1].looping and t[2].looping]
    memory = {id(p): _memory_ids(p) for p, _, _ in tables}
    found = []
    for x in _useful(items[0], [t[1] for t in tables]):
        for y in _useful(items[1], [t[2] for t in tables]):
            for a, b in COEFFICIENTS:
                offsets: set[int] | None = None
                for _, left, right in tables:
                    ours = [a * left.columns[x][i] for i in left.looping]
                    theirs = [b * right.columns[y][j] for j in right.looping]
                    here = {(u - v) % WORD for u in ours for v in theirs}
                    offsets = here if offsets is None else offsets & here
                    if not offsets:
                        break
                for offset in offsets or ():
                    for heap in (True, False):
                        predicate = Predicate(items[0][x], items[1][y], a, b, offset, heap)
                        score = _score(predicate, x, y, tables, memory)
                        if score > 0:
                            found.append((score, predicate))
    order = {q.text: n for side in items for n, q in enumerate(side)}

    def key(entry: tuple[float, Predicate]) -> tuple:
        score, p = entry
        distance = abs(signed(p.offset, 64))
        return -round(score, 6), not p.heap, distance, p.a * p.b, order[p.left.text] + order[p.right.text], p.text

    return sorted(found, key=key)


def _useful(items: Sequence[Quantity], tables: Sequence[_Table]) -> list[int]:
    """Quantities that change during a loop, without exact duplicates."""
    seen: set[tuple] = set()
    kept = []
    for n in range(len(items)):
        values = [tuple(t.columns[n][i] for i in t.looping) for t in tables]
        if any(len(set(v)) > 1 for v in values) and tuple(values) not in seen:
            seen.add(tuple(values))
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
    left = _tabulate(problem, 0, [predicate.left], pair, whole).columns[0]
    right = _tabulate(problem, 1, [predicate.right], pair, whole).columns[0]
    ours, theirs = _memory_ids(pair) if predicate.heap else ([0] * len(left), [0] * len(right))
    where: dict[tuple, list[int]] = {}
    for j, value in enumerate(right):
        where.setdefault(((predicate.b * value + predicate.offset) % WORD, theirs[j]), []).append(j)
    for i, value in enumerate(left):
        for j in where.get((predicate.a * value % WORD, ours[i]), ()):
            yield i, j


def build(problem: Problem, predicate: Predicate | None, pairs: Sequence[Pair], limits: Limits) -> Candidate:
    """Turn one predicate into a simplified graph that accepts the training pairs."""
    candidate = Candidate(predicate, 0.0)
    edges: set[Edge] = set()
    for pair in pairs:
        points = matches(problem, predicate, pair) if predicate else ()
        for edge, _, _ in align(*pair.paths, points):
            edges.add(edge)
        if len(edges) > 20 * limits.edges:
            candidate.outcome = f"rejected: more than {20 * limits.edges} different edges"
            return candidate
    simplified = simplify(edges, [p.paths for p in pairs])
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


def candidates(problem: Problem, training: Sequence[Pair], held_out: Sequence[Pair], limits: Limits) -> Iterator[Candidate]:
    """Graphs in the order they should be tried, including the rejected ones."""
    seen: dict[tuple[Edge, ...], str] = {}
    ranked: list[tuple[float, Predicate | None]] = [*predicates(problem, training)[: limits.predicates], (0.0, None)]
    for score, predicate in ranked:
        candidate = build(problem, predicate, training, limits)
        candidate.score = score
        if candidate.graph is not None and not candidate.outcome.startswith("rejected"):
            if candidate.graph.edges in seen:
                candidate.outcome = f"rejected: same graph as {seen[candidate.graph.edges]}"
            else:
                seen[candidate.graph.edges] = candidate.text
                fresh = [(p, explore(candidate.graph, *p.paths)) for p in held_out]
                if missing := rejection(candidate.graph, fresh):
                    candidate.outcome = f"rejected by a held-out run: {missing}"
        yield candidate
