import dataclasses
import hashlib
import json
import pathlib
import random
import tempfile
from dataclasses import dataclass

import capstone
import pytest
import unicorn
from building import ROOT
from emulator import Emulator

from invexalign.execution import image
from invexalign.model.case import load
from invexalign.model.traces import TestPlan
from invexalign.proof.outcome import DIFFERENT, EQUIVALENT, UNDECIDED, Outcome
from invexalign.run import run
from invexalign.smt.solver import find_bitwuzla

CASES = {"x86_64": "bitflip-x86", "aarch64": "bitflip-cross"}
MODE = {"x86_64": (capstone.CS_ARCH_X86, capstone.CS_MODE_64), "aarch64": (capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)}

SHORT = TestPlan(training=(0, 1, 2, 3, 4, 5), held_out=(6, 7))
LENGTHS = (*range(42), 63, 64, 65, 127, 128, 129, 255, 256, 257, 511, 1000, 1001, 4097, 20000, 20001)


def library(isa: str) -> bytes:
    return (ROOT / "fixtures" / "build" / isa / "bitflip.so").read_bytes()


def entry(isa: str) -> tuple[int, int]:
    """Address and size of flip_pairs."""
    symbol = json.loads((ROOT / "fixtures" / "manifest.json").read_text())["files"][f"{isa}/bitflip.so"]["symbols"]["flip_pairs"]
    return symbol["address"], symbol["size"]


def machine_code(isa: str) -> bytes:
    file = image.load(library(isa))
    return file.code(file.symbol("flip_pairs"))


@dataclass(frozen=True)
class Mutant:
    isa: str
    byte: int
    bit: int

    def code(self) -> bytes:
        code = bytearray(machine_code(self.isa))
        code[self.byte] ^= 1 << self.bit
        return bytes(code)

    def library(self) -> bytes:
        before, code = library(self.isa), machine_code(self.isa)
        assert before.count(code) == 1
        return before.replace(code, self.code())

    def change(self) -> tuple[str, str, str]:
        """The place of the first instruction that changed, what it was and what it is."""
        old, new = (
            {i.address: (bytes(i.bytes), f"{i.mnemonic} {i.op_str}".strip()) for i in capstone.Cs(*MODE[self.isa]).disasm(code, 0)}
            for code in (machine_code(self.isa), self.code())
        )
        place = next(at for at in sorted(old) if old[at] != new.get(at))
        was, now = old[place][1], new[place][1] if place in new else "no instruction"
        return f"`+{place:#x}`", f"`{was}`", f"`{now}`" if now != was else "the same in other bytes"


def verdict(mutant: Mutant, jobs: int) -> Outcome:
    """Compare flip_words with the mutant, as the case for this ISA does."""
    image = mutant.library()
    case = load(ROOT / "cases" / f"{CASES[mutant.isa]}.toml")
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder) / "mutant.so"
        path.write_bytes(image)
        right = dataclasses.replace(case.right, binary=path, sha256=hashlib.sha256(image).hexdigest())
        return run(dataclasses.replace(case, right=right, tests=SHORT), find_bitwuzla(), jobs=jobs)


@dataclass(frozen=True)
class Convention:
    """What a caller relies on. The verifier has its own list, and the judge must not borrow it."""

    registers: tuple[str, ...]
    pointer: str
    count: str
    stack: str
    kept: tuple[str, ...]
    slot: int


CONVENTIONS = {
    "x86_64": Convention(
        tuple("rax rbx rcx rdx rsi rdi rbp rsp r8 r9 r10 r11 r12 r13 r14 r15".split()), "rdi", "rsi", "rsp", tuple("rbx rbp r12 r13 r14 r15".split()), 8
    ),
    "aarch64": Convention((*(f"x{n}" for n in range(31)), "sp"), "x0", "x1", "sp", tuple(f"x{n}" for n in range(19, 30)), 0),
}
BASE, BUFFER, STACK, CALLER = 0x10000000, 0x520001000, 0x7FF000004000, 0x640000000
FENCE, DEPTH = 64, 4096


