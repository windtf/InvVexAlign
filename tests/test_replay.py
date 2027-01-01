"""What a replay runs, and when it confirms a difference.

The first part is about the program in memory: both files are loaded at one distance from where
they were linked, which is no distance at all for the TSVC executables. The second part takes
every reason away, one after the other, for which two runs may count as a difference.
"""

import dataclasses
import hashlib
import json
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tomllib

import oracle
import pytest
import samples
import transfer

import cases
from invexalign import bundle, engines, image, lift, native, tracing
from invexalign.case import from_mapping, load
from invexalign.cli import main
from invexalign.confirm import AGREES, DISAGREES, SKIPPED, Replay, doubt, unwatched
from invexalign.contract import RETURN_VALUE
from invexalign.machine import PUBLIC
from invexalign.outcome import Outcome, Settings
from invexalign.run import run
from invexalign.solver import find_bitwuzla
from invexalign.traces import Output, Sample, compare, observe
from invexalign.verify import DIFFERENT, UNDECIDED, judge

ROOT = pathlib.Path(__file__).resolve().parents[1]
#: Entry points, text and constants of the two reviewed builds, and where the old loader put the text.
ENTRIES, TEXT, ONES, OLD_TEXT = (0x603066, 0x6030B0), 0x603000, 0x601A80, 0xC03000


@pytest.fixture(scope="module")
def s000():
    return transfer.prepared(cases.CASES / "s000-gcc.toml")


@pytest.fixture(scope="module")
def wrong_lane():
    return transfer.prepared(cases.CASES / "s000-gcc-wrong-lane.toml")


def control(count=1):
    """The input for which the reviewers worked out by hand what the mutant does wrong."""
    return Sample("control", "chosen", dict.fromkeys(("Rsi", "Rdx", "Rcx"), 0) | {"Rdi": count}, {"a": bytes(512), "b": bytes(512)}, seed="control")


def loadable(data):
    """The parts of a file that get mapped, read with struct from the tables of the ELF standard."""
    (table,), (size, count) = struct.unpack_from("<Q", data, 0x20), struct.unpack_from("<HH", data, 0x36)
    found = []
    for number in range(count):
        kind, flags, offset, address, _, length, memory, _ = struct.unpack_from("<IIQQQQQQ", data, table + number * size)
        if kind == 1:
            found.append((address, data[offset : offset + length].ljust(memory, b"\0"), flags))
    return sorted(found)


def held(loaded):
    """Every byte of a loaded program, by address."""
    return {area.address + i: byte for area in (*loaded.fixed, *loaded.variables) for i, byte in enumerate(area.data)}


# ---------------------------------------------------------- one load bias (6.2)


