"""Keeping the guesses that are inductive, and dropping the rest.

This is the Houdini algorithm. Assume every candidate fact at every node, and
ask for an edge that leads from states satisfying them all to a state breaking
one. Whatever breaks is dropped and the edges that relied on it are asked again.
What survives is the strongest inductive subset of the candidates.

Contract, entry, safety and output conditions are never dropped, and the final
proof does not reuse any answer from here: it asks every question afresh.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Protocol

from ..model.contract import Fact, Problem
from ..model.graph import END, START, Edge, Exploration, Graph, Node
from ..model.traces import Pair
from ..proof.aliasing import settle
from ..proof.rules import Invariants, Obligation, Rank, Rules, loops_without_rank, with_laws
from ..smt.smtlib import Assertion
from ..smt.solver import SAT, UNSAT, Budget, Solver, in_parallel
from ..smt.terms import Term, evaluate, low, or_, sub, substitute
from .learn import Value, Vocabulary
from .loops import components

__all__ = ["Dropped", "Refined", "Transitions", "find_ranks", "houdini", "minimise", "refine"]


class Transitions(Protocol):
    def known(self, node: Node) -> Sequence[Assertion]: ...
    def along(self, edge: Edge) -> Sequence[Assertion]: ...
    def after(self, edge: Edge) -> Mapping[str, Term]: ...


#: What it says of a fact that was dropped although nothing speaks against it.
UNANSWERED = "no answer in time for"


@dataclass(frozen=True)
class Dropped:
    node: Node
    fact: Fact
    reason: str

    @property
    def unanswered(self) -> bool:
        return UNANSWERED in self.reason


@dataclass
class Refined:
    invariants: dict[Node, tuple[Fact, ...]]
    dropped: list[Dropped] = field(default_factory=list)
    #: Facts that hold but follow from the ones kept.
    implied: list[Dropped] = field(default_factory=list)
    rounds: int = 0


def refine(
    problem: Problem,
    graph: Graph,
    candidates: Mapping[Node, Sequence[Fact]],
    solver: Solver,
    budget: Budget,
    jobs: int,
    settled: Mapping[Node, Collection[Fact]] = MappingProxyType({}),
) -> Refined:
    """Find the largest set of candidate facts that proves itself. The ``settled`` ones do so without the others."""
    return houdini(graph, candidates, lambda invariants: Rules(problem, graph, invariants), solver, budget, jobs, settled)


def houdini(
    graph: Graph,
    candidates: Mapping[Node, Sequence[Fact]],
    under: Callable[[Invariants], Transitions],
    solver: Solver,
    budget: Budget,
    jobs: int,
    settled: Mapping[Node, Collection[Fact]] = MappingProxyType({}),
) -> Refined:
    """Drop facts that a graph edge can break.

    Once per round, ``under`` receives the live invariants. Worker threads share
    the ``Transitions`` object it returns. Its methods must not change shared
    state in a way that affects results. The survivors are inductive candidates.
    Check all final proof obligations separately.
    """
    result = Refined({n: tuple(candidates[n]) for n in graph.nodes if n not in (START, END)})
    inner = [e for e in graph.edges if e.target != END]
    pending = list(inner)
    while pending:
        result.rounds += 1
        transitions = under(result.invariants)
        asked = [(e, part) for e in pending for part in _parts([f for f in result.invariants[e.target] if f not in settled.get(e.target, ())])]
        answers = in_parallel(jobs, lambda item, transitions=transitions: _broken(graph, transitions, *item, solver, budget), asked)
        weaker: set[Node] = set()
        again: set[Edge] = set()
        for (edge, _), (broken, reason) in zip(asked, answers, strict=True):
            if not broken:
                continue
            kept = [f for f in result.invariants[edge.target] if f not in broken]
            result.dropped += [Dropped(edge.target, f, reason) for f in broken if f in result.invariants[edge.target]]
            result.invariants[edge.target] = tuple(kept)
            weaker.add(edge.target)
            again.add(edge)
        pending = [e for e in inner if e in again or e.source in weaker]
    return result


def _parts(facts: Sequence[Fact]) -> list[list[Fact]]:
    """Facts to ask about together. A question about all of memory is hard enough alone."""
    heaps = [[f] for f in facts if f.kind == "heap"]
    others = [f for f in facts if f.kind != "heap"]
    return [*heaps, others] if others else heaps


#: How long to wait for an answer about many facts at once. One state often breaks many of them, and that is found
#: quickly. But to show that none breaks can take longer than to show it for one after the other.
TOGETHER_MS = 2000


def _broken(graph: Graph, transitions: Transitions, edge: Edge, facts: Sequence[Fact], solver: Solver, budget: Budget) -> tuple[list[Fact], str]:
    """Which of the facts may fail after an edge, and why."""
    name = graph.edge_name(edge)
    if len(facts) == 1:
        fact = facts[0]
        target = graph.node_name(edge.target)
        question = Obligation(
            f"preservation-{name}-0",
            "preservation",
            f"after {name}, at {target}: {fact.text}",
            tuple(transitions.known(edge.source)),
            tuple(transitions.along(edge)),
            Assertion(substitute(fact.violation, transitions.after(edge)), f"goal: afterwards it is not true that {fact.text}"),
            refs={"edge": name, "node": target, "fact": fact.text, "about": fact.kind},
            node=edge.source,
        )
        found = settle(with_laws(question), solver, budget)
        if all(part.answer.status == UNSAT for part in found):
            return [], ""
        return list(facts), f"can fail after {name}" if found[-1].answer.status == SAT else f"{UNANSWERED} {name}"
    after = transitions.after(edge)
    failures = [substitute(f.violation, after) for f in facts]
    known, run = tuple(transitions.known(edge.source)), tuple(transitions.along(edge))
    question = with_laws(Obligation("facts", "preservation", f"after {name}, all facts hold", known, run, Assertion(or_(*failures), "goal: some fact fails")))
    answer = solver.check(question.assertions, Budget(min(budget.timeout_ms, TOGETHER_MS), budget.memory_mb), want=failures)
    if answer.status == UNSAT:
        return [], ""
    if answer.status == SAT:
        broken = [f for f, violated in zip(facts, answer.values, strict=True) if violated]
        if not broken:
            raise AssertionError("the solver's model breaks no fact")
        return broken, f"can fail after {name}"
    # After a timeout, ask about one at a time, and give up on the facts that are hard alone.
    parts = [_broken(graph, transitions, edge, [fact], solver, budget) for fact in facts]
    return [f for broken, _ in parts for f in broken], "; ".join(dict.fromkeys(reason for _, reason in parts if reason))


# ------------------------------------------------------------- minimisation

_PREFERENCE = {"heap": 0, "distance": 1, "linear": 2, "congruence": 3, "order": 4, "range": 5}


def _taste(fact: Fact) -> tuple:
    return _PREFERENCE.get(fact.kind, 9), "low(" in fact.text, len(fact.text), fact.text


#: Shorter statements are worth a little solver time, but not much.
READABILITY_MS = 500


def minimise(problem: Problem, graph: Graph, refined: Refined, solver: Solver, budget: Budget, jobs: int) -> None:
    """Drop facts that the others imply, so that what is left can be read."""
    budget = Budget(min(budget.timeout_ms, READABILITY_MS), budget.memory_mb)
    rules = Rules(problem, graph, {})
    always = rules.known(START)[: -len(problem.at_entry)] if problem.at_entry else rules.known(START)

    def implied(facts: Sequence[Fact], by: Sequence[Fact]) -> list[bool]:
        known = [*always, *(Assertion(f.term) for f in by)]
        answers = in_parallel(jobs, lambda f: solver.check([*known, Assertion(f.violation)], budget), facts)
        return [answer.status == UNSAT for answer in answers]

    for node, facts in refined.invariants.items():
        waiting = sorted(facts, key=_taste)
        kept: list[Fact] = []
        while waiting:
            known = [*always, *(Assertion(f.term) for f in kept)]
            failures = [f.violation for f in waiting]
            answer = solver.check([*known, Assertion(or_(*failures))], budget, want=failures)
            if answer.status == SAT:
                free = next(f for f, fails in zip(waiting, answer.values, strict=True) if fails)
                kept.append(free)
                waiting.remove(free)
                continue
            if answer.status != UNSAT:  # too hard all at once
                kept += [f for f, follows in zip(waiting, implied(waiting, kept), strict=True) if not follows]
            break
        for fact in reversed(kept[:]):
            others = [f for f in kept if f is not fact]
            if implied([fact], others) == [True]:
                kept = others
        refined.implied += [Dropped(node, f, "follows from the facts kept") for f in facts if f not in kept]
        refined.invariants[node] = tuple(kept)


# ------------------------------------------------------------------- ranking


def find_ranks(
    problem: Problem,
    graph: Graph,
    invariants: Mapping[Node, tuple[Fact, ...]],
    vocabulary: Vocabulary,
    explored: Sequence[tuple[Pair, Exploration]],
    solver: Solver,
    budget: Budget,
) -> tuple[list[Rank], list[list[Edge]]]:
    """Find numbers that fall on every loop. Also returns the loops left over."""
    labels = (problem.parties[0].label, problem.parties[1].label)
    steps: dict[Edge, list[tuple[dict, dict]]] = {}
    for pair, exploration in explored:
        for edge, before, after in exploration.moves:
            steps.setdefault(edge, []).append((pair.environment(labels, *before), pair.environment(labels, *after)))
    rules = Rules(problem, graph, invariants)
    ranks: list[Rank] = []
    while loops := loops_without_rank(graph, ranks, components):
        found = next((r for loop in loops for r in _proposals(loop, vocabulary, steps) if _proved(rules, r, solver, budget)), None)
        if found is None:
            return ranks, loops
        ranks.append(found)
    return ranks, []


def _proved(rules: Rules, rank: Rank, solver: Solver, budget: Budget) -> bool:
    return all(solver.run_text(o.text(), budget).status == UNSAT for o in rules.termination([rank]))


@dataclass(frozen=True)
class _Measure:
    """A value, or how far one is above another, in all 64 bits or in the low 32."""

    first: Value
    second: Value | None
    bits: int

    @property
    def text(self) -> str:
        names = [v.text if self.bits == 64 else f"low({v.text})" for v in (self.first, self.second) if v]
        return " - ".join(names)

    @property
    def term(self) -> Term:
        first, *second = [v.term if self.bits == 64 else low(v.term, self.bits) for v in (self.first, self.second) if v]
        return sub(first, *second) if second else first

    def of(self, values: Mapping[str, int]) -> int:
        return (values[self.first.text] - (values[self.second.text] if self.second else 0)) % 2**self.bits


def _measures(vocabulary: Vocabulary, node: Node) -> list[_Measure]:
    moving = [v for side in vocabulary.at(node) for v in side]
    found = [_Measure(v, None, bits) for bits in (64, 32) for v in moving]
    return found + [_Measure(a, b, bits) for a in (*vocabulary.inputs, *moving) for b in moving if a is not b for bits in (64, 32)]


def _proposals(loop: Sequence[Edge], vocabulary: Vocabulary, steps: Mapping[Edge, list[tuple[dict, dict]]], limit: int = 12) -> list[Rank]:
    """Measures that never rise on the traces and fall on some edge, best first."""
    if not all(steps.get(edge) for edge in loop):
        return []
    nodes = sorted({e.source for e in loop} | {e.target for e in loop})
    values = {node: [*vocabulary.inputs, *(v for side in vocabulary.at(node) for v in side)] for node in nodes}

    def table(node: Node, state: dict) -> dict[str, int]:
        known: dict[int, object] = {}
        return {v.text: evaluate(v.term, state, known) for v in values[node]}  # type: ignore[misc, arg-type]

    moves = {edge: [(table(edge.source, a), table(edge.target, b)) for a, b in steps[edge]] for edge in loop}
    first, *others = [{m.text: m for m in _measures(vocabulary, node)} for node in nodes]
    choices = []
    for text, measure in first.items():
        if not all(text in other for other in others):
            continue
        falls: dict[Edge, int | None] = {}
        steady = []
        for edge in loop:
            amounts = set()
            for a, b in moves[edge]:
                amounts.add(amount := measure.of(a) - measure.of(b))
                if amount < 0:
                    break
            else:
                if 0 in amounts:
                    steady.append(edge)
                else:
                    falls[edge] = amounts.pop() if len(amounts) == 1 else None
                continue
            break
        else:
            if falls:
                varying = sum(amount is None for amount in falls.values())
                choices.append((len(steady), varying, "low(" in text, len(text), text, measure, falls, tuple(steady)))
    choices.sort(key=lambda c: c[:5])
    return [Rank({node: (text, m.term) for node in nodes}, falls, steady) for *_, text, m, falls, steady in choices[:limit]]
