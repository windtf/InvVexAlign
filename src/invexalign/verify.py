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
from .confirm import SKIPPED, Replayer, conflict, doubt
from .contract import HISTORICAL, Fact, Problem
from .graph import START, Edge, Graph, Node, explore, graph_checks, structural_problems
from .journal import JournalError
from .learn import Vocabulary, candidate_facts, facts_about_ends, states_at_nodes
from .machine import ASTRAY, FAULTED, RETURNED, UNFINISHED, UNSAFE, UNSUPPORTED, in_words
from .outcome import ANSWERS, DIFFERENT, EQUIVALENT, GRAPHS, ROUNDS, UNDECIDED, Attempt, Checked, Counterexample, Outcome, Settings, Step
from .refine import find_ranks, minimise, refine
from .rules import EQUIVALENCE, Obligation, Rules, claim_of
from .search import Candidate, candidates, every_run_seen, rejection, short_runs
from .solver import SAT, UNSAT, Budget, in_parallel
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
    complete,
    contrast,
    observe,
    plan_samples,
    rounder,
    same_start,
    smaller,
    stopped,
)
from .witness import alike, allowed_samples, entry_samples, unlisted

#: Looks for a difference of one kind in a pair of runs.
Look = Callable[[Problem, Pair], Mismatch | Contrast | None]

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
#: How many runs that the tests have missed the solver may add to a list of all runs. If there are more, there may be no end of them.
FEW = 16
#: How a step of the search can end, besides with a verdict or at its limits, and what it says of a graph whose turn has not come.
EXHAUSTED, LATE = "every graph that the runs suggest was tried", "the time was over"
UNTRIED = "not tried"


def check(obligations: Sequence[Obligation], settings: Settings) -> list[Checked]:
    """Ask every obligation in a fresh solver process. Some turn into two questions."""
    asked = in_parallel(settings.jobs, lambda o: settle(o, settings.solver, settings.budget, proof=True), obligations)
    checked = [Checked(s.obligation, s.text, s.answer, layout=s.layout) for parts in asked for s in parts]
    if (second := settings.second) is not None:
        for c, answer in zip(checked, in_parallel(settings.jobs, lambda c: second.run_text(c.text, settings.budget, proof=True), checked), strict=True):
            c.second = answer
    return checked


def ask_again(checked: Sequence[Checked], settings: Settings, budget: Budget | None = None) -> None:
    """Get an answer of its own to every question that an earlier run has answered.

    The earlier answers were good enough to look for a proof. But they come from a file that anybody could have changed. So
    no verdict and no evidence rests on one of them. If the solver says the opposite now, nothing in that file is worth anything.
    """
    for solver, place in ((settings.solver, "answer"), (settings.second, "second")):
        old = [c for c in checked if (answer := getattr(c, place)) is not None and answer.run]
        fresh = in_parallel(settings.jobs, lambda c, ask=solver: ask.ask_again(c.text, budget or settings.budget), old)
        for c, answer in zip(old, fresh, strict=True):
            before = getattr(c, place)
            if {before.status, answer.status} == {SAT, UNSAT}:
                raise JournalError(
                    f"the journal has {before.status} as the answer to {c.obligation.id}, from the run {before.run}, and now {solver.name} says "
                    f"{answer.status}. So no answer in the journal can be trusted. Start again without it"
                )
            setattr(c, place, answer)


