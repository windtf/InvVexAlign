"""The program alignment automaton: which paths of the two functions go together.

A node is a pair of locations. An edge is a pair of paths, one per function,
and says "from this pair of states, these two finite runs belong together". A
path lists every location visited, both ends included, so it records which
branch the last block took. A path of one location is an empty run.

Nothing here is trusted by the proof except :func:`graph_checks`. A graph that
pairs the wrong things fails its obligations later.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from functools import cache, cached_property
from graphlib import CycleError, TopologicalSorter
from itertools import accumulate, chain, pairwise

from .machine import ENTRY, EXIT, Function, Path

Node = tuple[str, str]
START: Node = (ENTRY, ENTRY)
END: Node = (EXIT, EXIT)

#: A pair of positions, one in each trace.
Position = tuple[int, int]


@dataclass(frozen=True, order=True)
class Edge:
    left: Path
    right: Path

    @property
    def source(self) -> Node:
        return self.left[0], self.right[0]

    @property
    def target(self) -> Node:
        return self.left[-1], self.right[-1]

    @property
    def steps(self) -> tuple[int, int]:
        """Blocks executed on each side."""
        return len(self.left) - 1, len(self.right) - 1

    def then(self, other: Edge) -> Edge:
        assert self.target == other.source
        return Edge(self.left + other.left[1:], self.right + other.right[1:])

    def begins(self, other: Edge) -> bool:
        """Both paths are prefixes of the other edge's paths."""
        return is_prefix(self.left, other.left) and is_prefix(self.right, other.right)


def is_prefix(short: Path, long: Path) -> bool:
    return long[: len(short)] == short


def compatible(a: Path, b: Path) -> bool:
    """One path is a prefix of the other, so one run could follow both."""
    shared = min(len(a), len(b))
    return a[:shared] == b[:shared]


@dataclass(frozen=True)
class Graph:
    edges: tuple[Edge, ...]

    @cached_property
    def nodes(self) -> tuple[Node, ...]:
        """Start first, end last, the rest in order."""
        found = {n for e in self.edges for n in (e.source, e.target)}
        middle = sorted(found - {START, END})
        return tuple(n for n in (START, *middle, END) if n in found)

    @property
    def size(self) -> int:
        """How much it takes to write the graph down: every edge, and every block on its paths."""
        return sum(1 + sum(e.steps) for e in self.edges)

    def out(self, node: Node) -> tuple[Edge, ...]:
        return self._leaving.get(node, ())

    @cached_property
    def _leaving(self) -> dict[Node, tuple[Edge, ...]]:
        found: dict[Node, list[Edge]] = defaultdict(list)
        for edge in self.edges:
            found[edge.source].append(edge)
        return {node: tuple(edges) for node, edges in found.items()}

    @cached_property
    def _numbers(self) -> dict[Edge, int]:
        return {edge: number for number, edge in enumerate(self.edges)}

    @cached_property
    def _by_steps(self) -> dict[Node, dict[tuple[int, int], dict[tuple[Path, Path], Edge]]]:
        """The edges from each node by the number of blocks on their paths, and then by these paths."""
        found: dict[Node, dict[tuple[int, int], dict[tuple[Path, Path], Edge]]] = {}
        for edge in self.edges:
            found.setdefault(edge.source, {}).setdefault((len(edge.left), len(edge.right)), {})[edge.left, edge.right] = edge
        return found

    def fitting(self, node: Node, left: Path, right: Path, i: int, j: int) -> list[Edge]:
        """The edges from a node that two runs take from these positions on."""
        choices = self._by_steps.get(node, {}).items()
        found = [edge for (a, b), known in choices if (edge := known.get((left[i : i + a], right[j : j + b]))) is not None]
        return sorted(found, key=self._numbers.__getitem__)

    def node_name(self, node: Node) -> str:
        if node == START:
            return "start"
        return "end" if node == END else f"n{self.nodes.index(node)}"

    def edge_name(self, edge: Edge) -> str:
        return f"e{self._numbers[edge]}"


def make_graph(edges: Iterable[Edge]) -> Graph:
    """A graph with its edges in a fixed order, starting from the start node."""
    unique = set(edges)

    def key(edge: Edge) -> tuple:
        rank = {START: 0}.get(edge.source, 1)
        return rank, edge.source, edge.target == END, edge.target != edge.source, edge.steps, edge

    return Graph(tuple(sorted(unique, key=key)))


# ---------------------------------------------------------- structural checks

#: What a proof needs from its graph that no solver query covers. Every one of these has to be checked.
BEGINS, ADVANCES, FOLLOWS, LEFT_MOVES, RIGHT_MOVES = STRUCTURE = (
    "the graph has an edge from the start",
    "every edge advances a function",
    "every path is in the control flow",
    "every cycle advances the left function",
    "every cycle advances the right function",
)
#: The rules go through the nodes and the edges of a graph. If none leaves the start, they ask nothing about any run.
NO_BEGINNING = "the graph has no edge from the start"


