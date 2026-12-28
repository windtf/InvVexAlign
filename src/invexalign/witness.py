"""From a failed proof step to an input that a person can run.

A failed obligation comes with a model, but that model may start in the middle
of a loop, in a state no real run ever reaches. So the question is asked again
from function entry: walk the graph from the start to the failing node a few
times round, then require the failure. A model of *that* is an actual input. It
still counts for nothing until both functions have been run on it.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence

from .contract import Problem, Region
from .graph import START, Edge, Graph, Node
from .machine import PUBLIC
from .rules import Obligation, Rules
from .smtlib import Assertion, script
from .solver import SAT, Budget, Solver, in_parallel
from .terms import Term, add, and_, bv, eq, mask, select, substitute, ule, ult, var, variables
from .traces import FOUND, Sample, extent

#: How far to look. A longer walk or a longer region may exist and be missed.
EDGES, WALKS, ITEMS, LARGEST = 5, 40, 24, 1 << 20
#: The most bytes of memory to ask the solver for.
BYTES = 1 << 16


def walks(graph: Graph, node: Node) -> Iterator[Edge | None]:
    """Joined paths from the start to a node, short ones first. None is no step."""
    queue: list[tuple[Node, Edge | None, int]] = [(START, None, 0)]
    found = 0
    for here, joined, length in queue:
        if here == node:
            yield joined
            found += 1
        if found >= WALKS or length == EDGES:
            continue
        queue += [(e.target, joined.then(e) if joined else e, length + 1) for e in graph.out(here)]


def entry_samples(problem: Problem, graph: Graph, obligation: Obligation, solver: Solver, budget: Budget, jobs: int, name: str) -> Sample | None:
    """An input that drives both functions from entry into a failed obligation."""
    if obligation.node is None:
        return None
    rules = Rules(problem, graph, {})
    regions = problem.contract.regions
    entry = [*rules.known(START), *(a for r in regions for a in _at_most(r, LARGEST // r.stride))]
    situations = []
    for walk in walks(graph, obligation.node):
        if walk is None:
            situations.append(list(obligation.situation))
        else:
            after = rules.after(walk)
            situations.append([*rules.along(walk), *(Assertion(substitute(a.term, after), a.note) for a in obligation.situation)])
    want = _wanted(problem, [*entry, *(a for s in situations for a in s)])

    def ask(*wishes: Assertion) -> Sample | None:
        queries = [script([*entry, *wishes, *s], want=want) for s in situations]
        answers = in_parallel(jobs, lambda text: solver.run_text(text, budget), queries)
        for situation, answer in zip(situations, answers, strict=True):
            if answer.status == SAT:
                return _sample(problem, [*entry, *wishes, *situation], want, answer.values, solver, budget, name)
        return None

    # The nicest input comes first, and one at strange addresses only if there is no other.
    ordinary, short = _ordinary(problem), [a for r in regions for a in _at_most(r, ITEMS)]
    if (nice := ask(*short, *ordinary)) or not (strange := ask()):
        return nice
    return ask(*ordinary) or strange


def _at_most(region: Region, items: int) -> list[Assertion]:
    """A limit on the length of a region, unless its count is fixed or too narrow to reach it."""
    if region.count.is_const or items > mask(region.count.sort):  # type: ignore[arg-type]
        return []
    return [Assertion(ule(region.count, bv(items, region.count.sort)))]  # type: ignore[arg-type]


def _ordinary(problem: Problem) -> list[Assertion]:
    """Addresses as a real process has them."""

    def between(low: int, address: Term, high: int) -> Term:
        return and_(ule(bv(low, 64), address), ult(address, bv(high, 64)))

    regions = problem.contract.regions
    found = [between(0x10000, r.base, 1 << 46) for r in regions if not r.base.is_const]
    for party in problem.parties:
        caller = party.return_address
        found += [between(1 << 46, party.stack0, (1 << 47) - 4096), between(0x10000, caller, 1 << 46)]
        found += [region.avoids(caller, add(caller, bv(1, 64))) for region in regions]
    return [Assertion(term) for term in found]


def _wanted(problem: Problem, assertions: Sequence[Assertion]) -> list[Term]:
    """The inputs, and every register that the question mentions."""
    labels = tuple(f"{p.label}." for p in problem.parties)
    inputs = [var(i.name, i.bits) for i in problem.contract.inputs]
    used = variables(*(a.term for a in assertions))
    return [*inputs, *(term for name, term in used.items() if name.startswith(labels) and isinstance(term.sort, int))]


def _sample(
    problem: Problem, question: Sequence[Assertion], want: Sequence[Term], values: Sequence[int | bool], solver: Solver, budget: Budget, name: str
) -> Sample | None:
    """The input that a model describes. Only now is it known how much memory there is, so ask again for all of it."""
    names = {i.name for i in problem.contract.inputs}
    found = {str(term.param): int(value) for term, value in zip(want, values, strict=True)}
    inputs = {n: v for n, v in found.items() if n in names}
    heap = problem.runners[0].symbol(PUBLIC, "Heap")
    places = {r.name: extent(r, inputs) for r in problem.contract.regions}
    if sum(map(len, places.values())) > BYTES:
        return None
    cells = [select(heap, bv(address, 64)) for place in places.values() for address in place]
    contents: dict[str, bytes] = {}
    if cells:
        same = [Assertion(eq(term, bv(int(value), term.sort))) for term, value in zip(want, values, strict=True)]  # type: ignore[arg-type]
        answer = solver.check([*question, *same], budget, want=cells)
        if answer.status != SAT:
            return None
        data = iter(answer.values)
        contents = {name_: bytes(int(next(data)) for _ in place) for name_, place in places.items()}
    return Sample(name, FOUND, inputs, contents, seed=name, registers={n: v for n, v in found.items() if n not in names})
