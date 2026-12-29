"""Section 4.2, item 4: the paths that a proof is about can be taken, and all other code can never run.

A proof has a graph, and the solver shows that its edges cover every run that the contract allows. So code on no edge
can never run. The test runs of a comparison say the same in another way. They enter all code but this.
"""

import functools
import json

import contracts
import pytest
import transfer
from building import ROOT

from invexalign.machine import ENTRY, EXIT
from invexalign.terms import evaluate
from invexalign.traces import BLIND, HELD_OUT, TRAINING, observe, plan_samples

LEDGERS = sorted((ROOT / "parity" / "attempts" / "candidate").glob("*.json"))
MANIFEST = json.loads((ROOT / "parity" / "manifest.json").read_text())["cases"]


@functools.cache
def proofs():
    """For each comparison, what the newest proof on record leaves out."""
    return {row["comparison"]: row for path in LEDGERS for row in json.loads(path.read_text())["attempts"] if "never entered" in row}


@functools.cache
def runs(name):
    case, problem = transfer.prepared(ROOT / "parity" / "cases" / f"{name}.toml")
    pairs = [observe(problem, sample, case.tests.limit) for sample in plan_samples(problem, case.tests)]
    return problem, [pair for pair in pairs if pair is not None]


@pytest.mark.parametrize("name", contracts.names())
def test_the_code_that_no_test_enters_is_the_code_that_the_proof_rules_out(name):
    problem, pairs = runs(name)
    never = proofs()[name]["never entered"]
    for side, party in zip(("left", "right"), problem.parties, strict=True):
        entered = {snapshot.location for pair in pairs for snapshot in getattr(pair, side).snapshots}
        assert entered >= {ENTRY, EXIT} and party.function.blocks.keys() - entered == set(never[side])
    assert not never["left"]  # only optimized code has something to spare


@pytest.mark.parametrize("name", [name for name in contracts.names() if MANIFEST[name]["right"]["on several numbers at once"]])
def test_all_vector_code_runs_and_so_does_a_loop(name):
    """Every instruction with a vector register is on a path of some test, and one block with such an instruction comes round again."""
    problem, pairs = runs(name)
    blocks = problem.parties[1].function.blocks
    vectors = {at for at, block in blocks.items() if any("xmm" in text for _, text in block.instructions)}
    assert vectors and not vectors & set(proofs()[name]["never entered"]["right"])
    assert any([s.location for s in pair.right.snapshots].count(at) > 1 for pair in pairs for at in vectors)


@pytest.mark.parametrize("name", contracts.names())
def test_each_boundary_is_tried_and_something_is_seen(name):
    """The contract names the inputs that nobody may leave out by accident, such as a count of zero. A test starts from each, and some test leaves a result."""
    problem, pairs = runs(name)
    assert problem.contract.must_admit
    for text, wanted in problem.contract.must_admit:
        if text != "the largest length":  # that is a gigabyte for paper_example, and only the solver goes there
            assert any(evaluate(wanted, pair.sample.inputs) for pair in pairs), text
    changed = any(pair.left.last.memory["public"].differences(pair.left.snapshots[0].memory["public"]) for pair in pairs)
    assert changed or problem.contract.outputs or contracts.contract(name).unobserved_result


@pytest.mark.parametrize("name", contracts.names())
def test_no_complete_input_is_in_two_sets(name):
    """The search learns from one set of test runs, checks its graphs with the second, and a finished proof with the third (8.1.1)."""
    _, pairs = runs(name)
    states = []
    for sample in (pair.sample for pair in pairs):
        cells = tuple((where, tuple(held.items())) for where, held in sample.cells.items())
        states.append((tuple(sample.inputs.items()), tuple(sample.contents.items()), cells))
    assert len(set(states)) == len(states) and {pair.sample.split for pair in pairs} == {TRAINING, HELD_OUT, BLIND}
