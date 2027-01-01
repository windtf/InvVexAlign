"""N02, N03 and section 6.3: which memory two functions may share, and what each access needs.

The programs are fixtures/src/arrays.c, edges.c and fixed.c. Each comparison uses the lifter, the
search and the solver as they are, and a difference counts only if other engines confirm it. The
scalar kernel at the end is held against its C source.
"""

import dataclasses
import itertools
import json
import random
import re
import shutil
from concurrent.futures import ThreadPoolExecutor

import pytest
from building import ARM, BUILD, ONCE, PLDI19, ROOT, X86, case, described, prepare_case, verdict, words

from invexalign.execution import engines, image
from invexalign.execution.confirm import AGREES
from invexalign.lifting import lift
from invexalign.model.case import from_mapping
from invexalign.model.contract import WITNESS, Problem
from invexalign.model.machine import CONSTANTS, PUBLIC, RETURNED, STACK, Function, Load, Runner, Store, run
from invexalign.model.traces import Sample, prepare
from invexalign.proof import bundle
from invexalign.proof.outcome import DIFFERENT, EQUIVALENT, UNDECIDED
from invexalign.proof.recheck import recheck
from invexalign.proof.rules import Rules
from invexalign.smt.solver import SAT, UNSAT, Budget
from invexalign.smt.terms import HeapValue, evaluate, postorder, variables

FIVE = dict.fromkeys("ABCDE", 64) | {"N": 32}
ARRAYS = [words(name.lower(), name, "N") for name in "ABCDE"]


def rotating(left, right, isa=X86, regions=ARRAYS, **more):
    return lambda: case((X86, "arrays.so", left), (isa, "arrays.so", right), FIVE, regions, **more)


def adding(left, right, isa=X86, **more):
    inputs, regions = {"T": 64, "P": 64, "N": 32}, [words("p", "P", "N"), words("total", "T", 1)]
    return lambda: case((X86, "arrays.so", left), (isa, "arrays.so", right), inputs, regions, **more)


def fixed(name, address):
    return {"name": name, "address": address, "count": 4, "stride": 4, "align": 4}


#: fixed.ld puts four words of constants at 0x500030, right between the first two arrays.
ONES, PLACES = range(0x500030, 0x500040), [fixed("before", 0x500020), fixed("after", 0x500040), fixed("last", 0x500050)]


def placed(left, right, isa=X86, inputs=None, **more):
    return lambda: case((X86, "fixed", left), (isa, "fixed", right), inputs or {}, PLACES, **more)


def storing(left, right, isa=X86, most=2, tried=(0, 1, 2)):
    bound = {"few enough": f"(bvule I #x{most:08x})"}
    return placed(left, right, isa, {"I": 32, "V": 64}, assume=bound, tests={"values": {"I": list(tried)}})


def peeking(left, tried, **more):
    inputs, places = {"P": 64, "N": 32, "I": 32}, [words("p", "P", "N")]
    return lambda: case((X86, "edges.so", left), (X86, "edges.so", "check_then_peek"), inputs, places, returns=32, tests=tried, **more)


def clearing(right, isa):
    return lambda: case((X86, "edges.so", "clear_below"), (isa, "edges.so", right), {"P": 64, "N": 32}, [words("p", "P", "N")])


def mixing(isa):
    bounds = {"i": "(bvule I #x00000038)", "j": "(bvule J #x0000003c)"}
    tests = {"values": {"I": [0, 1, 4, 5, 30, 56], "J": [0, 2, 4, 7, 32, 60]}}
    inputs, places = {"P": 64, "I": 32, "J": 32, "V": 64}, [{"name": "p", "base": "P", "count": 64, "stride": 1}]
    sides = (X86, "edges.so", "wide_then_narrow"), (isa, "edges.so", "byte_by_byte")
    return lambda: case(*sides, inputs, places, returns=32, assume=bounds, tests=tests)


