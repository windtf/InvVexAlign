"""T06 to T10 on the paper's example: right verdicts, for the right reasons."""

import re

import pytest
import toy
from toy import DONE, EVEN, LOOP, ODD

import invexalign.verify as verify_module
from invexalign.contract import Fact
from invexalign.graph import END, START, make_graph
from invexalign.machine import EXIT, UNFINISHED, Block, Open
from invexalign.outcome import Limits
from invexalign.refine import Refined
from invexalign.rules import Rank, Rules, loops_without_rank, uncovered
from invexalign.solver import SAT, UNSAT, Budget
from invexalign.terms import FALSE, bv, bvand, bvor, eq, low, ne, ule, var, zext
from invexalign.traces import FOUND, TestPlan, observe
from invexalign.verify import DIFFERENT, EQUIVALENT, UNDECIDED, Outcome, Settings, judge, verify

EVEN_ONLY = TestPlan(training=(0, 2, 4, 8), held_out=(6, 12))
SHORT_ONLY = TestPlan(training=(0, 1, 2, 3, 4, 5), held_out=(6, 7))


@pytest.fixture(scope="module")
def proof(bitwuzla):
    return verify(toy.problem(), Settings(bitwuzla))


def decide(bitwuzla, right=None, problem=None, **settings):
    """The outcome with the limits of the first step alone. Many of these pairs have no proof, and test_steps.py is about the others."""
    return verify(problem or toy.problem(right=right), Settings(bitwuzla, **{"steps": 1, **settings}), toy.confirm)


# ------------------------------------------------------------------ T06, proof


def test_the_example_is_proved_without_any_hint(proof):
    assert (proof.verdict, proof.kind) == (EQUIVALENT, "proof")
    assert proof.attempt.terminates
    assert proof.attempt.candidate.text == "L.a + 4*L.i = R.p and public memory is equal"
    assert set(proof.attempt.graph.edges) == {ODD, EVEN, LOOP, DONE}


def test_it_learns_the_invariants_of_figure_6(proof):
    (facts,) = proof.attempt.refined.invariants.values()
    texts = {f.text for f in facts}
    # The first is the paper's "array + 4*i = array'", the second its "i + len' = len".
    assert texts == {"public memory is equal", "L.a + 4*L.i = R.p", "R.r = N - L.i", "L.i <= N", "R.r is even"}


def test_the_rank_falls_by_two_and_is_at_least_two_before(proof):
    (rank,) = proof.attempt.ranks
    assert rank.falls == {LOOP: 2} and not rank.steady
    purposes = {c.obligation.purpose for c in proof.attempt.checked if c.obligation.kind == "rank"}
    assert purposes == {"before e2, R.r is at least 2", "along e2, R.r falls"}


def test_every_kind_of_obligation_is_present_and_holds(proof):
    kinds = {c.obligation.kind for c in proof.attempt.checked}
    assert kinds == {"entry", "exits", "safety", "coverage", "preservation", "frame", "output", "rank"}
    assert all(c.holds for c in proof.attempt.checked)


def test_a_loop_tested_at_the_bottom_matches_one_tested_at_the_top(bitwuzla):
    """With one word, both come past their loop once, but never at matching moments."""
    outcome = verify(toy.problem(left=toy.words_tested_below()), Settings(bitwuzla))
    assert (outcome.verdict, outcome.attempt.terminates) == (EQUIVALENT, True), outcome.reason
    assert outcome.attempt.candidate.text == "L.a + 4*L.i = R.p and public memory is equal"


@pytest.mark.parametrize(("longest", "holds"), [(4, True), (5, False)])
def test_the_list_of_all_runs_is_tried_last_even_when_the_attempts_are_used_up(bitwuzla, longest, holds):
    """It proves the claim if there are no other runs than those with up to four words. Otherwise it proves nothing."""
    short = (("few words", ule(toy.N_, bv(longest, 32))),)
    plan = TestPlan(training=(0, 1, 2, 3, 4), held_out=())
    outcome = decide(bitwuzla, problem=toy.problem(assume=short), plan=plan, limits=Limits(candidates=0), learn_from_failures=False)
    [last] = [c for c in outcome.candidates if c.outcome == "proved" or c.outcome.startswith("not proved")]
    assert last.uncut and last.outcome == ("proved" if holds else f"not proved: {outcome.reason.partition(' (for example')[0]}")
    assert (outcome.verdict, outcome.kind) == ((EQUIVALENT, "proof") if holds else (UNDECIDED, "coverage"))
    skipped = [c for c in outcome.candidates[: outcome.candidates.index(last)] if not c.outcome.startswith("rejected")]
    assert skipped and {c.outcome for c in skipped} == {"not tried: the limit of 0 graphs was reached"}


