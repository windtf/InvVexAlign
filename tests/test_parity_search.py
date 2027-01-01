"""What the search gets to see, how it divides its test runs, what it tries, and which facts it can learn (sections 1.3 and 8.1).

Most of this runs on the small register machine in toy.py. The rest runs on the authors' programs,
or reads the ledger of the runs for the record.
"""

import dataclasses
import hashlib
import json
import os
import re
import tomllib
from collections import Counter

import candidate
import contracts
import manifest
import pytest
import toy
import transfer
import watching
from building import ARM, X86, case, verdict, words

import cases
import invexalign.verify as verify_module
from invexalign.case import from_mapping, load
from invexalign.graph import explore
from invexalign.learn import Vocabulary, candidate_facts, states_at_nodes
from invexalign.machine import EXIT, Block
from invexalign.outcome import Limits
from invexalign.rules import Rules
from invexalign.run import run
from invexalign.search import COEFFICIENTS, candidates, matches, predicates, quantities
from invexalign.solver import find_bitwuzla
from invexalign.terms import add, bv, shl, ult, zext
from invexalign.traces import BLIND, FOUND, HELD_OUT, TRAINING, TestPlan, observe, plan_samples
from invexalign.verify import EQUIVALENT, UNDECIDED, Settings, check, verify

CASE = cases.CASES / "s000-gcc.toml"


# ---------------------------------------------- 8.1.1, three sets of test runs


def test_an_input_that_comes_up_again_is_used_once():
    """The contract leaves nothing open but a count of 0, 1 or 2. Half of the tests have zeros in all arrays, and there a count is all there is."""
    _, problem = transfer.prepared(CASE)
    plan = TestPlan(samples=12, patterns=("zeros",), values={"Rdi": (0, 1, 2), "Rsi": (0,), "Rdx": (0,), "Rcx": (0,)})
    kept = {sample.id: sample for sample in plan_samples(problem, plan)}
    # The first test with zeros and a count of 1, and nothing in the registers that nobody reads, is for training. All later ones like it are gone.
    first = kept["training-4"]
    assert first.inputs == {"Rdi": 1, "Rsi": 0, "Rdx": 0, "Rcx": 0} and not any(any(held) for held in first.contents.values())
    planned = {f"{split}-{number}" for split in (TRAINING, HELD_OUT, BLIND) for number in range(12)}
    assert planned - kept.keys() == {"training-10", "held-out-4", "held-out-10", "blind-4", "blind-10"}
    # The same count with other data is another input, and may be in another set.
    counts = {split: {s.inputs["Rdi"] for s in kept.values() if s.split == split} for split in (TRAINING, HELD_OUT, BLIND)}
    assert set(map(frozenset, counts.values())) == {frozenset({0, 1, 2})}


def splits(pairs):
    return frozenset(pair.sample.split for pair in pairs)


@pytest.fixture
def events(monkeypatch):
    """What a verification does, in order: its plan, each test run by its set, each search and each attempt at a proof."""
    seen = []

    def spy(name, say):
        real = getattr(verify_module, name)

        def instead(*arguments, **more):
            seen.append(say(*arguments))
            return real(*arguments, **more)

        monkeypatch.setattr(verify_module, name, instead)

    spy("plan_samples", lambda problem, plan: "plan")
    spy("observe", lambda problem, sample, limit: sample.split)
    spy("candidates", lambda problem, training, held_out, *_: ("search", splits(training), splits(held_out)))
    spy("attempt_proof", lambda problem, candidate, training, *_: ("attempt", splits(p for p, _ in candidate.explored)))
    return seen


#: Even lengths only, so that the first search misses something and has to learn it from the solver.
EVEN_ONLY = TestPlan(training=(0, 2, 4, 8), held_out=(6, 12))


