"""Loops inside loops, and loops one after the other (N05 in the acceptance contract).

The functions are in fixtures/src/nests.c. Any loop may run zero times, inner counters start again in every
round of the outer loop, and of two loops in a row the first may count up and the second one down.
"""

import functools
import re
from dataclasses import replace
from types import SimpleNamespace

import pytest
import toy
from building import ARM, ONCE, X86, case, relift, words

from invexalign.alignment import loops
from invexalign.alignment.learn import NUMBER, Value, _order, _single, facts_about_ends
from invexalign.alignment.verify import check
from invexalign.model.graph import END, START, Graph, explore
from invexalign.proof import bundle
from invexalign.proof.outcome import DIFFERENT, EQUIVALENT
from invexalign.proof.recheck import recheck
from invexalign.proof.replay import rerun
from invexalign.proof.rules import TERMINATION, Rank, Rules, claim_of, loops_without_rank
from invexalign.run import run
from invexalign.smt.solver import SAT, find_bitwuzla
from invexalign.smt.terms import var, zext

BOTH = {"x86-64": (X86, X86), "AArch64": (ARM, ARM), "x86-64 and AArch64": (X86, ARM)}
#: For each group of functions: the inputs, where the array of words is, and the test values beyond the default ones.
GROUPS = {
    "again": ({"Items": 64, "N": 32, "M": 32}, [words("items", "Items", "M")], {"values": {"N": [0, 1, 2, 3]}}),
    "fill": ({"Items": 64, "N": 32, "First": 32}, [words("items", "Items", "N")], None),
    "turn": ({"Sum": 32, "N": 32, "M": 32}, [], {"values": {"N": [0, 1, 2, 3, 5]}}),
}
PROVED = {
    "nested loops": ("again_by_index", "again_by_pointer"),
    "two loops in a row": ("fill_and_sum_by_index", "fill_and_sum_by_pointer"),
    "an inner loop on one side only": ("turn_by_steps", "turn_at_once"),
}
DIFFER = {
    "the inner counter does not start again": ("again_by_index", "again_but_once"),
    "wrong only if the inner loop never runs": ("again_by_index", "again_but_empty"),
    "the second loop leaves out an item": ("fill_and_sum_by_index", "fill_and_sum_too_little"),
    "the inner loop stops too early": ("turn_by_steps", "turn_too_little"),
}


def pair(names, on):
    left, right = names
    inputs, regions, tests = GROUPS[left.partition("_")[0]]
    search = ONCE if names in DIFFER.values() else None
    return case((on[0], "nests.so", left), (on[1], "nests.so", right), inputs, regions, tests=tests, search=search, returns=32)


@functools.cache
def outcome(names, isa):
    return run(pair(names, BOTH[isa]), find_bitwuzla(), jobs=3)


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    """The evidence of one of the proofs or differences in this file."""

    @functools.cache
    def write(name, isa="x86-64 and AArch64"):
        names = {**PROVED, **DIFFER}[name]
        folder = tmp_path_factory.mktemp("saved") / "evidence"
        bundle.write(outcome(names, isa), pair(names, BOTH[isa]), folder)
        return folder

    return write


@pytest.mark.parametrize("isa", BOTH)
@pytest.mark.parametrize("name", PROVED)
def test_loops_are_proved_without_a_hint(name, isa):
    found = outcome(PROVED[name], isa)
    assert found.verdict == EQUIVALENT, found.reason
    assert not found.attempt.open("termination") and len(found.attempt.ranks) == (1 if "one side" in name else 2)
    runs = [p for p in found.pairs if p.sample.split != "training"]
    assert runs, "nothing was held back from the search"


@pytest.mark.parametrize("isa", BOTH)
@pytest.mark.parametrize("name", DIFFER)
def test_a_wrong_loop_is_found_out(name, isa):
    found = outcome(DIFFER[name], isa)
    assert found.verdict == DIFFERENT, found.reason
    inputs = {name: value for name, value in found.counterexample.pair.ghosts.items() if name in ("N", "M")}
    if "never runs" in name:
        assert inputs["M"] == 0 and inputs["N"] > 0
    elif "start again" in name:
        assert inputs["M"] > 0 and inputs["N"] > 1