def graph_checks(graph: Graph, left: Function, right: Function) -> dict[str, list[str]]:
    """All of :data:`STRUCTURE`, each with the problems that it found.

    One problem is enough to void a proof. The last two matter for the induction: a walk
    that leaves one function standing still could go on for ever while that function is stuck.
    """
    sides = (("left", left), ("right", right))
    checks = {
        # The start can also be the target of an edge, and then it is a node of the graph. But that says nothing about how a run begins.
        BEGINS: [] if graph.out(START) else [NO_BEGINNING],
        ADVANCES: [f"{graph.edge_name(e)} takes no step on either side" for e in graph.edges if e.steps == (0, 0)],
        FOLLOWS: [
            f"{graph.edge_name(edge)}: {here} does not lead to {there} in the {side} function"
            for edge in graph.edges
            for (side, function), path in zip(sides, (edge.left, edge.right), strict=True)
            for here, there in pairwise(path)
            if there not in function.successors(here)
        ],
    }
    for index, (check, (side, _)) in enumerate(zip((LEFT_MOVES, RIGHT_MOVES), sides, strict=True)):
        cycle = find_cycle([e for e in graph.edges if e.steps[index] == 0])
        names = " -> ".join(graph.node_name(n) for n in cycle or ())
        checks[check] = [f"the cycle {names} never advances the {side} function"] if cycle else []
    return checks


def structural_problems(graph: Graph, left: Function, right: Function) -> list[str]:
    """Reasons why no proof over this graph would mean anything."""
    return [problem for problems in graph_checks(graph, left, right).values() for problem in problems]


def find_cycle(edges: Iterable[Edge]) -> list[Node] | None:
    """A cycle of nodes, first node repeated at the end, or None."""
    order: TopologicalSorter[Node] = TopologicalSorter()
    for edge in edges:
        order.add(edge.target, edge.source)
    try:
        order.prepare()
    except CycleError as found:
        return found.args[1]
    return None


def components(edges: Sequence[Edge]) -> list[list[Edge]]:
    """The edges that lie on cycles, grouped by strongly connected component.

    This is the checker's own version, short enough to read. The search uses NetworkX.
    """
    after: dict[Node, set[Node]] = defaultdict(set)
    for edge in edges:
        after[edge.source].add(edge.target)

    def reach(node: Node) -> set[Node]:
        seen: set[Node] = set()
        queue = [node]
        while queue:
            for successor in after[queue.pop()]:
                if successor not in seen:
                    seen.add(successor)
                    queue.append(successor)
        return seen

    reachable = {n: reach(n) for n in {e.source for e in edges} | {e.target for e in edges}}
    groups: dict[frozenset[Node], list[Edge]] = defaultdict(list)
    for edge in edges:
        if edge.source in reachable[edge.target]:
            groups[frozenset(n for n in reachable[edge.source] if edge.source in reachable[n])].append(edge)
    return [groups[g] for g in sorted(groups, key=sorted)]


# ------------------------------------------------------- traces to a graph


def align(left: Path, right: Path, matches: Iterable[Position]) -> Iterator[tuple[Edge, Position, Position]]:
    """Turn matching positions of two traces into edges.

    From each match, an edge goes to every match that comes next: later or
    equal on both sides, and with no other match in between. Matches may be
    many-to-many. The first and last positions always match.
    """
    last = (len(left) - 1, len(right) - 1)
    points = sorted({(0, 0), last, *matches})
    # The nearest right position from each point on, so nobody has to look at the points that have nothing nearer.
    ahead = [*accumulate((l for _, l in reversed(points)), min)][::-1]
    for index, (i, j) in enumerate(points):
        nearest = len(right)
        for at in range(index + 1, len(points)):
            if nearest <= max(j, ahead[at]):
                break
            k, l = points[at]
            if j <= l < nearest:
                nearest = l
                yield Edge(left[i : k + 1], right[j : l + 1]), (i, j), (k, l)


@dataclass
class Simplification:
    """A simplified graph and the steps that led to it."""

    graph: Graph
    history: list[dict] = field(default_factory=list)


def _joined_in(graph: Graph, node: Node, runs: Iterable[tuple[Path, Path]]) -> set[Edge]:
    """Each edge into a node joined with the one out of it that some run takes next."""
    found = set()
    for left, right in dict.fromkeys(runs):
        moves = explore(graph, left, right).moves
        after = defaultdict(list)
        for edge, start, _ in moves:
            if edge.source == node:
                after[start].append(edge)
        found |= {edge.then(following) for edge, _, end in moves if edge.target == node for following in after[end]}
    return found


def _extensions(edges: set[Edge], new: set[Edge]) -> list[Edge]:
    """Those of some edges from one node that extend another one, if only the ``new`` ones can take part in that."""
    every, fresh = _by_left(edges), _by_left(new)

    def extends(edge: Edge) -> bool:
        shorter = every if edge in new else fresh
        starts = (edge.left[:length] for length in range(1, len(edge.left) + 1))
        return any(is_prefix(right, edge.right) and (start, right) != (edge.left, edge.right) for start in starts for right in shorter.get(start, ()))

    return [edge for edge in edges if extends(edge)]