@pytest.mark.parametrize("plan", [TestPlan(), EVEN_ONLY], ids=["all lengths", "even lengths"])
def test_the_sets_are_made_first_and_the_blind_one_stays_shut(bitwuzla, events, plan):
    outcome = verify(toy.problem(), Settings(bitwuzla, plan=plan))
    assert outcome.verdict == EQUIVALENT
    steps = [n for n, event in enumerate(events) if isinstance(event, tuple)]
    before, during, after = events[: steps[0]], events[steps[0] : steps[-1] + 1], events[steps[-1] + 1 :]
    assert before[0] == "plan" and "plan" not in events[1:] and set(before[1:]) == {TRAINING, HELD_OUT}
    # Until the proof is complete, no blind input has run, and no step has seen one. After that, nothing else happens.
    learned = frozenset({TRAINING, FOUND} if plan is EVEN_ONLY else {TRAINING})
    assert {event for event in during if not isinstance(event, tuple)} == learned - {TRAINING}
    assert set(after) == {BLIND}
    # A search makes graphs from what it may learn from, and tries them on the held-out runs. A graph that has passed learns from both.
    searches, attempts = ({event for event in during if event[0] == what} for what in ("search", "attempt"))
    assert searches <= {("search", frozenset(some), frozenset({HELD_OUT})) for some in ({TRAINING}, {TRAINING, FOUND})}
    assert during[-1] == ("attempt", learned | {HELD_OUT}) and all(event[1] <= learned | {HELD_OUT} for event in attempts)


def test_a_graph_that_has_passed_its_test_learns_from_the_test_as_well(bitwuzla):
    """The longest training run has 8 words, and the longest held-out one 14. So nobody guesses that there are never more than 8."""
    plan = TestPlan(training=(0, 1, 2, 5, 8), held_out=(9, 14), blind=())
    outcome = verify(toy.problem(), Settings(bitwuzla, plan=plan))
    attempt, problem = outcome.attempt, outcome.problem
    explored = attempt.candidate.explored
    assert outcome.verdict == EQUIVALENT and splits(pair for pair, _ in explored) == {TRAINING, HELD_OUT}
    [node] = attempt.refined.invariants
    guessed = {fact.text for fact in (*attempt.refined.invariants[node], *(dropped.fact for dropped in attempt.refined.dropped))}
    assert "N <= 14" in guessed and "N <= 8" not in guessed
    # The training runs alone would suggest it.
    alone = [(pair, exploration) for pair, exploration in explored if pair.sample.split == TRAINING]
    states = states_at_nodes(attempt.graph, alone, ("L", "R"))[node]
    assert "N <= 8" in {fact.text for fact in candidate_facts(problem, Vocabulary(problem, [pair for pair, _ in alone]), attempt.graph, node, states)}


def test_other_blind_inputs_give_the_same_proof(bitwuzla):
    one, other = (verify(toy.problem(), Settings(bitwuzla, plan=TestPlan(blind=lengths))) for lengths in ((9,), (3, 14)))
    blind = [{p.sample.inputs["N"] & 0xFFFFFFFF for p in o.pairs if p.sample.split == BLIND} for o in (one, other)]
    assert blind == [{9}, {3, 14}]
    assert one.attempt.graph == other.attempt.graph and one.attempt.ranks == other.attempt.ranks
    assert one.attempt.refined.invariants == other.attempt.refined.invariants


# ----------------------------------- 8.1.2, everything that a match may relate


def every_16_bytes(step):
    """Flips the first word of every 16 bytes. Its counter goes up by ``step`` in each round."""
    index, end = zext(toy.COUNT, 64), step.bit_length() - 1
    item = add(toy.A, shl(toy.I, bv(4 - end, 64)))
    return toy.function(
        f"by_{step}",
        Block("+0", exits=toy.go("+1", i=bv(0, 64))),
        Block("+1", exits=toy.branch(ult(toy.I, shl(index, bv(end, 64))), "+2", "+3")),
        Block("+2", events=toy.flip("+2", item, 4), exits=toy.go("+1", after=2, i=add(toy.I, bv(step, 64)))),
        Block("+3", exits=toy.go(EXIT, pc=toy.RA)),
    )


def observed(problem, *lengths):
    plan = TestPlan(training=lengths, held_out=(), blind=(), patterns=("random",))
    return [observe(problem, sample, 1000) for sample in plan_samples(problem, plan)]


def test_the_ratios_are_those_of_the_contract():
    powers = (1, 2, 4, 8, 16)
    assert set(COEFFICIENTS) == {(a, b) for a in powers for b in powers if 1 in (a, b)}


