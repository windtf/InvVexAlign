"""T04 and T12 on real instructions: what the lifter says against what an emulator does.

fixtures/samples.py has a small function for every form of every instruction
the lifter accepts. Each is run from random registers, once with its lifted
semantics and once in Unicorn, and all registers and all memory have to agree.
"""

import collections
import itertools
import pathlib
import random

import pytest
import samples
from emulator import Emulator

from invexalign import instructions, isa
from invexalign.lift import IMAGE_BASES, lift_symbol, open_binary
from invexalign.machine import EXIT, PUBLIC, RETURNED, STACK, run
from invexalign.terms import HeapValue

BUILD = pathlib.Path(__file__).resolve().parents[1] / "fixtures" / "build"
ABIS = {"x86_64": isa.SYSV, "aarch64": isa.AAPCS64}
ARGUMENTS = {"x86_64": ("rdi", "rsi", "rdx"), "aarch64": ("x0", "x1", "x2")}

#: States per sample. More follow until every block has run, if that can be.
STATES = 16
BUFFER, STACK_AREA, RETURN = 0x500000000000, 0x7FFF00000000, 0x600000000000
SIZE, DEPTH = 256, 256

#: Numbers at which some width overflows, wraps or changes sign.
CORNERS = (
    0, 1, 2, 7, 8, 31, 32, 63, 64, 0x7F, 0x80, 0xFF, 0x100, 0x7FFF, 0x8000, 0xFFFF, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF,
    0x100000000, 0x7FFFFFFFFFFFFFFF, 0x8000000000000000, 0xFFFFFFFFFFFFFFFE, 0xFFFFFFFFFFFFFFFF, 0x7F7F7F7F7F7F7F7F, 0x8080808080808080,
)  # fmt: skip


class Bench:
    """One ISA's samples, open in both angr and Unicorn."""

    def __init__(self, name: str):
        self.abi = ABIS[name]
        library = BUILD / name / "samples.so"
        self.project = open_binary(library, self.abi, IMAGE_BASES[0])
        self.names = tuple(r for r in self.abi.registers if r not in (*isa.FLAGS, "d"))
        self.emulator = Emulator(name, library.read_bytes(), IMAGE_BASES[0], self.names)
        for address in (BUFFER, STACK_AREA, RETURN):
            self.emulator.map(address, 0x10000)

    def lift(self, symbol: str):
        return lift_symbol(self.project, symbol, self.abi)

    def state(self, draw: random.Random) -> tuple[dict[str, int], dict[int, bytes], int]:
        """Registers, the contents of buffer and stack, and the return address."""

        def number() -> int:
            return draw.choice(CORNERS) if draw.random() < 0.5 else draw.getrandbits(64)

        registers = {name: number() for name in self.names}
        if draw.random() < 0.25:  # equal operands are rare otherwise
            registers = dict.fromkeys(registers, number())
        pointer, index, signed = ARGUMENTS[self.abi.isa]
        start = BUFFER + draw.randrange(64)
        registers[pointer] = start + 64
        registers[index] = draw.randrange(8)
        registers[signed] = (registers[signed] & ~0xFFFFFFFF) | (draw.randrange(-4, 4) & 0xFFFFFFFF)
        stack = STACK_AREA + 0x8000 + 16 * draw.randrange(64) + self.abi.stack_residue
        registers[self.abi.stack_pointer] = stack
        back = RETURN + 4 * draw.randrange(1024)
        if self.abi.link_register:
            registers[self.abi.link_register] = back
        contents = b"".join(number().to_bytes(8, "little") for _ in range(SIZE // 8))
        below = draw.randbytes(DEPTH) + back.to_bytes(8, "little")[: self.abi.return_slot]
        return registers, {start: contents, stack - DEPTH: below}, back

    def lifted(self, function, registers, memory):
        """Run the lifted semantics, in the form in which `Emulator.run` answers."""
        (buffer, contents), (bottom, below) = memory.items()
        heaps = {PUBLIC: HeapValue({buffer + i: b for i, b in enumerate(contents)}), STACK: HeapValue({bottom + i: b for i, b in enumerate(below)})}
        stack = bottom + DEPTH
        layout = {
            PUBLIC: ((buffer, buffer + SIZE, True),),
            STACK: ((bottom, stack, True), (bottom, stack + self.abi.return_slot, False)),
        }
        # Flags on entry are anything at all, and nothing may depend on them.
        extra = {name: 0x5EED + i for i, name in enumerate(isa.FLAGS)} | self.abi.fixed
        return run(function, {**extra, **registers}, heaps, layout, 200)


@pytest.fixture(scope="module", params=samples.SAMPLES)
def bench(request):
    return Bench(request.param)


def refusals(function) -> list[str]:
    """Why some instructions could not be used."""
    found = [leave.target.partition("@")[0] for b in function.blocks.values() for leave in b.exits if leave.target.startswith("!")]
    # These two do not refuse an instruction. They are questions for the proof.
    return [f.removeprefix("!") for f in found if f not in ("!misaligned-stack", "!unexpected-flags")]


def groups():
    for name, every in samples.SAMPLES.items():
        about = collections.defaultdict(list)
        for sample in every:
            if not sample.refused:
                about[sample.about].append(sample)
        for instruction, some in about.items():
            yield pytest.param(name, some, id=f"{name}-{instruction}")


@pytest.mark.parametrize(("bench", "some"), list(groups()), indirect=["bench"])
def test_lifted_code_does_what_the_emulator_does(bench, some):
    exhaustive = 0
    for sample in some:
        function = bench.lift(sample.name)
        assert refusals(function) == [], sample
        draw = random.Random(sample.name)
        seen = set()
        for number in itertools.count():
            registers, memory, back = bench.state(draw)
            trace = bench.lifted(function, registers, memory)
            assert trace.status == RETURNED, (sample, trace.detail)
            real = bench.emulator.run(function.address, back, registers, memory, draw.getrandbits(32))
            assert not real.problem, (sample, real.problem)
            here = trace.last
            assert here.location == EXIT and here.registers["pc"] == real.pc == back, sample
            wrong = {n: (hex(here.registers[n]), hex(real.registers[n])) for n in bench.names if here.registers[n] != real.registers[n]}
            assert not wrong, (sample, {n: hex(v) for n, v in registers.items()})
            for region, (start, after) in zip((PUBLIC, STACK), real.memory.items(), strict=True):
                heap = here.memory[region]
                assert bytes(heap[start + i] for i in range(len(after))) == after, (sample, region)
            seen |= {s.location for s in trace.snapshots}
            if number >= STATES and (seen >= set(function.blocks) or number >= 4 * STATES):
                break
        exhaustive += seen >= set(function.blocks)
    assert exhaustive, "no sample of this instruction ran every block"


@pytest.mark.parametrize(
    ("bench", "sample"), [pytest.param(i, s, id=f"{i}-{s.name}") for i, every in samples.SAMPLES.items() for s in every if s.refused], indirect=["bench"]
)
def test_it_says_why_it_refuses(bench, sample):
    assert refusals(bench.lift(sample.name)) == [sample.refused]


def test_every_accepted_instruction_has_a_sample(bench):
    image, used = bench.project.loader.main_object, set()
    for sample in samples.SAMPLES[bench.abi.isa]:
        if not sample.refused:
            place = image.get_symbol(sample.name)
            code = bench.project.loader.memory.load(place.rebased_addr, place.size)
            used |= {line.mnemonic for line in bench.project.arch.capstone.disasm(code, place.rebased_addr)}
    assert instructions.accepted(bench.abi.isa) - used == set()
