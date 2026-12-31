"""Inputs and results in any register, part of a register or condition flag, and memory as the original tool sees it.

A command line of the original says ``--def_in { %ah %cf }`` and ``--live_out { %xmm0 %zf }``. A case
file of schema 2 can say the same. It can also say that a condition is about the memory at entry, that
nobody looks at memory afterwards, or that both functions run on one stack that is memory like any
other. A historical contract does not have to name the memory that a function uses, even if the code has
the address. The programs are in fixtures/src/places.c, and what each contract allows is in the names.
"""

import copy
import dataclasses
import functools
import json
import shutil

import pytest
from building import ARM, ROOT, X86, above_the_code, away_from_the_code, described

import invexalign.verify as verify_module
from invexalign import bundle, isa
from invexalign.case import CaseError, MemoryPlan, from_mapping
from invexalign.confirm import AGREES, DISAGREES, SKIPPED
from invexalign.engines import replay_on
from invexalign.lift import IMAGE_BASES, lift
from invexalign.recheck import recheck
from invexalign.replay import rerun
from invexalign.run import run
from invexalign.solver import find_bitwuzla
from invexalign.terms import evaluate
from invexalign.traces import BLIND, HELD_OUT, TRAINING, Sample, complete
from invexalign.verify import DIFFERENT, EQUIVALENT, UNDECIDED
from invexalign.witness import allowed_samples

ANY = {"profile": "historical"}
CROSS = (X86, ARM)


def pair(left, right, inputs, results=None, on=(X86, X86), regions=(), **contract):
    """What the case file says. A side is a symbol, where its inputs are, where its results are, and what else it overwrites."""
    contract |= {"results": results} if results else {}
    data = described(*((on[n], "places.so", side[0]) for n, side in enumerate((left, right))), {}, list(regions), **contract)
    data["contract"]["inputs"] = inputs
    for name, (_, arguments, *more) in (("left", left), ("right", right)):
        data[name] |= {"arguments": arguments, **{key: value for key, value in zip(("results", "clobbers"), more, strict=False) if value}}
    return data


XY, XYC = {"X": 64, "Y": 64}, {"X": 64, "Y": 64, "C": 1}
TWO, ARM_TWO = {"X": "rdi", "Y": "rsi"}, {"X": "x0", "Y": "x1"}
FLAGS = {"C": "cf", "P": "pf", "A": "af", "Z": "zf", "S": "sf", "O": "of"}
ARM_FLAGS = {"N": "nf", "Z": "zf", "C": "cf", "V": "vf"}
HALVES, SWAPPED = {"A": "al", "B": "ah"}, {"First": "al", "Second": "ah"}
LANES, WIDE = {"A": "xmm0", "B": "xmm1"}, {"A": "ymm0", "B": "ymm1"}
WORD = "(concat (concat (select memory (bvadd P #x0000000000000003)) (select memory (bvadd P #x0000000000000002)))"
WORD += " (concat (select memory (bvadd P #x0000000000000001)) (select memory P)))"
IN_MEMORY = [{"name": "word", "base": "P", "count": 1, "stride": 4}]


def adding(right, places, **more):
    return pair(("add_with_carry", {**TWO, "C": "cf"}), (right, places), XYC, returns=64, **more)


def flags(right, places=None, on=(X86, X86)):
    names, arguments = (FLAGS, TWO) if on[0] == X86 else (ARM_FLAGS, ARM_TWO)
    return pair(("compare", arguments, names), (right, arguments, places or names), XY, dict.fromkeys(names, 1), on=on)


def halves(right, inputs=None, results=None):
    return pair(("swap_halves", HALVES, SWAPPED), (right, inputs or HALVES, results or SWAPPED), {"A": 8, "B": 8}, {"First": 8, "Second": 8})


def lanes(right, left="add_lanes", places=LANES, there=None, bits=128, on=(X86, X86)):
    there = there or places
    sides = (left, places, {"Sum": places["A"]}), (right, there, {"Sum": there["A"]})
    return pair(*sides, {"A": bits, "B": bits}, {"Sum": bits}, on=on)


def framed(left, right, inputs=None, **more):
    arguments = {"X": "rdi"} if inputs else {}
    return pair((left, arguments), (right, arguments), inputs or {}, returns=64, **ANY, **more)


