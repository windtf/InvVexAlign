"""Section 4.2, item 4: the paths that a proof is about can be taken, and all other code can never run.

A proof has a graph, and the solver shows that its edges cover every run that the contract allows. So code on no edge
can never run. The test runs of a comparison say the same in another way. They enter all code but this.
"""

import collections
import dataclasses
import functools
import json

import contracts
import pytest
import transfer
from building import ROOT

from invexalign.contract import Problem
from invexalign.machine import ENTRY, EXIT
from invexalign.terms import evaluate
from invexalign.traces import BLIND, HELD_OUT, TRAINING, Sample, observe, plan_samples

LEDGERS = sorted((ROOT / "parity" / "attempts" / "candidate").glob("*.json"))
MANIFEST = json.loads((ROOT / "parity" / "manifest.json").read_text())["cases"]


@functools.cache
def proofs():
    """For each comparison, what the newest proof on record leaves out."""
    return {row["comparison"]: row for path in LEDGERS for row in json.loads(path.read_text())["attempts"] if "never entered" in row}


@dataclasses.dataclass
class Seen:
    """What the test runs of a comparison showed. The runs themselves fill hundreds of megabytes, so nothing here keeps them."""

    problem: Problem
    #: The inputs of the runs that ended in both functions.
    samples: list[Sample]
    #: The blocks that some run enters, and those that a single run enters more than once.
    entered: dict[str, set[str]]
    again: dict[str, set[str]]
    #: Whether some run changes memory.
    writes: bool


@functools.cache
def runs(name):
    case, problem = transfer.prepared(ROOT / "parity" / "cases" / f"{name}.toml")
    seen = Seen(problem, [], {"left": set(), "right": set()}, {"left": set(), "right": set()}, False)
    for sample in plan_samples(problem, case.tests):
        if pair := observe(problem, sample, case.tests.limit):
            seen.samples.append(pair.sample)
            seen.writes |= bool(pair.left.last.memory["public"].differences(pair.left.snapshots[0].memory["public"]))
            for side in seen.entered:
                times = collections.Counter(snapshot.location for snapshot in getattr(pair, side).snapshots)
                seen.entered[side] |= times.keys()
                seen.again[side] |= {at for at, count in times.items() if count > 1}
    return seen


@pytest.mark.parametrize("name", contracts.names())
def test_the_code_that_no_test_enters_is_the_code_that_the_proof_rules_out(name):
    seen, never = runs(name), proofs()[name]["never entered"]
    for (side, entered), party in zip(seen.entered.items(), seen.problem.parties, strict=True):
        assert entered >= {ENTRY, EXIT} and party.function.blocks.keys() - entered == set(never[side])
    assert not never["left"]  # only optimized code has something to spare


@pytest.mark.parametrize("name", [name for name in contracts.names() if MANIFEST[name]["right"]["on several numbers at once"]])
def test_all_vector_code_runs_and_so_does_a_loop(name):
    """Every instruction with a vector register is on a path of some test, and one block with such an instruction comes round again."""
    seen = runs(name)
    blocks = seen.problem.parties[1].function.blocks
    vectors = {at for at, block in blocks.items() if any("xmm" in text for _, text in block.instructions)}
    assert vectors and not vectors & set(proofs()[name]["never entered"]["right"])
    assert vectors & seen.again["right"]


@pytest.mark.parametrize("name", contracts.names())
def test_each_boundary_is_tried_and_something_is_seen(name):
    """The contract names the inputs that nobody may leave out by accident, such as a count of zero. A test starts from each, and some test leaves a result."""
    seen = runs(name)
    contract = seen.problem.contract
    assert contract.must_admit
    for text, wanted in contract.must_admit:
        if text != "the largest length":  # that is a gigabyte for paper_example, and only the solver goes there
            assert any(evaluate(wanted, sample.inputs) for sample in seen.samples), text
    assert seen.writes or contract.outputs or contracts.contract(name).unobserved_result


@pytest.mark.parametrize("name", contracts.names())
def test_no_complete_input_is_in_two_sets(name):
    """The search learns from one set of test runs, checks its graphs with the second, and a finished proof with the third (8.1.1)."""
    seen = runs(name)
    states = []
    for sample in seen.samples:
        cells = tuple((where, tuple(held.items())) for where, held in sample.cells.items())
        states.append((tuple(sample.inputs.items()), tuple(sample.contents.items()), cells))
    assert len(set(states)) == len(states) and {sample.split for sample in seen.samples} == {TRAINING, HELD_OUT, BLIND}
