"""The limits of the search grow from step to step, and it says what they kept out."""

import pytest
import toy

from invexalign.alignment import search
from invexalign.alignment import verify as verifier
from invexalign.alignment.verify import EXHAUSTED, FEW, LATE, verify
from invexalign.model.case import Limits
from invexalign.model.graph import END, START
from invexalign.model.traces import FOUND, TestPlan
from invexalign.proof.outcome import ANSWERS, EDGES, EQUIVALENT, GRAPHS, GROWTH, PATHS, PREDICATES, ROUNDS, UNDECIDED, Settings
from invexalign.smt.smtlib import script
from invexalign.smt.solver import UNKNOWN, Answer, Budget
from invexalign.smt.terms import bv, ule

EVEN_ONLY = TestPlan(training=(0, 2, 4, 8), held_out=(6, 12))
AT_MOST_FOUR = (("few words", ule(toy.N_, bv(4, 32))),)


def decide(bitwuzla, problem=None, **settings):
    return verify(problem or toy.problem(), Settings(bitwuzla, **settings), toy.confirm)


# -------------------------------------------------------------- larger limits


def test_every_limit_grows_and_the_first_step_has_the_old_ones(bitwuzla):
    settings = Settings(bitwuzla)
    first, second, third = (settings.step(n) for n in range(3))
    assert first == settings
    assert (first.limits.candidates, first.limits.predicates, first.limits.edges, first.limits.path) == (8, 200, 60, 400)
    for name in Limits.__dataclass_fields__:
        assert getattr(second.limits, name) == GROWTH * getattr(first.limits, name)
        assert getattr(third.limits, name) == GROWTH**2 * getattr(first.limits, name)
    assert second.limits.edges >= 254  # the largest graph in the paper
    assert (second.quick.timeout_ms, second.budget.timeout_ms) == (GROWTH * first.quick.timeout_ms, GROWTH * first.budget.timeout_ms)
    assert (second.budget.memory_mb, second.jobs, second.plan) == (first.budget.memory_mb, first.jobs, first.plan)


@pytest.mark.parametrize(("limits", "what"), [(Limits(edges=3), EDGES), (Limits(path=1), PATHS)], ids=["edges", "path"])
def test_a_graph_that_was_too_large_gets_its_turn_in_the_next_step(bitwuzla, limits, what):
    """The right graph has four edges, and one of them has a path with two blocks."""
    outcome = decide(bitwuzla, limits=limits)
    assert outcome.verdict == EQUIVALENT and len(outcome.attempt.graph.edges) == 4
    first, second = outcome.steps
    assert first.left_out[what] > 0 and first.tried <= 1
    assert first.ended.startswith("the limits kept out ") and what in first.ended
    assert second.ended == "the verdict is EQUIVALENT"
    assert decide(bitwuzla, limits=limits, steps=1).verdict == UNDECIDED


@pytest.fixture
def one_graph(monkeypatch):
    """Lets the proof of a graph with four edges fail, although it is right. The next one that is right has five.

    Equal memory alone would suggest the first graph, whatever the ranking of the predicates, so nobody proposes that here.
    """

    def attempt(problem, candidate, *others):
        found = real(problem, candidate, *others)
        if len(found.graph.edges) == 4:
            found.checks["this test"] = ["it fails"]
        return found

    real = verifier.attempt_proof
    monkeypatch.setattr(verifier, "attempt_proof", attempt)
    monkeypatch.setattr(search, "_loops_store", lambda party: False)


@pytest.mark.usefixtures("one_graph")
def test_a_predicate_beyond_the_limit_gets_its_turn_in_the_next_step(bitwuzla):
    outcome = decide(bitwuzla, limits=Limits(candidates=50, predicates=6))
    assert outcome.verdict == EQUIVALENT and len(outcome.attempt.graph.edges) == 5
    first, second = outcome.steps
    assert +first.left_out == {PREDICATES: first.left_out[PREDICATES]}
    # The first step ends with the list of its runs. The solver finds others, but they are nothing new for the graph. So nothing starts again.
    assert (first.rounds, first.tried) == (1, 2) and any(p.sample.split == FOUND for p in outcome.pairs)
    assert (second.tried, second.known) == (1, 1)


@pytest.mark.usefixtures("one_graph")
def test_a_graph_beyond_the_limit_gets_its_turn_in_the_next_step(bitwuzla):
    """The first step tries one graph, and leaves out the next one and the list of the runs.

    The second one does not try the first graph again, because there was an answer to everything.
    """
    outcome = decide(bitwuzla, limits=Limits(candidates=1))
    assert outcome.verdict == EQUIVALENT and len(outcome.attempt.graph.edges) == 5
    first, second = outcome.steps
    assert (first.tried, first.left_out[GRAPHS]) == (1, 2) and "2 graph or more" in first.ended
    assert (second.tried, second.known) == (1, 1)


@pytest.mark.parametrize("learn", [True, False], ids=["learning", "not learning"])
@pytest.mark.parametrize("most", [1, 2, 3])
def test_no_step_makes_more_attempts_than_its_limit(bitwuzla, monkeypatch, most, learn):
    """Every proof fails here. After the first graph comes the list of all five runs, and the list of the runs in the tests comes last. Both count."""
    limits_of_the_attempts = []

    def attempt(problem, candidate, settings, *others):
        limits_of_the_attempts.append(settings.limits.candidates)
        found = real(problem, candidate, settings, *others)
        found.checks["this test"] = ["it fails"]
        return found

    real = verifier.attempt_proof
    monkeypatch.setattr(verifier, "attempt_proof", attempt)
    plan = TestPlan(training=(0, 2), held_out=())
    outcome = decide(bitwuzla, problem=toy.problem(assume=AT_MOST_FOUR), plan=plan, limits=Limits(candidates=most), learn_from_failures=learn)
    assert outcome.verdict == UNDECIDED
    for step in outcome.steps:
        limit = step.settings.limits.candidates
        assert step.tried == limits_of_the_attempts.count(limit) <= limit
    first, _ = outcome.steps
    assert first.tried == (most if learn else min(most, 2))
    assert (first.left_out[GRAPHS] > 0) == (first.tried == most and (learn or most == 1))