def verify(problem: Problem, settings: Settings, replay: Replayer | None = None, note: Callable[[str], None] = lambda _: None) -> Outcome:
    started = time.perf_counter()
    outcome = Outcome(UNDECIDED, "nothing was tried", "none", problem, settings)
    clock = _Clock(outcome.seconds)
    with clock("contract"):
        rules = Rules(problem, Graph(()), {})
        outcome.preliminary = check(list(rules.first()), settings)
        ask_again(outcome.preliminary, settings)
    if failed := [c for c in outcome.preliminary if not c.holds]:
        outcome.kind, outcome.reason = explain(failed, None)
        return outcome

    planned = plan_samples(problem, settings.plan)
    with clock("concrete runs"):
        for split in (TRAINING, HELD_OUT):
            outcome.pairs += _planned_runs(outcome, planned, split)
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
    search = _Search(outcome, returned, planned, replay, note, clock, started)
    for number in range(settings.steps):
        if search.step(settings.step(number)):
            search.own_answers()
            return outcome
        if search.late or not +outcome.steps[-1].left_out:
            break
    best = outcome.attempt = search.best
    search.own_answers()
    with clock("blind runs"):  # they can still show a difference, which needs no graph
        blind = _planned_runs(outcome, planned, BLIND)
    outcome.pairs += blind
    if _differ(outcome, blind, replay):
        return outcome
    if outcome.contrast:
        outcome.kind, outcome.reason = _on_the_fault(outcome.contrast)
    elif best is None and search.late:
        outcome.kind, outcome.reason = "timeout", "the time was over before any graph was tried"
    elif best is None:
        outcome.kind, outcome.reason = _no_alignment(problem, outcome.candidates)
    else:
        outcome.kind, outcome.reason = explain(best.failures, best)
        if example := next((p for p in outcome.pairs if p.sample.split == FOUND), None):
            outcome.reason += f" (for example {_inputs(example.sample.inputs)})"
    return outcome