def test_each_loop_has_a_rule_of_its_own():
    """With no items at all, only the outer loop runs. What matches the steps of the inner loop then says nothing."""
    attempt = outcome(PROVED["nested loops"], "x86-64").attempt
    assert attempt.candidate.text.startswith("loop 1: ") and "; loop 2: " in attempt.candidate.text
    outer, inner = attempt.ranks
    assert {text for text, _ in outer.terms.values()} != {text for text, _ in inner.terms.values()}
    empty = [p for p in outcome(PROVED["nested loops"], "x86-64").pairs if p.ghosts["M"] == 0 and p.ghosts["N"] > 1]
    assert empty, "no test runs the outer loop alone"


def test_an_inner_loop_without_a_partner_becomes_part_of_the_paths():
    attempt = outcome(PROVED["an inner loop on one side only"], "x86-64").attempt
    assert attempt.candidate.outer
    around = [edge for edge in attempt.graph.edges if edge.source == edge.target]
    rounds = sorted(edge.steps[0] for edge in around)
    assert len(around) == 4 and len(set(rounds)) == 4, "one way round for each number of bits from 0 to 3"


def unproved(name, graph=None, ranks=None):
    """The obligations that fail, by name, if a finished proof gets another graph or other ranks."""
    found = outcome(PROVED[name], "x86-64 and AArch64")
    attempt = found.attempt
    rules = Rules(found.problem, graph or attempt.graph, attempt.refined.invariants)
    checked = check(list(rules.all(attempt.ranks if ranks is None else ranks)), found.settings)
    return {c.obligation.id: c for c in checked if not c.holds}


def nested():
    """The graph for the nested loops, with its nodes in the outer and in the inner loop."""
    graph = outcome(PROVED["nested loops"], "x86-64 and AArch64").attempt.graph
    outer, inner = (node for node in graph.nodes if node not in (START, END))
    rounds = [edge for edge in graph.edges if edge.source == edge.target == inner]
    assert rounds == [min(rounds)] and rounds[0].steps == (1, 1)
    return graph, outer, inner


def test_without_the_way_out_of_the_inner_loop_there_is_no_proof():
    graph, _, inner = nested()
    ways_out = [edge for edge in graph.edges if edge.source == inner and edge.target != inner]
    assert ways_out
    for gone in ways_out:
        smaller = Graph(tuple(edge for edge in graph.edges if edge != gone))
        wrong = unproved("nested loops", smaller, [])
        name = smaller.node_name(inner)
        assert wrong and all(c.obligation.kind == "coverage" and c.answer.status == SAT for c in wrong.values()), wrong.keys()
        assert {c.obligation.node for c in wrong.values()} == {inner}, name


def test_without_the_round_that_skips_the_inner_loop_there_is_no_proof():
    graph, outer, _ = nested()
    around = [edge for edge in graph.edges if edge.source == edge.target == outer]
    assert around, "with no items, the outer loop goes round by itself"
    wrong = unproved("nested loops", Graph(tuple(edge for edge in graph.edges if edge not in around)), [])
    assert wrong and {(c.obligation.kind, c.answer.status) for c in wrong.values()} == {("coverage", SAT)}


def test_a_measure_that_starts_again_is_none_for_the_outer_loop():
    """What the inner loop has left goes up again in the next round. Equal results are still proved, but not that the loops end."""
    graph, outer, inner = nested()
    attempt = outcome(PROVED["nested loops"], "x86-64 and AArch64").attempt
    first, second = attempt.ranks
    assert unproved("nested loops") == {} and set(first.terms) == {outer, inner} and set(second.terms) == {inner}
    left = second.terms[inner]
    false = Rank({outer: left, inner: left}, first.falls, first.steady)
    wrong = unproved("nested loops", ranks=[false, second])
    assert wrong and {c.obligation.kind for c in wrong.values()} == {"rank"}
    assert {claim_of(c.obligation.kind, "strict") for c in wrong.values()} == {TERMINATION}
    assert not loops_without_rank(graph, [first, second])
    assert loops_without_rank(graph, [second]) and loops_without_rank(graph, [first])