@pytest.mark.parametrize("memory", [True, False], ids=["with equal memory", "whatever is in memory"])
@pytest.mark.parametrize(("a", "b"), COEFFICIENTS, ids=lambda n: str(n))
def test_every_ratio_is_found(a, b, memory):
    """One counter goes up by ``b`` while the other goes up by ``a``, so ``a`` times the one is always ``b`` times the other."""
    region = dataclasses.replace(toy.contract().regions[0], stride=16)
    problem = toy.problem(every_16_bytes(b), every_16_bytes(a), regions=(region,))
    pairs = observed(problem, 0, 1, 3, 5)
    names = {(p.left.text, p.right.text, p.a, p.b, p.offset): p for _, p in predicates(problem, pairs, memory)}
    found = names["L.i", "R.i", a, b, 0]
    assert found.heap is memory and found.text == "".join([f"{a}*" * (a > 1), "L.i = ", f"{b}*" * (b > 1), "R.i", " and public memory is equal" * memory])
    # It pairs each round with the same round of the other loop, and with nothing else.
    longest = pairs[-1]
    heads = [[n for n, here in enumerate(trace.snapshots) if here.location == "+1"] for trace in (longest.left, longest.right)]
    met = [(i, j) for i, j in matches(problem, found, longest) if i in heads[0] and j in heads[1]]
    assert met == list(zip(*heads, strict=True)) and len(met) == 6
    # Any other ratio of the two counters loses rounds. If memory has to be equal, only the first one is left.
    for other in set(COEFFICIENTS) - {(a, b)}:
        wrong = dataclasses.replace(found, a=other[0], b=other[1])
        left = [(i, j) for i, j in matches(problem, wrong, longest) if i in heads[0] and j in heads[1]]
        assert left[0] == met[0] and len(left) < len(met) and (len(left) == 1 or not memory)


KINDS = {
    "a register": "L.i",
    "its lower half": "low(L.i)",
    "an address that is only computed": "L.a + 4*L.i",
    "how far it is into the array": "(L.a + 4*L.i) - B",
    "how much is left": "N - L.i",
}


@pytest.mark.parametrize("kind", KINDS)
def test_every_kind_of_quantity_is_offered(kind):
    offered = {value.text: value for value in quantities(toy.problem(), 0)}
    assert KINDS[kind] in offered


def test_a_counter_that_runs_down_meets_one_that_runs_up():
    problem = toy.problem()
    texts = [p.text for _, p in predicates(problem, observed(problem, 1, 4, 7), True)]
    assert "N - L.i = R.r and public memory is equal" in texts


def test_a_variable_on_the_stack_is_matched_by_its_value(bitwuzla):
    """At -O0, sum_positive keeps its index in memory. The optimized one has it in a register."""
    some, problem = transfer.prepared(cases.CASES / "aplas17.toml")
    plan = dataclasses.replace(some.tests, samples=8)
    pairs = [pair for sample in plan_samples(problem, plan) if (pair := observe(problem, sample, plan.limit)) is not None]
    training, held_out = ([p for p in pairs if p.sample.split == split] for split in (TRAINING, HELD_OUT))
    chosen = next(c for c in candidates(problem, training, held_out, Limits()) if c.usable and not c.uncut)
    assert chosen.predicate.text == "L.stack[-20, 4 bytes] = R.rax" and not chosen.predicate.heap


# ------------------------------------------- 8.1.4, the graph takes every run


def test_a_walk_consumes_both_runs_of_every_pair(bitwuzla):
    outcome = verify(toy.problem(), Settings(bitwuzla))
    sets = {split: [p for p in outcome.pairs if p.sample.split == split] for split in (TRAINING, HELD_OUT, BLIND)}
    assert all(len(pairs) > 20 for pairs in sets.values())
    for pair in outcome.pairs:
        found = explore(outcome.attempt.graph, *pair.paths)
        walk = found.walk
        assert found.accepted and not found.stuck
        # The edges of the walk, one after the other, are the two runs from their first block to their last.
        for side, path in zip(("left", "right"), pair.paths, strict=True):
            steps = [getattr(edge, side) for edge, *_ in walk]
            assert (steps[0][:1] + tuple(at for step in steps for at in step[1:])) == path