#: Tests in which the index is good. The solver has to find out by itself what happens otherwise.
GOOD = {"values": {"I": [0]}, "training": [1, 2, 3, 4, 5, 8, 9], "blind": [1, 10, 11]}
CASES = {
    # Five arrays that may overlap in any way.
    "five": rotating("rotate5", "rotate5_counting_down"),
    "five on AArch64": rotating("rotate5", "rotate5_counting_down", ARM),
    # They are apart, because the contract says so.
    "five apart": rotating("rotate5", "rotate5_loads_first", separate=True),
    "five not apart": rotating("rotate5", "rotate5_loads_first", search=ONCE),
    "five without d": rotating("rotate5", "rotate5_without_d", separate=True, search=ONCE),
    # A total in memory after every step, or only at the end.
    "total": adding("add_up", "add_up_late", separate=True),
    "total on AArch64": adding("add_up", "add_up_late", ARM, separate=True),
    "total overlaps": adding("add_up", "add_up_late"),
    "total lost": adding("add_up", "add_up_lost", separate=True),
    # Variables and constants on one page.
    "ones": placed("add_ones", "add_one"),
    "ones on AArch64": placed("add_ones", "add_ones", ARM),
    "nine": placed("load_nine", "just_nine", returns=32),
    "zero": placed("load_zero", "just_zero", returns=32),
    "one": placed("load_one", "just_one", returns=32),
    "pair": storing("store_pair", "store_halves"),
    "pair on AArch64": storing("store_pair", "store_halves", ARM),
    "pair into constants": storing("store_pair", "store_halves", most=3),
    "pair into constants, seen": storing("store_pair", "store_halves", most=3, tried=(0, 1, 2, 3)),
    "pair into the next": storing("store_pair_later", "store_halves_later", most=3, tried=(0, 1, 2, 3)),
    # Accesses at the edge.
    "peek": peeking("peek_then_check", GOOD),
    "peek, seen": peeking("peek_then_check", {"values": {"I": [0, 4]}}),
    "peek, then trap": peeking("peek_then_trap", GOOD),
    "peek with a good index": peeking("peek_then_check", {"values": {"I": [0, 1, 2, 3, 4, 5]}}, assume={"in bounds": "(bvult I N)"}),
    "clear": clearing("clear_until", X86),
    "clear on AArch64": clearing("clear_below", ARM),
    "wide": mixing(X86),
    "wide on AArch64": mixing(ARM),
    "through the stack": lambda: case(
        (X86, "edges.so", "through_the_stack"), (X86, "edges.so", "direct"), {"P": 64}, [{"name": "p", "base": "P", "count": 1, "stride": 8}], returns=64
    ),
}


def outcome(name):
    return verdict(CASES[name])


def function(name, side=0):
    """A lifted function of one of the cases."""
    return outcome(name).problem.parties[side].function


def engine_runs(name, sample, wanted=("unicorn",)):
    """What both programs of a case do on independent engines."""
    made = CASES[name]()
    return engines.replay_on(wanted, (made.left.binary, made.right.binary))(outcome(name).problem, sample)


def touched(problem, side, sample):
    """Every access of a lifted run, and how the run ended."""
    party = problem.parties[side]
    setup = prepare(problem, party, sample)
    trace = run(party.function, setup.registers, setup.memory, setup.layout, 1000, setup.return_address)
    return trace.touches, trace


# --------------------------------------------------------- several arrays (N02)


@pytest.mark.parametrize("name", ["five", "five on AArch64", "five apart"])
def test_five_arrays_are_proved(name):
    found = outcome(name)
    assert found.verdict == EQUIVALENT, found.reason
    contract = found.problem.contract
    assert len([r for r in contract.regions if r.writable and r.observable]) == 5
    assert all(r.place is None and not r.count.is_const for r in contract.regions)
    texts = [a.note for a in found.problem.assumptions() if "do not overlap" in a.note]
    assert len(texts) == (10 if name == "five apart" else 0)


def narrowed(problem, name, region):
    """The same two functions under a contract in which one array is something else, or not there at all."""
    contract = problem.contract
    regions = tuple(region if r.name == name else r for r in contract.regions if region or r.name != name)
    apart = tuple(pair for pair in contract.apart if region or name not in pair)
    return Problem(dataclasses.replace(contract, regions=regions, apart=apart), *problem.parties)


