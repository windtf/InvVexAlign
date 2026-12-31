"""Encodings that no assembler writes, although both decoders read them. The programs are in fixtures/src/stray.c.

The processor stops at an instruction with a VEX prefix if a byte 0x66, 0xf2 or 0xf3 stands before it. Capstone and VEX
read past such a byte, so the lifted code goes on, and a proof about it is about another program. The same goes for a lock
prefix, 0xf0, before a movq from one register to another. They also read past 0x66 before a jump. Intel's processors do the
same, but AMD's jump to an address of 16 bits then. And Arm's manual leaves open what comes of a load that puts its number
where the address is, and moves the address on as well. VEX refuses most of these, but it reads the six that extend a sign.

A form of an instruction now names the prefixes of its opcode. So the lifter takes a prefix only where an assembler has
put it in a tested sample. And it refuses every load and store that moves on what it loads or stores.
"""

import collections
import itertools
import signal
import subprocess
import sys

import archinfo
import oracle
import pytest
import samples
from building import ARM, BUILD, ROOT, X86, described

from invexalign import bundle, image, isa
from invexalign import instructions as listing
from invexalign.case import from_mapping
from invexalign.cli import main
from invexalign.forms import FORMS
from invexalign.lift import IMAGE_BASES, lift_symbol, open_binary
from invexalign.run import run
from invexalign.verify import EQUIVALENT, UNDECIDED

#: Each function with a fault, its twin without, and the instruction that the lifter has to refuse.
PREFIXES = {
    "shift_after_66": ("shift", "shlx"),
    "copy_after_f2": ("copy", "vmovups"),
    "copy_after_f3": ("copy", "vmovups"),
    "unchanged_after_a_jump": ("unchanged", "jmp"),
}
LOADS = {
    "word_and_on": ("moved_on", "ldrsw"),
    "on_and_word": ("moved_on", "ldrsw"),
    "half_and_on": ("moved_on", "ldrsh"),
    "on_and_half": ("moved_on", "ldrsh"),
    "byte_and_on": ("moved_on", "ldrsb"),
    "on_and_byte": ("moved_on", "ldrsb"),
}
FAULTY = [(X86, name, *twin, "with-prefix") for name, twin in PREFIXES.items()] + [(ARM, name, *twin, "over-its-own-address") for name, twin in LOADS.items()]
EACH = pytest.mark.parametrize(("on", "name", "twin", "instruction", "reason"), FAULTY, ids=[row[1] for row in FAULTY])


def compared(on, left, right):
    if on == X86:
        return from_mapping(described((on, "stray.so", left), (on, "stray.so", right), {"X": 32, "N": 32}, [], returns=32), ROOT)
    numbers = [{"name": "x", "base": "X", "count": 4, "stride": 4, "align": 4, "access": "read-only"}]
    return from_mapping(described((on, "stray.so", left), (on, "stray.so", right), {"X": 64}, numbers, returns=64), ROOT)


# ------------------------------------------------------------- whole functions


@EACH
def test_there_is_no_proof(on, name, twin, instruction, reason, bitwuzla):
    outcome = run(compared(on, name, twin), bitwuzla, jobs=1)
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "unsupported")
    assert f"unsupported behaviour in {name}" in outcome.reason and f"{instruction}-{reason} at +0x" in outcome.reason


@pytest.mark.parametrize(("on", "twin"), dict.fromkeys((row[0], row[2]) for row in FAULTY))
def test_the_twin_is_still_equal_to_itself(on, twin, bitwuzla):
    assert run(compared(on, twin, twin), bitwuzla, jobs=1).verdict == EQUIVALENT


@pytest.mark.skipif(oracle.runner(X86) != [], reason="this needs an x86-64 processor")
@pytest.mark.parametrize("name", ["shift_after_66", "copy_after_f2", "copy_after_f3"])
def test_the_processor_stops_at_the_prefix(name):
    """Each function gets a process of its own, because the fault ends that."""
    call = "import ctypes, sys; print(getattr(ctypes.CDLL(sys.argv[1]), sys.argv[2])(5, 3))"
    ended = {}
    for symbol in (name, PREFIXES[name][0]):
        done = subprocess.run([sys.executable, "-c", call, str(BUILD / X86 / "stray.so"), symbol], capture_output=True, text=True, check=False)
        ended[symbol] = (done.returncode, done.stdout.strip())
    assert ended == {name: (-signal.SIGILL, ""), PREFIXES[name][0]: (0, "40" if name.startswith("shift") else "5")}


@pytest.fixture
def older(monkeypatch):
    """The lifter as it was when it read past these bytes, and let these loads through."""

    def use():
        with monkeypatch.context() as here:
            library = image.load((BUILD / X86 / "stray.so").read_bytes())
            forms = {name: list(some) for name, some in FORMS[X86].items()}
            for name in PREFIXES:
                place = library.symbol(name)
                for line in archinfo.ArchAMD64().capstone.disasm(library.read(place.address, place.size), 0):
                    forms[line.mnemonic].append(listing.form(X86, line))
            here.setitem(FORMS, X86, forms)
            here.setattr(listing, "_arm_moves_what_it_loads", lambda _: False, raising=False)
            yield

    return use


