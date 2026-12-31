"""From a failed proof step to an input that a person can run.

A failed obligation comes with a model, but that model may start in the middle
of a loop, in a state no real run ever reaches. So the question is asked again
from function entry: walk the graph from the start to the failing node a few
times round, then require the failure. A model of *that* is an actual input. It
still counts for nothing until both functions have been run on it.

One query gives the whole input: the arguments, the registers, and every byte of
memory at entry that the question depends on. What the other bytes hold makes no
difference to the model, so they follow a rule that is saved with the input.
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace

from .contract import Problem, Region
from .floats import nans_come_out
from .graph import START, Edge, Graph, Node
from .machine import CONSTANTS, PUBLIC, STACK
from .rules import Obligation, Rules, laws_for
from .smtlib import Assertion, script
from .solver import SAT, Budget, Solver, in_parallel
from .terms import (
    HEAP,
    Term,
    add,
    and_,
    bv,
    eq,
    extract,
    implies,
    low,
    mask,
    or_,
    postorder,
    select,
    substitute,
    substitute_all,
    ule,
    ult,
    var,
    variables,
)
from .traces import FOUND, Noise, Pair, Sample, extent, public_memory, return_slots

#: How far to look. A longer walk or a longer region may exist and be missed.
EDGES, WALKS, ITEMS, LARGEST = 5, 40, 24, 1 << 20
#: Regions up to this many bytes are written out in full, for people to read.
SHOWN = 1 << 12
#: How many low bits of an input to choose at random when the solver finds the rest.
VARIED = 3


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


@dataclass(frozen=True)
class _Question:
    """One way to reach the failure, and what to ask the solver about it."""

    assertions: tuple[Assertion, ...]
    #: The inputs, and every register that it mentions.
    names: tuple[Term, ...]
    #: Every byte at entry that it depends on: which memory it is in, its address and its value.
    cells: tuple[tuple[str, Term, Term], ...]

    @property
    def want(self) -> list[Term]:
        return [*self.names, *(part for _, address, value in self.cells for part in (address, value))]


def entry_samples(problem: Problem, graph: Graph, obligation: Obligation, solver: Solver, budget: Budget, jobs: int, name: str) -> Sample | None:
    """An input that drives both functions from entry into a failed obligation."""
    if obligation.node is None:
        return None
    rules = Rules(problem, graph, {})
    regions = problem.contract.regions
    known = rules.known_about_code if obligation.kind == "code" else rules.known
    entry = [*known(START), *(a for r in regions for a in _at_most(r, LARGEST // r.stride))]
    questions = []
    for walk in walks(graph, obligation.node):
        if walk is None:
            situation = list(obligation.situation)
        else:
            after = rules.after(walk)
            there = substitute_all([a.term for a in obligation.situation], after)
            situation = [*rules.along(walk), *(Assertion(term, a.note) for term, a in zip(there, obligation.situation, strict=True))]
        questions.append(_question(problem, [*entry, *situation]))

    def ask(short: bool, ordinary: bool) -> Sample | None:
        wishes = [[*(a for r in regions if short for a in _at_most(r, ITEMS)), *(_ordinary(problem, q) if ordinary else ())] for q in questions]
        queries = [script([*q.assertions, *more], want=q.want) for q, more in zip(questions, wishes, strict=True)]
        for question, answer in zip(questions, in_parallel(jobs, lambda text: solver.run_text(text, budget), queries), strict=True):
            if answer.status == SAT:
                return _sample(problem, question, answer.values, name)
        return None

    # The nicest input comes first, and one at strange addresses only if there is no other.
    if (nice := ask(short=True, ordinary=True)) or not (strange := ask(short=False, ordinary=False)):
        return nice
    return ask(short=False, ordinary=True) or strange


def unlisted(problem: Problem, runs: Graph, solver: Solver, budget: Budget, name: str) -> tuple[str, Sample | None]:
    """An input that leads the two functions on paths that no edge of a list of whole runs has, or the news that there is none."""
    rules = Rules(problem, runs, {})
    other = or_(*(and_(*(a.term for a in o.run)) for o in rules.coverage(START)))
    question = _question(problem, [*rules.known(START), Assertion(other, "goal: they take paths that are not listed")])
    answer = solver.run_text(script(question.assertions, want=question.want), budget)
    if answer.status != SAT:
        return answer.status, None
    nicer = solver.run_text(script([*question.assertions, *_ordinary(problem, question)], want=question.want), budget)
    return SAT, _sample(problem, question, (nicer if nicer.status == SAT else answer).values, name)


def alike(problem: Problem, pair: Pair, solver: Solver, budget: Budget, name: str) -> Sample | None:
    """An input with which both functions go the same ways as in a run and end differently again, all at addresses that a process can use.

    A random number makes a poor pointer. The lifted code reads there all the same, but no other engine can.
    """
    edge = Edge(*pair.paths)
    rules = Rules(problem, Graph((edge,)), {})
    after = rules.after(edge)
    differs = Assertion(or_(*(substitute(fact.violation, after) for fact in rules.goals(edge))), "goal: they end differently")
    touched = (a for runner, path in zip(problem.runners, pair.paths, strict=True) for n in range(1, len(path)) for a in runner.visit(path[:n]).accesses)
    places = [implies(a.condition, _usable(problem, a.address)) for a in touched if a.region == PUBLIC and not a.address.is_const]
    question = _question(problem, [*rules.known(START), *rules.along(edge), differs], places)
    wishes = [*_ordinary(problem, question), *map(Assertion, places)]
    answer = solver.run_text(script([*question.assertions, *wishes], want=question.want), budget)
    return _sample(problem, question, answer.values, name) if answer.status == SAT else None


def allowed_samples(problem: Problem, runs: Graph, split: str, count: int, solver: Solver, budget: Budget, jobs: int) -> list[Sample]:
    """Tests for a contract whose conditions no random input meets. Each differs from the others in some low bits, if it can.

    If the contract promises something about whole runs, ``runs`` has the pairs of runs to look at.
    """
    rules = Rules(problem, runs, {})
    regions = problem.contract.regions
    entry = [*rules.known(START), *(a for r in regions for a in _at_most(r, ITEMS))]
    questions = [_question(problem, [*entry, *rules.along(edge)]) for edge in runs.edges] or [_question(problem, entry)]
    if runs.edges:  # leave out what cannot happen
        answers = in_parallel(jobs, lambda q: solver.run_text(script(q.assertions), budget), questions)
        questions = [q for q, answer in zip(questions, answers, strict=True) if answer.status == SAT]

    def ask(number: int) -> Sample | None:
        name, question = f"{split}-asked-{number}", questions[number % len(questions)]
        draw = random.Random(name)
        parts = [low(var(i.name, i.bits), min(VARIED, i.bits)) for i in problem.contract.inputs]
        chosen = [Assertion(eq(part, bv(draw.getrandbits(part.sort), part.sort))) for part in parts]  # type: ignore[arg-type]
        # The solver likes zeros. A function that only reads the lower half of an input should also meet others above it.
        halved = problem.halved() if number % 4 else []
        above = [Assertion(eq(extract(63, 32, var(i.name, i.bits)), bv(draw.getrandbits(32), 32))) for i in halved]
        # With both stacks in the same place every time, everything about one would look like something about the other.
        stacks = {party.stack0: bv(draw.getrandbits(16), 16) for party in problem.parties if not party.stack0.is_const}
        placed = [Assertion(eq(extract(19, 4, stack), bits)) for stack, bits in stacks.items()]
        ordinary = _ordinary(problem, question)
        wishes = [[*chosen, *above, *placed], [*above, *placed]] if above else []
        for more in (*([*wish, *ordinary] for wish in (*wishes, [*chosen, *placed], placed, [])), []):
            answer = solver.run_text(script([*question.assertions, *more], want=question.want), budget)
            if answer.status == SAT:
                return replace(_sample(problem, question, answer.values, name), split=split)
        return None

    return [sample for sample in in_parallel(jobs, ask, range(count if questions else 0)) if sample]


def _question(problem: Problem, assertions: Sequence[Assertion], wishes: Sequence[Term] = ()) -> _Question:
    """What to ask the solver, with a name for all that it has to choose. ``wishes`` are conditions that may follow later."""
    labels = tuple(f"{p.label}." for p in problem.parties)
    inputs = [var(i.name, i.bits) for i in problem.contract.inputs]
    terms = [a.term for a in assertions]
    assertions = [*assertions, *laws_for(terms), *map(Assertion, nans_come_out(terms))]
    used = variables(*(a.term for a in assertions), *wishes)
    registers = (term for name, term in used.items() if name.startswith(labels) and isinstance(term.sort, int))
    return _Question(tuple(assertions), (*inputs, *registers), tuple(_cells([*(a.term for a in assertions), *wishes])))


def _cells(terms: Iterable[Term]) -> Iterator[tuple[str, Term, Term]]:
    """Every byte of the memory at entry that some terms look at, or that is there where they write. Constants come from the image."""
    under: dict[Term, Term] = {}
    seen = set()
    for term in postorder(*terms):
        if term.sort == HEAP:
            under[term] = under[term.args[0]] if term.op == "store" else term
        if term.op in ("select", "store"):
            heap, address = under[term.args[0]], term.args[1]
            if (heap, address) not in seen and not str(heap.param).endswith(f".{CONSTANTS}"):
                seen.add((heap, address))
                yield str(heap.param), address, select(heap, address)


def _at_most(region: Region, items: int) -> list[Assertion]:
    """A limit on the length of a region, unless its count is fixed or too narrow to reach it."""
    if region.count.is_const or items > mask(region.count.sort):  # type: ignore[arg-type]
        return []
    return [Assertion(ule(region.count, bv(items, region.count.sort)))]  # type: ignore[arg-type]


def _between(low: int, address: Term, high: int) -> Term:
    return and_(ule(bv(low, 64), address), ult(address, bv(high, 64)))


def _usable(problem: Problem, address: Term) -> Term:
    """Where a process can have data. If both functions share a stack, that is a part of it, and it is at the top."""
    return _between(0x10000, address, (1 << 47) - 4096 if problem.contract.shared_stack else 1 << 45)


def _ordinary(problem: Problem, question: _Question) -> list[Assertion]:
    """Addresses as a real process has them: data at the bottom, then the caller, then the stacks."""
    regions = problem.contract.regions
    data = [r.base for r in regions if not r.base.is_const]
    public = [address for heap, address, _ in question.cells if heap.endswith(f".{PUBLIC}") and not address.is_const]
    found = [_between(0x10000, address, 1 << 45) for address in data] + [_usable(problem, address) for address in public]
    if not problem.contract.shared_stack:
        data += public
    for party in problem.parties:
        caller = party.return_address
        # The frame lies below the stack pointer. A push must not write over the code of the caller.
        lowest, highest = (1 << 46) + problem.contract.stack + 4096, (1 << 47) - 4096 - problem.contract.stack_above
        found += [_between(lowest, party.stack0, highest), _between(1 << 45, caller, 1 << 46)]
        found += [region.avoids(caller, add(caller, bv(1, 64))) for region in regions]
        taken = party.function.fixed or (party.function.image,)
        found += [or_(ult(address, bv(first, 64)), ule(bv(end, 64), address)) for first, end in taken for address in data if end > first]
    return [Assertion(term) for term in found]


def _sample(problem: Problem, question: _Question, values: Sequence[int | bool], name: str) -> Sample:
    """The input that a model describes."""
    answers = map(int, values)
    known = {str(term.param): next(answers) for term in question.names}
    inputs = {i.name: known.pop(i.name) for i in problem.contract.inputs}
    left, right = (party.label for party in problem.parties)
    # Both functions start from one public memory, but each has a stack of its own.
    whose = {f"{left}.{PUBLIC}": PUBLIC, f"{right}.{PUBLIC}": PUBLIC, f"{left}.{STACK}": left, f"{right}.{STACK}": right}
    cells: dict[str, dict[int, int]] = {}
    for heap, _, _ in question.cells:
        address, byte = next(answers), next(answers)
        if cells.setdefault(whose[heap], {}).setdefault(address, byte) != byte:
            raise AssertionError(f"the model has two values for the byte at {address:#x}")
    found = Sample(name, FOUND, inputs, seed=name, registers=known, cells=cells, background=Noise(random.Random(name).getrandbits(32)))
    memory = public_memory(problem, found)
    places = {r.name: place for r in problem.contract.regions if len(place := extent(r, inputs)) <= SHOWN}
    contents = {region: bytes(memory[address % 2**64] for address in place) for region, place in places.items()}
    # Every byte is written down once. A return address has a field of its own.
    elsewhere = return_slots(problem, found)
    elsewhere[PUBLIC] += places.values()
    cells = {name: {a: b for a, b in here.items() if not any(a in place for place in elsewhere[name])} for name, here in cells.items()}
    return replace(found, contents=contents, cells=cells)