@pytest.mark.parametrize("name", ["five apart"])
def test_a_proof_asks_about_every_access_to_each_array_and_about_every_round(bitwuzla, name):
    """8.2: in one round, each function loads and stores one word of each array. The graph and its facts stay as they are, and the contract changes.

    Without one of the arrays, or with one word less in it, exactly the questions about this array and
    about the bytes that a round may change get another answer. If nobody may write to it, it is the
    same without the load.
    """
    found = outcome(name)
    problem, attempt = found.problem, found.attempt
    [loop] = [edge for edge in attempt.graph.edges if edge.source == edge.target]
    registers = [{party.arguments[array.upper()]: array for array in "abcde"} for party in problem.parties]
    accesses = {}
    for party, runner, path, names in zip(problem.parties, problem.runners, (loop.left, loop.right), registers, strict=True):
        for number, event in enumerate(runner.function.blocks[path[0]].events):
            [array] = [names[v] for v in variables(event.address) if v in names]
            accesses[f"safety-{attempt.graph.node_name(loop.source)}-{party.label}0-{number}"] = array, isinstance(event, Store)
    assert sorted(accesses.values()) == sorted((array, stores) for array in "abcde" for stores in (False, True) for _ in "LR")

    def missed(changed):
        """The questions about a round that the solver answers with an example, now that the contract is another one."""
        asked = [o for o in Rules(changed, attempt.graph, attempt.refined.invariants).all(attempt.ranks) if o.id in accesses or o.id in frames]
        assert {o.id for o in asked} == accesses.keys() | frames
        with ThreadPoolExecutor(2) as pool:
            answers = dict(zip((o.id for o in asked), pool.map(lambda o: bitwuzla.check(o.assertions, Budget()).status, asked), strict=True))
        assert set(answers.values()) <= {SAT, UNSAT}, answers
        return {question for question, answer in answers.items() if answer == SAT}

    frames = {f"frame-{attempt.graph.edge_name(loop)}-{label}" for label in "LR"}
    assert missed(problem) == set()
    for region in problem.contract.regions:
        about = {question for question, (array, _) in accesses.items() if array == region.name}
        writes = {question for question in about if accesses[question][1]}
        assert missed(narrowed(problem, region.name, None)) == about | frames
        assert missed(narrowed(problem, region.name, dataclasses.replace(region, writable=False))) == writes | frames


def test_separation_that_nobody_promised_is_not_assumed():
    """The same two functions are equal if the arrays are apart. The input that tells them apart has arrays that are not."""
    found = outcome("five not apart")
    assert found.verdict == DIFFERENT and not found.counterexample.doubt
    inputs = found.counterexample.pair.sample.inputs
    starts = sorted(inputs[name] for name in "ABCDE")
    assert any(after - before < 4 * inputs["N"] for before, after in itertools.pairwise(starts))
    for replay in engine_runs("five not apart", found.counterexample.pair.sample, ("unicorn", "native")):
        assert replay.result == AGREES, replay.detail


def test_a_region_that_is_not_observed_leaves_a_weaker_claim():
    """The full claim is refuted. What is left without d says so, and it belongs to another contract."""
    found = outcome("five without d")
    assert found.verdict == DIFFERENT and not found.counterexample.doubt
    assert " of d is " in found.reason
    weaker = [{**r, "observable": r["name"] != "d"} for r in ARRAYS]
    # No fact of ours describes memory that is equal but for a whole array, so one attempt at a proof is enough to see that.
    made = rotating("rotate5", "rotate5_without_d", regions=weaker, separate=True, search=ONCE)
    without = verdict(made)
    assert without.verdict != DIFFERENT
    said = [[fact.text for fact in o.problem.at_exit if fact.kind == "output memory"] for o in (found, without)]
    assert said == [["every byte of a, b, c, d and e is equal"], ["every byte of a, b, c and e is equal"]]
    assert made().source != CASES["five without d"]().source


# ------------------------------------------------- one page, two kinds of memory (N03)


def test_constants_and_variables_share_a_page():
    file = image.load((BUILD / X86 / "fixed").read_bytes())
    assert {address >> 12 for address in (0x500020, ONES.start, 0x500040, 0x50005F)} == {0x500}
    held = {name: file.read(file.symbol(name, "object").address, 16) for name in ("before", "ones", "after")}
    assert held == {"before": bytes([9, 0, 0, 0] * 4), "ones": bytes([1, 0, 0, 0] * 4), "after": bytes(16)}
    left = function("ones")
    assert left.tables == ((ONES.start, held["ones"]),)
    assert (ONES.start, ONES.stop) in left.fixed
    # The arrays in between are not constant, whatever the file says.
    assert not any(first <= address < end for first, end in left.fixed for address in (0x500020, 0x500040, 0x500050))


@pytest.mark.parametrize("name", ["ones", "ones on AArch64", "one", "pair", "pair on AArch64", "pair into the next"])
def test_variables_next_to_constants_are_proved(name):
    assert outcome(name).verdict == EQUIVALENT, outcome(name).reason