@pytest.mark.parametrize("side", [0, 1])
def test_an_executable_stays_where_it_was_linked(s000, side):
    case, problem = s000
    party, binary = problem.parties[side], (case.left, case.right)[side].binary
    loaded = engines.program(party, binary)
    assert (loaded.record["load bias"], loaded.record["entry point"]) == ("0x0", hex(ENTRIES[side]))
    parts = loadable(binary.read_bytes())
    assert min(address for address, _, _ in parts) == 0x600000
    wanted = {address + i: byte for address, contents, _ in parts for i, byte in enumerate(contents)}
    assert held(loaded) == wanted
    (code,) = [area for area in loaded.fixed if area.access & engines.EXECUTE]
    assert code.address == TEXT and not code.access & engines.WRITE
    assert OLD_TEXT not in held(loaded)
    if side == 1:  # the packed loop has constants on a page with variables, and only they are fixed
        (ones,) = [area for area in loaded.fixed if area.address <= ONES < area.address + len(area.data)]
        assert ones.data[:16] == (1).to_bytes(4, "little") * 4 and not ones.access & engines.WRITE
        assert any(area.address // 4096 == ONES // 4096 for area in loaded.variables)


def test_the_first_instruction_of_s000_is_fetched_at_its_linked_address(s000):
    case, problem = s000
    found = engines.replay_on(("unicorn",), (case.left.binary, case.right.binary))(problem, control())
    for replay, entry in zip(found, ENTRIES, strict=True):
        assert replay.result == AGREES, replay.detail
        stretches = [tuple(int(end, 16) for end in stretch.split("-")) for stretch in replay.record["executed"]]
        assert any(first <= entry <= last for first, last in stretches)
        assert all(TEXT <= first <= last < TEXT + 0x1000 for first, last in stretches)


BASES = (0x400000, 0x10000000, 0x7A5000000000)


@pytest.mark.parametrize("base", BASES, ids=hex)
@pytest.mark.parametrize("name", oracle.ISAS)
def test_a_relocatable_image_moves_as_a_whole(name, base):
    case = load(ROOT / "cases" / "mix-cross.toml")
    side = case.left if case.left.abi.isa == name else case.right
    binary = side.binary
    file = image.load(binary.read_bytes())
    function = lift.lift(binary, side.symbol, side.abi, base)
    assert function.address == base + file.symbol(side.symbol).address
    problem = dataclasses.replace(case, left=side, right=side).problem(function, function)
    loaded = engines.program(problem.parties[0], binary)
    assert int(loaded.record["load bias"], 16) == base
    parts = loadable(binary.read_bytes())
    pointers = {r.address + i for r in file.relocations if r.dynamic for i in range(8)}
    wanted = {base + address + i: byte for address, contents, _ in parts for i, byte in enumerate(contents) if address + i not in pointers}
    assert {a: b for a, b in held(loaded).items() if a - base not in pointers} == wanted
    names = [i.name for i in problem.contract.inputs]
    for number in range(4):
        values = dict(zip(names, (0x1234567 * (number + 1), 0x89ABCDEF ^ number << 20), strict=True))
        found = engines.replay_on(("unicorn", "native"), (binary, binary))(problem, Sample(f"at-{number}", "chosen", values, seed="moved"))
        for replay in found:
            if replay.result == SKIPPED:  # QEMU itself lies at one of these places
                assert replay.engine == "native" and oracle.runner(name) != []
                assert "taken by the emulator" in replay.detail or "is not installed" in replay.detail
                continue
            assert replay.result == AGREES, replay.detail
            assert replay.output.values[RETURN_VALUE] & 0xFFFFFFFF == oracle.expected_value(side.symbol, *values.values())


def test_an_address_that_is_taken_in_one_process_may_be_free_in_the_next(monkeypatch):
    """Linux puts a stack of its own at a random place in each new process. Now and then a state has its memory there."""
    if oracle.runner("x86_64") != []:
        pytest.skip("this needs an x86-64 processor")
    code, stack, back = 0x10000000, 0x7FFF00000000, 0x600000000000
    add = native.Area(code, bytes.fromhex("488d0437c3"), native.READ | native.EXECUTE)  # lea rax, [rdi + rsi]; ret
    areas, start = [add, native.Area(stack, back.to_bytes(8, "little"))], subprocess.run
    registers = dict.fromkeys(samples.GENERAL, 0) | {"rsp": stack, "rdi": 3, "rsi": 4}
    for unlucky, enough in ((0, True), (native._STARTS - 1, True), (native._STARTS, False)):
        tried = []

        def run(command, unlucky=unlucky, tried=tried, **options):
            tried.append(command)
            if len(tried) <= unlucky:
                return subprocess.CompletedProcess(command, native._NO_ROOM, b"", b"")
            return start(command, **options)

        with monkeypatch.context() as patch:
            patch.setattr(native.subprocess, "run", run)
            if enough:
                assert native.call("x86_64", areas, registers, code, back).registers["rax"] == 7
            else:
                with pytest.raises(native.Unavailable, match="some address that the function needs is taken"):
                    native.call("x86_64", areas, registers, code, back)
        assert len(tried) == min(unlucky + 1, native._STARTS)


def test_the_old_loader_is_caught(wrong_lane, monkeypatch):
    """It added the first address of the image to addresses that already had it, so the text came to lie at 0xc03000."""
    case, problem = wrong_lane
    party = problem.parties[0]
    monkeypatch.setattr(image.Image, "lowest", property(lambda self: 0))
    with pytest.raises(engines.Skip, match="cannot be loaded at 0x600000"):
        engines.program(party, case.left.binary)
    # Even for an image that could be moved, the function is not where it was lifted.
    read = image.load
    monkeypatch.setattr(image, "load", lambda data: dataclasses.replace(read(data), kind="ET_DYN"))
    with pytest.raises(engines.Skip, match="is not the code that was lifted"):
        engines.program(party, case.left.binary)
    outcome = concluded(case, problem, control())
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "unconfirmed")


# --------------------------------------------- the same program, byte for byte


def concluded(case, problem, sample, wanted=("lifted", "unicorn"), binaries=None):
    """What the verifier makes of one input, whatever it would have found by itself."""
    outcome = Outcome(UNDECIDED, "", "", problem, Settings(find_bitwuzla()))
    pair = observe(problem, sample, engines.BLOCKS)
    assert compare(problem, pair), "without a difference there is nothing to confirm"
    judge(outcome, [pair], engines.replay_on(wanted, binaries or (case.left.binary, case.right.binary)))
    return outcome


