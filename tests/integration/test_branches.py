"""N07: one loop with its branch the usual way, the other way round, and without a branch, and what goes wrong with each.

The programs are fixtures/src/branches.c. They cut every number of an array down to a limit, and count
the numbers that were above it. ``clamp`` jumps over the store with ``jbe``, ``clamp_inverted`` leaves
the loop for it with ``ja``, and ``clamp_without_branches`` always stores what ``cmov`` or ``csel`` has
chosen. ``clamp_pairs`` does two numbers in each round, after a single one if their number is odd.
"""

import dataclasses
import re
import shutil
from collections import Counter

import pytest
from building import ARM, BUILD, ONCE, X86, case, verdict, words
from evidence import without_edge

from invexalign.execution.confirm import AGREES
from invexalign.model.contract import RETURN_VALUE
from invexalign.model.graph import END, START, explore
from invexalign.model.traces import TRAINING, Sample, compare, ending_of, observe
from invexalign.proof import bundle
from invexalign.proof.outcome import DIFFERENT, EQUIVALENT
from invexalign.proof.recheck import recheck
from invexalign.proof.rules import EQUIVALENCE, TERMINATION

INPUTS = {"A": 64, "N": 32, "Limit": 32}


def clamping(left, right, on=X86, **more):
    return lambda: case((X86, "branches.so", left), (on, "branches.so", right), INPUTS, [words("a", "A", "N")], returns=32, **more)


CASES = {
    "the other way round": clamping("clamp", "clamp_inverted"),
    "the other way round, AArch64": clamping("clamp", "clamp_inverted", ARM),
    "without a branch": clamping("clamp_inverted", "clamp_without_branches"),
    "without a branch, AArch64": clamping("clamp", "clamp_without_branches", ARM),
    "two at a time": clamping("clamp", "clamp_pairs"),
    "two at a time, AArch64": clamping("clamp_inverted", "clamp_pairs", ARM),
}
WRONG = {
    "equal numbers count": clamping("clamp", "clamp_counts_equal_ones", search=ONCE),
    "equal numbers count, AArch64": clamping("clamp_without_branches", "clamp_counts_equal_ones", ARM, search=ONCE),
}
#: The instruction that decides in each version, by ISA.
DECIDES = {
    "clamp": {X86: "jbe", ARM: "b.ls"},
    "clamp_inverted": {X86: "ja", ARM: "b.hi"},
    "clamp_without_branches": {X86: "cmovael", ARM: "csel"},
    "clamp_pairs": {X86: "cmovael", ARM: "csel"},
}


def outcome(name):
    return verdict({**CASES, **WRONG}[name])


# --------------------------------------------------------- other ways are fine


@pytest.mark.parametrize("isa", [X86, ARM])
def test_each_version_decides_in_its_own_way(isa):
    """The compiler could have made one program of all of them. Then the proofs below would be about nothing new."""
    listing, names = (BUILD / isa / "branches.dis").read_text(), {decides[isa] for decides in DECIDES.values()}
    for symbol, decides in DECIDES.items():
        body = listing.partition(f"<{symbol}>:\n")[2].partition("\n\n")[0]
        assert names & set(re.findall(r"^\s*[0-9a-f]+:\s+(\S+)", body, re.MULTILINE)) == {decides[isa]}, symbol


@pytest.mark.parametrize("name", CASES)
def test_the_versions_are_equal(name):
    found = outcome(name)
    assert found.verdict == EQUIVALENT and found.kind == "proof", found.reason
    assert not found.attempt.lacks(EQUIVALENCE) and not found.attempt.lacks(TERMINATION)


def ways(name):
    """How many edges of a proof lead through the loop once more, by the rounds that each side does."""
    graph = outcome(name).attempt.graph
    return Counter((edge.left.count(edge.source[0]) - 1, edge.right.count(edge.source[1]) - 1) for edge in graph.edges if edge.source == edge.target)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("the other way round", {(1, 1): 2}),
        ("the other way round, AArch64", {(1, 1): 2}),
        ("without a branch", {(1, 1): 2}),
        ("without a branch, AArch64", {(1, 1): 2}),
        ("two at a time", {(2, 1): 4}),
        ("two at a time, AArch64", {(2, 1): 4}),
    ],
)
def test_the_proof_keeps_every_way_through_the_loop(name, expected):
    """A number is above the limit or not. So there are two ways for one number and four for two, whatever the other side does."""
    assert ways(name) == expected