def loading(right, regions=IN_MEMORY, conditions=(("it is five", f"(= {WORD} #x00000005)"),), **more):
    return pair(("load_a_word", {"P": "rdi"}), (right, {"P": "rdi"}), {"P": 64}, returns=32, regions=regions, assume=dict(conditions), **more)


def anywhere(left, right, inputs=None, returns=64, there=None, **more):
    """Memory that no region names."""
    arguments = {name: register for name, register in zip(inputs or {}, ("rdi", "rsi"), strict=False)}
    return pair((left, arguments), (right, there or arguments), inputs or {}, **({"returns": returns} if returns else {}), **ANY, **more)


def a_byte(right, clobbers=(), place="bl"):
    """A byte as the result, in a register that the caller wants back."""
    return pair(("a_byte_in_rax", {"X": "edi"}, {"Low": "al"}), (right, {"X": "edi"}, {"Low": place}, [*clobbers]), {"X": 32}, {"Low": 8})


def a_word(right, place, clobbers=()):
    """The same for AArch64."""
    return pair(("a_byte_in_rax", {"X": "edi"}, {"Low": "eax"}), (right, {"X": "w0"}, {"Low": place}, [*clobbers]), {"X": 32}, {"Low": 32}, on=CROSS)


ONE = {"X": 64}
SMALL_WORD, SIX = ("it is small", f"(bvult {WORD} #x00000008)"), ("it is six", f"(= {WORD} #x00000006)")
SHIFT = {"X": "edi", "N": "esi"}

PROVED = {
    "a carry that comes in a flag or in a register": adding("add_and_a_bit", {**TWO, "C": "dl"}),
    "a carry on both processors": adding("add_with_carry", {**ARM_TWO, "C": "cf"}, on=CROSS),
    "all six flags": flags("compare_again"),
    "all four flags of AArch64": flags("compare_again", on=(ARM, ARM)),
    "flags or registers": pair(
        ("compare", TWO, {"Below": "cf", "Equal": "zf"}), ("compare_in_registers", TWO, {"Below": "al", "Equal": "ah"}), XY, {"Below": 1, "Equal": 1}
    ),
    "flags on both processors": pair(
        ("compare", TWO, {"Z": "zf", "S": "sf", "O": "of"}), ("compare", ARM_TWO, {"Z": "zf", "S": "nf", "O": "vf"}), XY, dict.fromkeys("ZSO", 1), on=CROSS
    ),
    "a flag that may stay as it was": pair(
        *[("shift_and_carry", {**SHIFT, "Old": "cf"}, {"C": "cf"})] * 2, {"X": 32, "N": 32, "Old": 1}, {"C": 1}
    ),
    "both halves of ax": halves("rotate_halves"),
    "both halves of bx, for a function that does nothing": halves("nothing", {"A": "bl", "B": "bh"}, {"First": "bh", "Second": "bl"}),
    "a result in rbx": pair(("twice_in_rbx", {"X": "rdi"}, {"Twice": "rbx"}, ["rbx"]), ("twice_in_rax", {"X": "rdi"}, {"Twice": "rax"}), ONE, {"Twice": 64}),
    "a byte in rbx, and the rest as it was": a_byte("a_byte_in_rbx"),
    "a byte in rbx, which is given up": a_byte("a_byte_and_zeros_in_rbx", ["rbx"]),
    "a word in x19, and the rest as it was": a_word("a_word_in_x19", "w19"),
    "a word in v8, and the rest as it was": a_word("a_word_in_v8", "s8"),
    "rbx given up": pair(("twice_and_a_lost_register", {"X": "rdi"}, {}, ["rbx"]), ("twice_in_rax", {"X": "rdi"}), ONE, returns=64),
    "vectors": lanes("add_lanes_again"),
    "vectors on both processors": lanes("add_lanes", there={"A": "q0", "B": "q1"}, on=CROSS),
    "vectors of 256 bits": lanes("add_wide_lanes_again", "add_wide_lanes", WIDE, bits=256),
    "memory that nobody looks at": pair(
        ("double_with_a_note", TWO), ("double_without_a_note", TWO), XY, returns=64, memory="ignored", assume=away_from_the_code("X"), **ANY
    ),
    "what the caller has on a common stack": framed("load_from_the_caller", "load_by_another_register", frames="shared"),
    "a word left in a private frame": framed("leave_a_word_below", "leave_nothing_below", ONE),
    "a word left on a common stack, which nobody looks at": framed("leave_a_word_below", "leave_nothing_below", ONE, frames="shared", memory="ignored"),
    "a frame by way of another register": framed("store_and_load", "leave_nothing_below", ONE, frames="shared", memory="ignored"),
    "a word whose value is known": loading("just_five"),
    "a word whose value is known, somewhere": loading("just_five", (), **ANY),
    "a load from an address in the code": anywhere("load_global", "load_global_by_pointer"),
    "a load from an address in the code on both processors": anywhere("load_global", "load_global", on=CROSS),
    "a store to an address in the code": anywhere("store_global", "store_global_in_halves", ONE, None),
    "a load by way of a segment": anywhere("load_by_fs", "load_by_fs_in_halves", {"P": 64}),
    "a store by way of a segment": anywhere("store_by_gs", "store_by_gs_in_halves", {"P": 64, "X": 64}, None, assume=above_the_code("P")),
}  # fmt: skip

