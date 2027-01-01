"""Opening images and finding functions: mistakes are errors, and traps are kept."""

import pathlib
import shutil
import subprocess

import pytest
from building import case, words
from samples import SAMPLES

from invexalign.lifting.lift import IMAGE_BASES, lift, lift_symbol, open_binary
from invexalign.model import isa, traces
from invexalign.model.case import CaseError
from invexalign.model.machine import Function
from invexalign.proof import bundle
from invexalign.smt.terms import evaluate

BUILD = pathlib.Path(__file__).resolve().parents[2] / "fixtures" / "build"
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


def test_an_object_file_has_to_be_linked_first(tmp_path):
    """Proofs would work all the same, but no engine could run its code."""
    (tmp_path / "code.s").write_text(".globl three\n.type three, @function\nthree: movl $3, %eax\n ret\n.size three, . - three\n")
    tools = [next((p for n in names if (p := shutil.which(n))), names[0]) for names in (("clang-18", "clang"), ("ld.lld-18", "ld.lld"))]
    subprocess.run([tools[0], "--target=x86_64-linux-gnu", "-c", "code.s", "-o", "code.o"], cwd=tmp_path, check=True)
    with pytest.raises(CaseError, match=r"is an object file.*Link it first, for example with: ld\.lld -shared") as refused:
        lift(tmp_path / "code.o", "three", isa.SYSV)
    command = str(refused.value).partition("with: ")[2].split()
    subprocess.run([tools[1], *command[1:]], cwd=tmp_path, check=True)
    assert lift(tmp_path / "code.so", "three", isa.SYSV).blocks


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


def test_a_block_can_begin_at_any_instruction():
    """An earlier version of the lifter began more blocks, and its evidence is still about the same function."""
    some = case(("x86_64", "bitflip.so", "flip_words"), ("x86_64", "bitflip.so", "flip_words"), {"P": 64, "N": 32}, [words("p", "P", "N")])
    whole = lift(X86, "flip_words", isa.SYSV)
    lines = [line.address for line in open_binary(X86, isa.SYSV, IMAGE_BASES[0]).arch.capstone.disasm(whole.code, 0)]
    assert set(whole.beginnings()) < set(lines)
    assert lift(X86, "flip_words", isa.SYSV, cuts=whole.beginnings()) == whole
    # An offset inside an instruction changes nothing.
    fine = lift(X86, "flip_words", isa.SYSV, cuts=range(len(whole.code) + 8))
    assert fine.beginnings() == lines
    problem = some.problem(whole, fine)
    samples = traces.plan_samples(problem, some.tests)
    assert len(samples) > 20
    for sample in samples:
        pair = traces.observe(problem, sample, 10_000)
        assert pair is not None and traces.compare(problem, pair) is None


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

    arm = next(s.name for s in SAMPLES["aarch64"] if not s.refused and "stp x29, x30, [sp, #-32]!" in s.code)
    x86 = next(s.name for s in SAMPLES["x86_64"] if not s.refused and "push" in s.code[0])
    for off in range(16):
        assert traps("aarch64", arm, isa.AAPCS64, 0x7000 + off) == ({"!misaligned-stack"} if off else set())
        assert traps("x86_64", x86, isa.SYSV, 0x7000 + off) == set()


#: What some instructions need, according to Intel's manual. The baseline of x86-64 has SSE2.
NEEDS = {
    "addpd xmm1, xmm2": "", "haddpd xmm1, xmm2": "SSE3", "pabsb xmm1, xmm2": "SSSE3", "pmulld xmm1, xmm2": "SSE4.1", "pcmpgtq xmm1, xmm2": "SSE4.2",
    "popcnt eax, edx": "POPCNT", "lzcnt eax, edx": "LZCNT", "tzcnt eax, edx": "BMI1", "blsi eax, edx": "BMI1", "shlx eax, edx, ecx": "BMI2",
    "vaddps ymm1, ymm2, ymm3": "AVX", "vpaddd xmm1, xmm2, xmm3": "AVX", "vpaddd ymm1, ymm2, ymm3": "AVX2", "vpabsd xmm1, xmm2": "AVX",
    "vpabsd ymm1, ymm2": "AVX2", "vcvtsd2si edx, xmm1": "AVX", "vpbroadcastd xmm1, xmm2": "AVX2", "vfmadd231pd xmm1, xmm2, xmm3": "FMA",
}  # fmt: skip


def test_a_function_says_what_the_processor_must_have():
    project = open_binary(BUILD / "x86_64" / "samples.so", isa.SYSV, IMAGE_BASES[0])
    for code, needed in NEEDS.items():
        function = lift_symbol(project, sample(code), isa.SYSV)
        assert function.features == tuple(needed.split()), code
        assert Function.from_json(function.to_json(), isa.SYSV.registers) == function


def test_a_result_says_what_the_processor_must_have():
    def assumed(left, right):
        some = case(*(("x86_64", "samples.so", sample(code)) for code in (left, right)), {"P": 64}, [words("p", "P", 4)])
        return [line for line in bundle.model(some.problem(*(lift(s.binary, s.symbol, s.abi) for s in (some.left, some.right)))) if "The processor has" in line]

    assert assumed("addpd xmm1, xmm2", "addpd xmm9, xmm9") == []
    (line,) = assumed("vpaddd ymm1, ymm2, ymm3", "tzcnt eax, edx")
    assert line.startswith("The processor has AVX2 and BMI1.")


def sample(code):
    """The name of a function with one instruction."""
    return next(s.name for s in SAMPLES["x86_64"] if code in s.code and not s.refused)