def test_a_graph_that_a_held_out_run_refutes_is_not_tried(bitwuzla):
    """Learned from even lengths, every graph misses the odd one that was kept back. The record says so, for each of them.

    Then only the list of all runs in the tests is left, and it is no proof. But by its gaps the solver can show an input that the tests had
    missed. If the search may start again, it learns from that one, and not from the run that was kept back.
    """
    plan = TestPlan(training=(0, 2, 4, 8), held_out=(5,))
    outcome = verify(toy.problem(), Settings(bitwuzla, plan=plan, limits=Limits(rounds=1), steps=1))
    said = Counter(re.sub(r"held-out-5-\S+ gets stuck at .*", "a held-out run gets stuck", c.outcome) for c in outcome.candidates)
    assert said["rejected by a held-out run: a held-out run gets stuck"] > 1
    *others, last = outcome.candidates
    assert all(c.outcome.startswith("rejected") for c in others) and last.predicate is None and last.outcome.startswith("not proved: ")
    assert outcome.verdict == UNDECIDED and [step.tried for step in outcome.steps] == [1]
    whole = verify(toy.problem(), Settings(bitwuzla, plan=plan))
    assert whole.verdict == EQUIVALENT and [(step.rounds, step.tried) for step in whole.steps] == [(2, 2)]
    assert {pair.sample.split for pair in whole.pairs} == {TRAINING, HELD_OUT, BLIND, FOUND}


# --------------------------------------------------- 8.1.6, facts at the nodes