DIFFER = {
    "a byte has more than the one bit": (adding("add_and_a_byte", {**TWO, "C": "dl"}), "return value"),
    "the carry is lost": (adding("add_without_carry", {**TWO, "C": "cf"}), "return value"),
    "the carry is lost on AArch64": (adding("add_without_carry", {**ARM_TWO, "C": "cf"}, on=CROSS), "return value"),
    "the flags of the opposite comparison": (flags("compare_other_way"), "C"),
    "the flags of the opposite comparison on AArch64": (flags("compare_other_way", on=(ARM, ARM)), "N"),
    "carry and borrow": (pair(("compare", TWO, {"C": "cf"}), ("compare", ARM_TWO, {"C": "cf"}), XY, {"C": 1}, on=CROSS), "C"),
    "one half of ax": (halves("copy_a_half"), "Second"),
    "lanes of another size": (lanes("add_long_lanes"), "Sum"),
    "lanes of another size on AArch64": (lanes("add_long_lanes", there={"A": "q0", "B": "q1"}, on=CROSS), "Sum"),
    "the upper half of a vector": (lanes("add_half_the_lanes", "add_wide_lanes", WIDE, bits=256), "Sum"),
    "memory that somebody looks at": (pair(("double_with_a_note", TWO), ("double_without_a_note", TWO), XY, returns=64, **ANY), "the byte at"),
    "another word of the caller": (framed("load_from_the_caller", "load_further_up", frames="shared"), "return value"),
    "a word left on a common stack": (framed("leave_a_word_below", "leave_nothing_below", ONE, frames="shared"), "the byte at"),
    "a word with another value": (loading("just_six"), "return value"),
    "a word whose value is not known": (loading("just_five", conditions=[SMALL_WORD]), "return value"),
    "a load from the next address": (anywhere("load_global", "load_the_next_global"), "return value"),
    "a store of only one half": (anywhere("store_global", "store_half_a_global", ONE, None), "the byte at"),
    "a load without the segment": (anywhere("load_by_fs", "load_by_no_segment", {"P": 64}), "return value"),
    "a load by way of the other segment": (anywhere("load_by_fs", "load_by_gs", {"P": 64}), "return value"),
    "a store by way of the other segment": (anywhere("store_by_gs", "store_by_fs", {"P": 64, "X": 64}, None), "the byte at"),
}

OPEN = {
    "the flags that the caller left": (pair(*[("add_with_carry", TWO)] * 2, XY, returns=64), "unsupported", "undefined-flag-CF at +0x0"),
    "a flag that a shift may leave alone": (pair(*[("shift_and_carry", SHIFT, {"C": "cf"})] * 2, {"X": 32, "N": 32}, {"C": 1}), "unsupported", "CF at +0x4"),
    "a register that the caller wants back": (
        pair(("twice_and_a_lost_register", {"X": "rdi"}), ("twice_in_rax", {"X": "rdi"}), ONE, returns=64), "output", "L preserves rbx"
    ),
    "the right byte in rbx, and the rest is lost": (a_byte("a_byte_and_zeros_in_rbx"), "output", "R preserves bits 8 to 63 of rbx"),
    "the right word in x19, and the rest is lost": (a_word("a_word_and_zeros_in_x19", "w19"), "output", "R preserves bits 32 to 63 of x19"),
    "the right word in v8, and the rest is lost": (a_word("a_word_and_zeros_in_v8", "s8"), "output", "R preserves bits 32 to 63 of d8"),
    "a private stack is not the caller's": (framed("load_from_the_caller", "load_by_another_register"), "safety", "outside the stack"),
    "a word with two values": (loading("just_five", conditions=[("it is five", f"(= {WORD} #x00000005)"), SIX]), "contract", "vacuous"),
}  # fmt: skip