@pytest.mark.parametrize("name", ["nine", "zero"])
def test_the_file_does_not_say_what_a_variable_holds(name):
    """The file has nines for one of them and zeros for the other. A caller may have written something else there."""
    found = outcome(name)
    assert found.verdict == DIFFERENT and not found.counterexample.doubt
    assert found.counterexample.mismatch.what == "return value"


def test_a_constant_that_is_not_one_makes_a_difference(tmp_path):
    """The contents of the table matter. In this copy of the program, the third word of the constants is five."""
    data = bytearray((BUILD / X86 / "fixed").read_bytes())
    segment = next(s for s in image.load(bytes(data)).segments if s.address == ONES.start)
    data[segment.offset + 8] = 5
    (tmp_path / "fixed").write_bytes(data)
    asked = described((X86, "fixed", "add_ones"), (X86, "fixed", "add_one"), {}, PLACES)
    changed = image.load(bytes(data)).sha256
    for side in ("left", "right"):
        asked[side] |= {"binary": str(tmp_path / "fixed"), "sha256": changed}
    found = verdict(lambda: from_mapping(asked, ROOT))
    assert found.verdict == DIFFERENT and not found.counterexample.doubt
    assert "byte 8 of after" in found.reason


def test_a_store_may_cross_into_the_next_array_but_not_into_constants():
    for name in ("pair into constants", "pair into constants, seen"):
        found = outcome(name)
        assert (found.verdict, found.kind) == (UNDECIDED, "safety")
        assert re.search(r"store of 8 bytes at \+0x\w+ touches 0x500030, outside the public region", found.reason)
    # The same store into an array that may be written is fine, and it does happen in the runs.
    problem = outcome("pair into the next").problem
    sample = Sample("crossing", "chosen", {"I": 3, "V": 0x1122334455667788}, {r.name: bytes(16) for r in problem.contract.regions}, seed="crossing")
    touches, trace = touched(problem, 0, sample)
    assert trace.status == RETURNED
    assert [(t.writes, t.address, t.size) for t in touches if t.region == PUBLIC] == [(True, 0x50004C, 8)]
    for replay in engine_runs("pair into the next", sample, ("unicorn", "native")):
        assert replay.result == AGREES, replay.detail


def test_a_displacement_does_not_say_which_array_an_access_is_about():
    """The compiler reaches the first array with a negative index from its end, which is where the constants start.

    So each of the two loads may be about either. The lifter turns each into two, and whatever the
    index is, exactly one of them happens.
    """
    left = function("ones")
    (events,) = [block.events for block in left.blocks.values() if any(e.region == CONSTANTS for e in block.events)]
    loads = [e for e in events if isinstance(e, Load)]
    assert [(e.at, e.region) for e in loads] == [(at, region) for at in ("+0x10", "+0x16") for region in (CONSTANTS, PUBLIC)]
    for in_table, elsewhere in (loads[:2], loads[2:]):
        assert in_table.address is elsewhere.address
        for index in (*range(-40, 41), 1 << 63, (1 << 63) - 1):
            state = {"rax": index % 2**64}
            address = evaluate(in_table.address, state)
            inside = address in ONES and address + 3 in ONES
            assert (evaluate(in_table.guard, state), evaluate(elsewhere.guard, state)) == (inside, not inside)
    # In a run, the first load reads the variables and the second the constants, and no address is used twice.
    sample = Sample("once", "chosen", {}, {r["name"]: bytes(16) for r in PLACES}, seed="once")
    touches, _ = touched(outcome("ones").problem, 0, sample)
    steps = [(0x10, PUBLIC, 0x500020), (0x16, CONSTANTS, 0x500030), (0x1C, PUBLIC, 0x500040)]
    wanted = [(f"+{at:#x}", region, first + 4 * i) for i in range(4) for at, region, first in steps]
    assert [(t.at, t.region, t.address) for t in touches if t.region != STACK] == wanted


# -------------------------------------------- what an access may rely on (6.3, N03)


@pytest.mark.parametrize("name", ["peek", "peek, seen", "peek, then trap"])
def test_a_later_check_does_not_excuse_an_earlier_load(name):
    """The bad index is noticed after the load. The value is dropped, or the program ends, but the load has happened."""
    found = outcome(name)
    assert (found.verdict, found.kind) == (UNDECIDED, "safety")
    symbol = CASES[name]().left.symbol
    assert re.match(rf"safety failure in {symbol} with .*: load of 4 bytes at \+0x\w+ touches 0x\w+, outside the public region", found.reason)
    at = re.search(r"at (\+0x\w+) touches", found.reason)[1]
    ahead = [line for block in function(name).blocks.values() for line in block.instructions if int(line[0], 16) < int(at, 16)]
    assert not any(text.startswith(("cmp", "ud2")) for _, text in ahead)


