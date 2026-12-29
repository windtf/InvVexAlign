"""Where this project does not follow a library: every row of docs/exceptions.md, asked again.

If a test fails here because a library is right by now, what the code does instead may be able to go.
"""

import pathlib
import random
from dataclasses import replace

import archinfo
import exceptions
import pytest
import pyvex
import samples
import test_tracing
from exceptions import ARM, X86, Answers

from invexalign import image, undecoded
from invexalign import instructions as listing
from invexalign.aliasing import settle
from invexalign.semantics import FROM_ANGR
from invexalign.solver import SAT, UNKNOWN, UNSAT, Budget

ROOT = pathlib.Path(__file__).resolve().parents[1]
RECORD = exceptions.recorded()
ARCHES = {X86: archinfo.ArchAMD64(), ARM: archinfo.ArchAArch64()}
#: Into how many parts to split the examples, so that several processes can share them.
PARTS = 12


# --------------------------------------------------------------------- the rows


@test_tracing.pytestmark
@pytest.mark.parametrize("name", [name for name in exceptions.ROWS if name != "X56"])
def test_the_library_is_wrong_and_we_are_not(name):
    """The library alone, a judge, and our own code answer the same question. `asked` complains if the first two agree, or the last two do not."""
    assert exceptions.asked(name) == RECORD["rows"][name]


def test_the_question_about_memory_in_small():
    """X56 copies eight numbers. That takes the solver five minutes without our help, so `make exceptions` asks it.

    With two numbers everybody has an answer, and it is the same.
    """
    assert exceptions._without_layout(2) == Answers("no", "no", "no")


def test_eight_numbers_are_easy_with_our_help_and_hard_without_it(bitwuzla):
    question = exceptions.copy(exceptions.COPIED)
    assert [part.answer.status for part in settle(question, bitwuzla, Budget(timeout_ms=30_000))] == [UNSAT, UNSAT]
    assert bitwuzla.run_text(question.text(), Budget(timeout_ms=3_000)).status == UNKNOWN


def test_our_help_does_not_hide_a_difference(bitwuzla):
    """If the two areas may overlap, it does matter how the numbers are copied."""
    question = replace(exceptions.copy(2), known=())
    assert bitwuzla.run_text(question.text(), Budget()).status == SAT
    assert settle(question, bitwuzla, Budget())[-1].answer.status == SAT


# --------------------------------------------------------- the page and the code


def test_the_page_says_what_the_record_says():
    assert list(RECORD["rows"]) == list(exceptions.ROWS)
    assert exceptions.PAGE.read_text() == exceptions.page(RECORD)


def test_the_libraries_are_the_ones_that_were_asked():
    assert exceptions.versions() == RECORD["versions"]


def test_the_code_has_the_number_of_every_row_and_no_other():
    files = [*(ROOT / "src" / "invexalign").glob("*.py"), ROOT / "tools" / "registers.py"]
    assert set().union(*map(exceptions.marks, files)) == exceptions.ROWS.keys()
    # The tests above have asked for the places of all the others.
    assert exceptions.places("X56") == RECORD["rows"]["X56"]["in"]


# ------------------------------------------------- nothing is kept without need


def _instructions(name):
    """Every instruction of the examples, those that are refused too, and for x86-64 those that the tracer knows."""
    file, decoder = image.load((ROOT / "fixtures" / "build" / name / "samples.so").read_bytes()), ARCHES[name].capstone
    found = {}
    for place in (file.symbol(sample.name) for sample in samples.SAMPLES[name]):
        for line in decoder.disasm(file.read(place.address, place.size), 0):
            found.setdefault(bytes(line.bytes), line)
    for code, _ in test_tracing.KNOWN.values() if name == X86 else ():
        found.setdefault(code, next(decoder.disasm(bytes.fromhex(code), 0)))
    return list(found.values())


def _reading(name, line):
    """All that `instructions.py` says about an instruction."""
    if name == X86:
        uses = tuple((place is None, *how) for place, *how in listing.x86_places(line)), listing._x86_writes(line)
    else:
        uses = listing._arm_memory(line), listing._arm_writes(line)
    asked = listing.flag_use, listing.correction, listing.features, listing.refusal, listing.form
    return uses, [ask(name, line) for ask in asked]