@EACH
def test_the_full_check_turns_an_older_proof_down(on, name, twin, instruction, reason, older, bitwuzla, tmp_path, capsys):
    case = compared(on, name, twin)
    for _ in older():
        outcome = run(case, bitwuzla, jobs=1)
        assert outcome.verdict == EQUIVALENT, outcome.reason
        bundle.write(outcome, case, tmp_path / "bundle")
    status, said = main(["recheck", str(tmp_path / "bundle"), "--regenerate", "--jobs", "1"]), capsys.readouterr().out
    assert status == 1 and "does not support its verdict" in said
    assert "lifting the left binary again gives different block semantics" in said, (instruction, reason)


# -------------------------------------------------------------- every encoding


@pytest.fixture(scope="module")
def lines():
    """One instruction of each form in the samples for x86-64, without padding."""
    library, found = image.load((BUILD / X86 / "samples.so").read_bytes()), {}
    for sample in samples.SAMPLES[X86]:
        place = library.symbol(sample.name)
        for line in archinfo.ArchAMD64().capstone.disasm(library.read(place.address, place.size), 0) if not sample.refused else ():
            if line.mnemonic not in ("nop", "repz ret"):
                found.setdefault((line.mnemonic, listing.form(X86, line)), bytes(line.bytes))
    return list(found.values())


@pytest.mark.parametrize("extra", [0x66, 0xF0, 0xF2, 0xF3])
def test_a_prefix_that_changes_nothing_is_refused(lines, extra):
    """If Capstone reads the same with and without it, no assembler has put it there. It refuses 0xf0 before a VEX prefix itself."""
    decoder, seen = archinfo.ArchAMD64().capstone, collections.Counter()
    for code in lines:
        [line] = decoder.disasm(code, 0)
        assert listing.refusal(X86, line) is None
        for other in itertools.islice(decoder.disasm(bytes((extra,)) + code, 0), 1):
            if (other.size, other.mnemonic, other.op_str) == (len(code) + 1, line.mnemonic, line.op_str) and line.mnemonic != "push":
                assert listing.refusal(X86, other) == f"{line.mnemonic}-with-prefix", other
                seen["VEX" if code[0] in (0xC4, 0xC5) else "legacy"] += 1
    assert (seen["VEX"] > 500 or extra == 0xF0) and seen["legacy"] > 100, "the decoder does not read past it any more"


RET = bytes.fromhex("c0035fd6")


def one_register(size, opc, pre, base):
    """A load or store of x0 or w0 that also moves its base on by 8 bytes, before or after."""
    return size << 30 | 0b111 << 27 | opc << 22 | 8 << 12 | (3 if pre else 1) << 10 | base << 5


def two_registers(opc, load, pre, base, first):
    """The same for register 0 and register 1, in either order."""
    return opc << 30 | 0b101 << 27 | (3 if pre else 1) << 23 | load << 22 | 2 << 15 | (1 - first) << 10 | base << 5 | first


def refusals(words, folder):
    """Why the lifter refuses each of these instructions, or nothing. Each takes the place of a function that has only one."""
    data, names, found = (BUILD / ARM / "stray.so").read_bytes(), ["moved_on", *LOADS], []
    library = image.load(data)
    places = [data.index(library.read(library.symbol(name).address, 8)) for name in names]
    for number, some in enumerate(itertools.batched(words, len(names))):
        changed = bytearray(data)
        for place, word in zip(places, some, strict=False):
            changed[place : place + 8] = word.to_bytes(4, "little") + RET
        (folder / f"{number}.so").write_bytes(changed)
        project = open_binary(folder / f"{number}.so", isa.AAPCS64, IMAGE_BASES[0])
        found += [[one.reason for one in lift_symbol(project, name, isa.AAPCS64).refusals] for name, _ in zip(names, some, strict=False)]
    return found


#: Sizes from one byte to eight. The kinds are a store, a load, and one that extends a sign to 64 bits or to 32 bits.
SINGLE = [(size, kind, pre) for size, kind, pre in itertools.product(range(4), range(4), (False, True)) if kind < 2 or size < 5 - kind]
#: 32 bits, a sign extended to 64 bits, and 64 bits. The one in the middle has no store.
DOUBLE = [(size, load, pre) for size, load, pre in itertools.product(range(3), (0, 1), (False, True)) if load or size != 1]


def test_a_load_or_store_that_moves_what_it_loads_is_refused(tmp_path):
    words = [one_register(*some, 0) for some in SINGLE] + [two_registers(*some, 0, first) for some in DOUBLE for first in (0, 1)]
    assert [f"{word:#x}" for word, why in zip(words, refusals(words, tmp_path), strict=True) if not why] == []


def test_the_same_with_another_base_is_accepted(tmp_path):
    words = [one_register(*some, 1) for some in SINGLE] + [two_registers(*some, 2, first) for some in DOUBLE for first in (0, 1)]
    assert len(words) == 46
    assert {f"{word:#x}": why for word, why in zip(words, refusals(words, tmp_path), strict=True) if why} == {}