def fault(isa: str, image: bytes) -> str:
    """The first thing that goes wrong when flip_pairs runs in the emulator, or nothing."""
    rules = CONVENTIONS[isa]
    emulator = Emulator(isa, image, BASE, rules.registers)
    for address, size in ((BUFFER - FENCE, 4 * max(LENGTHS) + 4 + 2 * FENCE), (STACK - DEPTH, DEPTH + 8), (CALLER, 1)):
        emulator.map(address, size)
    top = STACK + rules.slot
    allowed: list[tuple[int, int, bool]] = []
    strays: list[str] = []

    def watch(_: object, access: int, address: int, size: int, *__: object) -> None:
        writes = access == unicorn.UC_MEM_WRITE
        if not any(first <= address and address + size <= last and (writable or not writes) for first, last, writable in allowed):
            strays.append("a store" if writes else "a load")

    emulator.machine.hook_add(unicorn.UC_HOOK_MEM_READ | unicorn.UC_HOOK_MEM_WRITE, watch)
    draw = random.Random(0)
    for length, base in ((length, base) for length in LENGTHS for base in (BUFFER, BUFFER + 4)):
        words, low, high = draw.randbytes(4 * length), draw.randbytes(FENCE), draw.randbytes(FENCE)
        before = {name: draw.getrandbits(64) for name in rules.registers}
        before |= {rules.pointer: base, rules.count: draw.getrandbits(32) << 32 | length, rules.stack: top}
        memory = {base - FENCE: low + words + high}
        if rules.slot:
            memory[top] = CALLER.to_bytes(rules.slot, "little")
        else:
            before["x30"] = CALLER
        allowed[:] = [(base, base + 4 * length, True), (top - DEPTH, top, True), (top, top + rules.slot, False)]
        after = emulator.run(BASE + entry(isa)[0], CALLER, before, memory, draw.getrandbits(32), limit=200_000)
        if after.problem or after.pc != CALLER:
            what = after.problem or "it does not return"
        elif strays:
            what = f"{strays[0]} outside the buffer and the stack"
        elif after.memory[base - FENCE] != low + bytes(255 - byte for byte in words) + high:
            what = "wrong bytes in or around the buffer"
        elif after.registers[rules.stack] != top + rules.slot or any(after.registers[name] != before[name] for name in rules.kept):
            what = "a register that the caller relies on has changed"
        else:
            continue
        return f"{length} words: {what}"
    return ""


@pytest.mark.parametrize("isa", CASES)
def test_the_judge_finds_no_fault_with_the_fixture(isa):
    assert fault(isa, library(isa)) == ""


@pytest.mark.parametrize(
    ("isa", "byte", "bit", "change", "expected"),
    [
        ("x86_64", 0x26, 4, "`adc rcx, 2`", (EQUIVALENT, "proof", "obligations hold")),  # two kinds of instruction set the carry
        ("aarch64", 0x0B, 5, "`subs w1, w1, #1`", (EQUIVALENT, "proof", "obligations hold")),
        ("x86_64", 0x28, 0, "`cmp al, cl`", (DIFFERENT, "counterexample", "N = 258,")),  # no test run is that long
        ("x86_64", 0x08, 3, "`add edi, 4`", (UNDECIDED, "safety", "outside the public region")),  # loses the upper half of the address
        ("x86_64", 0x20, 5, "`push 0x488f14f7`", (UNDECIDED, "return", "it goes to 0x488f14f7 and not back to its caller")),
        ("aarch64", 0x2C, 6, "`ret x28`", (UNDECIDED, "return", "and not back to its caller")),
        # VEX gives up on the whole block here, and does not say why.
        ("x86_64", 0x24, 1, "the same in other bytes", (UNDECIDED, "unsupported", "undecodable at +0x24")),
    ],
)
def test_one_wrong_bit(isa, byte, bit, change, expected):
    mutant = Mutant(isa, byte, bit)
    assert mutant.change()[2] == change
    outcome = verdict(mutant, jobs=4)
    verdict_, kind, words = expected
    assert (outcome.verdict, outcome.kind) == (verdict_, kind), outcome.reason
    assert words in outcome.reason
    works = verdict_ == EQUIVALENT or kind == "unsupported"
    assert (fault(isa, mutant.library()) == "") == works