@functools.cache
def outcome(name):
    data = PROVED.get(name) or (DIFFER.get(name) or OPEN[name])[0]
    return run(from_mapping(data, ROOT), find_bitwuzla(), jobs=3, engines=("lifted", "unicorn", "native"))


@pytest.mark.parametrize("name", PROVED)
def test_equal_functions_are_proved(name):
    found = outcome(name)
    assert found.verdict == EQUIVALENT, found.reason
    assert {p.sample.split for p in found.pairs} >= ({TRAINING, HELD_OUT, BLIND} if found.problem.contract.inputs else {TRAINING})


@pytest.mark.parametrize("name", DIFFER)
def test_different_functions_are_told_apart(name):
    found, what = outcome(name), DIFFER[name][1]
    assert found.verdict == DIFFERENT, found.reason
    example = found.counterexample
    assert not example.doubt and example.mismatch.what.startswith(what)
    # Every engine that knows these instructions has run both functions and has seen the same results.
    agree = {(r.engine, r.side) for r in example.replays if r.result == AGREES}
    skipped = {(r.engine, r.side): r.detail for r in example.replays if r.result == SKIPPED}
    assert len(agree) + len(skipped) == 6 and {side for engine, side in agree if engine != "lifted"} == {"left", "right"}
    # Unicorn does not know AVX. It stops at some of it, and we stop it at the rest. The other processor may be missing, and a process of
    # its own cannot have every address.
    reasons = {"unicorn": ("AVX", "does not know one of the instructions"), "native": ("not installed", "address")}
    assert all(any(words in detail for words in reasons[engine]) for (engine, _), detail in skipped.items()), skipped


@pytest.mark.parametrize("name", OPEN)
def test_what_the_contract_leaves_open_is_not_proved(name):
    (_, kind, words), found = OPEN[name], outcome(name)
    assert (found.verdict, found.kind) == (UNDECIDED, kind) and words in found.reason, found.reason


# ------------------------------------------------------------------- the tests


def test_the_solver_finds_tests_that_a_narrow_condition_allows():
    """No random word is five, so all of these tests come from the solver. They still differ in everything else."""
    found = outcome("a word whose value is known")
    samples = [p.sample for p in found.pairs]
    assert all(s.id.startswith(f"{s.split}-asked-") for s in samples) and {s.split for s in samples} == {TRAINING, HELD_OUT, BLIND}
    assert all(s.contents["word"] == bytes((5, 0, 0, 0)) for s in samples)
    assert len({s.inputs["P"] for s in samples}) == len({s.inputs["P"] % 8 for s in samples}) == 8
    for pair_of_runs in found.pairs:
        start = pair_of_runs.environment(("L", "R"), 0, 0)
        assert all(evaluate(fact.term, start) for fact in found.problem.at_entry)


def in_one_place():
    """The same with a condition that leaves one address and one word. Only the two stacks can still be anywhere."""
    data = copy.deepcopy(PROVED["a word whose value is known"])
    data["contract"].setdefault("assume", {})["in one place"] = "(= P #x0000000000010000)"
    return run(from_mapping(data, ROOT), find_bitwuzla(), jobs=3, engines=("lifted", "unicorn"))


def test_no_input_from_the_solver_is_in_two_sets():
    """8.1.1: as the contract leaves so little, all tests have the same input in the same place. But no two start from the same state."""
    samples = [p.sample for p in in_one_place().pairs]
    assert {s.split for s in samples} == {TRAINING, HELD_OUT, BLIND} and all(s.id.startswith(f"{s.split}-asked-") for s in samples)
    assert {(s.inputs["P"], s.contents["word"]) for s in samples} == {(0x10000, bytes((5, 0, 0, 0)))}
    stacks = {(s.registers["L.rsp"], s.registers["R.rsp"]) for s in samples}
    assert len(stacks) == len({complete(s) for s in samples}) == len(samples)


