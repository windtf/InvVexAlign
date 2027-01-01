"""Use the library without a case file or a binary."""

import toy

from invexalign.alignment.learn import Vocabulary, candidate_facts, states_at_nodes
from invexalign.alignment.refine import houdini
from invexalign.alignment.search import candidates
from invexalign.model.case import Limits
from invexalign.model.contract import WITNESS, Fact
from invexalign.model.graph import make_graph
from invexalign.model.machine import RETURNED
from invexalign.model.traces import HELD_OUT, TRAINING, TestPlan, observe, plan_samples
from invexalign.proof.rules import Rules
from invexalign.smt.smtlib import Assertion
from invexalign.smt.solver import Budget
from invexalign.smt.terms import eq, substitute, var, variables


def on_y(term):
    names = {name: var(f"{name}@y", value.sort) for name, value in variables(term).items() if value is not WITNESS}
    return substitute(term, names)


def both(assertions):
    return [*assertions, *(Assertion(on_y(a.term), a.note) for a in assertions)]


class FourRuns:
    """Both pairs follow the same edge. A fact about both inputs belongs to the pair of runs only once."""

    def __init__(self, problem, graph, invariants, equal_inputs):
        self.rules = Rules(problem, graph, {node: () for node in invariants})
        self.invariants = invariants
        inputs = [var(item.name, item.bits) for item in problem.contract.inputs]
        self.assumptions = [Assertion(eq(x, on_y(x))) for x in inputs] if equal_inputs else []

    def known(self, node):
        live = [Assertion(f.term, f.text) for f in self.invariants.get(node, ())]
        return [*both(self.rules.known(node)), *self.assumptions, *live]

    def along(self, edge):
        return both(self.rules.along(edge))

    def after(self, edge):
        changes = self.rules.after(edge)
        return {**changes, **{f"{name}@y": on_y(term) for name, term in changes.items()}}


HEAD = toy.LOOP.source
COUNTER = var("R.r", 64)
SAME_COUNTER = Fact("linear", eq(COUNTER, on_y(COUNTER)), "R.r = R.r@y")


def compare_counters(solver, *, equal_inputs):
    problem = toy.problem()
    graph = make_graph([toy.ODD, toy.EVEN, toy.LOOP, toy.DONE])

    def under(invariants):
        return FourRuns(problem, graph, invariants, equal_inputs)

    return houdini(graph, {HEAD: [SAME_COUNTER]}, under, solver, Budget(), jobs=2)


def test_equal_inputs_keep_the_counters_equal(bitwuzla):
    result = compare_counters(bitwuzla, equal_inputs=True)
    assert result.invariants[HEAD] == (SAME_COUNTER,)


def test_independent_inputs_can_give_different_counters(bitwuzla):
    result = compare_counters(bitwuzla, equal_inputs=False)
    assert not result.invariants[HEAD]
    [dropped] = result.dropped
    assert dropped.fact == SAME_COUNTER and not dropped.unanswered


def test_learn_and_refine_without_a_case_file(bitwuzla):
    problem = toy.problem()
    plan = TestPlan(blind=())
    pairs = []
    for sample in plan_samples(problem, plan):
        pair = observe(problem, sample, plan.limit)
        if pair is not None and pair.left.status == pair.right.status == RETURNED:
            pairs.append(pair)
    training = [p for p in pairs if p.sample.split == TRAINING]
    held_out = [p for p in pairs if p.sample.split == HELD_OUT]
    assert training and held_out
    best = next(c for c in candidates(problem, training, held_out, Limits(), heap=False) if c.usable)
    graph = best.graph
    states = states_at_nodes(graph, best.explored, ("L", "R"))
    vocabulary = Vocabulary(problem, pairs, data=False)
    guesses = {node: candidate_facts(problem, vocabulary, graph, node, rows) for node, rows in states.items()}
    result = houdini(graph, guesses, lambda live: Rules(problem, graph, live), bitwuzla, Budget(), jobs=2)
    assert "R.r = N - L.i" in {fact.text for fact in result.invariants[HEAD]}
