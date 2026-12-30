"""The whole run: from two functions and a contract to a verdict.

1. Check that the contract means something and that no successor is missing.
2. Run both functions on concrete inputs. A visible difference ends it here.
3. Propose alignments from the traces, best first. For each, learn invariants,
   keep the ones that prove themselves, and check every obligation afresh.
4. When that fails, look for an input that reaches the failure from function
   entry. It may show a real difference, or be a run that the traces lacked. In
   that case start again from 3 with one more trace.

Only two things lead to a definite verdict. One is a complete set of answered
obligations, which the blind runs then do not contradict. The other is an input on which
both functions return and leave different results, if engines that do not share the lifter
confirm that.

A fault that stops only one function is neither. It is kept as a finding of its own, and
the search goes on, because another input may still show two different results.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence

from .aliasing import settle
from .confirm import Replayer, conflict, doubt
from .contract import HISTORICAL, Fact, Problem
from .graph import START, Graph, Node, explore, graph_checks, structural_problems
from .learn import Vocabulary, candidate_facts, states_at_nodes
from .machine import ASTRAY, FAULTED, RETURNED, UNFINISHED, UNSAFE, UNSUPPORTED, in_words
from .outcome import DIFFERENT, EQUIVALENT, UNDECIDED, Attempt, Checked, Counterexample, Outcome, Settings
from .refine import find_ranks, minimise, refine
from .rules import EQUIVALENCE, Obligation, Rules, claim_of
from .search import Candidate, candidates, rejection, short_runs
from .solver import SAT, UNSAT, in_parallel
from .traces import (
    BLIND,
    FOUND,
    HELD_OUT,
    TRAINING,
    Contrast,
    Mismatch,
    Pair,
    Sample,
    TestPlan,
    compare,
    contrast,
    observe,
    plan_samples,
    rounder,
    smaller,
    stopped,
)
from .witness import allowed_samples, entry_samples

#: Longest pair of runs, in rows, that is worth adding to the training set.
LONGEST_LESSON = 500
#: With fewer runs of one kind than this, the solver looks for more inputs that the contract allows.
ENOUGH = 8
#: Blocks that a planned run gets at first.
SOON = 500
#: After so many planned runs that did not come to an end with more blocks either, the others do not get more.
HOPELESS = 4
#: How many different endings to run again before giving up on confirming one.
REPLAYS = 8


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
        outcome.preliminary = check(list(rules.first()), settings)
    if failed := [c for c in outcome.preliminary if not c.holds]:
        outcome.kind, outcome.reason = explain(failed, None)
        return outcome

    planned = plan_samples(problem, settings.plan)
    with clock("concrete runs"):
        outcome.pairs = [pair for split in (TRAINING, HELD_OUT) for pair in _planned_runs(outcome, planned, split)]
    note(f"ran {len(outcome.pairs)} tests on both functions")
    if not outcome.pairs:
        outcome.kind, outcome.reason = "tests", "the contract allows none of the planned test inputs"
        return outcome
    if judge(outcome, outcome.pairs, replay):
        return outcome

    # From here on, every run has returned, except for those that a fault has stopped. They teach nothing about the results.
    returned = [p for p in outcome.pairs if not stopped(problem, p)]
    if not returned:
        outcome.kind, outcome.reason = _on_the_fault(outcome.contrast) if outcome.contrast else ("tests", "a fault stops both functions in every test")
        return outcome
    training = [p for p in returned if p.sample.split == TRAINING]
    held_out = [p for p in returned if p.sample.split == HELD_OUT]
    attempts: list[Attempt] = []
    solved: list[Pair] = []  # runs on inputs that the solver found
    for number in range(settings.rounds):
        attempts, asked = [], set()
        outcome.candidates = []
        news: list[Pair] = []
        proposals = candidates(problem, training, held_out, settings.limits, settings.given)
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
            # The graph that lists all runs comes last, and there is only one. It has an attempt of its own.
            if len(attempts) >= settings.limits.candidates + candidate.uncut:
                candidate.outcome = "not tried: the limit on proof attempts was reached"
                continue
            note(f"trying {candidate.text}")
            attempt = attempt_proof(problem, candidate, training, settings, clock)
            attempts.append(attempt)
            if attempt.proved:
                candidate.outcome = "proved"
                outcome.attempt = attempt
                outcome.verdict, outcome.kind = EQUIVALENT, "proof"
                outcome.reason = _what_holds(attempt) + (", with the help of the predicate in the case file" if settings.given and not candidate.uncut else "")
                with clock("blind runs"):
                    blind = _planned_runs(outcome, planned, BLIND)
                    outcome.pairs += blind
                    if against := _contradiction(outcome, attempt.graph, blind):
                        outcome.verdict, outcome.kind = UNDECIDED, "contradiction"
                        outcome.reason = f"the proof went through, but {against}, so something here is wrong"
                return outcome
            candidate.outcome = f"not proved: {explain(attempt.failures, attempt)[1]}"
            with clock("counterexample search"):
                fresh = _runs(problem, _inputs_from(attempt, problem, settings, asked, f"found-{number}-{len(attempts)}"), settings)
            outcome.pairs += fresh
            # An input from the solver can be too long to run. Then the next alignment may still do.
            if judge(outcome, fresh, replay, but_not=UNFINISHED):
                outcome.attempt = attempt
                return outcome
            if outcome.contrast and _only_faults_differ(attempt):
                outcome.attempt = attempt
                others = _needed(attempt) - len(attempt.failures)
                outcome.kind, outcome.reason = _on_the_fault(outcome.contrast, f"All {others} other questions of the proof hold")
                return outcome
            fresh = [p for p in fresh if not stopped(problem, p)]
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
    with clock("blind runs"):  # they can still show a difference, which needs no graph
        blind = _planned_runs(outcome, planned, BLIND)
    outcome.pairs += blind
    if _differ(outcome, blind, replay):
        return outcome
    if outcome.contrast:
        outcome.kind, outcome.reason = _on_the_fault(outcome.contrast)
    elif best is None:
        outcome.kind, outcome.reason = _no_alignment(problem, outcome.candidates)
    else:
        outcome.kind, outcome.reason = explain(best.failures, best)
        if example := next((p for p in outcome.pairs if p.sample.split == FOUND), None):
            outcome.reason += f" (for example {_inputs(example.sample.inputs)})"
    return outcome


def _runs(problem: Problem, samples: Iterable[Sample], settings: Settings) -> list[Pair]:
    """Run both functions on some samples, leaving out those that the contract does not allow."""
    return [p for s in samples if (p := observe(problem, s, settings.plan.limit)) is not None]


def _in_time(problem: Problem, sample: Sample, plan: TestPlan, helped: Collection[str], patient: bool) -> Pair | None:
    """Run both functions on a sample. If that takes too long, it gives way to the first one with smaller numbers that does not.

    Most runs of more than a few hundred blocks never end, so everything gets a short time at first.
    """
    first, soon = None, min(SOON, plan.limit)
    for limit in dict.fromkeys((soon, plan.limit if patient else soon)):
        if (first := observe(problem, sample, limit)) is None or first.finished:
            return first
        for other in smaller(problem, plan, sample, helped):
            if (pair := observe(problem, other, limit)) is not None and pair.finished:
                return pair
    return first


def _planned_runs(outcome: Outcome, planned: Sequence[Sample], split: str) -> list[Pair]:
    """Run the planned samples of one kind.

    One that a fault stops stays, but gets company from a similar one without a fault. If the contract allows only a
    few of the samples, or if most are stopped or go on for ever, the solver finds some better ones. Then a run without
    an end is left out, unless one of the functions has come to its end.
    """
    problem, settings = outcome.problem, outcome.settings
    runs: list[Pair] = []
    helped: set[str] = set()
    endless: list[Pair] = []

    def ran(sample: Sample) -> Pair | None:
        pair = _in_time(problem, sample, settings.plan, helped, patient=len(endless) < HOPELESS)
        if pair is not None and {pair.left.status, pair.right.status} == {UNFINISHED}:
            endless.append(pair)
        elif pair is not None and pair.sample is not sample:
            # What made this run shorter will probably do the same for the next one.
            helped.clear()
            helped.update(name for name, value in pair.sample.inputs.items() if value != sample.inputs[name])
        return pair

    samples = [s for s in planned if s.split == split]
    for sample in samples:
        if (pair := ran(sample)) is None:
            continue
        runs.append(pair)
        if stopped(problem, pair):
            others = (p for s in rounder(problem, settings.plan, pair.sample) if (p := ran(s)) is not None)
            runs += [other] if (other := next((p for p in others if not stopped(problem, p)), None)) else []
    useful = sum(p.finished and not stopped(problem, p) for p in runs)
    if useful < min(ENOUGH, len(samples)) and (useful < len(runs) or problem.contract.assume or problem.contract.left_out):
        short = short_runs(problem, needed=not all(p.finished for p in runs))
        asked = allowed_samples(problem, short, split, settings.plan.samples, settings.solver, settings.budget, settings.jobs)
        runs += [pair for sample in asked if (pair := ran(sample)) is not None]
    if not (ended := [p for p in runs if {p.left.status, p.right.status} != {UNFINISHED}]):
        return runs
    outcome.endless += [p.sample.id for p in runs if {p.left.status, p.right.status} == {UNFINISHED}]
    return ended


def _contradiction(outcome: Outcome, graph: Graph, blind: Sequence[Pair]) -> str:
    """Something that a complete proof rules out and that a run shows all the same."""
    problem = outcome.problem
    if outcome.contrast:
        return f"in the run {outcome.contrast.pair.sample.id} {outcome.contrast.mismatch}"
    for pair in blind:
        if mismatch := compare(problem, pair):
            return f"{mismatch.what} differs in the blind run {pair.sample.id}"
        if uneven := contrast(problem, pair):
            return f"in the blind run {pair.sample.id} {uneven}"
        if stopped(problem, pair):
            continue
        if pair.finished and ({pair.left.status, pair.right.status} != {RETURNED} or _undescribed(graph, [pair])):
            return f"the graph does not describe the blind run {pair.sample.id}"
    return ""


def attempt_proof(problem: Problem, candidate: Candidate, training: Sequence[Pair], settings: Settings, clock: _Clock) -> Attempt:
    """Learn invariants for one graph and check the complete set of obligations."""
    graph = candidate.graph
    assert graph is not None
    checks = graph_checks(graph, problem.parties[0].function, problem.parties[1].function)
    labels = (problem.parties[0].label, problem.parties[1].label)
    with clock("learning"):
        vocabulary = Vocabulary(problem, training)
        states = states_at_nodes(graph, candidate.explored, labels)
        guesses = {node: candidate_facts(problem, vocabulary, graph, node, here) for node, here in states.items()}
    with clock("refinement"):
        refined = refine(problem, graph, guesses, settings.solver, settings.quick, settings.jobs)
        minimise(problem, graph, refined, settings.solver, settings.quick, settings.jobs)
    with clock("ranking"):
        ranks, _ = find_ranks(problem, graph, refined.invariants, vocabulary, candidate.explored, settings.solver, settings.quick)
    with clock("proof"):
        checked = check(list(Rules(problem, graph, refined.invariants).all(ranks)), settings)
    return Attempt(graph, ranks, checks, checked, problem.contract.profile, candidate, refined)


def _what_holds(attempt: Attempt) -> str:
    """The reason for a verdict of EQUIVALENT."""
    if all(c.holds for c in attempt.checked):
        return f"all {len(attempt.checked)} obligations hold"
    needed = _needed(attempt)
    others = len(attempt.checked) - needed
    failed = sum(not c.holds for c in attempt.checked)
    return f"all {needed} obligations of the equivalence claim hold, but not {failed} of the {others} for other claims"


def _needed(attempt: Attempt) -> int:
    """How many of the obligations belong to the equivalence claim."""
    return sum(claim_of(c.obligation.kind, attempt.profile) == EQUIVALENCE for c in attempt.checked)


def _no_alignment(problem: Problem, proposed: Sequence[Candidate]) -> tuple[str, str]:
    """Why nothing that the search proposed was worth a proof attempt."""
    functions = [party.function for party in problem.parties]
    void = (reason for c in proposed if c.graph is not None for reason in structural_problems(c.graph, *functions))
    if reason := next(void, None):
        return "progress", f"no alignment describes the test runs and lets both functions advance, for example {reason}"
    return "alignment", "no alignment describes the test runs"


def _undescribed(graph: Graph, pairs: Sequence[Pair]) -> list[Pair]:
    return [p for p in pairs if rejection(graph, [(p, explore(graph, *p.paths))])]


def _best(attempts: Sequence[Attempt]) -> Attempt | None:
    return min(attempts, key=lambda a: (len(a.structure), len(a.failures)), default=None)


# ------------------------------------------------------------ concrete results


def judge(outcome: Outcome, pairs: Sequence[Pair], replay: Replayer | None, but_not: str = "") -> bool:
    """Draw a conclusion from concrete runs, if they allow one. ``but_not`` is an ending that does not count."""
    problem = outcome.problem
    if _differ(outcome, pairs, replay):
        return True
    endings = {
        UNSAFE: ("safety", "safety failure"),
        FAULTED: ("safety", "safety failure"),
        ASTRAY: ("return", "a wrong return"),
        UNSUPPORTED: ("unsupported", "unsupported behaviour"),
        UNFINISHED: ("budget", "a run did not finish"),
    }
    # Under a historical contract, a fault is one of the ways in which a function can end.
    passing = {but_not, FAULTED} if problem.contract.profile == HISTORICAL else {but_not}
    for status, (kind, words) in endings.items():
        for pair in pairs if status not in passing else ():
            for party, trace in zip(problem.parties, (pair.left, pair.right), strict=True):
                if trace.status == status:
                    outcome.verdict, outcome.kind = UNDECIDED, kind
                    outcome.reason = f"{words} in {party.function.symbol} {_inputs(pair.sample.inputs)}: {trace.detail}"
                    return True
    return False


def _differ(outcome: Outcome, pairs: Sequence[Pair], replay: Replayer | None) -> bool:
    """Whether some run shows two different results. That decides the matter if engines of their own confirm it.

    On the way, the first run that a fault ends on one side only is kept as well, if there is one. It decides nothing.
    Every other run that was tried and is still in doubt stays on record next to these two.
    """
    if outcome.contrast is None or outcome.contrast.doubt:
        tried = [*([outcome.contrast] if outcome.contrast else []), *_examples(outcome, pairs, replay, contrast)]
        outcome.contrast = _first(tried)
        outcome.unconfirmed += [e for e in tried if e is not outcome.contrast]
    examples = _examples(outcome, pairs, replay, compare)
    if (example := _first(examples)) is None:
        return False
    outcome.counterexample = example
    outcome.unconfirmed += [e for e in examples if e is not example]
    outcome.verdict, outcome.kind = DIFFERENT, "counterexample"
    outcome.reason = f"{_inputs(example.pair.sample.inputs)}, {example.mismatch}"
    if example.doubt:
        outcome.verdict, outcome.kind = UNDECIDED, "replay" if conflict(example.replays) else "unconfirmed"
        outcome.reason = f"{outcome.reason} when lifted, but {example.doubt}"
    return True


def _first(examples: Sequence[Counterexample]) -> Counterexample | None:
    """The first one that other engines confirm. Without one, the first of all."""
    return next((e for e in examples if not e.doubt), examples[0] if examples else None)


def _examples(
    outcome: Outcome, pairs: Sequence[Pair], replay: Replayer | None, look: Callable[[Problem, Pair], Mismatch | Contrast | None]
) -> list[Counterexample]:
    """Runs that show something, up to the first one that other engines confirm.

    An input that is in doubt is not tried a second time, because a try that goes well would not explain the first one.
    """
    problem, found = outcome.problem, list[Counterexample]()
    before = [_state(e.pair.sample) for e in (outcome.contrast, *outcome.unconfirmed) if e is not None]
    for pair in pairs:
        if len(found) == REPLAYS or (found and not found[-1].doubt):
            break
        if (shows := look(problem, pair)) and _state(pair.sample) not in before:
            replays = replay(problem, pair.sample) if replay else []
            found.append(Counterexample(pair, shows, replays, doubt(problem, pair.sample, shows, replays)))
    return found


def _state(sample: Sample) -> tuple:
    """Everything that both runs start from, whatever the sample is called."""
    return tuple(getattr(sample, part) for part in ("seed", "inputs", "contents", "registers", "cells", "background", "stacks"))


def _on_the_fault(example: Counterexample, besides: str = "") -> tuple[str, str]:
    """Why a run that a fault ends on one side only leaves the verdict open."""
    said = f"{_inputs(example.pair.sample.inputs)}, {example.mismatch}"
    if example.doubt:
        return "replay" if conflict(example.replays) else "fault", f"{said} when lifted, but {example.doubt}"
    return "fault", f"{said}. That rules out a proof, but there are no two results that could differ{f'. {besides}' if besides else ''}"


def _only_faults_differ(attempt: Attempt) -> bool:
    """Whether a proof lacks nothing but the questions about faults. Then the results agree wherever both functions return."""
    return not attempt.structure and all(c.obligation.kind == "fault" for c in attempt.failures)


def _inputs(values: Mapping[str, int]) -> str:
    said = ", ".join(f"{name} = {value if value < 1 << 16 else hex(value)}" for name, value in values.items())
    return f"with {said}" if said else "in one run"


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

_IMPORTANCE = ("entry", "exits", "fault", "trap", "safety", "stack", "coverage", "frame", "preservation", "output")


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
        case "fault" | "safety" | "stack":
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
    "DIFFERENT", "EQUIVALENT", "START", "UNDECIDED", "Attempt", "Checked", "Counterexample", "Fact", "Node",
    "Outcome", "Settings", "attempt_proof", "check", "explain", "judge", "verify",
]  # fmt: skip