def test_if_the_solver_finds_the_same_input_again_it_is_used_once(monkeypatch):
    """Here it finds the inputs of the training set once more for the held-out set, and again for the blind one."""
    first = []

    def again(problem, runs, split, *arguments):
        first.extend([] if first else allowed_samples(problem, runs, split, *arguments))
        return [dataclasses.replace(sample, id=sample.id.replace(TRAINING, split), split=split) for sample in first]

    monkeypatch.setattr(verify_module, "allowed_samples", again)
    found = in_one_place()
    assert found.verdict == EQUIVALENT, found.reason
    assert first and [p.sample for p in found.pairs] == first and {s.split for s in first} == {TRAINING}


@pytest.mark.parametrize("place", ["al", "bl", "bh"])
def test_a_byte_as_the_result_does_not_give_up_its_register(place):
    """The finding of the review. Only the place of the result changes, and nobody says anything about rbx."""
    assert "rbx" in from_mapping(a_byte("a_byte_in_rbx", place=place), ROOT).right.abi.callee_saved


@pytest.mark.parametrize(("clobbers", "place", "bits", "kept", "changed"), [
    ([], "al", 8, ["rbx"], []),
    ([], "bl", 8, ["bits 8 to 63 of rbx"], ["bits 0 to 7 of rbx"]),
    ([], "bh", 8, ["bits 0 to 7 of rbx", "bits 16 to 63 of rbx"], ["bits 8 to 15 of rbx"]),
    ([], "rbx", 8, ["bits 8 to 63 of rbx"], ["bits 0 to 7 of rbx"]),
    ([], "ebx", 1, ["bits 1 to 63 of rbx"], ["bit 0 of rbx"]),
    (["rbx"], "bl", 8, [], ["rbx"]),
    (["rbx"], "rbx", 64, [], ["rbx"]),
    (["rbx"], "al", 8, [], ["rbx"]),
])  # fmt: skip
def test_a_result_takes_its_own_bits_and_no_others(clobbers, place, bits, kept, changed):
    """The caller gets every other bit back, unless the case says that the function may change the whole register."""
    data = a_byte("a_byte_in_rbx", clobbers, place)
    data["contract"]["results"], data["left"]["results"] = {"Low": bits}, {"Low": "rax"}
    abi = from_mapping(data, ROOT).right.abi
    others = [name for name in isa.SYSV.callee_saved if name != "rbx"]
    assert [*abi.preserved] == [*kept, *others] and abi.exceptions == changed


@pytest.mark.parametrize(("place", "bits", "name", "on"), [
    ("rbx", 64, "rbx", (X86, X86)), ("r12", 64, "r12", (X86, X86)), ("x19", 64, "x19", CROSS), ("d8", 64, "d8", CROSS), ("q8", 128, "d8", CROSS),
])  # fmt: skip
def test_a_result_as_wide_as_the_register_has_to_say_that_it_is_given_up(place, bits, name, on):
    """Nothing would be left for the caller to have back, and that is no accident that a case file may hide."""
    sides = ("nothing", {}, {"All": "xmm0"}), ("nothing", {}, {"All": place})
    data = pair(*sides, {}, {"All": bits}, on=on)
    with pytest.raises(CaseError, match=rf"right\.clobbers must name {name}, which carries a result and which \w+ asks the function to preserve"):
        from_mapping(data, ROOT)
    data["right"]["clobbers"] = [name]
    abi = from_mapping(data, ROOT).right.abi
    assert name not in abi.preserved and abi.exceptions == [name]


def test_the_claim_says_what_a_function_may_change():
    lines = {name: [line for line in _assumptions(outcome(name)) if "may change" in line] for name in PROVED if "rbx" in name or "x19" in name}
    asked = "which its calling convention tells a function to preserve."
    assert lines == {
        "a result in rbx": [f"L may change rbx, {asked}"],
        "a byte in rbx, and the rest as it was": [f"R may change bits 0 to 7 of rbx, {asked}"],
        "a byte in rbx, which is given up": [f"R may change rbx, {asked}"],
        "a word in x19, and the rest as it was": [f"R may change bits 0 to 31 of x19, {asked}"],
        "rbx given up": [f"L may change rbx, {asked}"],
    }
    assert not any("may change" in line for line in _assumptions(outcome("vectors")))


