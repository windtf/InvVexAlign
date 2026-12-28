"""Opening images and finding functions: mistakes are errors, and traps are kept."""

import pathlib

import pytest

from invexalign import isa
from invexalign.case import CaseError
from invexalign.lift import IMAGE_BASES, lift
from invexalign.terms import evaluate

BUILD = pathlib.Path(__file__).resolve().parents[1] / "fixtures" / "build"
X86, ARM = BUILD / "x86_64" / "bitflip.so", BUILD / "aarch64" / "bitflip.so"


def test_a_missing_file_a_wrong_file_and_a_wrong_isa_are_errors(tmp_path):
    text = tmp_path / "notes.txt"
    text.write_text("not a program\n")
    cut = tmp_path / "cut.so"
    cut.write_bytes(X86.read_bytes()[:4])
    for path, abi, reason in (
        (tmp_path / "absent.so", isa.SYSV, "cannot read .*absent.so: No such file"),
        (tmp_path, isa.SYSV, "cannot read .*: Is a directory"),
        (text, isa.SYSV, "not a little-endian 64-bit ELF file"),
        (cut, isa.SYSV, "not a little-endian 64-bit ELF file"),
        (ARM, isa.SYSV, "holds AARCH64 code, not x86_64"),
        (X86, isa.AAPCS64, "holds AMD64 code, not aarch64"),
    ):
        with pytest.raises(CaseError, match=reason):
            lift(path, "flip_words", abi)


def test_a_symbol_that_is_not_there_is_an_error():
    with pytest.raises(CaseError, match="has no function 'flip' of known size"):
        lift(X86, "flip", isa.SYSV)


@pytest.mark.parametrize(("binary", "abi"), [(X86, isa.SYSV), (ARM, isa.AAPCS64)], ids=["x86_64", "aarch64"])
def test_a_function_does_not_depend_on_where_its_image_is_loaded(binary, abi):
    here, there = (lift(binary, "flip_pairs", abi, base) for base in IMAGE_BASES)
    assert here.blocks == there.blocks
    assert there.address - here.address == IMAGE_BASES[1] - IMAGE_BASES[0]
    assert here.address in range(*here.image)


def test_branches_name_the_block_they_lead_to():
    for binary, abi, branch in ((X86, isa.SYSV, "jne +0x20"), (ARM, isa.AAPCS64, "cbz w1, +0x2c")):
        text = [line for block in lift(binary, "flip_pairs", abi).blocks.values() for _, line in block.instructions]
        assert branch in text


def test_a_misaligned_stack_pointer_is_a_trap_on_aarch64_only():
    def traps(name: str, symbol: str, abi, pointer: int) -> set[str]:
        function = lift(BUILD / name / "samples.so", symbol, abi)
        taken = set()
        for block in function.blocks.values():
            for leave in block.exits:
                values = {register: 0 for register in abi.registers} | {abi.stack_pointer: pointer}
                if leave.target.startswith("!") and evaluate(leave.guard, values):
                    taken.add(leave.target.split("@")[0])
        return taken

    from samples import SAMPLES

    arm = next(s.name for s in SAMPLES["aarch64"] if not s.refused and "stp x29, x30, [sp, #-32]!" in s.code)
    x86 = next(s.name for s in SAMPLES["x86_64"] if not s.refused and "push" in s.code[0])
    for off in range(16):
        assert traps("aarch64", arm, isa.AAPCS64, 0x7000 + off) == ({"!misaligned-stack"} if off else set())
        assert traps("x86_64", x86, isa.SYSV, 0x7000 + off) == set()