def test_a_handful_of_runs_does_not_lead_to_wild_equations(bitwuzla):
    """Few points fit many equations. Those with huge factors are chance, and slow the solver down."""
    few = TestPlan(training=(4, 5), held_out=(6,), residues=(4,), patterns=("random",))
    outcome = decide(bitwuzla, plan=few)
    assert outcome.verdict == EQUIVALENT
    guessed = [d.fact.text for d in (*outcome.attempt.refined.dropped, *outcome.attempt.refined.implied)]
    assert guessed and not [text for text in guessed if re.search(r"\d{6,}\*", text)]


# ------------------------------------------------------------ T07, differences


@pytest.mark.parametrize(
    ("right", "count", "byte"),
    [(toy.pairs(value_mask=0xFFFFFFFF), 2, 4), (toy.pairs(skip_odd=True), 1, 0)],
    ids=["low half only", "odd element skipped"],
)
def test_a_wrong_function_is_refuted_by_a_run(bitwuzla, right, count, byte):
    outcome = decide(bitwuzla, right)
    assert (outcome.verdict, outcome.kind) == (DIFFERENT, "counterexample")
    example = outcome.counterexample
    assert example.pair.sample.inputs["N"] == count
    assert example.mismatch.address == example.pair.sample.inputs["B"] + byte
    assert example.mismatch.left != example.mismatch.right


def test_a_difference_that_no_test_hits_is_found_by_the_solver(bitwuzla):
    outcome = decide(bitwuzla, toy.magic())
    assert outcome.verdict == DIFFERENT
    sample = outcome.counterexample.pair.sample
    assert sample.split == FOUND
    assert (0x1BADB0021BADB002).to_bytes(8, "little") in sample.contents["buffer"]


# --------------------------------------------------------------- T08, coverage

HEAD = ("+1", "+2")


def invariants(problem, *without):
    i, r, p = var("L.i", 64), var("R.r", 64), var("R.p", 64)
    count = zext(toy.N_, 64)
    facts = {
        "memory": problem.heaps_equal(),
        "pointer": Fact("linear", eq(p, toy.add(toy.B_, toy.shl(i, bv(2, 64)))), "R.p = B + 4*L.i"),
        "count": Fact("linear", eq(toy.add(i, r), count), "L.i + R.r = N"),
        "bound": Fact("order", ule(i, count), "L.i <= N"),
        "even": Fact("congruence", eq(low(r, 1), bv(0, 1)), "R.r is even"),
    }
    return {HEAD: tuple(f for name, f in facts.items() if name not in without)}


def failing(bitwuzla, problem, graph, facts, ranks=()):
    checked = verify_module.check(list(Rules(problem, graph, facts).all(ranks)), Settings(bitwuzla))
    return {c.obligation.id: c.answer.status for c in checked if not c.holds}


RANK = Rank({HEAD: ("R.r", var("R.r", 64))}, {LOOP: 2})


def test_hand_written_invariants_prove_the_complete_graph(bitwuzla):
    problem = toy.problem()
    assert failing(bitwuzla, problem, make_graph([ODD, EVEN, LOOP, DONE]), invariants(problem), [RANK]) == {}


def test_without_the_odd_edge_coverage_fails(bitwuzla):
    problem = toy.problem()
    graph = make_graph([EVEN, LOOP, DONE])
    wrong = failing(bitwuzla, problem, graph, invariants(problem))
    assert wrong == {"coverage-start-0": SAT}
    assert uncovered(problem, graph, START)[0][1][-1] == "+1"  # the block for an odd count


def test_without_the_parity_fact_the_loop_does_not_close(bitwuzla):
    problem = toy.problem()
    wrong = failing(bitwuzla, problem, make_graph([ODD, EVEN, LOOP, DONE]), invariants(problem, "even"))
    assert {name.split("-")[0] for name in wrong} == {"safety", "coverage", "frame"}


def test_training_on_even_lengths_only_never_gives_a_proof(bitwuzla):
    outcome = decide(bitwuzla, plan=EVEN_ONLY, learn_from_failures=False)
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "coverage")
    assert "for example with" in outcome.reason
    example = next(p for p in outcome.pairs if p.sample.split == FOUND)
    assert example.sample.inputs["N"] % 2 == 1
    # One odd length is enough to see that no other graph from these runs can work either.
    tried = [c.outcome for c in outcome.candidates]
    assert sum(text.startswith("not proved") for text in tried) == 1
    odd = [p.sample.id for p in outcome.pairs if p.sample.split == FOUND and p.sample.inputs["N"] % 2 == 1]
    assert any(f"rejected: it does not describe {name}, an input that the solver found" in tried for name in odd)


