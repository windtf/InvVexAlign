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
from collections import defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import islice, product

from .contract import Party, Problem
from .graph import END, START, Edge, Exploration, Graph, Position, align, explore, make_graph, simplify, structural_problems
from .learn import Value, live_registers, loop_addresses, loose_bits, stack_slots
from .loops import loop_locations
from .machine import ENTRY, EXIT, PUBLIC, Function, Path, Snapshot, Store
from .outcome import Given, Limits
from .terms import evaluate, low, signed, sub, var, zext
from .traces import Pair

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


@dataclass
class Candidate:
    """A graph worth trying, and what became of it."""

    predicate: Predicate | Given | None
    score: float
    graph: Graph | None = None
    history: list[dict] = field(default_factory=list)
    explored: list[tuple[Pair, Exploration]] = field(default_factory=list)
    outcome: str = "not tried"

    @property
    def usable(self) -> bool:
        return self.graph is not None and not self.outcome.startswith("rejected")

    @property
    def uncut(self) -> bool:
        """Whether the graph nowhere cuts a loop. Then it only lists the runs that it was made from."""
        return self.graph is not None and set(self.graph.nodes) <= {START, END}

    @property
    def text(self) -> str:
        return self.predicate.text if self.predicate else "match only the two entries and the two exits"


# ---------------------------------------------------------------- quantities


def quantities(problem: Problem, index: int, slots: Sequence[Value] = ()) -> list[Value]:
    """What one side offers for matching, simplest first. ``slots`` are the pieces of its stack frame."""
    party = problem.parties[index]
    contract = problem.contract
    loops = loop_locations(party)
    live = live_registers(party, contract.outputs)
    names = [r for r, bits in party.abi.registers.items() if bits == 64 and any(r in live[at] for at in loops)]
    found = [Value(f"{party.label}.{r}", var(f"{party.label}.{r}", 64)) for r in names]
    found += [*slots, *loop_addresses(problem, index)]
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
        environment, known = _environment(party, pair, here), {}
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


def predicates(problem: Problem, pairs: Sequence[Pair], memory: bool) -> list[tuple[float, Predicate]]:
    """All predicates that match something in every pair that goes round both loops, best first.

    If no pair does, one that comes past both loops will do. ``memory`` says whether
    public memory has to be equal too.

    The score rewards a long chain of matches that moves forward on both sides,
    covers much of both loops, and leaves few stray matches beside it. Matches that
    use up one run while the other is still halfway have the wrong ratio.
    """
    loops = [loop_locations(p) for p in problem.parties]
    if not loops[0] or not loops[1]:
        return []
    items = [quantities(problem, index, stack_slots(problem, index, pairs)) for index in (0, 1)]
    chosen = _representatives(_lessons(problem, pairs) if memory else pairs)
    tables = [(p, *(_tabulate(problem, n, items[n], p, loops[n]) for n in (0, 1))) for p in chosen]
    tables = [t for t in tables if t[1].round and t[2].round] or [t for t in tables if t[1].looping and t[2].looping]
    # Short runs leave the fewest offsets to look for in the long ones.
    tables.sort(key=lambda t: len(t[1].looping) * len(t[2].looping))
    order = {q.text: n for side in items for n, q in enumerate(side)}

    def key(entry: tuple[float, Predicate]) -> tuple:
        score, p = entry
        distance = abs(signed(p.offset, 64))
        assert p.left is not None and p.right is not None
        return -round(score, 6), distance, p.a * p.b, order[p.left.text] + order[p.right.text], p.text

    left, right = _useful(items[0], [t[1] for t in tables]), _useful(items[1], [t[2] for t in tables])
    moments = [_moments(*p.memories, ours, theirs) if memory else None for p, ours, theirs in tables]
    found = []
    for x, y, (a, b) in product(left, right, COEFFICIENTS):
        for offset, hits in _hits(tables, moments, x, y, a, b).items():
            found.append((_score(hits, tables), Predicate(items[0][x], items[1][y], a, b, offset, memory)))
    return sorted(found, key=key)


#: For some positions of the left trace, the positions of the right trace that each may go with.
Moments = list[tuple[int, Sequence[int]]]


def _moments(ours: Sequence[int], theirs: Sequence[int], left: _Table, right: _Table) -> Moments:
    """The pairs of positions inside loops where memory is equal."""
    where: dict[int, list[int]] = defaultdict(list)
    for j in right.looping:
        where[theirs[j]].append(j)
    return [(i, where[ours[i]]) for i in left.looping if ours[i] in where]


