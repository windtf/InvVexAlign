"""The whole run: from two functions and a contract to a verdict.

1. Check that the contract means something and that no successor is missing.
2. Run both functions on concrete inputs. A visible difference ends it here.
3. Propose alignments from the traces, best first. For each, learn invariants,
   keep the ones that prove themselves, and check every obligation afresh.
4. When that fails, look for an input that reaches the failure from function
   entry. It may show a real difference, or be a run that the traces lacked. In
   that case start again from 3 with one more trace.

Only two things lead to a definite verdict: a complete set of answered
obligations, or a run of both functions that ends differently.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from .aliasing import Layout, settle
from .contract import STRICT, Fact, Problem
from .graph import START, Graph, Node, explore, graph_checks
from .learn import Vocabulary, candidate_facts, states_at_nodes
from .machine import ASTRAY, UNFINISHED, UNSAFE, UNSUPPORTED, in_words
from .refine import Refined, find_ranks, minimise, refine
from .rules import EQUIVALENCE, SAFETY, TERMINATION, Obligation, Rank, Rules, claim_of, loops_without_rank
from .search import Candidate, Limits, candidates, rejection
from .solver import SAT, UNSAT, Answer, Budget, Solver, in_parallel
from .traces import HELD_OUT, TRAINING, Mismatch, Pair, Sample, TestPlan, compare, observe, plan_samples
from .witness import entry_samples

EQUIVALENT, DIFFERENT, UNDECIDED = "EQUIVALENT", "DIFFERENT", "UNKNOWN"

#: What another engine makes of a counterexample.
AGREES, DISAGREES, SKIPPED = "agrees", "disagrees", "skipped"

#: Longest pair of runs, in rows, that is worth adding to the training set.
LONGEST_LESSON = 500


@dataclass(frozen=True)
class Settings:
    solver: Solver
    #: Runs every final query again. It can only ever block a verdict.
    second: Solver | None = None
    budget: Budget = field(default_factory=Budget)
    #: For questions asked while searching, where giving up is cheap.
    quick: Budget = field(default_factory=lambda: Budget(timeout_ms=20_000))
    jobs: int = 4
    plan: TestPlan = field(default_factory=TestPlan)
    limits: Limits = field(default_factory=Limits)
    #: Use inputs found by the solver as new training runs.
    learn_from_failures: bool = True
    rounds: int = 4


@dataclass
class Checked:
    """An obligation and the answers it got."""

    obligation: Obligation
    text: str
    answer: Answer
    second: Answer | None = None
    #: Where the addresses lie, if the question is written for that.
    layout: Layout | None = None

    @property
    def conflict(self) -> bool:
        """The two solvers contradict each other."""
        return self.second is not None and {self.answer.status, self.second.status} == {SAT, UNSAT}

    @property
    def holds(self) -> bool:
        return self.answer.status == self.obligation.expect and not self.conflict


@dataclass
class Attempt:
    """One graph, what was learned about it, and how its proof went."""

    candidate: Candidate
    graph: Graph
    refined: Refined
    ranks: list[Rank]
    #: Each check of the graph itself, and the problems it found.
    checks: dict[str, list[str]]
    checked: list[Checked]
    profile: str = STRICT

    @property
    def structure(self) -> list[str]:
        return [problem for problems in self.checks.values() for problem in problems]

    def open(self, claim: str) -> list[Checked]:
        """The obligations of a claim that are refuted or have no answer."""
        return [c for c in self.checked if not c.holds and claim_of(c.obligation.kind, self.profile) == claim]

    @property
    def failures(self) -> list[Checked]:
        """What the equivalence claim still lacks."""
        return self.open(EQUIVALENCE)

    @property
    def proved(self) -> bool:
        return not self.structure and not self.failures

    @property
    def safe(self) -> bool:
        """Both functions stay inside the memory they are given, and nothing faults."""
        return self.proved and not self.open(SAFETY)

    @property
    def terminates(self) -> bool:
        return self.proved and not self.open(TERMINATION) and not loops_without_rank(self.graph, self.ranks)


@dataclass
class Counterexample:
    pair: Pair
    mismatch: Mismatch
    #: One entry per engine: ``engine``, ``result`` and ``detail``.
    replays: list[dict]


@dataclass
class Outcome:
    verdict: str
    reason: str
    kind: str
    problem: Problem
    settings: Settings
    pairs: list[Pair] = field(default_factory=list)
    candidates: list[Candidate] = field(default_factory=list)
    attempt: Attempt | None = None
    counterexample: Counterexample | None = None
    #: Obligations that do not depend on a graph, when nothing later was reached.
    preliminary: list[Checked] = field(default_factory=list)
    #: What the bounded memory mode listed, if that is what ran.
    diagnosis: list[dict] = field(default_factory=list)
    seconds: dict[str, float] = field(default_factory=dict)


#: Runs a sample on engines that do not share the lifter, and says what each saw.
Replayer = Callable[[Problem, Sample, Mismatch], list[dict]]


def check(obligations: Sequence[Obligation], settings: Settings) -> list[Checked]:
    """Ask every obligation in a fresh solver process. Some turn into two questions."""
    asked = in_parallel(settings.jobs, lambda o: settle(o, settings.solver, settings.budget), obligations)
    checked = [Checked(s.obligation, s.text, s.answer, layout=s.layout) for parts in asked for s in parts]
    if (second := settings.second) is not None:
        for c, answer in zip(checked, in_parallel(settings.jobs, lambda c: second.run_text(c.text, settings.budget), checked), strict=True):
            c.second = answer
    return checked


def verify(problem: Problem, settings: Settings, replay: Replayer | None = None, note: Callable[[str], None] = lambda _: None) -> Outcome:
    outcome = Outcome(UNDECIDED, "nothing was tried", "none", problem, settings)
    clock = _Clock(outcome.seconds)
    with clock("contract"):
        rules = Rules(problem, Graph(()), {})
        outcome.preliminary = check([*rules.entry(), *rules.exits()], settings)
    if failed := [c for c in outcome.preliminary if not c.holds]:
        outcome.kind, outcome.reason = explain(failed, None)
        return outcome

    with clock("concrete runs"):
        runs = [observe(problem, s, settings.plan.limit) for s in plan_samples(problem, settings.plan)]
        outcome.pairs = [p for p in runs if p is not None]
    note(f"ran {len(outcome.pairs)} tests on both functions")
    if not outcome.pairs:
        outcome.kind, outcome.reason = "tests", "the contract allows none of the planned test inputs"
        return outcome
    if judge(outcome, outcome.pairs, replay):
        return outcome

    training = [p for p in outcome.pairs if p.sample.split == TRAINING]
    held_out = [p for p in outcome.pairs if p.sample.split == HELD_OUT]
    attempts: list[Attempt] = []
    solved: list[Pair] = []  # runs on inputs that the solver found
    for number in range(settings.rounds):
        attempts, asked = [], set()
        outcome.candidates = []
        news: list[Pair] = []
        proposals = candidates(problem, training, held_out, settings.limits)
        while not (news and settings.learn_from_failures):
            with clock("alignment"):
                candidate = next(proposals, None)
            if candidate is None:
                break
            outcome.candidates.append(candidate)
            if candidate.outcome.startswith("rejected"):
                continue
            assert candidate.graph is not None
            # A graph that misses one of these runs cannot be proved. The search starts again and learns from the run.
            if news := _undescribed(candidate.graph, solved):
                candidate.outcome = f"rejected: it does not describe {news[0].sample.id}, an input that the solver found"
                continue
            if len(attempts) == settings.limits.candidates:
                candidate.outcome = "not tried: the limit on proof attempts was reached"
                continue
            note(f"trying {candidate.text}")
            attempt = attempt_proof(problem, candidate, training, settings, clock)
            attempts.append(attempt)
            if attempt.proved:
                candidate.outcome = "proved"
                outcome.attempt = attempt
                outcome.verdict, outcome.kind = EQUIVALENT, "proof"
                outcome.reason = _what_holds(attempt)
                return outcome
            candidate.outcome = f"not proved: {explain(attempt.failures, attempt)[1]}"
            with clock("counterexample search"):
                found = _inputs_from(attempt, problem, settings, asked, f"found-{number}-{len(attempts)}")
                fresh = [p for s in found if (p := observe(problem, s, settings.plan.limit)) is not None]
            outcome.pairs += fresh
            # An input from the solver can be too long to run. Then the next alignment may still do.
            if judge(outcome, fresh, replay, but_not=UNFINISHED):
                outcome.attempt = attempt
                return outcome
            # A run that the graph does not describe is one the traces had missed.
            short = [p for p in fresh if len(p.left.snapshots) + len(p.right.snapshots) < LONGEST_LESSON]
            news = _undescribed(attempt.graph, short)
            solved += short
        if not (news and settings.learn_from_failures):
            break
        note(f"learning from {len(news)} inputs that the traces had missed")
        training = [*training, *news]
    best = _best(attempts)
    outcome.attempt = best
    if best is None:
        outcome.kind, outcome.reason = "alignment", "no alignment describes the test runs"
    else:
        outcome.kind, outcome.reason = explain(best.failures, best)
        if example := next((p for p in outcome.pairs if p.sample.split not in (TRAINING, HELD_OUT)), None):
            outcome.reason += f" (for example with {_inputs(example.sample.inputs)})"
    return outcome


def attempt_proof(problem: Problem, candidate: Candidate, training: Sequence[Pair], settings: Settings, clock: _Clock) -> Attempt:
    """Learn invariants for one graph and check the complete set of obligations."""
    graph = candidate.graph
    assert graph is not None
    checks = graph_checks(graph, problem.parties[0].function, problem.parties[1].function)
    labels = (problem.parties[0].label, problem.parties[1].label)
    with clock("learning"):
        vocabulary = Vocabulary(problem, training)
        states = states_at_nodes(graph, candidate.explored, labels)
        guesses = {node: candidate_facts(problem, vocabulary, node, here) for node, here in states.items()}
    with clock("refinement"):
        refined = refine(problem, graph, guesses, settings.solver, settings.quick, settings.jobs)
        minimise(problem, graph, refined, settings.solver, settings.quick, settings.jobs)
    with clock("ranking"):
        ranks, _ = find_ranks(problem, graph, refined.invariants, vocabulary, candidate.explored, settings.solver, settings.quick)
    with clock("proof"):
        checked = check(list(Rules(problem, graph, refined.invariants).all(ranks)), settings)
    return Attempt(candidate, graph, refined, ranks, checks, checked, problem.contract.profile)


def _what_holds(attempt: Attempt) -> str:
    """The reason for a verdict of EQUIVALENT."""
    if all(c.holds for c in attempt.checked):
        return f"all {len(attempt.checked)} obligations hold"
    needed = sum(claim_of(c.obligation.kind, attempt.profile) == EQUIVALENCE for c in attempt.checked)
    others = len(attempt.checked) - needed
    failed = sum(not c.holds for c in attempt.checked)
    return f"all {needed} obligations of the equivalence claim hold, but not {failed} of the {others} for other claims"


def _undescribed(graph: Graph, pairs: Sequence[Pair]) -> list[Pair]:
    return [p for p in pairs if rejection(graph, [(p, explore(graph, *p.paths))])]


def _best(attempts: Sequence[Attempt]) -> Attempt | None:
    return min(attempts, key=lambda a: (len(a.structure), len(a.failures)), default=None)


# ------------------------------------------------------------ concrete results


def judge(outcome: Outcome, pairs: Sequence[Pair], replay: Replayer | None, but_not: str = "") -> bool:
    """Draw a conclusion from concrete runs, if they allow one. ``but_not`` is an ending that does not count."""
    problem = outcome.problem
    for pair in pairs:
        mismatch = compare(problem, pair)
        if mismatch is None:
            continue
        replays = replay(problem, pair.sample, mismatch) if replay else []
        outcome.counterexample = Counterexample(pair, mismatch, replays)
        if against := next((r for r in replays if r["result"] == DISAGREES), None):
            outcome.verdict, outcome.kind = UNDECIDED, "replay"
            outcome.reason = f"the lifted code and {against['engine']} disagree on {pair.sample.id}: {against['detail']}"
        else:
            outcome.verdict, outcome.kind = DIFFERENT, "counterexample"
            outcome.reason = f"with {_inputs(pair.sample.inputs)}, {mismatch.what} is {mismatch.left:#x} on the left and {mismatch.right:#x} on the right"
        return True
    endings = {
        UNSAFE: ("safety", "safety failure"),
        ASTRAY: ("return", "a wrong return"),
        UNSUPPORTED: ("unsupported", "unsupported behaviour"),
        UNFINISHED: ("budget", "a run did not finish"),
    }
    for status, (kind, words) in endings.items():
        for pair in pairs:
            for party, trace in zip(problem.parties, (pair.left, pair.right), strict=True):
                if trace.status == status != but_not:
                    outcome.verdict, outcome.kind = UNDECIDED, kind
                    outcome.reason = f"{words} in {party.function.symbol} with {_inputs(pair.sample.inputs)}: {trace.detail}"
                    return True
    return False


def _inputs(values: Mapping[str, int]) -> str:
    return ", ".join(f"{name} = {value if value < 1 << 16 else hex(value)}" for name, value in values.items())


def _inputs_from(attempt: Attempt, problem: Problem, settings: Settings, asked: set[tuple], name: str) -> list[Sample]:
    """Entry-level inputs that reach the refuted obligations of a failed attempt."""
    found: list[Sample] = []
    for checked in attempt.failures:
        obligation = checked.obligation
        about = (
            obligation.kind,
            obligation.refs.get("instruction"),
            str(obligation.refs.get("left")),
            str(obligation.refs.get("right")),
            obligation.refs.get("fact"),
        )
        if checked.answer.status != SAT or obligation.expect == SAT or about in asked:
            continue
        asked.add(about)
        sample = entry_samples(problem, attempt.graph, obligation, settings.solver, settings.quick, settings.jobs, f"{name}-{len(found)}")
        if sample is not None:
            found.append(sample)
    return found


# ----------------------------------------------------------------- explaining

_IMPORTANCE = ("entry", "exits", "safety", "stack", "coverage", "frame", "preservation", "output")


def explain(failures: Sequence[Checked], attempt: Attempt | None) -> tuple[str, str]:
    """The most basic reason why a proof did not go through, in one sentence."""
    if attempt is not None and attempt.structure:
        return "progress", attempt.structure[0]
    if conflict := next((c for c in failures if c.conflict), None):
        assert conflict.second is not None
        return "conflict", f"the solvers contradict each other on {conflict.obligation.id}: {conflict.answer.status} against {conflict.second.status}"
    worst = min(failures, key=lambda c: (_IMPORTANCE.index(c.obligation.kind), "!" not in str(c.obligation.refs)))
    obligation, answer = worst.obligation, worst.answer
    if answer.status not in (SAT, UNSAT):
        return "timeout" if "limit" in answer.detail else "solver", f"no answer for {obligation.id} ({answer.detail}): {obligation.purpose}"
    match obligation.kind:
        case "entry":
            return "contract", f"the contract is vacuous or too narrow, no input shows that {obligation.purpose}"
        case "exits":
            return "successor", f"a successor is missing, it is not true that {obligation.purpose}"
        case "safety" | "stack":
            return obligation.kind, f"safety failure, cannot show that {obligation.purpose}"
        case "coverage":
            for side in ("left", "right"):
                last = obligation.refs[side][-1]  # type: ignore[index]
                if last.startswith("!"):
                    return "unsupported", f"unsupported behaviour may be reached: {in_words(last)}"
            return "coverage", f"incomplete coverage, cannot show that {obligation.purpose}"
    return obligation.kind, f"cannot show that {obligation.purpose}"


class _Clock:
    """Adds up the wall-clock time of each phase."""

    def __init__(self, totals: dict[str, float]):
        self.totals = totals
        self.running: list[tuple[str, float]] = []

    def __call__(self, phase: str) -> _Clock:
        self.running.append((phase, time.perf_counter()))
        return self

    def __enter__(self) -> None:
        pass

    def __exit__(self, *_: object) -> None:
        phase, started = self.running.pop()
        self.totals[phase] = self.totals.get(phase, 0.0) + time.perf_counter() - started


__all__ = [
    "AGREES", "DIFFERENT", "DISAGREES", "EQUIVALENT", "SKIPPED", "START", "UNDECIDED", "Attempt", "Checked", "Counterexample", "Fact", "Node",
    "Outcome", "Settings", "attempt_proof", "check", "explain", "judge", "verify",
]  # fmt: skip