def _by_left(edges: Iterable[Edge]) -> dict[Path, list[Path]]:
    found: dict[Path, list[Path]] = defaultdict(list)
    for edge in edges:
        found[edge.left].append(edge.right)
    return found


def simplify(edges: Iterable[Edge], observed: Sequence[tuple[Path, Path]], limit: int = 200, weight: Callable[[Node], int] = lambda _: 0) -> Simplification:
    """Reduce a graph the way the paper does, until nothing changes.

    An edge whose paths extend another edge from the same node is redundant.
    A node that is not on a loop of its own can be removed by joining each edge
    into it with each edge out of it. Joined edges that no training pair ever
    takes are dropped here, so every edge that is left has rows to point at.
    Coverage has to prove the dropped ones impossible. Nodes with more ``weight``
    go first, and among equals the one that is easiest to remove.
    """
    out: dict[Node, set[Edge]] = defaultdict(set)
    for edge in edges:
        out[edge.source].add(edge)
    runs = [(_Run(a), _Run(b)) for a, b in dict.fromkeys(observed)]
    history: list[dict] = []
    weigh = cache(weight)
    fresh = {node: set(leaving) for node, leaving in out.items()}
    while True:
        # Of two edges from a node that have been there for a while, neither extends the other.
        extended = [e for node, new in fresh.items() for e in _extensions(out[node], new)]
        fresh = {}
        if extended:
            for edge in extended:
                out[edge.source].remove(edge)
            history.append({"step": "drop edges that extend a shorter one", "edges": len(extended)})
        into: dict[Node, list[Edge]] = defaultdict(list)
        for edge in chain.from_iterable(out.values()):
            into[edge.target].append(edge)
        choices = [n for n in {*into, *(n for n, leaving in out.items() if leaving)} - {START, END} if all(e.source != n for e in into[n])]
        if not choices or sum(map(len, out.values())) > limit:
            return Simplification(make_graph(chain.from_iterable(out.values())), history)
        node = min(choices, key=lambda n: (-weigh(n), len(into[n]) * len(out[n]), n))
        before, after = into[node], out[node]
        if len(before) * len(after) > limit:  # so many that it pays to follow the runs from edge to edge
            joined = seen = _joined_in(make_graph(chain.from_iterable(out.values())), node, observed)
        else:
            joined = {a.then(b) for a in before for b in after}
            seen = {e for e in joined if any(a.has(e.left) and b.has(e.right) for a, b in runs)}
        del out[node]
        for edge in before:
            out[edge.source].discard(edge)
        for edge in seen:
            if edge not in out[edge.source]:
                out[edge.source].add(edge)
                fresh.setdefault(edge.source, set()).add(edge)
        history.append({"step": "remove node", "node": list(node), "in": len(before), "out": len(after), "joined": len(joined), "observed": len(seen)})


class _Run:
    """The locations that a trace visits, with an index of where each one is."""

    def __init__(self, trace: Path):
        self.trace = trace
        self.starts: dict[str, list[int]] = defaultdict(list)
        for i, location in enumerate(trace):
            self.starts[location].append(i)
        self.known: dict[Path, bool] = {}

    def has(self, path: Path) -> bool:
        if path not in self.known:
            self.known[path] = any(self.trace[i : i + len(path)] == path for i in self.starts.get(path[0], ()))
        return self.known[path]


# --------------------------------------------------------- walking a graph


@dataclass
class Exploration:
    """Every walk of the graph over one pair of traces, taken together."""

    #: Each node reached, with the trace positions it was reached at.
    visits: list[tuple[Node, Position]]
    #: Each edge taken, with the positions before and after it.
    moves: list[tuple[Edge, Position, Position]]
    accepted: bool
    #: Where a walk got stuck, if one did.
    stuck: tuple[Node, Position] | None

    @property
    def walk(self) -> list[tuple[Edge, Position, Position]]:
        """One walk from the start to the end of both traces, if there is any."""
        into: dict[tuple[Node, Position], tuple[Edge, Position, Position]] = {}
        for edge, before, after in self.moves:
            into.setdefault((edge.target, after), (edge, before, after))
        found = []
        here = next(((node, position) for node, position in self.visits if node == END), None) if self.accepted else None
        while here in into:
            found.append(into[here])  # type: ignore[index]
            edge, before, _ = found[-1]
            here = (edge.source, before)
        return found[::-1]


def explore(graph: Graph, left: Path, right: Path) -> Exploration:
    """Follow every edge that fits the two traces, from the start."""
    first = (START, (0, 0))
    seen = {first}
    queue = [first]
    moves = []
    stuck = None
    done = (len(left) - 1, len(right) - 1)
    accepted = False
    for node, (i, j) in queue:
        if node == END:
            accepted = accepted or (i, j) == done
            continue
        fitting = graph.fitting(node, left, right, i, j)
        for edge in fitting:
            there = i + len(edge.left) - 1, j + len(edge.right) - 1
            moves.append((edge, (i, j), there))
            if (reached := (edge.target, there)) not in seen:
                seen.add(reached)
                queue.append(reached)
        if not fitting and stuck is None:
            stuck = (node, (i, j))
    return Exploration(list(queue), moves, accepted, stuck)