def test_the_check_before_a_load_does():
    """With the check first, or with a promise about the index, the same load is safe."""
    found = outcome("peek with a good index")
    assert found.verdict == EQUIVALENT, found.reason
    asked = [c for c in found.attempt.checked if c.obligation.kind == "safety" and "public" in c.obligation.purpose]
    assert {c.obligation.refs["side"] for c in asked} == {"L", "R"}


def test_a_question_about_a_load_mentions_nothing_that_happens_later():
    """The path up to the load is all that it takes for granted. That the load works, or what follows it, is not on the list."""
    found = outcome("peek with a good index")
    for checked in found.attempt.checked:
        asked = checked.obligation
        if asked.kind != "safety":
            continue
        party = found.problem.parties["LR".index(asked.refs["side"])]
        path, block = asked.refs["path"], party.function.blocks[asked.refs["block"]]
        assert path[-1] == asked.refs["block"]
        # One line for every step of the path so far, and none for a way out of the block with the load.
        assert len(asked.run) <= len(path) - 1
        later = {e.result.param for e in block.events[asked.refs["event"] :] if isinstance(e, Load)}
        used = {name.partition(".")[2] for a in (*asked.run, asked.goal) for name in variables(a.term)}
        assert not later & used


def test_an_access_that_is_skipped_neither_happens_nor_faults():
    """With an index out of range the second function never loads, and neither does the emulator."""
    problem = outcome("peek").problem
    sample = Sample("skipped", "chosen", {"P": 0x20000000000, "N": 2, "I": 2}, {"p": bytes(8)}, seed="skipped")
    touches, trace = touched(problem, 1, sample)
    assert trace.status == RETURNED and not [t for t in touches if t.region == PUBLIC]
    left, right = engine_runs("peek", sample)
    assert right.result == AGREES, right.detail
    assert right.record["loads"] == 1  # the return address
    # The first function does load, and the emulator objects to it just like the lifted run.
    assert left.result == AGREES and "load of 4 bytes at 0x20000000008 is outside the allowed memory" in left.detail


def test_one_instruction_with_two_accesses():
    """``push qword ptr [rdi]`` loads from the caller's memory and stores on the stack. The order and both places count."""
    found = outcome("through the stack")
    assert found.verdict == EQUIVALENT, found.reason
    events = found.problem.parties[0].function.blocks["+0x0"].events[:2]
    assert [(type(e), e.at, e.region, e.size if isinstance(e, Load) else 8) for e in events] == [
        (Load, "+0x0", PUBLIC, 8),
        (Store, "+0x0", STACK, 8),
    ]
    assert events[1].value is events[0].result
    asked = [c.obligation.refs for c in found.attempt.checked if c.obligation.kind == "safety" and c.obligation.refs["side"] == "L"]
    assert {(r["instruction"], r["event"]) for r in asked} >= {("+0x0", 0), ("+0x0", 1)}
    sample = Sample("order", "chosen", {"P": 0x20000000000}, {"p": bytes(range(1, 9))}, seed="order")
    touches, _ = touched(found.problem, 0, sample)
    assert [(t.at, t.region, t.writes) for t in touches[:2]] == [("+0x0", PUBLIC, False), ("+0x0", STACK, True)]
    assert all(replay.result == AGREES for replay in engine_runs("through the stack", sample, ("unicorn", "native")))


def test_accesses_that_overlap_in_part():
    """Eight bytes in and four bytes out, at any two places. The other function does the same byte by byte, on either processor."""
    for name in ("wide", "wide on AArch64"):
        assert outcome(name).verdict == EQUIVALENT, outcome(name).reason
    problem, value, before = outcome("wide").problem, 0x8877665544332211, bytes(range(100, 164))
    for i, j in itertools.product(range(12), repeat=2):
        after = before[:i] + value.to_bytes(8, "little") + before[i + 8 :]
        sample = Sample(f"{i}-{j}", "chosen", {"P": 0x20000000003, "I": i, "J": j, "V": value}, {"p": before}, seed="wide")
        for side in (0, 1):
            _, trace = touched(problem, side, sample)
            assert trace.last.registers["rax"] & 0xFFFFFFFF == int.from_bytes(after[j : j + 4], "little")
            assert bytes(trace.last.memory[PUBLIC][0x20000000003 + n] for n in range(64)) == after


