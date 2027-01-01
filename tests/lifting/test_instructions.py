"""T04, T12 and N01 on real instructions: what the lifter says against what a machine does.

Run each sample from fixtures/samples.py with random registers. Compare all registers
and memory after running the lifted code and the machine code on this processor or in Unicorn.
"""

import collections
import functools
import itertools
import math
import operator
import pathlib
import random
import re
import struct
from dataclasses import dataclass, replace

import archinfo
import pytest
import samples
from emulator import After, Emulator

from invexalign.execution import engines, image, native
from invexalign.execution.decoding import decode
from invexalign.lifting import instructions as listing
from invexalign.lifting.lift import IMAGE_BASES, lift_symbol, open_binary
from invexalign.model import isa
from invexalign.model.machine import EXIT, FAULTED, PUBLIC, RETURNED, STACK, Check, Open, Trace, run
from invexalign.smt.terms import HeapValue, bvnot

BUILD = pathlib.Path(__file__).resolve().parents[2] / "fixtures" / "build"
ABIS = {"x86_64": isa.SYSV, "aarch64": isa.AAPCS64}
ARGUMENTS = {"x86_64": ("rdi", "rsi", "rdx"), "aarch64": ("x0", "x1", "x2")}

#: The fewest states per form, and per sample. More follow until every block has run, if that can be.
PER_FORM, PER_SAMPLE = 100, 16
BUFFER, STACK_AREA, RETURN, RECORDS = 0x500000000000, 0x7FFF00000000, 0x600000000000, 0x400000000000
#: Where the buffer is if an address has only 32 bits.
SHORT_BUFFER = 0x50000000
SIZE, DEPTH = 256, 256

#: Numbers at which some width overflows, wraps or changes sign, and one that a float of 32 bits gets wrong by way of 64 bits.
CORNERS = (
    0, 1, 2, 7, 8, 31, 32, 63, 64, 0x7F, 0x80, 0xFF, 0x100, 0x7FFF, 0x8000, 0xFFFF, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF,
    0x100000000, 0x7FFFFFFFFFFFFFFF, 0x8000000000000000, 0xFFFFFFFFFFFFFFFE, 0xFFFFFFFFFFFFFFFF, 0x7F7F7F7F7F7F7F7F, 0x8080808080808080,
    0x4000004000000001,
)  # fmt: skip
#: Zeros, the smallest and largest numbers, infinities, quiet and signalling NaNs, and numbers near the limits of integers.
FLOATS = {
    32: (0, 0x80000000, 1, 0x7FFFFF, 0x800000, 0x3F800000, 0xBF800000, 0x3FC00000, 0x7F7FFFFF, 0x7F800000, 0xFF800000,
         0x7FC00001, 0xFFC00002, 0x7F800003, 0xFFA00004, 0x4EFFFFFF, 0x4F000000, 0xCF000000, 0x5F000000, 0x34000000),
    64: (0, 1 << 63, 1, 0xFFFFFFFFFFFFF, 0x10000000000000, 0x3FF0000000000000, 0xBFF0000000000000, 0x3FF8000000000000, 0x7FEFFFFFFFFFFFFF,
         0x7FF0000000000000, 0xFFF0000000000000, 0x7FF8000000000001, 0xFFF8000000000002, 0x7FF0000000000003, 0xFFF4000000000004,
         0x41DFFFFFFFC00000, 0x41E0000000000000, 0xC1E0000000000000, 0x43E0000000000000, 0x47EFFFFFE0000000, 0x3690000000000000),
}  # fmt: skip


@dataclass(frozen=True)
class State:
    registers: dict[str, int]
    #: The contents of the buffer and of the stack, by address.
    memory: dict[int, bytes]
    back: int
    #: Condition flags and rounding mode.
    flags: int
    mode: int