def _hits(tables: Sequence[tuple[Pair, _Table, _Table]], moments: Sequence[Moments | None], x: int, y: int, a: int, b: int) -> dict[int, list[list[Position]]]:
    """The values of ``a*x - b*y`` that occur in every trace with any moments to compare.

    Each comes with the pairs of positions where it does, trace by trace, in the order of the left ones.
    If there are no moments, all pairs of positions inside loops count.
    """
    common: dict[int, list[list[Position]]] | None = None
    skipped = 0
    for (_, left, right), here in zip(tables, moments, strict=True):
        if here == []:
            if common is not None:
                common = {offset: [*before, []] for offset, before in common.items()}
            else:
                skipped += 1
            continue
        ours, theirs = [a * v for v in left.columns[x]], [b * v for v in right.columns[y]]
        found: dict[int, list[Position]] = defaultdict(list)
        if here is None and common is not None and len(common) < len(right.looping):
            where: dict[int, list[int]] = defaultdict(list)
            for j in right.looping:
                where[theirs[j] % WORD].append(j)
            for offset in common:
                if rows := [(i, j) for i in left.looping for j in where.get((ours[i] - offset) % WORD, ())]:
                    found[offset] = rows
        else:
            for i, those in here if here is not None else ((i, right.looping) for i in left.looping):
                value = ours[i]
                for j in those:
                    found[(value - theirs[j]) % WORD].append((i, j))
        if common is None:
            common = {offset: [[]] * skipped + [rows] for offset, rows in found.items()}
        else:
            common = {offset: [*before, found[offset]] for offset, before in common.items() if offset in found}
        if not common:
            break
    return common or {}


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


def _score(hits: Sequence[Sequence[Position]], tables: Sequence[tuple[Pair, _Table, _Table]]) -> float:
    matched, chained = sum(map(len, hits)), sum(_longest_chain(j for _, j in rows) for rows in hits)
    parts = []
    for side in (0, 1):
        loops = [t[side + 1].looping for t in tables]
        reached = sum(_reach([p[side] for p in rows], looping) for rows, looping in zip(hits, loops, strict=True))
        parts.append((chained / sum(map(len, loops)), reached / len(loops)))
    return chained / matched * (parts[0][0] + parts[1][0]) / 2 * min(parts[0][1], parts[1][1])


def _reach(rows: Sequence[int], looping: Sequence[int]) -> float:
    """How much of a run's time in loops lies between the first and the last of these positions."""
    return (max(rows) - min(rows) + 1) / (looping[-1] - looping[0] + 1) if rows else 1.0


def _longest_chain(rows: Iterable[int]) -> int:
    """Length of the longest strictly increasing subsequence."""
    ends: list[int] = []
    for row in rows:
        at = bisect_left(ends, row)
        ends[at : at + 1] = [row]
    return len(ends)


# -------------------------------------------------------------------- graphs


def matches(problem: Problem, predicate: Predicate, pair: Pair) -> Iterator[Position]:
    """Every pair of trace positions where a predicate holds."""
    found = []
    for party, trace, memory, quantity in zip(problem.parties, (pair.left, pair.right), pair.memories, (predicate.left, predicate.right), strict=True):
        rows = []
        for at, here in enumerate(trace.snapshots):
            value = evaluate(quantity.term, _environment(party, pair, here)) if quantity else 0
            rows.append((at, value, memory[at] if predicate.heap else 0))
        found.append(rows)
    where: dict[tuple, list[int]] = {}
    for j, value, memory in found[1]:
        where.setdefault(((predicate.b * value + predicate.offset) % WORD, memory), []).append(j)  # type: ignore[operator]
    for i, value, memory in found[0]:
        for j in where.get((predicate.a * value % WORD, memory), ()):  # type: ignore[operator]
            yield i, j


def cuts(problem: Problem, predicate: Predicate | Given, pair: Pair) -> Iterator[Position]:
    """The matches at which a graph may be cut: those inside a loop on both sides.

    A graph has to cut loops, and both sides have to move in each of them. So no other position is
    of use. There a register may still hold anything, and a match would only be an accident.
    """
    left, right = (loop_locations(party) for party in problem.parties)
    if isinstance(predicate, Given):
        yield from _where_it_holds(problem, predicate, pair, left, right)
        return
    for i, j in matches(problem, predicate, pair):
        if pair.left.snapshots[i].location in left and pair.right.snapshots[j].location in right:
            yield i, j