# ----------------------------------------------- the end of the address space (N03)


def test_an_array_may_end_right_before_the_last_word_of_memory():
    """The two loops stop at the same place only because no array wraps around. That is proved for all addresses up to the top."""
    for name in ("clear", "clear on AArch64"):
        assert outcome(name).verdict == EQUIVALENT, outcome(name).reason
    problem = outcome("clear on AArch64").problem
    base, count = 2**64 - 4 - 4 * 5, 5
    sample = Sample("top", "chosen", {"P": base, "N": count}, {"p": b"\xff" * 20}, seed="top")
    touches, trace = touched(problem, 1, sample)
    assert trace.status == RETURNED
    assert [t.address for t in touches if t.region == PUBLIC] == [base + 4 * i for i in range(count)]
    allowed = [
        bool(evaluate(a.term, {"P": p, "N": n}))
        for p, n in ((base, 5), (base, 6), (2**64 - 4, 1), (2**64 - 4, 0))
        for a in problem.assumptions()
        if "wrap around" in a.note
    ]
    assert allowed == [True, False, False, True]


def test_an_emulator_that_has_these_addresses_agrees():
    left, right = engine_runs("clear on AArch64", Sample("top", "chosen", {"P": 2**64 - 0x2000, "N": 5}, {"p": b"\xff" * 20}, seed="top"))
    assert (left.result, right.result) == ("skipped", AGREES), (left.detail, right.detail)
    assert "unicorn cannot use the address" in left.detail


# ------------------------------------------- stores that come later (6.3, N06)


def test_a_total_that_reaches_memory_only_at_the_end():
    """Between the loops' rounds the two memories differ at the total, and only there. At the end they are equal everywhere."""
    for name in ("total", "total on AArch64"):
        found = outcome(name)
        assert found.verdict == EQUIVALENT, found.reason
        facts = [fact for some in found.attempt.refined.invariants.values() for fact in some]
        assert "public memory is equal, but for 4 bytes at [L.rdi]" in {fact.text for fact in facts}


def test_a_lost_store_is_found():
    found = outcome("total lost")
    assert found.verdict == DIFFERENT and not found.counterexample.doubt
    assert " of total is " in found.reason


def test_a_total_that_lies_in_the_array_it_adds_up():
    """Then the order of loads and stores matters after all, and nobody said that it is not so."""
    found = outcome("total overlaps")
    assert found.verdict == DIFFERENT and not found.counterexample.doubt
    inputs = found.counterexample.pair.sample.inputs
    assert -4 < inputs["T"] - inputs["P"] < 4 * inputs["N"]


def test_memory_is_compared_at_every_address():
    """The address in a goal about memory is a variable that no assumption mentions."""
    for name in ("five", "ones", "total"):
        found = outcome(name)
        goals = [c.obligation for c in found.attempt.checked if c.obligation.goal and WITNESS in postorder(c.obligation.goal.term)]
        assert any(o.kind == "exit" or "observ" in o.purpose or "every byte" in o.purpose for o in goals), {o.kind for o in goals}
        for asked in goals:
            assert not any(WITNESS in postorder(a.term) for a in asked.known)


# ------------------------------------------------------------- in the evidence


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    """The evidence for three of the proofs. One looks up constants, in one an instruction has two accesses, and in one a function is late with a store."""
    folder = tmp_path_factory.mktemp("memory")
    for name in ("ones", "through the stack", "total"):
        bundle.write(outcome(name), CASES[name](), folder / name.replace(" ", "-"))
    return folder


def relift(some, side):
    party = getattr(some.case, side)
    return lift.lift(party.binary, party.symbol, party.abi, some.problem.parties[side == "right"].function.image[0], some.case.contract)


@pytest.mark.parametrize("name", ["ones", "through-the-stack", "total"])
def test_the_evidence_holds_the_same_functions_and_survives_a_full_recheck(saved, name, bitwuzla):
    folder = saved / name
    made = outcome(name.replace("-", " "))
    for side, party in zip(("left", "right"), made.problem.parties, strict=True):
        text = json.loads((folder / "functions" / f"{side}.json").read_text())
        assert Function.from_json(text, party.abi.registers).to_json() == party.function.to_json()
    report = recheck(folder, bitwuzla, lifter=relift)
    assert report.accepted and report.regenerated, report.problems