class _Search:
    """Looks for a graph with a proof, in steps with larger and larger limits.

    The runs suggest graphs, and each gets a proof attempt. If one fails, the solver looks for an input that leads there.
    That can show a difference, which ends everything. Or it is a run that the tests had missed. Then the step starts
    again and learns from it.
    """

    def __init__(
        self, outcome: Outcome, runs: Sequence[Pair], planned: Sequence[Sample], replay: Replayer | None, note: Callable[[str], None], clock: _Clock,
        started: float,
    ):  # fmt: skip
        self.outcome, self.problem, self.planned = outcome, outcome.problem, planned
        self.replay, self.note, self.clock, self.started = replay, note, clock, started
        self.training = [p for p in runs if p.sample.split == TRAINING]
        self.held_out = [p for p in runs if p.sample.split == HELD_OUT]
        #: Runs on inputs that the solver found, and those among them from which the next round has to learn.
        self.solved: list[Pair] = []
        self.news: list[Pair] = []
        self.failures = 0
        self.best: Attempt | None = None
        #: What these training runs have led to so far: predicates and graphs, and for each graph that was tried the last step and whether time was short.
        self.memory: dict = {}
        #: The list of every run, if the limit of an earlier step or round has kept it from its attempt.
        self.postponed: Candidate | None = None
        self.tried: dict[tuple[Edge, ...], tuple[Step, bool]] = {}

    @property
    def late(self) -> bool:
        limit = self.outcome.settings.seconds
        return limit is not None and time.perf_counter() - self.started > limit

    def step(self, settings: Settings) -> bool:
        """One step of the search. Returns whether there is a verdict."""
        step = Step(settings)
        if self.outcome.steps:
            self.note(f"nothing was proved, and the limits kept out {_listed(self.outcome.steps[-1].left_out)}, so they grow")
        self.outcome.steps.append(step)
        started = time.perf_counter()
        found = self._round(step)
        while self.news and not found and not self.late:
            if step.rounds == settings.limits.rounds:
                step.left_out[ROUNDS] += 1
                break
            self._learn()
            found = self._round(step)
        step.seconds = time.perf_counter() - started
        if found:
            step.ended = f"the verdict is {self.outcome.verdict}"
        elif self.late:
            step.ended = LATE
        else:
            step.ended = f"the limits kept out {_listed(step.left_out)}" if +step.left_out else EXHAUSTED
        return found

    def own_answers(self) -> None:
        """Whatever the evidence says about the last attempt, this run has to have heard from the solver."""
        if (attempt := self.outcome.attempt) is not None:
            with self.clock("proof"):
                ask_again(attempt.checked, self.outcome.settings, attempt.budget)

    def _learn(self) -> None:
        self.note(f"learning from {len(self.news)} inputs that the traces had missed")
        self.training = [*self.training, *self.news]
        self.news, self.best, self.memory, self.tried = [], None, {}, {}

    def _round(self, step: Step) -> bool:
        """Try the graphs that the training runs suggest, until there is a verdict or something new to learn. Returns whether there is a verdict."""
        if self.news:  # from the last round of the step before
            self._learn()
        outcome, settings, limits = self.outcome, step.settings, step.settings.limits
        step.rounds += 1
        step.left_out.clear()
        outcome.candidates = []
        asked: set[tuple] = set()
        turns = 0
        if (postponed := self.postponed) is not None:
            outcome.candidates.append(postponed)
            step.proposed += 1
            if not self._kept_out(step, postponed):
                self.postponed = None
                attempt = self._attempt(step, postponed)
                if attempt.proved or self._settled_by(attempt, settings, asked):
                    return True
                if self.news:
                    return False
        proposals = candidates(self.problem, self.training, self.held_out, limits, settings.given, step.left_out, self.memory)
        while True:
            with self.clock("alignment"):
                candidate = next(proposals, None)
            if candidate is None:
                break
            outcome.candidates.append(candidate)
            step.proposed += 1
            if self._turned_down(step, candidate):
                continue
            if self._kept_out(step, candidate):
                break
            turns += 1
            if self._known(step, candidate):
                continue
            failed = [self._attempt(step, candidate)]
            if failed[0].proved:
                return True
            # If there are only a few runs in all, the list of them needs nothing else to be found.
            if turns == 1 and settings.given is None:
                every, more = self._every_run(step)
                if judge(outcome, more, self.replay, but_not=UNFINISHED):
                    outcome.attempt = failed[0]
                    return True
                if every and not self._known(step, every):
                    if self._kept_out(step, every):
                        self.postponed = every
                    else:
                        failed.insert(0, self._attempt(step, every))
                        if failed[0].proved:
                            return True
            if any(self._settled_by(attempt, settings, asked) for attempt in failed):
                return True
            if self.news:
                return False
        # The list of the runs in the tests comes last. Its proof will hardly succeed, but the failure may show another run.
        if settings.given is None and not self.late:
            listed = every_run_seen(self.problem, self.training, limits)
            outcome.candidates.append(listed)
            step.proposed += 1
            if not self._turned_down(step, listed) and not self._known(step, listed) and not self._kept_out(step, listed):
                attempt = self._attempt(step, listed)
                return attempt.proved or self._settled_by(attempt, settings, asked)
        return False

    def _turned_down(self, step: Step, candidate: Candidate) -> bool:
        """Whether a graph is not worth an attempt, for a reason that is there to see."""
        if candidate.usable:
            assert candidate.graph is not None
            # A graph that misses one of these runs cannot be proved. The search starts again and learns from the run.
            if missed := _undescribed(candidate.graph, self.solved):
                candidate.outcome = f"rejected: it does not describe {missed[0].sample.id}, an input that the solver found"
        if candidate.limited:
            step.left_out[candidate.limited] += 1
        step.rejected += not candidate.usable
        return not candidate.usable

    def _kept_out(self, step: Step, candidate: Candidate) -> bool:
        """Whether the time or the limit on graphs keeps a graph from an attempt. The limit is for a whole step, whatever suggested the graph."""
        limit = step.settings.limits.candidates
        if not self.late and step.tried < limit:
            return False
        candidate.outcome = f"{UNTRIED}: {LATE}" if self.late else f"{UNTRIED}: the limit of {limit} graphs was reached"
        step.left_out[GRAPHS] += 1
        return True

    def _known(self, step: Step, candidate: Candidate) -> bool:
        """Whether there is no use in trying a graph again. That is so in one step, and in a later one if nothing there lacked time."""
        assert candidate.graph is not None
        last, hurried = self.tried.get(candidate.graph.edges, (None, True))
        if last is not step and hurried:
            return False
        step.known += last is not step
        return True

    def _every_run(self, step: Step) -> tuple[Candidate | None, list[Pair]]:
        """The graph that lists every run that the contract allows, if there are only a few, and the runs that the tests had missed.

        The solver looks for inputs that lead both functions on paths that are not in the list yet.
        """
        settings, problem = step.settings, self.problem
        found: list[Pair] = []
        with self.clock("alignment"):
            while len(found) <= FEW:
                candidate = every_run_seen(problem, [*self.training, *found], settings.limits)
                if not candidate.usable:
                    break
                assert candidate.graph is not None
                status, sample = unlisted(problem, candidate.graph, settings.solver, settings.quick, f"missing-{self.failures}-{len(found)}")
                if status == UNSAT:
                    self.outcome.candidates.append(candidate)
                    self.outcome.pairs += found
                    step.proposed += 1
                    return candidate, found
                pair = observe(problem, sample, settings.plan.limit) if sample else None
                if pair is None or not pair.finished:
                    break
                found.append(pair)
                if stopped(problem, pair):  # it has no results, so it teaches nothing. It can still show that only one side has a fault
                    break
        self.outcome.pairs += found
        return None, found

    def _attempt(self, step: Step, candidate: Candidate) -> Attempt:
        """Try to prove one graph. If that works, the verdict is there."""
        outcome, settings = self.outcome, step.settings
        assert candidate.graph is not None
        self.note(f"trying {candidate.text}")
        step.tried += 1
        attempt = attempt_proof(self.problem, candidate, settings, self.clock)
        if attempt.proved:
            with self.clock("proof"):
                ask_again(attempt.checked, settings)
        self.tried[candidate.graph.edges] = step, attempt.hurried
        if attempt.proved:
            candidate.outcome = "proved"
            outcome.attempt = attempt
            outcome.verdict, outcome.kind = EQUIVALENT, "proof"
            outcome.reason = _what_holds(attempt) + (", with the help of the predicate in the case file" if settings.given and not candidate.uncut else "")
            with self.clock("blind runs"):
                blind = _planned_runs(outcome, self.planned, BLIND)
                outcome.pairs += blind
                if against := _contradiction(outcome, attempt.graph, blind):
                    outcome.verdict, outcome.kind = UNDECIDED, "contradiction"
                    outcome.reason = f"the proof went through, but {against}, so something here is wrong"
            return attempt
        candidate.outcome = f"not proved: {explain(attempt.failures, attempt)[1]}"
        if attempt.hurried:
            step.left_out[ANSWERS] += 1
        self.best = _best([self.best, attempt] if self.best else [attempt])
        return attempt

    def _settled_by(self, attempt: Attempt, settings: Settings, asked: set[tuple]) -> bool:
        """Look for inputs that lead to the failures of an attempt. Returns whether one of them shows a difference.

        If one leads to a run that the graph does not describe, there is something to learn from it.
        """
        outcome, problem = self.outcome, self.problem
        self.failures += 1
        with self.clock("counterexample search"):
            fresh = _runs(problem, _inputs_from(attempt, problem, settings, asked, f"found-{self.failures}"), settings)
        outcome.pairs += fresh
        # An input from the solver can be too long to run. Then the next alignment may still do.
        if judge(outcome, fresh, self.replay, but_not=UNFINISHED):
            outcome.attempt = attempt
            return True
        if outcome.contrast and _only_faults_differ(attempt):  # the reason speaks of all other questions
            ask_again(attempt.checked, settings)
        if outcome.contrast and _only_faults_differ(attempt):
            outcome.attempt = attempt
            others = _needed(attempt) - len(attempt.failures)
            outcome.kind, outcome.reason = _on_the_fault(outcome.contrast, f"All {others} other questions of the proof hold")
            return True
        short = [p for p in fresh if not stopped(problem, p) and len(p.left.snapshots) + len(p.right.snapshots) < LONGEST_LESSON]
        self.solved += short
        if settings.learn_from_failures:
            self.news += [p for p in short if any(_undescribed(graph, [p]) for graph in self._pupils(attempt))]
        return False

    def _pupils(self, attempt: Attempt) -> list[Graph]:
        """The graphs for which a new run counts as news after this attempt has failed.

        A list of runs lacks all others, and there may be no end of them. So if the tests have led to graphs that
        describe them and cut loops, a run is only news if one of these does not describe it.
        """
        graphs = [c.graph for c in self.outcome.candidates if c.graph is not None and c.fits and not c.uncut] if attempt.candidate.uncut else []
        return graphs or [attempt.graph]