@pytest.mark.parametrize("engine", ["unicorn", "native"])
def test_a_replay_looks_at_the_bits_that_a_result_leaves_alone(engine):
    """Here the lifted code has the right byte and the wrong idea of the rest of rbx. A real run says so."""
    case = from_mapping(PROVED["a byte in rbx, and the rest as it was"], ROOT)
    left, right = (lift(side.binary, side.symbol, side.abi, base, case.contract) for side, base in zip((case.left, case.right), IMAGE_BASES, strict=True))
    wrong = lift(case.right.binary, "a_byte_and_zeros_in_rbx", case.right.abi, IMAGE_BASES[1], case.contract)
    sample = Sample("one", HELD_OUT, {"X": 0x1234}, {}, seed="places")
    replayer = replay_on([engine], (case.left.binary, case.right.binary))
    assert [found.result for found in replayer(case.problem(left, right), sample)] == [AGREES, AGREES]
    found = replayer(case.problem(left, dataclasses.replace(right, blocks=wrong.blocks)), sample)[1]
    assert found.result == DISAGREES and found.detail.startswith("bits 8 to 63 of rbx is 0x0 when lifted and "), found.detail


def test_an_address_over_the_end_of_memory_is_nobody_s_business():
    """An access there faults, and the historical claim is about runs without faults. Half of all corner cases are such addresses."""
    found = outcome("memory that nobody looks at")
    assert all(p.sample.inputs["X"] <= 2**64 - 8 for p in found.pairs)
    assert "No access faults because of where it goes. Whether both functions stay in the named memory is a separate claim." in _assumptions(found)
    assert "Nobody looks at memory afterwards. Only the results in registers are compared." in _assumptions(found)


def _assumptions(found):
    return list(bundle.model(found.problem))


# ---------------------------------------------------------------- the evidence

KEPT = [
    "a carry that comes in a flag or in a register",
    "all six flags",
    "both halves of ax",
    "a byte in rbx, and the rest as it was",
    "a word in v8, and the rest as it was",
    "vectors on both processors",
    "what the caller has on a common stack",
    "a word whose value is known",
    "the flags of the opposite comparison",
    "carry and borrow",
    "one half of ax",
    "lanes of another size on AArch64",
    "another word of the caller",
    "a word left on a common stack",
    "a word with another value",
]


def relift(some, side):
    party = getattr(some.case, side)
    return lift(party.binary, party.symbol, party.abi, some.problem.parties[side == "right"].function.image[0], some.case.contract)


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    folder = tmp_path_factory.mktemp("places")

    @functools.cache
    def one(name):
        data = PROVED.get(name) or DIFFER[name][0]
        place = folder / str(KEPT.index(name))
        bundle.write(outcome(name), from_mapping(data, ROOT), place)
        return place

    return one


@pytest.mark.parametrize("name", [name for name in KEPT if name in PROVED])
def test_the_evidence_survives_a_full_recheck(saved, name, bitwuzla):
    report = recheck(saved(name), bitwuzla, lifter=relift)
    assert report.accepted and report.regenerated, report.problems


@pytest.mark.parametrize("name", [name for name in KEPT if name in DIFFER])
def test_a_saved_difference_can_be_run_again(saved, name):
    again = rerun(bundle.read(saved(name)), ("lifted", "unicorn", "native"))
    assert not again.problems and not again.doubt
    assert {r.side for r in again.replays if r.result == AGREES and r.independent} == {"left", "right"}


def test_a_result_somewhere_else_is_another_theorem(saved, tmp_path, bitwuzla):
    """Someone who moves a result to another flag and seals the evidence again is found out by the questions themselves."""
    folder = shutil.copytree(saved("all six flags"), tmp_path / "changed")
    case = json.loads((folder / "case.json").read_text())
    for name in ("left", "right"):
        case[name]["results"] |= {"C": "zf", "Z": "cf"}
    (folder / "case.json").write_text(json.dumps(case, indent=2))
    manifest = json.loads((folder / "manifest.json").read_text())
    manifest["files"]["case.json"] = bundle.digest(folder / "case.json")
    (folder / "manifest.json").write_text(json.dumps(manifest))
    report = recheck(folder, bitwuzla)
    assert not report.accepted and any("is not the query" in problem for problem in report.problems), report.problems


# --------------------------------------------------------------- the case file

GOOD = PROVED["a carry that comes in a flag or in a register"]


def change(path, value):
    def changed(data):
        *parents, last = path.split(".")
        for key in parents:
            data = data[key]
        data[last] = value

    return changed