def resealed(saved, name, folder, change):
    """A copy of a bundle with one change to the left function and a manifest that fits."""
    shutil.copytree(saved / name, folder)
    path = folder / "functions" / "left.json"
    text = json.loads(path.read_text())
    change(text)
    path.write_text(json.dumps(text))
    manifest = json.loads((folder / "manifest.json").read_text())
    manifest["files"]["functions/left.json"] = bundle.digest(path)
    (folder / "manifest.json").write_text(json.dumps(manifest))
    return folder


def test_another_place_for_the_second_access_is_noticed(saved, tmp_path, bitwuzla):
    """Both accesses have the address of one instruction. The event says which of them was changed."""

    def change(text):
        (event,) = [e for e in text["blocks"]["+0x0"]["events"] if e["kind"] == "store"]
        event["region"] = PUBLIC

    report = recheck(resealed(saved, "through-the-stack", tmp_path / "changed", change), bitwuzla, lifter=relift)
    assert not report.accepted
    assert any("block +0x0, event 1, which is at +0x0" in problem for problem in report.problems), report.problems


def test_another_table_of_constants_is_noticed(saved, tmp_path, bitwuzla):
    def change(text):
        ((first, contents),) = text["tables"]
        text["tables"] = [[first, "02" + contents[2:]]]

    report = recheck(resealed(saved, "ones", tmp_path / "changed", change), bitwuzla, lifter=relift)
    assert not report.accepted
    assert any("another tables" in problem for problem in report.problems), report.problems


# --------------------------------------- the scalar control for fixed arrays (2)

#: Where the linker script of the TSVC programs puts the arrays of 128 words that s112 uses.
A, B, WORDS = 0x601080, 0x601280, 128


@pytest.fixture(scope="module")
def s112():
    return prepare_case(PLDI19 / "s112-llvm.toml")


def chosen(problem, count, seed):
    """Every byte of both arrays is there, and none of them is zero."""
    draw = random.Random(seed)
    contents = {name: bytes(draw.randrange(1, 256) for _ in range(4 * WORDS)) for name in "ab"}
    inputs = {i.name: draw.getrandbits(64) for i in problem.contract.inputs} | {"Rdi": count}
    return Sample(f"{count}-{seed}", "chosen", inputs, contents, seed="s112", background=0x5A)


def kernel(count, contents):
    """``for (i = 8 * count - 1; i >= 1; i--) a[i] = a[i-1] + b[i];`` with every access that this takes."""
    a, b = ([int.from_bytes(contents[name][4 * i : 4 * i + 4], "little") for i in range(WORDS)] for name in "ab")
    steps = []
    for i in range(8 * count - 1, 0, -1):
        a[i] = (a[i - 1] + b[i]) % 2**32
        steps += [(False, B + 4 * i, 4), (False, A + 4 * (i - 1), 4), (True, A + 4 * i, 4)]
    return b"".join(word.to_bytes(4, "little") for word in a), steps


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("count", [0, 1, 15])
def test_the_scalar_kernel_agrees_with_its_source_and_two_engines(s112, count, seed):
    case, problem = s112
    sample = chosen(problem, count, seed)
    after, steps = kernel(count, sample.contents)
    for side in (0, 1):
        touches, trace = touched(problem, side, sample)
        assert trace.status == RETURNED
        # The very words, widths and order of the source.
        assert [(t.writes, t.address, t.size) for t in touches if t.region == PUBLIC] == steps
        heap = trace.last.memory[PUBLIC]
        assert bytes(heap[A + i] for i in range(4 * WORDS)) == after
        assert bytes(heap[B + i] for i in range(4 * WORDS)) == sample.contents["b"]
        assert all(heap[address] == 0x5A for address in (*range(A - 64, A), *range(B + 4 * WORDS, B + 4 * WORDS + 64)))
    for replay in engines.replay_on(("unicorn", "native"), (case.left.binary, case.right.binary))(problem, sample):
        assert replay.result == AGREES, replay.detail  # Unicorn's accesses are compared one by one
        assert replay.output.changed == {A + i: byte for i, byte in enumerate(after) if byte != sample.contents["a"][i]}
        if replay.engine == "unicorn":
            rounds = len(steps) // 3
            assert (replay.record["loads"], replay.record["stores"]) == (2 * rounds + 1, rounds)


#: Registers of each side at the start of the round for i = 5.
ROUND = {"L.rax": 5}, {"R.rdx": 20, "R.rcx": A + 16}