def test_a_list_of_runs_that_the_limit_keeps_out_says_so(bitwuzla):
    plan = TestPlan(training=(0, 2), held_out=())
    outcome = decide(bitwuzla, problem=toy.problem(assume=AT_MOST_FOUR), plan=plan, limits=Limits(candidates=1), learn_from_failures=False, steps=1)
    assert outcome.verdict == UNDECIDED
    assert [c.outcome for c in outcome.candidates if c.usable and c.uncut] == ["not tried: the limit of 1 graphs was reached"]


def test_the_list_of_every_run_gets_its_turn_in_the_next_step(bitwuzla):
    """The first step has room for one graph only. The list of all five runs waits, and then it is the first one to be tried."""
    plan = TestPlan(training=(0, 2), held_out=())
    outcome = decide(bitwuzla, problem=toy.problem(assume=AT_MOST_FOUR), plan=plan, limits=Limits(candidates=1), learn_from_failures=False)
    assert outcome.verdict == EQUIVALENT and outcome.attempt.candidate.uncut and len(outcome.attempt.graph.edges) == 5
    assert [step.tried for step in outcome.steps] == [1, 1]


class Slow:
    """Takes its time for long questions: whoever does not wait long enough gets no answer."""

    def __init__(self, solver, needs_ms):
        self.solver, self.needs = solver, needs_ms

    def __getattr__(self, name):
        return getattr(self.solver, name)

    def check(self, assertions, budget, want=()):
        return self.run_text(script(assertions, want=want), budget)

    def run_text(self, text, budget):
        if len(text) > 3500 and budget.timeout_ms < self.needs:
            return Answer(UNKNOWN, budget.timeout_ms / 1000, "time limit")
        return self.solver.run_text(text, budget)


def test_a_graph_whose_proof_lacked_time_is_tried_again_with_more(bitwuzla):
    outcome = decide(Slow(bitwuzla, 80_000), limits=Limits(candidates=1))
    assert outcome.verdict == EQUIVALENT
    first, second = outcome.steps
    assert first.left_out[ANSWERS] >= 1 and "graphs with unanswered questions" in first.ended
    assert (second.tried, second.known) == (1, 0)
    # The proof was allowed the larger budget, and the evidence has to say so.
    assert outcome.attempt.budget == Budget(300_000)


def test_what_was_learned_in_the_last_round_of_a_step_counts_in_the_next(bitwuzla):
    outcome = decide(bitwuzla, plan=EVEN_ONLY, limits=Limits(rounds=1))
    assert outcome.verdict == EQUIVALENT
    first, _ = outcome.steps
    assert (first.rounds, first.left_out[ROUNDS]) == (1, 1)
    assert any(p.sample.split == FOUND and p.sample.inputs["N"] % 2 for p, _ in outcome.attempt.candidate.explored)


# -------------------------------------------------------------------- the end


def test_the_search_stops_when_there_is_nothing_left_to_try(bitwuzla):
    outcome = decide(bitwuzla, plan=EVEN_ONLY, learn_from_failures=False, limits=Limits(predicates=10_000), steps=5)
    assert outcome.verdict == UNDECIDED
    (only,) = outcome.steps
    assert only.ended == EXHAUSTED and not +only.left_out


def test_no_attempt_begins_when_the_time_is_over(bitwuzla):
    outcome = decide(bitwuzla, seconds=0)
    assert (outcome.verdict, outcome.kind, outcome.reason) == (UNDECIDED, "timeout", "the time was over before any graph was tried")
    (only,) = outcome.steps
    assert (only.tried, only.ended) == (0, LATE)
    assert [c.outcome for c in outcome.candidates if c.usable] == [f"not tried: {LATE}"]


# ------------------------------------------------------- the list of all runs


def test_if_there_are_only_a_few_runs_the_solver_completes_their_list(bitwuzla):
    """The tests only have zero words and two. The first graph fails. The list of all five runs comes next, before any other graph."""
    plan = TestPlan(training=(0, 2), held_out=())
    outcome = decide(bitwuzla, problem=toy.problem(assume=AT_MOST_FOUR), plan=plan)
    assert outcome.verdict == EQUIVALENT and outcome.attempt.candidate.uncut
    (only,) = outcome.steps
    assert only.tried == 2
    graph = outcome.attempt.graph
    assert {(e.source, e.target) for e in graph.edges} == {(START, END)} and len(graph.edges) == 5
    found = [p.sample.inputs["N"] for p in outcome.pairs if p.sample.split == FOUND]
    assert sorted(found) == [1, 3, 4]


@pytest.mark.usefixtures("one_graph")
def test_if_there_is_no_end_of_runs_nobody_waits_for_their_list(bitwuzla):
    """A length can be anything here, so after some more runs the search goes on with the next graph."""
    outcome = decide(bitwuzla)
    assert outcome.verdict == EQUIVALENT and len(outcome.attempt.graph.edges) == 5
    (only,) = outcome.steps
    assert only.tried == 2 and not any(c.usable and c.uncut for c in outcome.candidates)
    assert sum(p.sample.split == FOUND for p in outcome.pairs) <= FEW + 1