REFUSED = {
    "the stack pointer": (change("left.arguments.X", "rsp"), "rsp has a use of its own"),
    "a register for bookkeeping": (change("left.arguments.C", "cc_op"), "cc_op"),
    "no such flag": (change("left.arguments.C", "vf"), "not a register of x86_64"),
    "a number in a flag": (change("left.arguments.X", "zf"), "holds 1 bits"),
    "two inputs in one place": (change("left.arguments", {"X": "rax", "Y": "rsi", "C": "ah"}), "not a free argument register"),
    "one flag for two inputs": (change("contract.inputs", {"X": 64, "Y": 1, "C": 1}), "must be"),
    "an odd width": (change("contract.inputs.C", 2), "1, 8, 16, 32, 64, 128 or 256 bits"),
    "true for a width": (change("contract.inputs.C", True), "bits wide"),
    "results that the contract does not name": (change("left.results", {"Z": "zf"}), "must name a register for each of nothing"),
    "a result without a place": (change("contract.results", {"Z": 1}), "must name a register for each of Z"),
    "a clobber that nobody misses": (change("left.clobbers", ["rcx"]), "does not ask a function to preserve rcx"),
    "a common stack under a strict contract": (change("contract.frames", "shared"), "only a historical contract"),
    "memory that a strict contract forgets": (change("contract.memory", "ignored"), "only a historical contract"),
    "no such way to have a stack": (change("contract.frames", "common"), "private or shared"),
    "a condition on memory with a wrong address": (change("contract.assume", {"x": "(= (select memory C) #x05)"}), "assume"),
}


@pytest.mark.parametrize("name", REFUSED)
def test_a_wrong_place_is_refused(name):
    data = copy.deepcopy(GOOD)
    if name == "one flag for two inputs":
        data["left"]["arguments"]["Y"] = "cf"
        REFUSED[name] = (REFUSED[name][0], "not a free argument register")
    alter, message = REFUSED[name]
    alter(data)
    with pytest.raises(CaseError, match=message):
        from_mapping(data, ROOT)


def test_the_first_schema_knows_none_of_this():
    """Its functions keep to the calling convention, and a case file that asks for more is wrong."""
    data = json.loads(json.dumps(GOOD)) | {"schema": 1}
    data["contract"] = {"inputs": XY, "returns": 64}
    data["left"]["arguments"], data["right"]["arguments"] = dict(TWO), {**TWO, "X": "rax"}
    with pytest.raises(CaseError, match=r"right\.arguments\.X: rax is not a free argument register"):
        from_mapping(data, ROOT)
    data["right"]["arguments"] = dict(TWO)
    assert from_mapping(data, ROOT).contract.outputs[0].bits == 64
    for alter in (change("contract.inputs.X", 1), change("contract.results", {}), change("left.results", {}), change("left.clobbers", [])):
        wrong = copy.deepcopy(data)
        alter(wrong)
        with pytest.raises(CaseError, match=r"8, 16, 32 or 64 bits|unknown setting"):
            from_mapping(wrong, ROOT)


def test_every_part_of_a_register_has_a_name():
    """The names are those of the manuals and of the original's command line."""
    flags = {name: isa.SYSV.find(name) for name in FLAGS.values()}
    assert {name: (p.register, p.low, p.width) for name, p in flags.items()} == {
        name: ("flags", bit, 1) for name, bit in (("cf", 0), ("pf", 2), ("af", 4), ("zf", 6), ("sf", 7), ("of", 11))
    }
    assert [(p.low, p.width) for p in map(isa.SYSV.find, ("rax", "eax", "ax", "al", "ah", "xmm3", "ymm3"))] == [
        (0, 64), (0, 32), (0, 16), (0, 8), (8, 8), (0, 128), (0, 256),
    ]  # fmt: skip
    assert [isa.AAPCS64.find(name).low for name in ARM_FLAGS.values()] == [31, 30, 29, 28]
    place = isa.SYSV.find("ah")
    assert place.of(0x1234) == 0x12 and place.put(0x1234, 0xFFAB) == 0xAB34


@pytest.mark.parametrize("name", ["all six flags", "both halves of ax", "what the caller has on a common stack", "a word whose value is known", "vectors"])
def test_the_bounded_mode_refuses_what_it_does_not_know(name):
    found = run(dataclasses.replace(from_mapping(PROVED[name], ROOT), memory=MemoryPlan("bounded", 16)), find_bitwuzla())
    assert (found.verdict, found.kind) == (UNDECIDED, "bounded") and "bounded memory mode" in found.reason