@pytest.mark.parametrize("name", PROVED)
def test_the_evidence_survives_a_full_recheck(saved, name, bitwuzla):
    report = recheck(saved(name), bitwuzla, jobs=3, lifter=relift)
    assert report.problems == [] and report.verdict == EQUIVALENT and report.regenerated


def forged(folder, graph=None, ranks=None):
    """Evidence for a proof with another graph or other ranks. It says that every obligation holds, and is sealed like any other."""
    names, isa = PROVED["nested loops"], "x86-64 and AArch64"
    found = outcome(names, isa)
    attempt = found.attempt
    graph, ranks = graph or attempt.graph, attempt.ranks if ranks is None else ranks
    ranks = [Rank(r.terms, {e: n for e, n in r.falls.items() if e in graph.edges}, tuple(e for e in r.steady if e in graph.edges)) for r in ranks]
    checked = check(list(Rules(found.problem, graph, attempt.refined.invariants).all(ranks)), found.settings)
    lies = [replace(c, answer=replace(c.answer, status=c.obligation.expect)) for c in checked]
    runs = [(p, explore(graph, *p.paths)) for p, _ in attempt.candidate.explored]
    false = replace(attempt, candidate=replace(attempt.candidate, graph=graph, explored=runs), graph=graph, ranks=ranks, checked=lies)
    bundle.write(replace(found, attempt=false), pair(names, BOTH[isa]), folder)
    return folder


def test_forged_evidence_without_the_way_out_is_refused(tmp_path, bitwuzla):
    graph, _, inner = nested()
    kept = [edge for edge in graph.edges if not (edge.source == inner and edge.target != inner)]
    report = recheck(forged(tmp_path / "evidence", graph=Graph(tuple(kept))), bitwuzla, jobs=3, lifter=relift)
    assert any(re.fullmatch(r"coverage-n\d-\d is sat, but the bundle says unsat", problem) for problem in report.problems), report.problems


def test_forged_evidence_with_a_false_measure_is_refused(tmp_path, bitwuzla):
    _, outer, inner = nested()
    first, second = outcome(PROVED["nested loops"], "x86-64 and AArch64").attempt.ranks
    false = Rank({outer: second.terms[inner], inner: second.terms[inner]}, first.falls, first.steady)
    report = recheck(forged(tmp_path / "evidence", ranks=[false, second]), bitwuzla, jobs=3, lifter=relift)
    assert any(re.fullmatch(r"rank0-e\d+-\w+ is sat, but the bundle says unsat", problem) for problem in report.problems), report.problems


@pytest.mark.parametrize("name", DIFFER)
def test_a_saved_difference_can_be_run_again(saved, name):
    report = rerun(bundle.read(saved(name)), ("lifted", "unicorn"))
    assert report.problems == [] and not report.doubt


# ---------------------------------------------------------- the loops of a function


def test_the_loops_of_a_function_and_how_deep_they_are():
    problem = outcome(PROVED["nested loops"], "x86-64").problem
    party = problem.parties[0]
    outer, inner = loops.loops(party)
    assert outer.around is None and inner.around == 0 and inner.locations < outer.locations
    assert loops.nesting(party) == {at: 1 + (at in inner.locations) for at in outer.locations}
    first, second = loops.loops(outcome(PROVED["two loops in a row"], "x86-64").problem.parties[0])
    assert first.around is second.around is None and not first.locations & second.locations
    assert min(int(at, 16) for at in first.locations) < min(int(at, 16) for at in second.locations)