def test_the_control_is_confirmed(wrong_lane):
    case, problem = wrong_lane
    outcome = concluded(case, problem, control())
    assert outcome.verdict == DIFFERENT
    found = outcome.counterexample.mismatch
    assert (found.address, found.left, found.right) == (0x60108C, 1, 0)


def altered(tmp_path, binary, address, byte):
    """A copy of a program file in which one mapped byte is another."""
    data = bytearray(binary.read_bytes())
    segment = image.load(bytes(data)).segment(address)
    data[segment.offset + address - segment.address] ^= byte
    path = tmp_path / f"{binary.name}-altered"
    path.write_bytes(data)
    return path


def test_other_code_is_not_run(wrong_lane, tmp_path):
    case, problem = wrong_lane
    other = altered(tmp_path, case.right.binary, problem.parties[1].function.address + 3, 0x40)
    outcome = concluded(case, problem, control(), binaries=(case.left.binary, other))
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "unconfirmed")
    assert "s000 in s000-gcc-wrong-lane-altered is not the code that was lifted" in outcome.reason


def test_a_changed_constant_contradicts_the_lifted_code(wrong_lane, tmp_path):
    """The lifter had taken four ones from the image. The engine reads what the file holds. The mutant moves each by a lane."""
    case, problem = wrong_lane
    other = altered(tmp_path, case.right.binary, ONES + 4, 0x06)
    outcome = concluded(case, problem, control(), binaries=(case.left.binary, other))
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "replay")
    assert "unicorn disagree about the right function: the byte at 0x601080 is 0x01 when lifted and 0x07 here" in outcome.reason


@pytest.mark.parametrize("engine", ["unicorn", "native"])
def test_what_only_a_full_loader_fills_in_has_no_known_value(wrong_lane, monkeypatch, engine):
    case, problem = wrong_lane
    read = image.load
    loose = image.Relocation(ONES + 8, 6, "somewhere_else", 0, dynamic=True)  # R_X86_64_GLOB_DAT
    monkeypatch.setattr(image, "load", lambda data: dataclasses.replace(read(data), relocations=(loose,)))
    outcome = concluded(case, problem, control(), wanted=("lifted", engine))
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "unconfirmed")
    assert "only a full loader fills in" in outcome.reason


def test_a_pointer_in_a_moved_image_moves_with_it():
    file = image.load((oracle.BUILD / "x86_64" / "mix.so").read_bytes())
    place = next(s for s in file.segments if s.writable).address
    moved = dataclasses.replace(file, relocations=(image.Relocation(place, 8, "", 0x1234, dynamic=True),))  # R_X86_64_RELATIVE
    for bias in (0, 0x400000):
        mapped, unknown = moved.mapped(bias)
        contents = next(data for segment, data in mapped if segment.address == place)
        assert int.from_bytes(contents[:8], "little") == 0x1234 + bias and not unknown


@pytest.mark.parametrize(
    ("address", "size", "writes", "says"),
    [
        (ONES, 16, False, ""),
        (ONES, 16, True, "store of 16 bytes at 0x601a80 hits code or constants"),
        (ONES - 8, 16, True, "store of 16 bytes at 0x601a78 hits code or constants"),
        (0x601A80 + 0x60, 16, True, ""),
        (0x603066, 1, True, "store of 1 bytes at 0x603066 hits code or constants"),
        (0x601080, 16, True, ""),
    ],
)
def test_every_access_of_the_engine_is_held_against_image_and_contract(s000, address, size, writes, says):
    """The constants share a page with variables, so permissions of whole pages would not notice."""
    case, problem = s000
    party, sample = problem.parties[1], control()
    setup = engines.prepare(problem, party, sample)
    watched = engines._Watch(engines.Job(problem, party, sample, setup, case.right.binary, None), engines.program(party, case.right.binary))
    watched.saw(address, size, writes)
    assert watched.stray == says


# ------------------------------------------- a witness that needs a far byte (N08)

FAR = {
    "schema": 2,
    "name": "far-byte",
    "contract": {
        # One function stores a zero at I and loads from J. The other one only loads. So the results
        # differ if J is close to I and some byte there is not zero, 100 elements into the buffer.
        "inputs": {"B": 64, "I": 32, "J": 32, "V": 32},
        "returns": 32,
        "assume": {
            "the store lies far into the buffer": "(and (bvule #x00000064 I) (bvule I #x000000fc))",
            "the load lies far into the buffer": "(and (bvule #x00000064 J) (bvule J #x000000fc))",
            "the word to store is zero": "(= V #x00000000)",
        },
        "buffer": {"base": "B", "count": 256, "stride": 1, "align": 1, "observable": False},
    },
    "tests": {"values": {"I": [100], "J": [200], "V": [0]}},
}