#: The tables with corrections. The others say what the lifter refuses, and how things are called.
TABLES = {
    X86: "ADDRESS_ONLY STACK ACCESS SIZE READ_TWICE_AS_MUCH CHANGES_FIRST CHANGES_LESS BITS FUSED KEPT ANYWHERE VEX_ALIGNED SHIFTS UNSAID",
    ARM: "COMPARES LEFT_OUT TESTS_FLAGS",
}


@pytest.mark.parametrize(("name", "table"), [(name, table) for name, tables in TABLES.items() for table in tables.split()])
def test_every_correction_changes_the_reading_of_an_instruction(name, table, monkeypatch):
    attribute = f"_{'X86' if name == X86 else 'ARM'}_{table}"
    whole, some = getattr(listing, attribute), _instructions(name)
    readings = {bytes(line.bytes): _reading(name, line) for line in some}
    for entry in whole:
        rest = {key: value for key, value in whole.items() if key != entry} if isinstance(whole, dict) else type(whole)(e for e in whole if e != entry)
        monkeypatch.setattr(listing, attribute, rest)
        words = entry if isinstance(entry, tuple) else (entry,)
        likely = sorted(some, key=lambda line, words=words: line.mnemonic not in words)
        assert any(_reading(name, line) != readings[bytes(line.bytes)] for line in likely), f"nothing needs {entry}"


@test_tracing.pytestmark
@pytest.mark.parametrize("part", range(PARTS))
def test_angr_alone_is_wrong_only_where_a_row_says_so(part):
    """Every example in angr, with nothing of ours, and on the processor. The record has three states for each, and this has one."""
    number, differ = exceptions.everything(part, PARTS, states=1)
    assert number > 300
    assert differ
    assert [name for name, reasons in differ.items() if not reasons] == []


@pytest.mark.parametrize("name", [X86, ARM])
def test_code_that_looks_like_an_example_needs_nothing_else(name):
    """Change a few bits of accepted instructions. Each result is still read or refused, and uses no operation that the examples do not use."""
    undecoded.install()
    draw, arch = random.Random(name), ARCHES[name]
    codes, accepted = [bytes(line.bytes) for line in exceptions.accepted(name)], 0
    for _ in range(20_000):
        code = bytearray(draw.choice(codes))
        for _ in range(draw.choice((1, 1, 2, 3))):
            # Mostly the last bytes, which say what the operands are.
            at = draw.randrange(len(code)) if name == ARM or draw.random() < 0.3 else max(0, len(code) - 1 - draw.randrange(3))
            code[at] ^= 1 << draw.randrange(8) if draw.random() < 0.5 else draw.randrange(1, 256)
        line = next(arch.capstone.disasm(bytes(code), 0x400000, 1), None)
        if line is None or listing.refusal(name, line):
            continue
        lifted = pyvex.lift(bytes(line.bytes), line.address, arch, max_inst=1, opt_level=0)
        if lifted.jumpkind == "Ijk_NoDecode" or listing.audit(name, line, lifted.statements, lifted.tyenv, arch.ip_offset):
            continue
        accepted += 1
        left = {operation for operation in exceptions.operations_of(lifted) if not FROM_ANGR.fullmatch(operation)}
        assert left <= exceptions.ours(), f"{line.mnemonic} {line.op_str} ({bytes(line.bytes).hex()})"
    assert accepted > 5_000


def test_an_address_can_say_that_it_has_no_index():
    """Capstone then names a register that does not exist, `riz`. Without a base that is common, and with one it is rare."""

    def meaning(code):
        lifted = pyvex.lift(bytes.fromhex(code), 0x400000, ARCHES[X86], max_inst=1, opt_level=0)
        assert lifted.jumpkind == "Ijk_Boring"
        return [str(statement) for statement in lifted.statements[1:]]

    undecoded.install()
    assert meaning("668d0427") == meaning("668d07")  # leaw (%rdi,%riz), %ax and leaw (%rdi), %ax
    assert meaning("668d0467") == meaning("668d07")
    assert meaning("668d0477") != meaning("668d07")  # leaw (%rdi,%rsi,2), %ax