def test_the_missed_input_repairs_the_graph(bitwuzla):
    outcome = decide(bitwuzla, plan=EVEN_ONLY)
    assert outcome.verdict == EQUIVALENT
    assert ODD in outcome.attempt.graph.edges


def returns(result):
    """Returns something made of a value that the manual leaves open, which is 0 in runs."""
    anything = Open("+0", var("open0", 64), bv(0, 64))
    return toy.function("f", Block("+0", events=(anything,), exits=toy.go(EXIT, after=1, pc=toy.RA, r=result)))


ANYTHING = var("open0", 64)


@pytest.mark.parametrize(
    ("left", "right", "verdict"),
    [
        ("no bit of it is left", bvand(bvor(ANYTHING, bv(3, 64)), bv(3, 64)), EQUIVALENT),
        ("some of it is left", bvand(ANYTHING, bv(4, 64)), UNDECIDED),
    ],
)
def test_a_result_that_the_manual_leaves_open_is_not_the_same_in_both(bitwuzla, left, right, verdict):
    """Even two copies of a function differ then. No run shows it, so there is no verdict."""
    function = returns(right)
    outcome = decide(bitwuzla, problem=toy.problem(function, function, returns=64))
    assert outcome.verdict == verdict, left


def test_termination_is_a_claim_of_its_own(bitwuzla):
    problem = toy.problem()
    graph = make_graph([ODD, EVEN, LOOP, DONE])
    assert loops_without_rank(graph, []) == [[LOOP]]
    assert loops_without_rank(graph, [RANK]) == []
    assert loops_without_rank(graph, [Rank(RANK.terms, {}, (LOOP,))]) == [[LOOP]]
    rising = Rank({HEAD: ("L.i", var("L.i", 64))}, {LOOP: None})
    assert failing(bitwuzla, problem, graph, invariants(problem), [rising]) == {"rank0-e2-falls": SAT}


# ----------------------------------------------------- T09, honest "don't know"


NINE = (("a long buffer", eq(toy.N_, bv(9, 32))),)
SHORT = (("at most eight words", ule(toy.N_, bv(8, 32))),)


@pytest.mark.parametrize(
    ("change", "kind", "words"),
    [
        ({"right": toy.lost_successor()}, "successor", "always takes an exit that is known"),
        ({"right": toy.past_the_end()}, "safety", "outside the public region"),
        ({"right": toy.calls_out(40000)}, "unsupported", "syscall at +0"),
        ({"right": toy.calls_out(4)}, "unsupported", "syscall at +0"),
        ({"right": toy.goes_astray(9), "plan": SHORT_ONLY}, "return", "and not back to its caller"),
        ({"right": toy.goes_astray(4)}, "return", "and not back to its caller"),
        ({"problem": toy.problem(assume=(("nothing is allowed", FALSE),))}, "contract", "some input satisfies the contract"),
        ({"problem": toy.problem(must_admit=NINE, assume=SHORT)}, "contract", "a long buffer"),
        ({"budget": Budget(timeout_ms=100)}, "timeout", "time limit of 100 ms"),
        ({"plan": TestPlan(limit=5)}, "budget", "a run did not finish"),
    ],
    ids=[
        "lost successor", "out of bounds", "rare system call", "tested system call", "rare wrong return", "tested wrong return",
        "empty contract", "narrow contract", "timeout", "run too long",
    ],
)  # fmt: skip
def test_the_reason_for_not_deciding_is_exact(bitwuzla, change, kind, words):
    outcome = decide(bitwuzla, **change)
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, kind)
    assert words in outcome.reason


@pytest.mark.parametrize(("wrong", "count"), [(toy.goes_astray, 9), (toy.calls_out, 40000)])
def test_an_input_that_the_solver_finds_has_ordinary_addresses(bitwuzla, wrong, count):
    """An emulator can then run it. That a buffer cannot be short, as in the second case, does not change this."""
    outcome = decide(bitwuzla, right=wrong(count), plan=SHORT_ONLY)
    [found] = [p for p in outcome.pairs if p.sample.split == FOUND]
    assert found.sample.inputs["N"] == count and f"N = {count}" in outcome.reason
    assert 0x10000 <= found.sample.inputs["B"] < 2**46
    for party in outcome.problem.parties:
        assert 2**46 <= found.ghosts[party.stack0.param] < 2**47
        assert 0x10000 <= found.ghosts[party.return_address.param] < 0x7F0000000000
        # What the function pushes must not overwrite the code that it returns to.
        frame = found.ghosts[party.stack0.param] - outcome.problem.contract.stack
        assert found.ghosts[party.return_address.param] <= frame - 4096


