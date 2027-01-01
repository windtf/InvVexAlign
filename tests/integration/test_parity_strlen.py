"""The paper's string length functions, with a limit on what they may read (4.3, 6.3, N04).

The authors' claim lets both functions read anywhere, and it stays as it is. Next to it stands a
strict one, about a string in a piece of memory that ends where a word ends.
"""

import hashlib
import json
import tomllib

import pytest
from building import BENCHMARKS, PLDI19, prepare_case

from invexalign.execution import engines, image
from invexalign.model.case import load
from invexalign.model.machine import PUBLIC, RETURNED, UNSAFE, Load
from invexalign.model.traces import Sample
from invexalign.proof.outcome import DIFFERENT, EQUIVALENT, UNDECIDED
from invexalign.run import run
from invexalign.smt.terms import variables

STRICT = BENCHMARKS / "strict"
CLAIM = "strlen-strict"
SHORT, SKIPPED, ANYWHERE, BARE = (f"{CLAIM}-{suffix}" for suffix in ("one-short", "skipped-zero", "any-address", "no-padding"))
PAGE = 4096
#: Where the memory of the tests ends, unless they need another place: at the last byte of a page, with nothing behind it.
END = 0x10040000


def first_zero(memory):
    return memory.index(0)


def sample(memory, start=None):
    """A test in which the string's memory ends where a page ends."""
    start = END - len(memory) if start is None else start
    return Sample("chosen", "chosen", {"S": start, "Room": len(memory)}, {"string": memory}, seed="strlen", background=0xA5)


@pytest.fixture(scope="module")
def prepared():
    return {name: prepare_case(STRICT / f"{name}.toml") for name in (CLAIM, SHORT, SKIPPED, ANYWHERE, BARE)}


@pytest.fixture(scope="module")
def verdicts(bitwuzla):
    """The outcome of each case. A case is only run if a test asks for it."""
    found = {}

    def verdict(name):
        if name not in found:
            # The test runs alone show what is wrong with these two. If they did not, a search for a proof would take half an hour.
            limits = {"steps": 1, "timeout_ms": 2000} if name in (SHORT, SKIPPED) else {}
            found[name] = run(load(STRICT / f"{name}.toml"), bitwuzla, jobs=3, **limits)
        return found[name]

    return verdict


def replays(prepared, name, some, wanted=("lifted", "unicorn", "native")):
    case, problem = prepared[name]
    return engines.replay_on(wanted, (case.left.binary, case.right.binary))(problem, some)


# ---------------------------------------------------------- the authors' claim


def test_the_historical_claim_has_no_region_and_no_condition():
    """Both functions are the paper's, they may read anywhere, and nobody says what a string looks like."""
    case = tomllib.loads((PLDI19 / "strlen.toml").read_text())
    assert (case["left"]["symbol"], case["right"]["symbol"]) == ("func_2", "func_1")
    assert case["left"]["sha256"] == case["right"]["sha256"] == hashlib.sha256((BENCHMARKS / "binaries" / "strlen-gcc-O1").read_bytes()).hexdigest()
    assert case["contract"]["profile"] == "historical" and not case["contract"].keys() & {"assume", "regions", "buffer"}


def test_the_historical_claim_is_tested_with_and_without_an_empty_string():
    given = json.loads((BENCHMARKS / "states" / "strlen.json").read_text())["states"]
    firsts = []
    for state in given:
        cells = {int(at, 16) + n: byte for at, held in state["memory"].items() for n, byte in enumerate(bytes.fromhex(held))}
        firsts.append(cells[int(state["inputs"]["Rdi"], 16)])
    assert any(firsts) and not all(firsts)


# ------------------------------------------------------------- the strict cases


def test_neither_function_is_told_how_much_memory_there_is(prepared):
    for case, problem in prepared.values():
        assert case.contract.profile == "strict" and [i.name for i in case.contract.passed] == ["S"]
        assert all(party.arguments == {"S": "rdi"} for party in problem.parties)
        assert not any("Room" in name for party in problem.parties for name in variables(*party.function.terms))


def chosen():
    for state in json.loads((BENCHMARKS / "states" / "strlen-strict.json").read_text())["states"]:
        start = state["inputs"]["S"]
        yield state["name"], int(start, 16), bytes.fromhex(state["memory"][start])


def test_the_strings_have_every_start_and_every_place_of_the_zero():
    """All 64 pairs, empty and longer strings, zeros and other bytes behind the end, and earlier and later zeros."""
    found = [(at % 8, (at + first_zero(memory)) % 8, first_zero(memory), memory) for _, at, memory in chosen()]
    every = {(start, place) for start in range(8) for place in range(8)}

    def pairs(kind):
        return {(start, place) for start, place, length, memory in found if kind(length, memory)}

    assert {start for start, _, length, _ in found if length == 0} == {*range(8)}
    assert pairs(lambda length, memory: length >= 40) == every
    # Another zero can come behind the first, even two words later, and so can any other byte.
    assert pairs(lambda length, memory: memory.count(0) > 1) == pairs(lambda length, memory: len(memory) - length > 16) == every
    assert pairs(lambda length, memory: any(memory[length:]) and memory.count(0) == 1) == {pair for pair in every if pair[1] < 7}
    assert all((at + len(memory)) % 8 == 0 and 0 in memory[-8:] for _, at, memory in chosen())


# ------------------------------------------------- N04, the length is the right one


