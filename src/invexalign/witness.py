"""From a failed proof step to an input that a person can run.

A failed obligation comes with a model, but that model may start in the middle
of a loop, in a state no real run ever reaches. So the question is asked again
from function entry: walk the graph from the start to the failing node a few
times round, then require the failure. A model of *that* is an actual input. It
still counts for nothing until both functions have been run on it.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence

from .contract import Problem
from .graph import START, Edge, Graph, Node
from .machine import PUBLIC
from .rules import Obligation, Rules
from .smtlib import Assertion, script
from .solver import SAT, Budget, Solver, in_parallel
from .terms import Term, add, and_, bv, select, substitute, ule, ult, var, variables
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
    entry = rules.known(START)
    situations = []
    for walk in walks(graph, obligation.node):
        if walk is None:
            situations.append(list(obligation.situation))
        else:
            after = rules.after(walk)
            situations.append([*rules.along(walk), *(Assertion(substitute(a.term, after), a.note) for a in obligation.situation)])
    for modest in (_modest(problem), []):
        want, _ = _wanted(problem, [*entry, *(a for s in situations for a in s)])
        queries = [script([*entry, *modest, *s], want=want) for s in situations]
        answers = in_parallel(jobs, lambda text: solver.run_text(text, budget), queries)
        for answer in answers:
            if answer.status == SAT:
                return _sample(problem, want, answer.values, name)
    return None


def _modest(problem: Problem) -> list[Assertion]:
    """Prefer a short buffer at an ordinary address. Dropped if nothing fits."""
    found = []
    region = problem.contract.region
    if region is not None:
        found.append(ule(region.count, bv(ITEMS, region.count.sort)))  # type: ignore[arg-type]
        found.append(and_(ule(bv(0x10000, 64), region.base), ult(region.base, bv(1 << 46, 64))))
    for party in problem.parties:
        found.append(and_(ule(bv(1 << 46, 64), party.stack0), ult(party.stack0, bv((1 << 47) - 4096, 64))))
    return [Assertion(term) for term in found]


def _wanted(problem: Problem, assertions: Sequence[Assertion]) -> tuple[list[Term], int]:
    labels = tuple(f"{p.label}." for p in problem.parties)
    inputs = [var(i.name, i.bits) for i in problem.contract.inputs]
    used = variables(*(a.term for a in assertions))
    registers = [term for name, term in used.items() if name.startswith(labels) and term.sort == 64]
    region = problem.contract.region
    cells = []
    if region is not None:
        heap = problem.runners[0].symbol(PUBLIC, "Heap")
        cells = [select(heap, add(region.base, bv(i, 64))) for i in range(ITEMS * region.stride)]
    return [*inputs, *registers, *cells], len(cells)


def _sample(problem: Problem, want: Sequence[Term], values: Sequence[int | bool], name: str) -> Sample | None:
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
        if size > LARGEST:
            return None
        contents = bytes(cells)[:size].ljust(size, b"\0")
    return Sample(name, FOUND, inputs, contents, seed=name, registers=registers)