def far_case():
    side = tomllib.loads((ROOT / "cases" / "overlap-x86.toml").read_text())["left"]
    return from_mapping(FAR | {"left": side, "right": {**side, "symbol": "store_if"}}, ROOT / "cases")


@pytest.fixture(scope="module")
def far(bitwuzla, tmp_path_factory):
    """The evidence of a difference that no test hits, because the words of all tests lie apart."""
    case = far_case()
    outcome = run(case, bitwuzla)
    folder = tmp_path_factory.mktemp("far") / "bundle"
    bundle.write(outcome, case, folder)
    assert outcome.verdict == DIFFERENT, outcome.reason
    return folder


def saved(folder):
    return json.loads((folder / "counterexample.json").read_text())


def forged(folder, tmp_path, change):
    """A copy with another counterexample, and with fresh hashes for all files."""
    copy = tmp_path / "forged"
    shutil.copytree(folder, copy)
    data = saved(folder)
    change(data)
    (copy / "counterexample.json").write_text(json.dumps(data))
    files = (p for p in copy.rglob("*") if p.is_file() and p.name != "manifest.json")
    listing = json.loads((copy / "manifest.json").read_text())
    listing["files"] = {p.relative_to(copy).as_posix(): bundle.digest(p) for p in files}
    (copy / "manifest.json").write_text(json.dumps(listing))
    return copy


def far_word(data):
    """Offset and contents of the word that the witness is about."""
    place = int(data["inputs"]["J"], 16)
    return place, bytes.fromhex(data["contents"])[place : place + 4]


def test_the_solver_finds_an_input_that_needs_a_byte_beyond_the_first_24(far):
    data = saved(far)
    place, word = far_word(data)
    assert data["test"].startswith("found") and data["confirmed"] is True
    assert place >= 100 and any(word)
    assert len(bytes.fromhex(data["contents"])) == 256
    results = {r["engine"]: r for r in data["replayed on"] if r["side"] == "right"}
    assert int(results["unicorn"]["output"]["return value"], 16) == int.from_bytes(word, "little") != 0
    # The engine really looked there.
    first = int(data["inputs"]["B"], 16) + place
    assert f"{first:#x}-{first + 3:#x}" in results["unicorn"]["read"]


def test_the_untouched_witness_is_confirmed_again(far, tmp_path, capsys):
    copy = forged(far, tmp_path, lambda data: None)
    assert main(["replay", str(copy / "counterexample.json")]) == 0
    assert "reproduced: return value" in capsys.readouterr().out
    assert main(["recheck", str(copy), "--regenerate"]) == 0
    assert "confirmed on both sides" in capsys.readouterr().out


def without_far_word(data):
    place, _ = far_word(data)
    contents = bytearray.fromhex(data["contents"])
    contents[place : place + 4] = bytes(4)
    data["contents"] = contents.hex()


def moved(side, name, change):
    """A change of one register at entry."""

    def apply(data):
        entry = data[side]["registers at entry"]
        entry[name] = hex(change(int(entry[name], 16)))

    return apply


def said_twice(region, place):
    """A second entry for a byte that the file has already."""
    return lambda data: data.update({"further bytes": {region: {place(data): "00"}}})


def another_index(data):
    """An input that the contract does not allow, with registers that go with it."""
    data["inputs"].update(I="0x1")
    for side in ("left", "right"):
        data[side]["registers at entry"]["rsi"] = "0x1"


def seen_by(engine, change):
    """A change in what one engine says about the left function."""
    return lambda data: change(next(r for r in data["replayed on"] if (r["engine"], r["side"]) == (engine, "left")))