def test_an_input_that_the_solver_finds_is_never_too_large_to_run(bitwuzla):
    """Four billion lengths would do, but only one of them fits in memory."""
    outcome = decide(bitwuzla, right=toy.calls_out(40000, huge=1 << 28))
    [found] = [p for p in outcome.pairs if p.sample.split == FOUND]
    assert found.sample.inputs["N"] == 40000 and "N = 40000" in outcome.reason


def test_an_input_that_takes_too_long_does_not_end_the_search(proof):
    """A planned test that does not finish is a reason to stop. One from the solver only means that it has to look on."""
    sample = proof.pairs[-1].sample
    unfinished = observe(proof.problem, sample, limit=3)
    outcome = Outcome(UNDECIDED, "", "none", proof.problem, proof.settings)
    assert not judge(outcome, [unfinished], None, but_not=UNFINISHED) and outcome.kind == "none"
    assert judge(outcome, [unfinished], None) and outcome.kind == "budget"


# ------------------------------------------------ T10, false in a state no run reaches


def test_a_fact_that_breaks_only_in_unreachable_states_is_no_difference(bitwuzla, monkeypatch):
    """R.r is never 5 in a real run. A solver state with R.r = 7 breaks that."""
    problem = toy.problem()
    fact = Fact("range", ne(var("R.r", 64), bv(5, 64)), "R.r is not 5")
    facts = {HEAD: (*invariants(problem, "even")[HEAD], fact)}
    monkeypatch.setattr(verify_module, "refine", lambda *_: Refined(dict(facts)))
    monkeypatch.setattr(verify_module, "minimise", lambda *_: None)
    outcome = decide(bitwuzla)
    wrong = {c.obligation.id: c.answer.status for c in outcome.attempt.failures}
    assert SAT in wrong.values() and any(name.startswith("preservation") for name in wrong)
    assert outcome.verdict == UNDECIDED
    assert outcome.counterexample is None


def test_the_local_model_is_not_reported_even_when_all_facts_are_lost(bitwuzla, monkeypatch):
    monkeypatch.setattr(verify_module, "candidate_facts", lambda problem, *_: [problem.heaps_equal()])
    outcome = decide(bitwuzla)
    assert outcome.verdict == UNDECIDED and outcome.counterexample is None
    assert {c.answer.status for c in outcome.attempt.failures} <= {SAT}


def test_houdini_drops_what_cannot_be_kept(bitwuzla):
    from invexalign.refine import refine

    problem = toy.problem()
    graph = make_graph([ODD, EVEN, LOOP, DONE])
    lucky = Fact("range", ne(var("R.r", 64), bv(4, 64)), "R.r is not 4")
    given = {HEAD: (*invariants(problem)[HEAD], lucky)}
    result = refine(problem, graph, given, bitwuzla, Budget(), 4)
    assert result.invariants == invariants(problem)
    assert [d.fact.text for d in result.dropped] == ["R.r is not 4"]


# ----------------------------------------------------------------- the rules


def test_obligations_are_reproducible(bitwuzla, proof):
    again = verify(toy.problem(), Settings(bitwuzla))
    texts = [{c.obligation.id: c.text for c in run.attempt.checked} for run in (proof, again)]
    assert texts[0] == texts[1]


def test_a_second_solver_that_disagrees_blocks_the_verdict(bitwuzla, tmp_path):
    from invexalign.solver import Solver

    liar = tmp_path / "liar"
    liar.write_text("#!/bin/sh\necho sat\n")
    liar.chmod(0o755)
    outcome = decide(bitwuzla, second=Solver("liar", str(liar), "1"))
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "conflict")


def test_a_silent_second_solver_does_not_block(bitwuzla, tmp_path):
    from invexalign.solver import Solver

    mute = tmp_path / "mute"
    mute.write_text("#!/bin/sh\necho unknown\n")
    mute.chmod(0o755)
    assert decide(bitwuzla, second=Solver("mute", str(mute), "1")).verdict == EQUIVALENT


def test_both_entry_and_exit_are_nodes_of_every_graph(proof):
    assert proof.attempt.graph.nodes == (START, HEAD, END)
    assert UNSAT in {c.answer.status for c in proof.attempt.checked}
