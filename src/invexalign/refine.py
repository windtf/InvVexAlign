"""Keeping the guesses that are inductive, and dropping the rest.

This is the Houdini algorithm. Assume every candidate fact at every node, and
ask for an edge that leads from states satisfying them all to a state breaking
one. Whatever breaks is dropped and the edges that relied on it are asked again.
What survives is the strongest inductive subset of the candidates.

Contract, entry, safety and output conditions are never dropped, and the final
proof does not reuse any answer from here: it asks every question afresh.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from .aliasing import settle
from .contract import Fact, Problem
from .graph import END, START, Edge, Exploration, Graph, Node
from .learn import Value, Vocabulary
from .loops import components
from .rules import Obligation, Rank, Rules, loops_without_rank, with_laws
from .smtlib import Assertion
from .solver import SAT, UNSAT, Budget, Solver, in_parallel
from .terms import Term, evaluate, low, or_, sub, substitute
from .traces import Pair


@dataclass(frozen=True)
class Dropped:
    node: Node
    fact: Fact
    reason: str


@dataclass
class Refined:
    invariants: dict[Node, tuple[Fact, ...]]
    dropped: list[Dropped] = field(default_factory=list)
    #: Facts that hold but follow from the ones kept.
    implied: list[Dropped] = field(default_factory=list)
    rounds: int = 0


def refine(problem: Problem, graph: Graph, candidates: Mapping[Node, Sequence[Fact]], solver: Solver, budget: Budget, jobs: int) -> Refined:
    """Find the largest set of candidate facts that proves itself."""
    result = Refined({n: tuple(candidates[n]) for n in graph.nodes if n not in (START, END)})
    inner = [e for e in graph.edges if e.target != END]
    pending = list(inner)
    while pending:
        result.rounds += 1
        rules = Rules(problem, graph, result.invariants)
        asked = [(edge, part) for edge in pending for part in _parts(result.invariants[edge.target])]
        answers = in_parallel(jobs, lambda item, rules=rules: _broken(rules, *item, solver, budget), asked)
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


def _broken(rules: Rules, edge: Edge, facts: Sequence[Fact], solver: Solver, budget: Budget) -> tuple[list[Fact], str]:
    """Which of the facts may fail after an edge, and why."""
    name = rules.graph.edge_name(edge)
    if len(facts) == 1:
        found = settle(with_laws(rules.preserves(edge, facts[0])), solver, budget)
        if all(part.answer.status == UNSAT for part in found):
            return [], ""
        return list(facts), f"can fail after {name}" if found[-1].answer.status == SAT else f"no answer in time for {name}"
    after = rules.after(edge)
    failures = [substitute(f.violation, after) for f in facts]
    known, run = tuple(rules.known(edge.source)), tuple(rules.along(edge))
    question = with_laws(Obligation("facts", "preservation", f"after {name}, all facts hold", known, run, Assertion(or_(*failures), "goal: some fact fails")))
    answer = solver.check(question.assertions, budget, want=failures)
    if answer.status == UNSAT:
        return [], ""
    if answer.status == SAT:
        broken = [f for f, violated in zip(facts, answer.values, strict=True) if violated]
        if not broken:
            raise AssertionError("the solver's model breaks no fact")
        return broken, f"can fail after {name}"
    # After a timeout, ask about each half and give up on the facts that are hard alone.
    half = len(facts) // 2
    parts = [_broken(rules, edge, part, solver, budget) for part in (facts[:half], facts[half:])]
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


def _proposals(loop: Sequence[Edge], vocabulary: Vocabulary, steps: Mapping[Edge, list[tuple[dict, dict]]], limit: int = 12) -> list[Rank]:
    """Measures that never rise on the traces and fall on some edge, best first."""
    nodes = sorted({e.source for e in loop} | {e.target for e in loop})
    shared: dict[str, Term] | None = None
    for node in nodes:
        here = {text: term for text, term in _measures(vocabulary, node)}
        shared = here if shared is None else {t: m for t, m in shared.items() if t in here}
    choices = []
    for text, term in (shared or {}).items():
        falls: dict[Edge, int | None] = {}
        steady = []
        for edge in loop:
            drops = [(evaluate(term, a), evaluate(term, b)) for a, b in steps.get(edge, [])]
            if not drops or any(b > a for a, b in drops):  # type: ignore[operator]
                break
            amounts = {a - b for a, b in drops}  # type: ignore[operator]
            if 0 in amounts:
                steady.append(edge)
            else:
                falls[edge] = amounts.pop() if len(amounts) == 1 else None
        else:
            if falls:
                rank = Rank({node: (text, term) for node in nodes}, falls, tuple(steady))
                varying = sum(amount is None for amount in falls.values())
                choices.append((len(steady), varying, "low(" in text, len(text), text, rank))
    return [c[-1] for c in sorted(choices, key=lambda c: c[:-1])[:limit]]


def _measures(vocabulary: Vocabulary, node: Node) -> list[tuple[str, Term]]:
    left, right = vocabulary.at(node)
    moving = [*left, *right]
    everything: list[Value] = [*vocabulary.inputs, *moving]
    found = [(v.text, v.term) for v in moving]
    found += [(f"low({v.text})", low(v.term, 32)) for v in moving]
    for a in everything:
        for b in moving:
            if a is not b:
                found.append((f"{a.text} - {b.text}", sub(a.term, b.term)))
                found.append((f"low({a.text}) - low({b.text})", sub(low(a.term, 32), low(b.term, 32))))
    return found