OTHER_ENTRY = "the run of the left function on {} has another entry for {!r} than was recorded"
OTHER_GAP = "what it calls still open is not what its own replays leave open"
DIGEST = "sha256 of all accesses"
#: What a forger may try, and the words that turn it down. Exit status 1 means that the evidence does not hold, 3 that it is no evidence.
UNREADABLE = "cannot read the counterexample"
ALTERED = {
    "the far byte": (without_far_word, 1, "the lifted functions do not differ on this input"),
    "all contents after 24 elements": (lambda d: d.update(contents=d["contents"][:48]), 3, UNREADABLE),
    "the contents of the buffer": (lambda d: d.pop("contents"), 3, UNREADABLE),
    "the difference on the right": (lambda d: d["first difference"].update(right="0x1"), 1, "and not as recorded"),
    "the difference on the left": (lambda d: d["first difference"].update(left="0x1"), 1, "and not as recorded"),
    "the place of the difference": (lambda d: d["first difference"].update(what="byte 100 of buffer", address="0x1"), 1, "and not as recorded"),
    "what one side returned": (lambda d: d["right"]["output"].update({"return value": "0x5"}), 1, "leaves something else behind"),
    "an input alone": (lambda d: d["inputs"].update(I="0x1"), 1, "was set up wrongly"),
    "an input and its registers": (another_index, 1, "the contract does not allow this input"),
    "the register of an argument": (moved("left", "rdi", lambda v: v + 8), 1, "was set up wrongly"),
    "the alignment of the stack": (moved("right", "rsp", lambda v: v + 4), 1, "the contract does not allow this input"),
    "a register left out": (lambda d: d["left"]["registers at entry"].pop("r11"), 3, "it has no value for r11 of the left function"),
    "the return address left out": (lambda d: d["right"].pop("return address"), 3, UNREADABLE),
    "the rest of the stack left out": (lambda d: d["left"].pop("every other stack byte"), 3, UNREADABLE),
    "a rule that nobody knows": (lambda d: d["left"]["every other stack byte"].update(rule="7"), 3, "is not one that we know"),
    "a byte said twice": (said_twice("public", lambda d: hex(int(d["inputs"]["B"], 16) + 7)), 3, "it has two entries for the byte at"),
    "a second return address": (said_twice("L", lambda d: d["left"]["registers at entry"]["rsp"]), 3, "it has two entries for the byte at"),
    "a load left out": (seen_by("unicorn", lambda r: r["accesses"].pop(0)), 1, OTHER_ENTRY.format("unicorn", "accesses")),
    "one load more": (seen_by("unicorn", lambda r: r.update(loads=r["loads"] + 1)), 1, OTHER_ENTRY.format("unicorn", "loads")),
    "another digest": (seen_by("unicorn", lambda r: r.update({DIGEST: "0" * 64})), 1, OTHER_ENTRY.format("unicorn", DIGEST)),
    "other code that ran": (seen_by("unicorn", lambda r: r["executed"].pop()), 1, OTHER_ENTRY.format("unicorn", "executed")),
    "another result of a run": (seen_by("unicorn", lambda r: r["output"].update({"return value": "0x5"})), 1, OTHER_ENTRY.format("unicorn", "output")),
    "a run without its engine": (seen_by("unicorn", lambda r: r.pop("engine")), 3, UNREADABLE),
    "a list that is missing without a word": (seen_by("unicorn", lambda r: r.pop("accesses")), 1, OTHER_GAP),
    "a gap that is not there": (lambda d: d.update({"still open": ["the left function"]}), 1, OTHER_GAP),
}


@pytest.mark.parametrize("name", ALTERED)
def test_an_altered_witness_is_rejected_even_with_fresh_hashes(far, tmp_path, capsys, name):
    change, status, words = ALTERED[name]
    copy = forged(far, tmp_path, change)
    assert main(["replay", str(copy / "counterexample.json")]) == status
    shown = capsys.readouterr()
    assert words in shown.out + shown.err
    assert main(["recheck", str(copy), "--regenerate"]) == 1
    shown = capsys.readouterr().out
    assert words in shown and "REJECTED" in shown


def test_an_altered_list_of_the_processor_is_rejected_when_it_runs_again(tmp_path, capsys):
    if oracle.runner("x86_64") != []:
        pytest.skip("this needs an x86-64 processor")
    case = far_case()
    outcome = run(case, find_bitwuzla(), engines=("lifted", "unicorn", "native"))
    assert outcome.verdict == DIFFERENT, outcome.reason
    bundle.write(outcome, case, tmp_path / "bundle")
    folder = forged(tmp_path / "bundle", tmp_path / "same", lambda data: None)
    assert main(["replay", "--native", str(folder / "counterexample.json")]) == 0
    folder = forged(tmp_path / "bundle", tmp_path / "other", seen_by("native", lambda r: r["accesses"].reverse()))
    capsys.readouterr()
    assert main(["replay", str(folder / "counterexample.json")]) == 0  # Unicorn knows nothing about the other run
    assert main(["replay", "--native", str(folder / "counterexample.json")]) == 1
    assert OTHER_ENTRY.format("native", "accesses") in capsys.readouterr().out