def test_loops_go_together_if_they_lie_in_each_other_in_the_same_way():
    nested_pair = outcome(PROVED["nested loops"], "x86-64").problem.parties
    in_a_row = outcome(PROVED["two loops in a row"], "x86-64").problem.parties
    uneven = outcome(PROVED["an inner loop on one side only"], "x86-64").problem.parties
    assert [around for _, _, around in loops.loop_by_loop(*nested_pair)] == [None, 0]
    assert [around for _, _, around in loops.loop_by_loop(*in_a_row)] == [None, None]
    assert not list(loops.loop_by_loop(nested_pair[0], in_a_row[0])) and not list(loops.loop_by_loop(*uneven))
    # A single loop goes with each of several in a row, but not with a loop that has another one inside.
    single = next(party for party in uneven if len(loops.loops(party)) == 1)
    first, second = loops.loops(in_a_row[0])
    alone = loops.loops(single)[0].locations
    assert list(loops.loop_by_loop(single, in_a_row[0])) == [(alone, first.locations, None), (alone, second.locations, None)]
    assert list(loops.loop_by_loop(in_a_row[0], single)) == [(first.locations, alone, None), (second.locations, alone, None)]
    for party in (*nested_pair, *in_a_row, *uneven):
        parts = [loops._alone(loops.loops(party), n) for n in range(len(loops.loops(party)))]
        assert sum(map(len, parts)) == len(frozenset().union(*parts)) == len(loops.loop_locations(party))


# ------------------------------------------------------------- facts about them


def bounds(*seen):
    """The upper limits that the tool proposes for a register, given what it held in some tests."""
    facts = _single([Value("L.x", var("L.x", 64))], [NUMBER], [(value,) for value in seen], [0])
    return [f.text for f in facts if "<=" in f.text]


def test_a_small_number_of_rounds_has_an_exact_limit():
    """An inner loop that runs ``n % 4`` times ends after three rounds, and no power of two says so."""
    assert bounds(0, 3, 1) == ["L.x <= 3", "L.x <= 4"]
    assert bounds(0, 4, 1) == ["L.x <= 4"]
    assert bounds(0, 0) == ["L.x <= 1"]
    assert bounds(5, 100) == ["L.x <= 128"]


@pytest.mark.parametrize(("beyond", "expected"), [(0, ["L.x <= the end of buffer", "L.y <= 4*N"]), (1, [])])
def test_an_index_in_bytes_stays_within_the_region(beyond, expected):
    states = [{"B": 0x1000, "N": n, "L.x": 0x1000 + 4 * i, "L.y": 4 * i} for n in (0, 3) for i in range(n + 1 + beyond)]
    assert ends(states) == expected


def test_a_loop_that_takes_several_items_per_round_starts_with_some_left():
    states = [{"B": 0x1000, "N": n, "L.x": 0x1000 + 4 * i, "L.y": 4 * i} for n in range(5, 12) for i in range(0, n - 4, 4)]
    assert "the end of buffer - L.x >= 16" in ends(states)
    assert "4*N - L.y >= 16" in ends(states)
    values = [Value("N", zext(var("N", 32), 64)), Value("L.i", var("L.i", 64))]
    facts = _order(values, [NUMBER] * 2, [(n, i) for n in range(5, 12) for i in range(0, n - 4, 4)], [(0, 1), (1, 0)])
    assert [f.text for f in facts] == ["L.i < N", "N - L.i >= 4"]


def ends(states):
    """What the tool proposes about the end of the buffer for an address and a number of bytes."""
    problem = toy.problem()
    stacks = {party.stack0.param: 0x9000 for party in problem.parties}
    values = [Value(f"L.{name}", var(f"L.{name}", 64)) for name in "xy"]
    vocabulary = SimpleNamespace(inputs=[], at=lambda node: (values, []))
    return [f.text for f in facts_about_ends(problem, vocabulary, None, [state | stacks for state in states])]