def _where_it_holds(problem: Problem, given: Given, pair: Pair, left: Collection[str], right: Collection[str]) -> Iterator[Position]:
    """The pairs of positions in loops where a condition that somebody supplied is true."""
    states = []
    for party, trace, loops in zip(problem.parties, (pair.left, pair.right), (left, right), strict=True):
        states.append([(at, _environment(party, pair, here)) for at, here in enumerate(trace.snapshots) if here.location in loops])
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
    would find hard to describe. Such locations are the first to go.
    """
    predicate = candidate.predicate
    edges: set[Edge] = set()
    for pair in _lessons(problem, pairs) if predicate is not None and predicate.heap else pairs:
        points = cuts(problem, predicate, pair) if predicate else ()
        for edge, _, _ in align(*pair.paths, points):
            edges.add(edge)
        if len(edges) > 20 * limits.edges:
            candidate.outcome = f"rejected: more than {20 * limits.edges} different edges"
            return candidate
    runs = list(dict.fromkeys(p.paths for p in pairs))
    while True:
        simplified = simplify(edges, runs, weight=lambda node: sum(side.get(at, 0) for at, side in zip(node, loose, strict=True)))
        candidate.graph = simplified.graph
        candidate.history += simplified.history
        found = {paths: explore(simplified.graph, *paths) for paths in runs}
        # Joining two edges that no run takes one after the other can leave an edge that no run takes.
        edges = {edge for exploration in found.values() for edge, _, _ in exploration.moves}
        if len(edges) == len(simplified.graph.edges):
            break
        candidate.history.append({"step": "drop edges that no run takes", "edges": len(simplified.graph.edges) - len(edges)})
    if len(simplified.graph.edges) > limits.edges:
        candidate.outcome = f"rejected: {len(simplified.graph.edges)} edges after simplification, limit {limits.edges}"
    elif any(max(e.steps) > limits.path for e in simplified.graph.edges):
        candidate.outcome = f"rejected: a path longer than {limits.path} blocks"
    else:
        candidate.explored = [(p, found[p.paths]) for p in pairs]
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


def _proposals(problem: Problem, training: Sequence[Pair], limits: Limits, given: Given | None) -> Iterator[Candidate]:
    """A graph for every predicate worth trying.

    If both functions write to memory in their loops, equal memory alone already says
    much about which moments belong together, whichever registers the loops use.

    A graph that nowhere cuts the loops only lists the runs it was made from. That can be
    enough if there are no others, but it is the last thing to try. If the contract itself
    leaves only so many runs, it is the first.
    """
    if problem.contract.rounds is not None:
        yield every_run(problem)
    if not training:
        return
    if given is not None:
        yield build(Candidate(given, 0.0), problem, training, limits, [loose_bits(problem, index, training) for index in (0, 1)])
        return
    plain = [Candidate(Predicate(None, None, 1, 1, 0, True), 0.0)] if all(_loops_store(p) for p in problem.parties) else []
    loose = [loose_bits(problem, index, training) for index in (0, 1)]
    uncut: list[Candidate] = []
    for number, batch in enumerate(_batches(problem, training, limits)):
        built = [build(c, problem, training, limits, loose) for c in (*batch, *(plain if number == 0 else ()))]
        # The graph that takes the least to write down is the one that found the most in common.
        for candidate in sorted(built, key=lambda c: c.graph.size if c.usable and c.graph else 0):
            if candidate.usable and candidate.uncut:
                uncut.append(candidate)
            else:
                yield candidate
    yield from uncut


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


def _batches(problem: Problem, training: Sequence[Pair], limits: Limits) -> Iterator[list[Candidate]]:
    """The best predicates with a claim about memory, then the best without, then the next best with one, and so on.

    There are many without, so nobody looks for them before the first batch has failed.
    """
    waiting = [_ranked(problem, training, limits, memory) for memory in (True, False)]
    while waiting:
        for source in tuple(waiting):
            if batch := list(islice(source, BATCH)):
                yield batch
            else:
                waiting.remove(source)
    yield [Candidate(None, 0.0)]


def _ranked(problem: Problem, training: Sequence[Pair], limits: Limits, memory: bool) -> Iterator[Candidate]:
    yield from (Candidate(predicate, score) for score, predicate in predicates(problem, training, memory)[: limits.predicates])


def candidates(problem: Problem, training: Sequence[Pair], held_out: Sequence[Pair], limits: Limits, given: Given | None = None) -> Iterator[Candidate]:
    """Graphs in the order they should be tried, including the rejected ones."""
    seen: dict[tuple[Edge, ...], str] = {}
    for candidate in _proposals(problem, training, limits, given):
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
        yield candidate