def test_another_version_of_the_emulator_may_split_a_load(far, tmp_path):
    def older(record):
        record.update(version="unicorn 2.0.0", accesses=[], loads=0)

    copy = forged(far, tmp_path, seen_by("unicorn", older))
    assert main(["replay", str(copy / "counterexample.json")]) == 0


def test_a_strict_witness_need_not_say_what_nobody_may_read(far, tmp_path):
    """Under this contract an access outside the buffer ends the run, so the other bytes can hold anything."""
    copy = forged(far, tmp_path, lambda data: data.pop("every other byte"))
    assert main(["replay", str(copy / "counterexample.json")]) == 0


def test_a_historical_witness_has_to_say_what_every_other_byte_holds(wrong_lane, tmp_path, capsys):
    case, problem = wrong_lane
    outcome = concluded(case, problem, control())
    folder = tmp_path / "bundle"
    bundle.write(outcome, case, folder)
    assert main(["replay", str(folder / "counterexample.json")]) == 0
    capsys.readouterr()
    copy = forged(folder, tmp_path, lambda data: data.pop("every other byte"))
    assert main(["replay", str(copy / "counterexample.json")]) == 3
    assert "it does not say what memory holds outside the regions" in capsys.readouterr().err


def test_a_region_that_is_too_large_to_show_has_a_digest(bitwuzla, tmp_path, capsys):
    """Its bytes follow from the listed ones and a rule. The digest says which bytes were meant."""
    source, contract = far_case().source, FAR["contract"]
    case = from_mapping({**source, "contract": {**contract, "buffer": {**contract["buffer"], "count": 1 << 16}}}, ROOT / "cases")
    outcome = run(case, bitwuzla)
    assert outcome.verdict == DIFFERENT
    bundle.write(outcome, case, tmp_path / "bundle")
    data = saved(tmp_path / "bundle")
    assert not data["contents"] and data["regions not shown"]["buffer"]["bytes"] == 1 << 16
    assert main(["replay", str(tmp_path / "bundle" / "counterexample.json")]) == 0
    capsys.readouterr()
    changes = {
        "a listed byte": lambda d: d["further bytes"]["public"].update({hex(int(d["inputs"]["B"], 16) + 9): "77"}),
        "the rule": lambda d: d.update({"every other byte": {"rule": "0", "number": 0}}),
        "the digest": lambda d: d.pop("regions not shown"),
    }
    for name, change in changes.items():
        copy = forged(tmp_path / "bundle", tmp_path / name, change)
        assert main(["replay", str(copy / "counterexample.json")]) == 3, name
        assert "buffer" in capsys.readouterr().err


# ------------------------------------------------ nothing less confirms it (N09)


def only_on(label, engine):
    def one_sided(job):
        if job.party.label != label:
            raise engines.Skip(f"told to leave {job.party.label} out")
        return engine(job)

    return one_sided


def elsewhere(job):
    """The caller waits at another address than the one that the function returns to."""
    return engines.unicorn(dataclasses.replace(job, setup=dataclasses.replace(job.setup, return_address=job.setup.return_address ^ 0x100000)))


def another_result(job):
    seen = engines.unicorn(job)
    changed = {name: value ^ 1 for name, value in seen.output.values.items()}
    return dataclasses.replace(seen, output=Output(seen.output.changed, changed))


def silent(job):
    """It says that all went well, and has nothing to show for it."""
    return engines.Observed(True)


REAL = engines.unicorn
#: Which engines run, what stands in for Unicorn, and why the verdict stays open.
WEAK = {
    "no engine at all": ((), None, "unconfirmed", "there is no engine for it"),
    "only the lifted code": (("lifted",), None, "unconfirmed", "there is no engine for it"),
    "the lifted code twice": (("lifted", "lifted"), None, "unconfirmed", "there is no engine for it"),
    "nothing on the left": (("lifted", "unicorn"), only_on("R", REAL), "unconfirmed", "the left function (unicorn was skipped, told to leave L out)"),
    "nothing on the right": (("lifted", "unicorn"), only_on("L", REAL), "unconfirmed", "the right function (unicorn was skipped, told to leave R out)"),
    "nothing on either": (("lifted", "unicorn"), only_on("?", REAL), "unconfirmed", "the left function (unicorn was skipped, told to leave L out)"),
    "a run that does not come back": (("lifted", "unicorn"), elsewhere, "replay", "it returned: True when lifted, False here"),
    "an engine that sees something else": (("lifted", "unicorn"), another_result, "replay", "the return value is"),
    "an engine with nothing to show": (("lifted", "unicorn"), silent, "unconfirmed", "no independent engine has run the left function"),
}