def results(problem, pair):
    """What both functions return."""
    return [ending_of(problem, party, trace).values[RETURN_VALUE] for party, trace in zip(problem.parties, (pair.left, pair.right), strict=True)]


def numbers(*values):
    return b"".join(value.to_bytes(4, "little") for value in values)


@pytest.mark.parametrize("name", ["two at a time", "two at a time, AArch64"])
def test_a_run_over_five_numbers_takes_the_loop_twice(name):
    """T03 with branches: the odd number, then two numbers against one round, and the last two together with the way out."""
    found = outcome(name)
    pair = observe(found.problem, Sample("five", TRAINING, {"A": 0x100000, "N": 5, "Limit": 5}, {"a": numbers(9, 1, 8, 7, 2)}, seed="five"), 200)
    assert pair.finished and compare(found.problem, pair) is None and results(found.problem, pair) == [3, 3]
    steps = explore(found.attempt.graph, *pair.paths)
    assert steps.accepted and steps.stuck is None
    walk = [edge for edge, _, _ in steps.walk]
    [loop] = {edge.source for edge in walk if edge.source == edge.target}
    assert [(edge.source, edge.target) for edge in walk] == [(START, loop), (loop, loop), (loop, END)]
    assert [(edge.left.count(loop[0]), edge.right.count(loop[1])) for edge in walk] == [(2, 1), (3, 2), (2, 1)]


# ------------------------------------------------------- a way that is missing


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    """The evidence for a comparison, written once."""
    folders = {}

    def written(name):
        if name not in folders:
            folders[name] = tmp_path_factory.mktemp("saved") / "bundle"
            bundle.write(outcome(name), CASES[name](), folders[name])
        return folders[name]

    return written


@pytest.mark.parametrize("name", ["the other way round", "without a branch, AArch64", "two at a time"])
def test_a_proof_that_forgets_a_way_is_refused(saved, bitwuzla, tmp_path, name):
    """Somebody takes out one edge of the loop, and makes all questions, numbers and digests fit. Then a number can come that nobody looked at."""
    graph = bundle.read(saved(name)).graph
    loops = [graph.edge_name(edge) for edge in graph.edges if edge.source == edge.target]
    assert len(loops) == sum(ways(name).values())
    for edge in [None, *loops]:
        folder = tmp_path / str(edge)
        shutil.copytree(saved(name), folder)
        without_edge(folder, edge)
        report = recheck(folder, bitwuzla)
        if edge is None:  # The same tools with nothing taken out: so it is the missing edge that counts.
            assert report.accepted and report.shown == [EQUIVALENCE, TERMINATION], report.problems
            continue
        assert not report.accepted and report.problems, edge
        assert all(re.match(r"coverage-\S+ (is sat, but the bundle says unsat|needs unsat and got sat, )", problem) for problem in report.problems), (
            report.problems
        )


# ---------------------------------------------------- wrong for equal numbers


@pytest.mark.parametrize("name", WRONG)
def test_a_comparison_that_is_wrong_for_equal_numbers_is_found(name):
    """``>=`` in place of ``>``. The array comes out right, so only the count can tell, and only if a number is equal to the limit."""
    found = outcome(name)
    assert found.verdict == DIFFERENT, found.reason
    example = found.counterexample
    assert example.mismatch.what == "return value" and example.mismatch.left < example.mismatch.right
    assert not example.doubt and {(r.engine, r.side) for r in example.replays if r.result == AGREES} >= {("unicorn", "left"), ("unicorn", "right")}
    sample = example.pair.sample
    count, limit, contents = sample.inputs["N"], sample.inputs["Limit"], sample.contents["a"]
    values = [int.from_bytes(contents[4 * i : 4 * i + 4], "little") for i in range(count)]
    assert values.count(limit) == example.mismatch.right - example.mismatch.left
    # With another number in place of each equal one, both functions give the same again.
    others = [value if value != limit else limit ^ 1 for value in values]
    pair = observe(found.problem, dataclasses.replace(sample, contents={"a": numbers(*others)}), 100_000)
    assert pair.finished and compare(found.problem, pair) is None and len(set(results(found.problem, pair))) == 1