def recorded():
    """The proofs that count, by comparison, from the ledger of the runs for the record."""
    before = candidate.AT_ONCE
    candidate.AT_ONCE = max(before, min(16, (os.cpu_count() or 1) // 3))
    try:
        standing = candidate.standing()
    finally:
        candidate.AT_ONCE = before
    chosen = {decision["counts"] for decision in standing["decisions"].values()}
    return {row["comparison"]: row for row in standing["attempts"] if row["attempt"] in chosen and row["verdict"] == EQUIVALENT}


def test_the_proofs_for_the_record_rest_on_these_kinds_of_facts():
    proofs = recorded()
    needed = {kind: {name for name, row in proofs.items() if kind in row["kinds of facts"]} for row in proofs.values() for kind in row["kinds of facts"]}
    assert set(needed) == {"linear", "order", "distance", "heap", "pending stores", "congruence", "range", "branch", "memory", "rest"}
    # aplas17 writes its sum to memory in each round of one loop, and after the other loop has ended.
    assert needed["pending stores"] == {"aplas17"}
    # Only the list of all runs of s351-gcc needs no fact at all, because no run comes to one place twice.
    assert [name for name, row in proofs.items() if not row["kinds of facts"]] == ["s351-gcc"]


def jumping(isa):
    return lambda: case((X86, "flags.so", "sum"), (isa, "flags.so", "sum_jumps_first"), {"A": 64, "N": 32}, [words("a", "A", "N")], returns=32)


SUMS = {"x86-64": jumping(X86), "AArch64": jumping(ARM)}


@pytest.mark.parametrize("isa", SUMS)
def test_a_loop_that_starts_with_its_jump_is_proved(isa):
    found = verdict(SUMS[isa])
    assert found.verdict == EQUIVALENT and found.attempt.terminates, found.reason


def test_the_flags_may_come_from_two_kinds_of_instructions():
    """The first time, the jump of the loop asks about a ``testl``, and later about a ``subl``. The graph below needs a fact that allows both."""
    found = verdict(SUMS["x86-64"])
    attempt, settings = found.attempt, found.settings
    ((node, facts),) = attempt.refined.invariants.items()
    (either,) = [fact for fact in facts if fact.kind == "flags"]
    assert either.text == "R.cc_op is 7 or 19"
    without = {node: tuple(fact for fact in facts if fact is not either)}
    checked = check(list(Rules(found.problem, attempt.graph, without).all(attempt.ranks)), settings)
    assert {c.obligation.kind for c in checked if not c.holds} >= {"coverage"}


def test_facts_come_in_every_shape_and_what_only_the_tests_say_is_dropped(bitwuzla):
    refined = verify(toy.problem(), Settings(bitwuzla)).attempt.refined
    holds = {fact.text for facts in refined.invariants.values() for fact in facts} | {gone.fact.text for gone in refined.implied}
    assert holds >= {
        "public memory is equal",
        "L.a + 4*L.i = R.p",  # two pointers
        "R.r = N - L.i",
        "L.i <= N",
        "R.r < 2^32",
        "R.p = 0 (mod 4)",
        "R.r is even",
    }
    # No test from which it learns has more than 32 words. The contract allows more, so none of this may stay.
    assert {gone.fact.text for gone in refined.dropped} == {"N <= 32", "L.i <= 32", "R.r <= 32"}


# ----------------------------------------- 1.3, what the search may not look at


@pytest.fixture(scope="module")
def original():
    return run(load(CASE), find_bitwuzla(), jobs=3)


def test_the_facts_about_a_vector_register_have_its_full_width(original):
    """The ones that s000 adds are four numbers. There is an equation for each, and together they say what all 128 bits are."""
    (facts,) = original.attempt.refined.invariants.values()
    ones = {fact.text for fact in facts if ".xmm" in fact.text}
    assert ones == {f"R.xmm1[{first + 31}:{first}] = 1" for first in (0, 32, 64, 96)}


def disguised(folder):
    """The same two programs under other names, with other hashes and another name for the function."""
    data = tomllib.loads(CASE.read_text())
    for side, name in (("left", "one"), ("right", "two")):
        program = (CASE.parent / data[side]["binary"]).read_bytes()
        assert program.count(b"\0s000\0") == 1
        path = folder / name
        path.write_bytes(program.replace(b"\0s000\0", b"\0work\0") + b"another hash")
        data[side] |= {"binary": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "symbol": "work"}
    data["tests"]["states"]["file"] = str((CASE.parent / data["tests"]["states"]["file"]).resolve())
    return from_mapping({**data, "name": "something-else", "title": "two functions"}, folder)


def test_other_names_and_hashes_give_the_same_proof(original, tmp_path):
    case = disguised(tmp_path)
    old = load(CASE)
    assert not {case.name, case.left.symbol, case.left.sha256, case.right.sha256} & {old.name, old.left.symbol, old.left.sha256, old.right.sha256}
    found = run(case, find_bitwuzla(), jobs=3)
    assert found.verdict == original.verdict == EQUIVALENT
    ours, theirs = found.attempt, original.attempt
    assert (ours.graph, ours.ranks, ours.refined.invariants) == (theirs.graph, theirs.ranks, theirs.refined.invariants)
    assert [c.outcome for c in found.candidates] == [c.outcome for c in original.candidates]
    assert [(c.obligation.id, c.obligation.purpose) for c in ours.checked] == [(c.obligation.id, c.obligation.purpose) for c in theirs.checked]


def test_the_source_names_no_benchmark():
    """No comparison, kernel, function, image, array or constant of the benchmarks appears in the verifier."""
    known = {*contracts.names(), *contracts.variants()}
    known |= {name.rpartition("-")[0] or name for name in contracts.names()}
    data = json.loads((manifest.HERE / "manifest.json").read_text())
    known |= {data["cases"][name][side]["function"] for name in data["cases"] for side in ("left", "right")}
    known |= {image["sha256"] for image in data["images"].values()} | {image["sha256"][:12] for image in data["images"].values()}
    regions = [region for name in contracts.names() for region in load(cases.CASES / f"{name}.toml").contract.regions]
    known |= {hex(region.base.value) for region in regions if region.base.is_const}
    text = {path: set(re.findall(r"[\w-]+", path.read_text())) for path in watching.SOURCE.rglob("*.py")}
    assert len(known) > 100 and len(text) > 30
    assert not {(path.name, word) for path, said in text.items() for word in said & known}


def test_the_environment_only_says_where_programs_are():
    used = {
        line.strip()
        for path in watching.SOURCE.rglob("*.py")
        for line in path.read_text().splitlines()
        if "environ" in re.findall(r"\w+", line) and "os." in line
    }
    assert used == {
        "if chosen := os.environ.get(variable):",
        'found = os.environ.get(name.replace("-", "_").upper()) or shutil.which(name) or shutil.which(f"{name}-static")',
    }


def test_the_search_opens_the_case_its_programs_and_nothing_else(tmp_path):
    """No archived run, no earlier proof, no list of benchmarks and no answer is within its reach."""
    done, opened = watching.of_the_project(tmp_path, "verify", str(CASE), "--out", str(tmp_path / "bundle"), "--jobs", "3", "--quiet")
    assert done.returncode == 0, done.stderr
    case, states = load(CASE), tomllib.loads(CASE.read_text())["tests"]["states"]["file"]
    assert opened == {CASE, case.left.binary.resolve(), case.right.binary.resolve(), (CASE.parent / states).resolve()}