def witness(folder):
    """The saved input as the verifier runs it."""
    from invexalign.replay import rerun

    found = bundle.read(folder)
    return found, rerun(found, ()).sample


@pytest.mark.parametrize("name", WEAK)
def test_a_difference_needs_an_independent_run_of_each_side(far, monkeypatch, name):
    wanted, stand_in, kind, words = WEAK[name]
    if stand_in:
        monkeypatch.setitem(engines.ENGINES, "unicorn", engines.Engine(stand_in, True))
    case = far_case()
    found, sample = witness(far)
    outcome = concluded(case, found.problem, sample, wanted=wanted)
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, kind)
    assert words in outcome.reason and "return value is" in outcome.reason  # the candidate itself is kept
    sides = [(r.engine, r.side) for r in outcome.counterexample.replays]
    assert sides == [(engine, side) for side in ("left", "right") for engine in wanted]


def test_the_two_sides_may_be_confirmed_by_different_engines(far, monkeypatch):
    monkeypatch.setitem(engines.ENGINES, "unicorn", engines.Engine(only_on("L", engines.unicorn), True))
    monkeypatch.setitem(engines.ENGINES, "native", engines.Engine(only_on("R", engines.native), True))
    found, sample = witness(far)
    outcome = concluded(far_case(), found.problem, sample, wanted=("unicorn", "native"))
    assert outcome.verdict == DIFFERENT
    assert [r.result for r in outcome.counterexample.replays] == [AGREES, SKIPPED, SKIPPED, AGREES]


def test_an_engine_that_is_not_independent_does_not_count(far, monkeypatch):
    monkeypatch.setitem(engines.ENGINES, "unicorn", engines.Engine(engines.unicorn, False))
    found, sample = witness(far)
    assert concluded(far_case(), found.problem, sample).kind == "unconfirmed"


@pytest.mark.parametrize("engine", ["unicorn", "native"])
@pytest.mark.parametrize("base", [0x8000000000001000, (1 << 64) - 4096], ids=hex)
def test_an_address_that_an_engine_does_not_have_confirms_nothing(far, engine, base):
    """The contract allows every address. No process has these, and Unicorn would silently use others. So the verdict needs another input."""
    found, sample = witness(far)
    moved_there = dataclasses.replace(sample, inputs={**sample.inputs, "B": base}, registers={**sample.registers, "L.rdi": base, "R.rdi": base})
    outcome = concluded(far_case(), found.problem, moved_there, wanted=("lifted", engine))
    first, decides = outcome.unconfirmed[0], outcome.counterexample
    assert first.pair.sample.inputs["B"] == base and re.search(rf"{engine} was skipped, .* can(not)? use the address 0x", first.doubt)
    assert outcome.verdict == DIFFERENT and decides.pair.sample.inputs["B"] != base and not decides.doubt


def test_the_outputs_of_the_engines_are_compared_with_each_other(far):
    """Two affirmative runs are not enough: they have to differ in the place that was reported."""
    found, sample = witness(far)
    pair = observe(found.problem, sample, engines.BLOCKS)
    mismatch = compare(found.problem, pair)
    outputs = {"left": mismatch.left, "right": mismatch.right}

    def says(**changes):
        replays = [Replay("unicorn", side, AGREES, "", True, Output({}, {RETURN_VALUE: value})) for side, value in (outputs | changes).items()]
        return doubt(found.problem, sample, mismatch, replays)

    assert says() == ""
    assert "do not differ in the same place" in says(left=mismatch.right)
    assert "do not differ in the same place" in says(right=mismatch.right ^ 2)
    against = [Replay("unicorn", side, AGREES, "", True, Output({}, {RETURN_VALUE: value})) for side, value in outputs.items()]
    against.append(Replay("native", "right", DISAGREES, "the return value is another", True))
    assert "native disagree about the right function" in doubt(found.problem, sample, mismatch, against)


def test_what_is_still_open_after_a_difference_is_confirmed():
    def ran(engine, side, result=AGREES, independent=True, **record):
        return Replay(engine, side, result, "", independent, record=record)

    def missing(side, why=""):
        return f"no independent engine has recorded what the {side} function loads and stores{why}"

    listed, unlisted = {"accesses": []}, {"accesses": None, "no accesses because": "nobody looked"}
    assert unwatched([ran("unicorn", "left", **listed), ran("unicorn", "right", **listed)]) == []
    assert unwatched([ran("native", "left", **unlisted), ran("unicorn", "left", **listed), ran("native", "right", **listed)]) == []
    assert unwatched([ran("native", "left", **unlisted), ran("native", "right", **listed)]) == [missing("left", ", because nobody looked")]
    assert unwatched([ran("lifted", "left", independent=False, **listed), ran("unicorn", "right", **listed)]) == [missing("left")]
    assert unwatched([ran("unicorn", "left", **listed), ran("unicorn", "right", SKIPPED, **listed)]) == [missing("right")]
    assert unwatched([]) == [missing("left"), missing("right")]


