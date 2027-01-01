"""A loop with 256 ways through it. The largest graph in the paper has 254 edges, and this one needs more."""

import dataclasses
from collections import Counter

import pytest
from building import X86, case, relift, verdict

from invexalign.alignment.verify import check
from invexalign.model.case import Limits
from invexalign.model.graph import END, START, explore, make_graph
from invexalign.model.traces import EVERY, observe
from invexalign.proof import bundle
from invexalign.proof.outcome import DIFFERENT, EDGES, EQUIVALENT
from invexalign.proof.recheck import recheck
from invexalign.proof.rules import Rules
from invexalign.smt.solver import SAT, UNSAT

INPUTS = {"B": 64, "N": 32}
BYTES = {"name": "bytes", "base": "B", "count": "N", "stride": 1, "align": 1, "access": "read-only"}
TESTS = {"training": [0, 1, 2, 256], "held_out": [3, 300], "blind": [1, 500], "residues": [0], "patterns": [EVERY], "limit": 10000}
PAPER = 254


def weighed(other):
    return case((X86, "ways.so", "weigh"), (X86, "ways.so", other), INPUTS, [BYTES], returns=32, tests=TESTS)


def equal():
    return weighed("weigh_the_rest")


@pytest.fixture(scope="module")
def proof():
    found = verdict(equal)
    assert found.verdict == EQUIVALENT, found.reason
    return found


def ways(graph):
    return [edge for edge in graph.edges if edge.source == edge.target]


def test_the_limits_grow_until_the_graph_fits(proof):
    """The usual limit is 60 edges. It keeps this graph out of the first step, and out of that one alone."""
    first, second = proof.steps
    assert first.settings.limits == Limits() and first.left_out[EDGES] and not first.tried
    assert second.settings.limits.edges == 5 * Limits().edges and second.tried
    assert len(proof.attempt.graph.edges) >= PAPER


def test_every_byte_takes_a_way_of_its_own(proof):
    graph, some = proof.attempt.graph, next(p.sample for p in proof.pairs if p.sample.inputs["N"] == 1)
    taken = set()
    for byte in range(256):
        pair = observe(proof.problem, dataclasses.replace(some, id=f"byte-{byte}", contents={"bytes": bytes([byte])}), 100)
        walk = explore(graph, *pair.paths)
        assert walk.accepted, byte
        taken |= {edge for edge, _, _ in walk.moves if edge.source == edge.target}
    assert taken == set(ways(graph)) and len(taken) == 256


def test_every_way_has_its_own_questions(proof):
    """All facts hold after it, and the loop has fewer rounds to go. Whatever else the two sides could do together is impossible."""
    graph, facts = proof.attempt.graph, proof.attempt.refined.invariants
    asked = Counter((c.obligation.refs.get("edge"), c.obligation.kind) for c in proof.attempt.checked)
    (node,) = facts
    for edge in ways(graph):
        name = graph.edge_name(edge)
        assert asked[name, "preservation"] == len(facts[node]) and asked[name, "rank"] == 2
    assert {c.answer.status for c in proof.attempt.checked} == {SAT, UNSAT}
    assert all(c.holds for c in proof.attempt.checked)


@pytest.mark.parametrize("number", [0, 100, 255])
def test_without_one_way_the_graph_is_not_complete(proof, number):
    graph, facts = proof.attempt.graph, proof.attempt.refined.invariants
    missing = ways(graph)[number]
    smaller = Rules(proof.problem, make_graph(e for e in graph.edges if e != missing), facts)
    known = {(tuple(o.refs["left"]), tuple(o.refs["right"])) for o in Rules(proof.problem, graph, facts).coverage(missing.source)}
    new = [o for o in smaller.coverage(missing.source) if (tuple(o.refs["left"]), tuple(o.refs["right"])) not in known]
    answers = check(new, proof.settings)
    assert SAT in {c.answer.status for c in answers}


def test_a_new_solver_run_confirms_every_way(proof, bitwuzla, tmp_path):
    made = equal()
    bundle.write(proof, made, tmp_path / "bundle")
    report = recheck(tmp_path / "bundle", bitwuzla, case=made, jobs=3, lifter=relift)
    assert report.accepted and report.verdict == EQUIVALENT, report
    assert report.discharged == report.queries == len(proof.attempt.checked)


def test_one_wrong_way_of_256_is_found():
    found = weighed("weigh_one_wrong")
    outcome = verdict(lambda: found)
    assert outcome.verdict == DIFFERENT, outcome.reason
    assert 0xB6 in outcome.counterexample.pair.sample.contents["bytes"]


def test_the_ends_of_the_graph_are_simple(proof):
    """A run over no byte at all and the start of any other one share an edge, and so do all last rounds."""
    graph = proof.attempt.graph
    assert Counter((e.source == START, e.target == END) for e in graph.edges) == {(True, False): 1, (False, False): 256, (False, True): 1}