def _listed(left_out: Mapping[str, int]) -> str:
    """What the limits have kept out, as in "3 graphs and 21 predicates"."""
    said = [f"{number} {what}" for what, number in left_out.items() if number]
    return " and ".join([", ".join(said[:-1]), said[-1]] if len(said) > 1 else said)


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

    No two tests start from the same state, whatever set they are in. If the search has met an input that was planned for
    the blind set, it is not blind any more.
    """
    problem, settings = outcome.problem, outcome.settings
    runs: list[Pair] = []
    helped: set[str] = set()
    endless: list[Pair] = []
    met = {complete(pair.sample) for pair in outcome.pairs}
    elsewhere = {complete(sample) for sample in planned if sample.split != split}

    def ran(sample: Sample) -> Pair | None:
        """Both runs from a state that no other test starts from, or from one like it that they get through in time."""
        pair = _in_time(problem, sample, settings.plan, helped, patient=len(endless) < HOPELESS)
        if pair is not None:
            if (state := complete(pair.sample)) in met or state in elsewhere:
                return None
            met.add(state)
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


def attempt_proof(problem: Problem, candidate: Candidate, settings: Settings, clock: _Clock) -> Attempt:
    """Learn invariants for one graph and check the complete set of obligations.

    The graph is made from the training runs alone, and has taken the held-out ones. Both teach something about its nodes.
    """
    graph = candidate.graph
    assert graph is not None
    with clock("learning"):
        vocabulary = Vocabulary(problem, [pair for pair, _ in candidate.explored])
        states = states_at_nodes(graph, candidate.explored, (problem.parties[0].label, problem.parties[1].label))
        guesses = {node: candidate_facts(problem, vocabulary, graph, node, here) for node, here in states.items()}
    first, survivors = _prove(problem, candidate, vocabulary, guesses, {}, settings, clock)
    if first.structure or all(c.holds for c in first.checked):
        return first
    with clock("learning"):
        ends = {node: facts_about_ends(problem, vocabulary, node, here) for node, here in states.items()}
    if not any(ends.values()):
        return first
    guesses = {node: [*facts, *(f for f in ends[node] if f not in facts)] for node, facts in guesses.items()}
    second, _ = _prove(problem, candidate, vocabulary, guesses, survivors, settings, clock)
    return min(first, second, key=lambda a: (len(a.failures), sum(not c.holds for c in a.checked)))


def _prove(
    problem: Problem, candidate: Candidate, vocabulary: Vocabulary, guesses: Mapping[Node, Sequence[Fact]], settled: Mapping[Node, Sequence[Fact]],
    settings: Settings, clock: _Clock,
) -> tuple[Attempt, dict[Node, tuple[Fact, ...]]]:  # fmt: skip
    """An attempt with some guesses, and those of them that prove themselves."""
    graph = candidate.graph
    assert graph is not None
    checks = graph_checks(graph, problem.parties[0].function, problem.parties[1].function)
    with clock("refinement"):
        refined = refine(problem, graph, guesses, settings.solver, settings.quick, settings.jobs, settled)
        survivors = dict(refined.invariants)
        minimise(problem, graph, refined, settings.solver, settings.quick, settings.jobs)
    with clock("ranking"):
        ranks, _ = find_ranks(problem, graph, refined.invariants, vocabulary, candidate.explored, settings.solver, settings.quick)
    with clock("proof"):
        checked = check(list(Rules(problem, graph, refined.invariants).all(ranks)), settings)
    return Attempt(graph, ranks, checks, checked, problem.contract.profile, candidate, refined, settings.budget), survivors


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
    """The attempt that came closest. A mere list of runs has little that can fail, and tells little if it does not work."""
    return min(attempts, key=lambda a: (a.candidate.uncut, len(a.structure), len(a.failures)), default=None)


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


def _examples(outcome: Outcome, pairs: Sequence[Pair], replay: Replayer | None, look: Look) -> list[Counterexample]:
    """Runs that show something, up to the first one that other engines confirm. If they can follow none, the solver looks for more."""
    found = _shown(outcome, pairs, replay, look)
    if replay and found and all(e.doubt and not conflict(e.replays) for e in found):
        found += _elsewhere(outcome, found, replay, look)
    return found


def _shown(outcome: Outcome, pairs: Sequence[Pair], replay: Replayer | None, look: Look) -> list[Counterexample]:
    """The runs among these that show something, up to the first one that other engines confirm.

    An input that is in doubt is not tried a second time, whatever it is called then. What has gone wrong on it once is not
    explained by a try that goes well. If the manual leaves something open in a run, no other engine may be able to follow
    it, so those runs come last.
    """
    problem, found = outcome.problem, list[Counterexample]()
    tried = [e.pair.sample for e in (outcome.contrast, *outcome.unconfirmed) if e is not None]
    for pair in sorted(pairs, key=lambda pair: bool(pair.left.guesses or pair.right.guesses)):
        if len(found) == REPLAYS or (found and not found[-1].doubt):
            break
        if (shows := look(problem, pair)) and not any(same_start(problem, pair.sample, before) for before in tried):
            replays = replay(problem, pair.sample) if replay else []
            found.append(Counterexample(pair, shows, replays, doubt(problem, pair.sample, shows, replays)))
            tried.append(pair.sample)
    return found


def _on_the_fault(example: Counterexample, besides: str = "") -> tuple[str, str]:
    """Why a run that a fault ends on one side only leaves the verdict open."""
    said = f"{_inputs(example.pair.sample.inputs)}, {example.mismatch}"
    if example.doubt:
        return "replay" if conflict(example.replays) else "fault", f"{said} when lifted, but {example.doubt}"
    return "fault", f"{said}. That rules out a proof, but there are no two results that could differ{f'. {besides}' if besides else ''}"


def _only_faults_differ(attempt: Attempt) -> bool:
    """Whether a proof lacks nothing but the questions about faults. Then the results agree wherever both functions return."""
    return not attempt.structure and all(c.obligation.kind == "fault" for c in attempt.failures)


def _elsewhere(outcome: Outcome, examples: Sequence[Counterexample], replay: Replayer, look: Look) -> list[Counterexample]:
    """The same finding in runs that the other engines can follow, if the solver finds some. The first one that they confirm is the last."""
    problem, settings, found = outcome.problem, outcome.settings, list[Counterexample]()
    skipped = [e.pair for e in reversed(examples) if any(r.result == SKIPPED for r in e.replays)]
    by_path = {pair.paths: pair for pair in skipped if {pair.left.status, pair.right.status} == {RETURNED}}
    for number, pair in enumerate(reversed(by_path.values())):
        if max(map(len, pair.paths)) > LONGEST_LESSON or not (sample := alike(problem, pair, settings.solver, settings.quick, f"elsewhere-{number}")):
            continue
        fresh = _runs(problem, [sample], settings)
        outcome.pairs += fresh
        found += _shown(outcome, fresh, replay, look)
        if found and (not found[-1].doubt or conflict(found[-1].replays)):
            break
    return found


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

_IMPORTANCE = ("entry", "exits", "fault", "trap", "safety", "stack", "code", "coverage", "frame", "preservation", "output")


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
        case "code":
            return "unsupported", f"unsupported behaviour may be reached, cannot show that {obligation.purpose}"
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