class Bench:
    """One ISA's samples, open in angr, in Unicorn and as machine code."""

    def __init__(self, name: str):
        self.abi = ABIS[name]
        library = BUILD / name / "samples.so"
        self.file = image.load(library.read_bytes())
        self.project = open_binary(library, self.abi, IMAGE_BASES[0])
        self.names = tuple(r for r in self.abi.registers if r not in (*isa.FLAGS, *self.abi.fixed, *self.abi.shared))
        self.emulator = Emulator(name, library.read_bytes(), IMAGE_BASES[0], self.names)
        for area in (BUFFER, SHORT_BUFFER, STACK_AREA, RETURN):
            self.emulator.map(area, 0x100000)
        try:
            self.native = "avx2" in native.features() if name == "x86_64" and not native.runner(name) else False
        except native.Unavailable:
            self.native = False

    def lift(self, symbol: str):
        return lift_symbol(self.project, symbol, self.abi)

    def address(self, symbol: str) -> int:
        return IMAGE_BASES[0] + self.file.symbol(symbol).address

    def state(self, draw: random.Random, number: int, short: bool = False) -> State:
        """A state to start from. Those with different numbers are at different places. ``short`` is for samples with addresses of 32 bits."""

        def word() -> int:
            return draw.choice(CORNERS) if draw.random() < 0.5 else draw.getrandbits(64)

        def lanes(bits: int) -> int:
            """A row of numbers of one width, or of floats."""
            width = draw.choice((8, 16, 32, 64))
            corners = FLOATS[width] if width >= 32 and draw.random() < 0.7 else [c for c in CORNERS if c < 1 << width]
            if draw.random() < 0.3:  # ordinary floats, small enough that sums are not just one of the summands
                form = "<f" if width <= 32 else "<d"
                parts = [struct.pack(form, draw.choice((1, 3, 1000)) * draw.uniform(-2, 2)) for _ in range(bits // 32)]
                return int.from_bytes(b"".join(parts)[: bits // 8], "little")
            found = 0
            for _ in range(0, bits, width):
                found = found << width | (draw.choice(corners) if draw.random() < 0.6 else draw.getrandbits(width))
            return found

        registers = {name: word() if self.abi.registers[name] == 64 else lanes(self.abi.registers[name]) for name in self.names}
        if draw.random() < 0.25:  # equal operands are rare otherwise
            low, wide = word(), lanes(256)
            registers = {name: low if self.abi.registers[name] == 64 else wide & (1 << self.abi.registers[name]) - 1 for name in registers}
        pointer, index, signed = ARGUMENTS[self.abi.isa]
        start = (SHORT_BUFFER if short else BUFFER) + 0x1000 * number + draw.randrange(64)
        registers[pointer] = start + 64 + (draw.getrandbits(32) << 32 if short else 0)
        registers[index] = draw.randrange(8) + (draw.getrandbits(32) << 32 if short else 0)
        registers[signed] = (registers[signed] & ~0xFFFFFFFF) | (draw.randrange(-4, 4) & 0xFFFFFFFF)
        stack = STACK_AREA + 0x1000 * number + 0x800 + 16 * draw.randrange(64) + self.abi.stack_residue
        registers[self.abi.stack_pointer] = stack
        back = self.address("driver_back") if self.abi.isa == "x86_64" else RETURN + 4 * draw.randrange(1024)
        if self.abi.link_register:
            registers[self.abi.link_register] = back
        contents = b"".join(lanes(128).to_bytes(16, "little") for _ in range(SIZE // 16))
        below = draw.randbytes(DEPTH) + back.to_bytes(8, "little")[: self.abi.return_slot]
        return State(registers, {start: contents, stack - DEPTH: below}, back, draw.getrandbits(32), draw.randrange(4))

    def lifted(self, function, state: State):
        """Run the lifted semantics."""
        (buffer, contents), (bottom, below) = state.memory.items()
        heaps = {PUBLIC: HeapValue({buffer + i: b for i, b in enumerate(contents)}), STACK: HeapValue({bottom + i: b for i, b in enumerate(below)})}
        stack = bottom + DEPTH
        layout = {
            PUBLIC: ((buffer, buffer + SIZE, True),),
            STACK: ((bottom, stack, True), (bottom, stack + self.abi.return_slot, False)),
        }
        # Flags on entry are anything at all, and nothing may depend on them.
        extra = {name: 0x5EED + i for i, name in enumerate(isa.FLAGS)} | self.abi.fixed | dict.fromkeys(self.abi.shared, state.mode)
        return run(function, {**extra, **state.registers}, heaps, layout, 200)

    def returning(self, function, sample, draw: random.Random, enough: int) -> tuple[list[State], list[Trace]]:
        """So many states from which the function comes back, and what the lifted code does. In the others a division has no result."""
        states, traces = [], []
        for tried in itertools.count():
            state = self.state(draw, len(states), sample.short)
            trace = self.lifted(function, state)
            if "division" not in trace.detail:
                states.append(state)
                traces.append(trace)
            if len(states) == enough:
                return states, traces
            assert tried < 50 * enough, (sample, trace.detail)
        raise AssertionError

    def emulated(self, function, state: State) -> After:
        return self.emulator.run(function.address, state.back, state.registers, state.memory, state.flags)

    def areas(self, states: list[State]) -> list[native.Area]:
        """The library, and the memory of some states."""
        writable = native.READ | native.WRITE
        areas = [native.Area(IMAGE_BASES[0] + s.address, s.contents, writable if s.writable else native.READ | native.EXECUTE) for s in self.file.segments]
        return areas + [native.Area(address, data) for state in states for address, data in state.memory.items()]

    def once(self, start: int, state: State) -> native.Finished:
        """Run on this processor from an address in the middle of a sample."""
        areas = self.areas([state])
        stack = state.registers["rsp"]
        areas.append(native.Area(stack, RETURN.to_bytes(8, "little")))
        return native.call("x86_64", areas, state.registers, start, RETURN)

    def executed(self, function, states: list[State]) -> list[After]:
        """Run on this processor, by way of the driver in the library."""
        assert self.abi.isa == "x86_64"
        areas = self.areas(states)
        records = bytearray()
        for state in states:
            general = b"".join(state.registers[name].to_bytes(8, "little") for name in samples.GENERAL)
            vectors = b"".join(state.registers[f"ymm{n}"].to_bytes(32, "little") for n in range(16))
            rest = struct.pack("<QII Q", state.flags & 0x8D5 | 2, 0x1F80 | state.mode << 13, 0, function.address)
            records += (general + vectors + rest).ljust(samples.RECORD, b"\0")
        areas += [native.Area(RECORDS, bytes(records)), native.Area(STACK_AREA - 0x3000, bytes(0x1000))]
        stack = STACK_AREA - 0x2100
        areas.append(native.Area(stack, RETURN.to_bytes(8, "little")))
        start = {**dict.fromkeys(samples.GENERAL, 0), "rdi": RECORDS, "rsi": RECORDS + len(records), "rsp": stack}
        found = native.call("x86_64", areas, start, self.address("driver"), RETURN)
        assert not found.signal, f"signal {found.signal}"

        def after(address: int, before: bytes) -> bytes:
            return bytes(found.changed.get(address + i, b) for i, b in enumerate(before))

        results = []
        for number, state in enumerate(states):
            first = samples.RECORD * number
            record = after(RECORDS + first, bytes(records[first : first + samples.RECORD]))
            registers = {name: int.from_bytes(record[8 * n : 8 * n + 8], "little") for n, name in enumerate(samples.GENERAL)}
            places = {f"ymm{n}": samples.AT_VECTORS + 32 * n for n in range(16)}
            registers |= {name: int.from_bytes(record[at : at + 32], "little") for name, at in places.items()}
            results.append(After(registers, state.back, {address: after(address, data) for address, data in state.memory.items()}))
        return results


@functools.cache
def forms_of(name: str) -> dict[str, frozenset[str]]:
    """The forms in each sample."""
    library = image.load((BUILD / name / "samples.so").read_bytes())
    decoder = {"x86_64": archinfo.ArchAMD64, "aarch64": archinfo.ArchAArch64}[name]().capstone
    found = {}
    for sample in samples.SAMPLES[name]:
        if not sample.refused:
            symbol = library.symbol(sample.name)
            lines = decoder.disasm(library.code(symbol), symbol.address)
            found[sample.name] = frozenset(f"{line.mnemonic} {listing.form(name, line)}" for line in lines)
    return found


@functools.cache
def homes(name: str) -> dict[str, str]:
    """Assign each form to the instruction it tests or to the instruction that uses it most."""
    counts = collections.defaultdict(collections.Counter)
    for sample in samples.SAMPLES[name]:
        if not sample.refused:
            for form in forms_of(name)[sample.name]:
                counts[form][sample.about] += 1
    found = {}
    for form, uses in counts.items():
        mnemonic = form.partition(" ")[0]
        by_name = mnemonic in uses and form not in ("ret [c3]", "ret [d6]")
        found[form] = mnemonic if by_name else max(uses, key=lambda one: (uses[one], one))
    return found


@functools.cache
def states_for(name: str) -> dict[str, int]:
    """How many states each sample gets, so that the samples of an instruction are enough for all forms that they answer for."""
    home = homes(name)
    own = {sample.name: {form for form in forms_of(name)[sample.name] if home[form] == sample.about} for sample in samples.SAMPLES[name] if not sample.refused}
    uses = collections.Counter(form for some in own.values() for form in some)
    return {sample: max([PER_SAMPLE, *(math.ceil(PER_FORM / uses[form]) for form in some)]) for sample, some in own.items()}


@pytest.fixture(scope="module", params=samples.SAMPLES)
def bench(request):
    return Bench(request.param)


def groups():
    for name, every in samples.SAMPLES.items():
        about = collections.defaultdict(list)
        for sample in every:
            if not sample.refused:
                about[sample.about].append(sample)
        for instruction, some in about.items():
            yield pytest.param(name, some, id=f"{name}-{instruction}")


@pytest.mark.parametrize(("bench", "some"), list(groups()), indirect=["bench"])
def test_lifted_code_does_what_a_machine_does(bench, some):
    """Where the manual leaves a result open, only the rest has to agree. States in which a division faults have a test of their own."""
    exhaustive, ran = 0, collections.Counter()
    for sample in some:
        function = bench.lift(sample.name)
        assert function.unsupported == (), sample
        inside = forms_by_block(bench, function, sample)
        if sample.native and not bench.native:
            pytest.skip("this needs an x86-64 processor with AVX2")
        draw, other = random.Random(sample.name), with_open_values_turned(function)
        seen, enough = set(), states_for(bench.abi.isa)[sample.name]
        for turn in itertools.count():
            states, traces = bench.returning(function, sample, draw, enough)
            judges = {} if sample.native else {"Unicorn": [bench.emulated(function, state) for state in states]}
            if bench.native:
                judges["the processor"] = bench.executed(function, states)
            for number, (state, trace) in enumerate(zip(states, traces, strict=True)):
                assert trace.status == RETURNED, (sample, trace.detail)
                here = trace.last
                seen |= {s.location for s in trace.snapshots}
                for snapshot in trace.snapshots[1:-1]:
                    ran.update(inside[snapshot.location])
                for judge, results in judges.items():
                    compare(bench, sample, state, here, results[number], judge, bench.lifted(other, state).last if other else here)
                if "Unicorn" in judges:
                    built_in = {address + i for address, data in function.constants for i in range(len(data))}
                    touched = [step for step in judges["Unicorn"][number].touched if step[0] or step[1] not in built_in]
                    assert [(t.writes, t.address + i) for t in trace.touches for i in range(t.size)] == touched, sample
            if seen >= set(function.blocks) or turn >= 3:
                break
        exhaustive += seen >= set(function.blocks)
    assert exhaustive, "no sample of this instruction ran every block"
    own = [form for form, home in homes(bench.abi.isa).items() if home == some[0].about]
    assert {form: ran[form] for form in own if ran[form] < PER_FORM} == {}


def forms_by_block(bench, function, sample) -> dict[str, list[str]]:
    """The form of every instruction in each block."""
    place = bench.file.symbol(sample.name)
    code = bench.file.read(place.address, place.size)
    forms = {f"+{line.address:#x}": f"{line.mnemonic} {listing.form(bench.abi.isa, line)}".strip() for line in bench.project.arch.capstone.disasm(code, 0)}
    return {name: [forms[at] for at, _ in block.instructions] for name, block in function.blocks.items()}


def with_open_values_turned(function):
    """The same function, except that each value that the manual leaves open is the opposite in every bit. Nothing if there is no such value."""
    blocks = {
        name: replace(block, events=tuple(replace(e, usual=bvnot(e.usual)) if isinstance(e, Open) else e for e in block.events))
        for name, block in function.blocks.items()
    }
    return replace(function, blocks=blocks) if blocks != function.blocks else None


def compare(bench, sample, state, here, real, judge, other):
    """``other`` is how the function ends with other values for what the manual leaves open. Only the bits that are the same count."""
    assert not real.problem, (sample, judge, real.problem)
    assert here.location == EXIT and here.registers["pc"] == real.pc == state.back, (sample, judge)
    agree = near if sample.close else operator.eq
    wrong = {}
    for name in bench.names:
        mine, settled = here.registers[name], ~(here.registers[name] ^ other.registers[name])
        if not agree(mine & settled, real.registers[name] & settled):
            wrong[name] = hex(mine), hex(real.registers[name]), hex(~settled)
    assert not wrong, (sample, judge, {n: hex(v) for n, v in state.registers.items()}, state.mode)
    for region, (start, after) in zip((PUBLIC, STACK), real.memory.items(), strict=True):
        heap, loose = here.memory[region], other.memory[region]
        found = [i for i, byte in enumerate(after) if (heap[start + i] ^ byte) & ~(heap[start + i] ^ loose[start + i])]
        assert not found, (sample, judge, region, found)


def near(mine: int, real: int) -> bool:
    """Whether two rows of 32-bit floats agree, up to what the manual allows for an estimate."""
    for shift in range(0, 256, 32):
        one, two = (number >> shift & 0xFFFFFFFF for number in (mine, real))
        x, y = struct.unpack("<ff", struct.pack("<II", one, two))
        # Around the smallest normal number, a processor may also give zero.
        if one != two and not abs(x - y) <= 1.501 * 2**-12 * abs(x) and not (y == 0 and abs(x) < 1.001 * 2**-126 and (one ^ two) >> 31 == 0):
            return False
    return True


@pytest.mark.parametrize("bench", ["x86_64"], indirect=True)
def test_what_the_emulator_gets_wrong(bench):
    """The processor agrees with the lifted code about these samples, as other tests show. Unicorn does not, so replays do not ask it.

    If this fails because fewer are wrong, Unicorn has been repaired, and the replays may ask it again.
    """
    integers = r"andn|bextr|bls\w+|pshufb|ph(add|sub)\w+|rorx|sarx|sh[lr]x|[lt]zcnt|pabs\w|psign\w|palignr|pmadd\w+"
    wrong, right, known = set(), set(), engines.MISTAKES | engines.WIDE_MISTAKES
    for sample in samples.SAMPLES["x86_64"]:
        if not sample.native or not re.fullmatch(integers, sample.about) or any(line.startswith("v") for line in sample.code):
            continue
        function, draw = bench.lift(sample.name), random.Random(sample.name)
        other = with_open_values_turned(function) or function
        states = [bench.state(draw, number, sample.short) for number in range(40)]
        # A replay looks at the code that ran, in the notation of ``decode``. The target instruction is the last one in ``sample.code``.
        line = [found.text for found in decode(function.code, function.address)][len(sample.code) - 1]
        for state in states:
            here, turned = (bench.lifted(some, state).last for some in (function, other))
            try:
                compare(bench, sample, state, here, bench.emulated(function, state), "Unicorn", turned)
            except AssertionError:
                wrong.add(line)
        right |= {line} - wrong
    assert wrong and all(any(re.match(pattern, line) for pattern in known) for line in wrong), wrong
    assert {pattern for pattern in known if any(re.match(pattern, line) for line in wrong)} == known.keys()
    assert not [line for line in right if any(re.match(pattern, line) for pattern in known) and not line.startswith("bextr")], right


@pytest.mark.parametrize("bench", ["x86_64"], indirect=True)
def test_a_division_faults_if_the_quotient_does_not_fit(bench):
    """At random states and on the border, the lifted code and the processor agree about when."""
    if not bench.native:
        pytest.skip("this needs an x86-64 processor with AVX2")
    found = collections.Counter()
    for sample in samples.SAMPLES["x86_64"]:
        if sample.about not in ("div", "idiv") or sample.refused or len(sample.code) > 1:
            continue
        form = next(form for form in forms_of("x86_64")[sample.name] if form.startswith(sample.about))
        function, draw = bench.lift(sample.name), random.Random(sample.name)
        width = int(re.search(r"\d+", form)[0])
        for number in range(60):
            state = bench.state(draw, 0)
            if number % 3:  # a quotient that is the largest or the smallest one that fits, or one step beyond
                on_the_border(state, sample.about == "idiv", width, sample.code[0].split(maxsplit=1)[1], draw)
            fault = bench.lifted(function, state).status == FAULTED
            assert bench.once(function.address, state).signal == (8 if fault else 0), (sample, number)
            found[form, fault] += 1
    assert len(found) == 2 * 18 and min(found.values()) >= 5, found


def on_the_border(state, signed: bool, width: int, place: str, draw: random.Random) -> None:
    """Put a dividend and a divisor into a state, so that the quotient just fits, or just does not."""
    lowest, highest = (-(1 << width - 1), (1 << width - 1) - 1) if signed else (0, (1 << width) - 1)
    divisor = 0
    while divisor == 0:
        divisor = draw.choice((draw.randint(lowest, highest), draw.choice((lowest, highest, 1, -1 if signed else 2))))
    quotient = draw.choice((highest, highest + 1, *((lowest, lowest - 1) if signed else ())))
    size = abs(divisor)
    rest = draw.choice((0, size - 1, draw.randrange(size)))
    dividend = quotient * divisor + (rest if (quotient < 0) == (divisor < 0) else -rest)
    dividend = min(max(dividend, -(1 << 2 * width - 1)), (1 << 2 * width - 1) - 1) if signed else dividend % (1 << 2 * width)
    parts = {"rax": (dividend, 2 * width)} if width == 8 else {"rax": (dividend, width), "rdx": (dividend >> width, width)}
    for name, (value, bits) in parts.items():
        state.registers[name] = state.registers[name] >> bits << bits | value % (1 << bits)
    if place.startswith("c"):  # ch is the second byte of the register
        shift = 8 if place == "ch" else 0
        mask = (1 << width) - 1 << shift
        state.registers["rcx"] = state.registers["rcx"] & ~mask | (divisor % (1 << width)) << shift
    elif place.startswith("r"):
        state.registers["rcx"] = divisor % (1 << width)
    elif place.startswith("e"):
        state.registers["rcx"] = state.registers["rcx"] >> 32 << 32 | divisor % (1 << width)
    else:
        (start, contents), *_ = state.memory.items()
        at = state.registers["rdi"] + 6 - start
        state.memory[start] = contents[:at] + (divisor % (1 << width)).to_bytes(width // 8, "little") + contents[at + width // 8 :]


@pytest.mark.parametrize(
    ("bench", "sample"), [pytest.param(i, s, id=f"{i}-{s.name}") for i, every in samples.SAMPLES.items() for s in every if s.refused], indirect=["bench"]
)
def test_it_says_why_it_refuses(bench, sample):
    assert [found.partition(" at ")[0] for found in bench.lift(sample.name).unsupported] == [sample.refused]


@pytest.mark.parametrize(
    ("name", "code"),
    [
        ("nop", "0f1fc8"),
        ("popfq", "9d"),
        ("cld", "fc"),
        ("cli", "fa"),
        ("sti", "fb"),
        ("hlt", "f4"),
        ("fld1", "d9e8"),
        ("movsd", "a5"),
        ("cmpsd", "a7"),
        ("lodsb", "ac"),
        ("scasb", "ae"),
        ("stosq", "48ab"),
        ("pext", "c4e26af5c1"),
        ("lock xchg", "f0488707"),
        ("cmpxchg", "0fb1ca"),
        ("cmpxchg8b", "0fc708"),
        ("rdtscp", "0f01f9"),
        ("wrpkru", "0f01ef"),
        ("ldmxcsr", "0fae17"),
        ("vaddps", "62f17c0858c1"),
        ("vcmpeq_uqps", "c4e178c2c108"),
        ("vcmpneq_oqps", "c4e178c2c10c"),
        ("vcmpeq_uspd", "c4e179c2c118"),
        ("vcmpneq_ossd", "c4e17bc2c11c"),
        ("dpps", "660f3a40c1f1"),
        ("dppd", "660f3a41c131"),
        ("vdpps", "c4e37940c1f1"),
        ("vdppd", "c4e37941c131"),
        ("cldemote", "0f1c07"),
        ("vpmaskmovd", "c4e2718c07"),
    ],
)
def test_unsupported_x86_instructions_are_refused(name, code):
    [line] = archinfo.ArchAMD64().capstone.disasm(bytes.fromhex(code), 0)
    assert line.mnemonic == name
    assert listing.refusal("x86_64", line) == name.replace(" ", "-")


@pytest.mark.parametrize(("name", "code"), [("sal", "c1f002 d3f0 c0f008"), ("shl", "c1e002 d3e0 c0e008")])
def test_left_shift_flags_depend_on_the_count(name, code):
    two, variable, full_width = archinfo.ArchAMD64().capstone.disasm(bytes.fromhex(code), 0)
    assert two.mnemonic == variable.mnemonic == full_width.mnemonic == name
    assert "OF" in listing.flag_use("x86_64", two).spoils
    assert not listing.flag_use("x86_64", variable).sets
    assert "CF" in listing.flag_use("x86_64", full_width).spoils


def test_movbe_requires_the_movbe_feature():
    [line] = archinfo.ArchAMD64().capstone.disasm(bytes.fromhex("0f38f007"), 0)
    assert listing.features("x86_64", line) == {"MOVBE"}


@pytest.mark.parametrize(
    ("name", "code"),
    [
        ("fmsub", "0080001f"),
        ("fnmadd", "0000201f"),
        ("fnmsub", "0080201f"),
        ("fadd", "0028201e"),
        ("ldaxr", "00fc5fc8"),
        ("stlxr", "00fc01c8"),
        ("swp", "008020f8"),
        ("tlbi", "1f8708d5"),
        ("dsb", "9f3f03d5"),
        ("isb", "df3f03d5"),
    ],
)
def test_unsupported_arm_instructions_are_refused(name, code):
    [line] = archinfo.ArchAArch64().capstone.disasm(bytes.fromhex(code), 0)
    assert line.mnemonic == name
    assert listing.refusal("aarch64", line) == name


@pytest.mark.parametrize("bench", ["x86_64"], indirect=True)
def test_a_long_integer_is_rounded_once(bench):
    """VEX makes it a float of 64 bits first, and then one of 32. This number would come out one step too low that way."""
    sample = next(s for s in samples.SAMPLES["x86_64"] if s.code == ("cvtsi2ss xmm1, rdx",))
    function, state = bench.lift(sample.name), replace(bench.state(random.Random(1), 0), mode=0)
    state.registers["rdx"] = (1 << 62) + (1 << 38) + 1
    results = [bench.lifted(function, state).last] + (bench.executed(function, [state]) if bench.native else [])
    assert {found.registers["ymm1"] & 0xFFFFFFFF for found in results} == {0x5E800001}


@pytest.mark.parametrize("name", samples.SAMPLES)
def test_some_instruction_answers_for_every_form(name):
    home, states = homes(name), states_for(name)
    covered = collections.Counter()
    for sample in samples.SAMPLES[name]:
        if not sample.refused:
            for form in forms_of(name)[sample.name]:
                if home[form] == sample.about:
                    covered[form] += states[sample.name]
    assert {form: covered[form] for form in home if covered[form] < PER_FORM} == {}


@pytest.mark.parametrize("bench", ["x86_64"], indirect=True)
def test_a_misaligned_address_is_a_fault(bench):
    """Every vector instruction that needs an aligned address says so, and the others do not. The processor agrees."""
    if not bench.native:
        pytest.skip("this needs an x86-64 processor with AVX2")
    tried = {}
    for sample in samples.SAMPLES["x86_64"]:
        if sample.refused or sample.short or sample.about == "mixture":
            continue
        place = bench.file.symbol(sample.name)
        for line in bench.project.arch.capstone.disasm(bench.file.read(place.address, place.size), IMAGE_BASES[0] + place.address):
            operands = listing.form("x86_64", line)
            if ("m128" in operands or "m256" in operands) and (line.mnemonic, operands) not in tried:
                draw = random.Random(sample.name)
                state = bench.state(draw, 0)
                # Start at this very instruction, with an address that is one too high.
                state.registers["rdi"] = (state.registers["rdi"] & -32) + 1
                real = bench.once(line.address, state)
                multiple = listing.correction("x86_64", line).alignment
                assert real.signal == (11 if multiple > 1 else 0), f"{line.mnemonic} {operands}"
                checks = [e for block in bench.lift(sample.name).blocks.values() for e in block.events if isinstance(e, Check) and "aligned" in e.fault]
                assert bool(checks) == (multiple > 1), f"{line.mnemonic} {operands}"
                tried[line.mnemonic, operands] = multiple
    assert collections.Counter(tried.values()).keys() >= {1, 16}


@pytest.mark.parametrize("bench", ["x86_64"], indirect=True)
def test_an_operand_in_memory_is_as_wide_as_the_lifter_says(bench):
    """The processor gets by if its last byte is the last one on a page, and not if it is one step further."""
    if not bench.native:
        pytest.skip("this needs an x86-64 processor with AVX2")
    alone, end = 0x700000000000, BUFFER + 0x10000
    wanted = {form for form in homes("x86_64") if in_memory(form)}
    tried = set()
    for sample in samples.SAMPLES["x86_64"]:
        if sample.refused or sample.short or not forms_of("x86_64")[sample.name] & (wanted - tried):
            continue
        place = bench.file.symbol(sample.name)
        state = bench.state(random.Random(sample.name), 0)
        state.registers["rdi"] = (state.registers["rdi"] & -64) + 64
        touches = collections.defaultdict(list)
        for touch in bench.lifted(bench.lift(sample.name), state).touches:
            touches[touch.at].append(touch)
        for line in bench.project.arch.capstone.disasm(bench.file.read(place.address, place.size), 0):
            form, found = f"{line.mnemonic} {listing.form('x86_64', line)}", touches[f"+{line.address:#x}"]
            if form not in wanted - tried or not found or any(touch.region == STACK for touch in found):
                continue
            last = max(touch.address + touch.size for touch in found)
            step, signals = listing.correction("x86_64", line).alignment, []
            for beyond in (0, step):
                registers = {**state.registers, "rdi": state.registers["rdi"] + end - last + beyond}
                areas = [
                    native.Area(alone, bytes(line.bytes) + b"\xc3", native.READ | native.EXECUTE),
                    native.Area(end - 0x2000, bytes(0x2000), native.READ | native.WRITE),
                    native.Area(registers["rsp"], RETURN.to_bytes(8, "little"), native.READ | native.WRITE),
                ]
                signals.append(native.call("x86_64", areas, registers, alone, RETURN).signal)
            assert signals[0] in (0, 8 if "div" in line.mnemonic else 0) and signals[1] == 11, (form, sample.name, signals)
            tried.add(form)
    assert tried == wanted


def in_memory(form: str) -> bool:
    """Whether an instruction loads or stores its operand in memory, and nothing on the stack besides."""
    mnemonic, _, kinds = form.partition(" ")
    return any(kind.strip().startswith("m") for kind in kinds.split(",")) and mnemonic not in ("lea", "nop", "push", "pop")