def test_a_function_that_goes_another_way_while_it_is_watched_confirms_nothing(wrong_lane, monkeypatch):
    """Two runs of one function from one state that do not agree. One of them is wrong, and nobody knows which."""
    if oracle.runner("x86_64") != []:
        pytest.skip("this needs an x86-64 processor")

    def noticing(*arguments, **options):
        end, steps = watch(*arguments, **options)
        return dataclasses.replace(end, flags=end.flags ^ 1), steps

    watch = tracing.follow
    case, problem = wrong_lane
    assert unwatched(concluded(case, problem, control(), wanted=("native",)).counterexample.replays) == []
    monkeypatch.setattr(tracing, "follow", noticing)
    outcome = concluded(case, problem, control(), wanted=("unicorn", "native"))
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "replay")
    assert [r.result for r in outcome.counterexample.replays] == [AGREES, DISAGREES] * 2
    assert "native contradicts itself about the left function: the flags were" in outcome.reason


def test_a_second_input_can_be_confirmed_after_the_first_was_not(wrong_lane, monkeypatch):
    case, problem = wrong_lane
    engine, calls = engines.unicorn, []

    def first_time_out(job):
        calls.append(job.sample.id)
        if job.sample.id == "control":
            raise engines.Skip("not this one")
        return engine(job)

    monkeypatch.setitem(engines.ENGINES, "unicorn", engines.Engine(first_time_out, True))
    outcome = Outcome(UNDECIDED, "", "", problem, Settings(find_bitwuzla()))
    pairs = [observe(problem, sample, engines.BLOCKS) for sample in (control(), dataclasses.replace(control(2), id="again"))]
    judge(outcome, pairs, engines.replay_on(("unicorn",), (case.left.binary, case.right.binary)))
    assert outcome.verdict == DIFFERENT and outcome.counterexample.pair.sample.id == "again"
    assert calls == ["control", "control", "again", "again"]


# ------------------------------------------------------ an engine without Python


def test_the_record_of_each_run_names_engine_program_layout_and_accesses(far):
    for entry in saved(far)["replayed on"]:
        assert entry.keys() >= {"engine", "side", "result", "detail", "independent", "output"}
        if entry["independent"]:
            assert entry["version"] == "unicorn 2.1.4"
            assert entry["program"] == saved(far)[entry["side"]]["sha256"]
            assert int(entry["entry point"], 16) - int(entry["load bias"], 16) > 0
            assert entry["executed"] and entry["read"] and entry["loads"] > 0
            assert (entry["stores"] > 0) == bool(entry["written"])
            kinds = [line.split()[0] for line in entry["accesses"]]
            assert (kinds.count("load"), kinds.count("store"), len(kinds)) == (entry["loads"], entry["stores"], entry["loads"] + entry["stores"])
            assert entry["sha256 of all accesses"] == hashlib.sha256("\n".join(entry["accesses"]).encode()).hexdigest()


def test_a_long_list_is_cut_but_not_its_digest(wrong_lane, monkeypatch):
    case, problem = wrong_lane
    whole = concluded(case, problem, control(8)).counterexample.replays[1].record
    monkeypatch.setattr(engines, "LISTED", 10)
    cut = concluded(case, problem, control(8)).counterexample.replays[1].record
    assert len(whole["accesses"]) > 20 and "accesses left out" not in whole
    assert cut["accesses"] == whole["accesses"][:10] and cut["accesses left out"] == len(whole["accesses"]) - 10
    assert cut["sha256 of all accesses"] == whole["sha256 of all accesses"]


def test_a_clean_python_leaves_the_difference_open(far):
    """No packages, no engine for machine code: the recheck must not call the difference confirmed."""
    code = "import sys; sys.path.insert(0, sys.argv.pop(1)); from invexalign.cli import main; sys.exit(main(sys.argv[1:]))"
    done = subprocess.run([sys.executable, "-I", "-S", "-c", code, str(ROOT / "src"), "recheck", str(far)], capture_output=True, text=True)
    assert done.returncode == 2, done.stderr
    assert "UNCONFIRMED" in done.stdout and PUBLIC not in done.stderr