@pytest.mark.parametrize("side", [0, 1])
def test_a_load_reads_the_initial_contents_of_the_right_array(s112, side):
    """On symbols, the word that a round stores is the sum of two words of the memory it began with, one from each array."""
    party, state = s112[1].parties[side], ROUND[side]
    runner = Runner(party.function, party.label, party.abi.registers)
    loop = next(n for n, b in party.function.blocks.items() if any(isinstance(e, Store) and e.region == PUBLIC for e in b.events))
    visit = runner.visit((loop,))
    assert [(a.kind, evaluate(a.address, state)) for a in visit.accesses] == [("load", B + 20), ("load", A + 16), ("store", A + 20)]
    (after,) = {state.memory[PUBLIC] for _, state in visit.exits.values()}
    draw = random.Random(7)
    before = HeapValue({address: draw.randrange(256) for address in (*range(A, A + 512), *range(B, B + 512))})
    heap = evaluate(after, {**state, f"{party.label}.{PUBLIC}": before})
    assert word(heap, A + 20) == (word(before, B + 20) + word(before, A + 16)) % 2**32
    assert all(heap[address] == before[address] for address in range(A, B + 512) if address not in range(A + 20, A + 24))


def word(memory, address):
    return int.from_bytes(bytes(memory[address + i] for i in range(4)), "little")


def test_a_load_sees_the_store_before_it():
    """This kernel never reads what it wrote, so another function shows this: eight bytes in and four of them out."""
    party = outcome("wide").problem.parties[0]
    visit = Runner(party.function, party.label, party.abi.registers).visit(("+0x0",))
    assert [a.kind for a in visit.accesses if a.region == PUBLIC] == ["store", "load"]
    result = next(state for _, state in visit.exits.values()).registers["rax"]
    draw, base = random.Random(3), 0x20000000000
    for i, j in itertools.product(range(4), range(12)):
        value = draw.getrandbits(64)
        before = HeapValue({base + n: draw.randrange(256) for n in range(32)})
        after = before.stored(base + i, *value.to_bytes(8, "little"))
        state = dict.fromkeys(variables(result), 0) | {"L.rdi": base, "L.rsi": i, "L.rdx": j, "L.rcx": value, "L.public": before}
        assert evaluate(result, state) & 0xFFFFFFFF == word(after, base + j)


# Three faults that the comparison above has to catch.


def replayed(s112, sample, change=None, lifted_from=None):
    """What Unicorn says about the left side, if its lifted code is changed or was run from other contents."""
    case, problem = s112
    left, right = problem.parties
    if change:
        text = json.loads(json.dumps(left.function.to_json()))
        change(text)
        left = dataclasses.replace(left, function=Function.from_json(text, left.abi.registers))
    problem = Problem(problem.contract, left, right)
    _, trace = touched(problem, 0, lifted_from or sample)
    job = engines.Job(problem, left, sample, prepare(problem, left, sample), case.left.binary, trace)
    return engines._compare(job, engines.lifted(job), engines.unicorn(job))


def test_a_moved_array_is_noticed(s112):
    """The lifted code looks for the second array one array further on, as if the linker had put it there."""

    def change(text):
        (event,) = [e for b in text["blocks"].values() for e in b["events"] if f"{B:016x}" in e["address"]]
        event["address"] = event["address"].replace(f"{B:016x}", f"{B + 0x200:016x}")

    sample = chosen(s112[1], 1, 0)
    assert replayed(s112, sample) == ""
    assert f"a load from {B + 0x200 + 28:#x} when lifted and a load from {B + 28:#x} here" in replayed(s112, sample, change)


def test_guessed_contents_are_noticed(s112):
    sample = chosen(s112[1], 1, 0)
    guessed = dataclasses.replace(sample, contents={**sample.contents, "b": bytes(4 * WORDS)})
    assert re.search(r"the byte at 0x6010\w\w is 0x\w\w when lifted and 0x\w\w here", replayed(s112, sample, lifted_from=guessed))


def test_a_missing_output_is_noticed(s112):
    def change(text):
        for block in text["blocks"].values():
            if gone := [n for n, e in enumerate(block["events"]) if e["kind"] == "store"]:
                del block["events"][gone[0]]
                for leave in block["exits"]:
                    leave["after"] = len(block["events"])

    found = replayed(s112, chosen(s112[1], 1, 0), change)
    assert f"a load from {B + 24:#x} when lifted and a store to {A + 28:#x} here" in found