@pytest.mark.parametrize("start", range(8))
def test_n04_both_functions_find_the_first_zero(prepared, start):
    """The last word ends where a page ends, and the next page does not exist. So the processor would notice a load that goes too far."""
    for name, at, memory in chosen():
        if at % 8 != start:
            continue
        for replay in replays(prepared, CLAIM, sample(memory)):
            assert replay.result == engines.AGREES, (name, replay)
            assert replay.output.values == {"return value": first_zero(memory)} and not replay.output.changed, (name, replay)


@pytest.mark.parametrize("length", [100, 1021, 4099])
def test_n04_a_longer_string(prepared, length):
    memory = bytes(1 + n % 255 for n in range(length)) + b"\0" + bytes([7]) * (-(length + 1) % 8)
    for replay in replays(prepared, CLAIM, sample(memory)):
        assert (replay.result, replay.output.values) == (engines.AGREES, {"return value": length}), replay


# ---------------------------------------------------------------- N04, the proof


def test_n04_the_two_functions_are_equal_and_read_nothing_else(verdicts):
    outcome = verdicts(CLAIM)
    assert (outcome.verdict, outcome.reason) == (EQUIVALENT, f"all {len(outcome.attempt.checked)} obligations hold")
    # The proof says of each load of a whole word that all eight bytes are there.
    loads = [c.obligation for c in outcome.attempt.checked if c.obligation.purpose.startswith("R's 8-byte load at +0x48 stays in the public region")]
    assert len({obligation.node for obligation in loads}) >= 2
    # It also shows that the claim is about empty strings, and about more memory than any test had.
    admitted = [c.obligation.purpose for c in outcome.attempt.checked if c.obligation.kind == "entry"]
    assert any("an empty string" in purpose for purpose in admitted) and any("more memory than any test has" in purpose for purpose in admitted)


# ------------------------------------------------------- N04, the wrong versions


@pytest.mark.parametrize(("name", "place"), [(SHORT, 3), (SKIPPED, 2)])
def test_n04_a_wrong_length_is_found(prepared, verdicts, name, place):
    """One version is a byte short for some strings, and the other does not see the zero at one place in a word."""
    outcome = verdicts(name)
    assert outcome.verdict == DIFFERENT
    shown = outcome.counterexample
    memory, start = shown.pair.sample.contents["string"], shown.pair.sample.inputs["S"]
    length = first_zero(memory)
    assert (start + length) % 8 == place and start % 8 + length >= 8
    independent = {(r.side, r.engine): r.output.values["return value"] for r in shown.replays if r.independent and r.result == engines.AGREES}
    left, right = independent["left", "unicorn"], independent["right", "unicorn"]
    assert left == length
    assert right == length - 1 if name == SHORT else right > length and memory[right] == 0


# -------------------------------------------------- N04, a word that is not all there


@pytest.mark.parametrize("name", [ANYWHERE, BARE])
def test_n04_a_last_word_that_is_not_all_there(prepared, verdicts, name):
    """The lengths are right, so this is about nothing but the bytes that a load may touch."""
    outcome = verdicts(name)
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "safety")
    assert "safety failure in func_1 with S = " in outcome.reason and "load of 8 bytes at +0x48 touches " in outcome.reason
    pair = next(p for p in outcome.pairs if p.right.status == UNSAFE)
    end = pair.sample.inputs["S"] + pair.sample.inputs["Room"]
    assert f"touches {end:#x}, outside the public region" in pair.right.detail
    assert pair.left.status == RETURNED


def test_n04_the_processor_notices_that_word_as_well(prepared):
    """At the end of a page, the version that reads words at any address is stopped by a real fault."""
    memory = b"abc\0"
    found = {(r.side, r.engine): r for r in replays(prepared, ANYWHERE, sample(memory), ("unicorn", "native"))}
    assert found["left", "native"].output.values == {"return value": 3}
    assert all(r.output is None for (side, _), r in found.items() if side == "right"), found
    assert "signal 11" in found["right", "native"].detail and f"{END:#x}" in found["right", "native"].detail
    # In the middle of a page nothing happens, and the length is right.
    calm = b"abc\0" + bytes(4)
    assert {r.output.values["return value"] for r in replays(prepared, ANYWHERE, sample(calm, END - 8), ("unicorn", "native"))} == {3}


def test_the_wrong_versions_differ_from_the_paper_in_one_place():
    original = image.load((BENCHMARKS / "binaries" / "strlen-gcc-O1").read_bytes())
    for name in (SHORT, SKIPPED, ANYWHERE):
        wrong = image.load(load(STRICT / f"{name}.toml").right.binary.read_bytes())
        assert {(s.name, s.address, s.size) for s in original.symbols} == {(s.name, s.address, s.size) for s in wrong.symbols}
        for ours, theirs in zip(original.segments, wrong.segments, strict=True):
            changed = [ours.address + n for n, pair in enumerate(zip(ours.contents, theirs.contents, strict=True)) if pair[0] != pair[1]]
            symbol = original.symbol("func_1")
            inside = [at for at in changed if symbol.address <= at < symbol.address + symbol.size]
            assert not inside or inside[-1] - inside[0] < 4
            # The linker's hash of the whole file is the only other thing.
            assert {*changed} - {*inside} <= {*range(0x400284, 0x400298)}


def test_the_word_loads_are_the_only_ones_that_go_beyond_the_zero(prepared):
    """What a proof has to show: func_2 reads single bytes, and func_1 whole words as well."""
    _, problem = prepared[CLAIM]
    sizes = [{e.size for block in p.function.blocks.values() for e in block.events if isinstance(e, Load) and e.region == PUBLIC} for p in problem.parties]
    assert sizes == [{1}, {1, 8}]
