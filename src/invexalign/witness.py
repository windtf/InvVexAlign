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
from .terms import Term, add, and_, bv, mask, select, substitute, ule, ult, var, variables
from .traces import FOUND, Sample

#: How far to look. A longer walk or a longer buffer may exist and be missed.
EDGES, WALKS, ITEMS, LARGEST = 5, 40, 24, 1 << 20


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
    region = problem.contract.region
    entry = [*rules.known(START), *_at_most(region, LARGEST // region.stride if region else 0)]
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
        return next((_sample(problem, want, a.values, name) for a in answers if a.status == SAT), None)

    # The nicest input comes first, and one at strange addresses only if there is no other.
    ordinary = _ordinary(problem)
    if (nice := ask(*_at_most(region, ITEMS), *ordinary)) or not (strange := ask()):
        return nice
    return ask(*ordinary) or strange


def _at_most(region: Region | None, items: int) -> list[Assertion]:
    """A limit on the length of the buffer, unless its count is too narrow to reach it."""
    if region is None or items > mask(region.count.sort):  # type: ignore[arg-type]
        return []
    return [Assertion(ule(region.count, bv(items, region.count.sort)))]  # type: ignore[arg-type]


def _ordinary(problem: Problem) -> list[Assertion]:
    """Addresses as a real process has them."""

    def between(low: int, address: Term, high: int) -> Term:
        return and_(ule(bv(low, 64), address), ult(address, bv(high, 64)))

    region = problem.contract.region
    found = [between(0x10000, region.base, 1 << 46)] if region else []
    for party in problem.parties:
        caller = party.return_address
        found += [between(1 << 46, party.stack0, (1 << 47) - 4096), between(0x10000, caller, 1 << 46)]
        if region:
            found.append(region.avoids(caller, add(caller, bv(1, 64))))
    return [Assertion(term) for term in found]


def _wanted(problem: Problem, assertions: Sequence[Assertion]) -> list[Term]:
    labels = tuple(f"{p.label}." for p in problem.parties)
    inputs = [var(i.name, i.bits) for i in problem.contract.inputs]
    used = variables(*(a.term for a in assertions))
    registers = [term for name, term in used.items() if name.startswith(labels) and term.sort == 64]
    region = problem.contract.region
    cells = []
    if region is not None:
        heap = problem.runners[0].symbol(PUBLIC, "Heap")
        cells = [select(heap, add(region.base, bv(i, 64))) for i in range(ITEMS * region.stride)]
    return [*inputs, *registers, *cells]


def _sample(problem: Problem, want: Sequence[Term], values: Sequence[int | bool], name: str) -> Sample:
    inputs, registers, cells = {}, {}, []
    names = {i.name for i in problem.contract.inputs}
    for term, value in zip(want, values, strict=True):
        if term.op == "select":
            cells.append(value)
        elif term.param in names:
            inputs[str(term.param)] = int(value)
        else:
            registers[str(term.param)] = int(value)
    contents = b""
    region = problem.contract.region
    if region is not None:
        count = region.count.value if region.count.is_const else inputs[str(region.count.param)]
        size = count * region.stride
        contents = bytes(cells)[:size].ljust(size, b"\0")
    return Sample(name, FOUND, inputs, contents, seed=name, registers=registers)
