"""Concrete runs of both functions on the same logical inputs.

Each :class:`Sample` fixes the logical inputs, the buffer's contents, and two
independent environments: stack addresses, return addresses and junk in every
register the calling convention leaves unspecified. The two functions never see
each other's memory.
"""

from __future__ import annotations

import random
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field

from .contract import Party, Problem
from .machine import ENTRY, PUBLIC, RETURNED, STACK, Layout, Path, Trace, run
from .terms import HeapValue, evaluate, mask

TRAINING, HELD_OUT, FOUND = "training", "held-out", "found by the solver"
PATTERNS = ("random", "zeros", "ones", "alternating")
CORNERS = (0, 1, 2, 3, 0x7F, 0x80, 0xFF, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, 0x7FFFFFFFFFFFFFFF, 0x8000000000000000, mask(64))


@dataclass(frozen=True)
class TestPlan:
    """How to choose concrete inputs. Limits here never limit a proof."""

    __test__ = False  # not a test case, whatever pytest makes of the name

    seed: int = 20190622
    #: Values of the region's count, for functions over a buffer.
    training: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 8, 9)
    held_out: tuple[int, ...] = (6, 7, 12, 13, 21, 32)
    #: Buffer addresses to try, modulo 8.
    residues: tuple[int, ...] = (0, 4)
    patterns: tuple[str, ...] = PATTERNS
    #: Number of random inputs per split, for functions without a buffer.
    samples: int = 24
    #: Values to draw from for particular inputs, where random ones would mostly
    #: break the contract.
    values: Mapping[str, tuple[int, ...]] = field(default_factory=dict)
    #: Longest run, in blocks.
    limit: int = 4000


@dataclass(frozen=True)
class Sample:
    """One test: values for the logical inputs and for everything unspecified."""

    id: str
    split: str
    inputs: Mapping[str, int]
    contents: bytes = b""
    seed: str = ""
    #: Values for particular entry registers, by state variable (``L.rax``).
    #: Any register not listed gets junk that depends only on the seed.
    registers: Mapping[str, int] = field(default_factory=dict)


@dataclass
class Pair:
    """Both runs of one sample."""

    sample: Sample
    ghosts: Mapping[str, object]
    left: Trace
    right: Trace
    _positions: dict[int, dict[str, object]] = field(default_factory=dict, repr=False)

    @property
    def paths(self) -> tuple[Path, Path]:
        return tuple(s.location for s in self.left.snapshots), tuple(s.location for s in self.right.snapshots)

    def environment(self, labels: tuple[str, str], i: int, j: int) -> dict[str, object]:
        """Values of all state variables when the runs stand at ``i`` and ``j``."""
        found = dict(self.ghosts)
        for label, trace, index in ((labels[0], self.left, i), (labels[1], self.right, j)):
            here = trace.snapshots[index]
            found |= {f"{label}.{name}": value for name, value in here.registers.items()}
            found |= {f"{label}.{name}": value for name, value in here.memory.items()}
        return found


def plan_samples(problem: Problem, plan: TestPlan) -> list[Sample]:
    return [*_samples(problem, plan, TRAINING, plan.training), *_samples(problem, plan, HELD_OUT, plan.held_out)]


def _samples(problem: Problem, plan: TestPlan, split: str, counts: tuple[int, ...]) -> Iterator[Sample]:
    contract = problem.contract
    region = contract.region
    draw = random.Random(f"{plan.seed}/{split}")
    if region is None:
        for number in range(plan.samples):
            corner = number % 3 != 2
            values = {i.name: (draw.choice(CORNERS) if corner else draw.getrandbits(64)) & mask(i.bits) for i in contract.inputs}
            values |= _chosen(plan, draw)
            yield Sample(f"{split}-{number}", split, values, seed=f"{plan.seed}/{split}/{number}")
        return
    base = str(region.base.param)
    sizes = [int(region.count.value)] if region.count.is_const else counts
    for size in sizes:
        for residue in plan.residues:
            for pattern in plan.patterns:
                name = f"{split}-{size}-{residue}-{pattern}"
                values = {i.name: draw.getrandbits(i.bits) for i in contract.inputs} | _chosen(plan, draw)
                values[base] = (draw.randrange(0x10000000, 0x700000000000) & ~0xF) + residue
                if not region.count.is_const:
                    values[str(region.count.param)] = size
                contents = _fill(pattern, size * region.stride, draw)
                yield Sample(name, split, values, contents, seed=f"{plan.seed}/{name}")


def _chosen(plan: TestPlan, draw: random.Random) -> dict[str, int]:
    return {name: draw.choice(pool) for name, pool in plan.values.items()}


def _fill(pattern: str, size: int, draw: random.Random) -> bytes:
    match pattern:
        case "zeros":
            return bytes(size)
        case "ones":
            return b"\xff" * size
        case "alternating":
            return (b"\x55\x55\x55\x55\xaa\xaa\xaa\xaa" * (size // 8 + 1))[:size]
        case "random":
            return draw.randbytes(size)
    raise ValueError(f"unknown pattern {pattern!r}, expected one of {', '.join(PATTERNS)}")


@dataclass(frozen=True)
class Setup:
    """The machine state one function starts from."""

    registers: Mapping[str, int]
    memory: Mapping[str, HeapValue]
    layout: Layout
    stack0: int
    return_address: int


def prepare(problem: Problem, party: Party, sample: Sample) -> Setup:
    """Put a sample's inputs where the calling convention says they go."""
    abi = party.abi
    draw = random.Random(f"{sample.seed}/{party.label}")
    registers = {name: draw.getrandbits(64) for name in abi.registers}
    depth = problem.contract.stack
    stack0 = (draw.randrange(0x7FF000000000, 0x7FFFFF000000) & ~0xF) + abi.stack_residue
    return_address = draw.randrange(0x10000, 0x7F0000000000)
    for item in problem.contract.inputs:
        register, width = abi.view(party.arguments[item.name])
        carried = min(width, item.bits)
        junk = registers[register] & ~mask(carried)
        registers[register] = junk | (sample.inputs[item.name] & mask(carried))
    registers[abi.stack_pointer] = stack0
    registers |= abi.fixed
    registers |= {name: sample.registers[v] for name in registers if (v := f"{party.label}.{name}") in sample.registers}
    stack0 = registers[abi.stack_pointer]
    return_address = sample.registers.get(str(party.return_address.param), return_address)
    stack: dict[int, int] = {}
    if abi.link_register:
        registers[abi.link_register] = return_address
    else:
        stack = {stack0 + i: b for i, b in enumerate(return_address.to_bytes(abi.return_slot, "little"))}
    noise = draw.getrandbits(32)
    region = problem.contract.region
    public: dict[int, int] = {}
    ranges: tuple[tuple[int, int, bool], ...] = ()
    if region is not None:
        base = sample.inputs[str(region.base.param)]
        public = {base + i: b for i, b in enumerate(sample.contents)}
        ranges = ((base, base + len(sample.contents), region.writable),)
    layout = {
        PUBLIC: ranges,
        STACK: ((stack0 - depth, stack0, True), (stack0 - depth, stack0 + abi.return_slot, False)),
    }
    memory = {PUBLIC: HeapValue(public), STACK: HeapValue(stack, lambda a: (a * 2654435761 ^ noise) >> 13 & 0xFF)}
    return Setup(registers, memory, layout, stack0, return_address)


def observe(problem: Problem, sample: Sample, limit: int) -> Pair | None:
    """Run both functions on one sample, each on its own copy of the input.

    Returns None if the contract does not allow this input.
    """
    ghosts: dict[str, object] = dict(sample.inputs)
    traces = []
    for party in problem.parties:
        setup = prepare(problem, party, sample)
        for register in party.abi.registers:
            ghosts[party.initially(register).param] = setup.registers[register]  # type: ignore[index]
        ghosts[party.return_address.param] = setup.return_address  # type: ignore[index]
        traces.append(run(party.function, setup.registers, setup.memory, setup.layout, limit, setup.return_address))
    pair = Pair(sample, ghosts, *traces)
    start = pair.environment((problem.parties[0].label, problem.parties[1].label), 0, 0)
    for fact in (*problem.everywhere, *problem.at_entry):
        if not evaluate(fact.term, start):
            raise AssertionError(f"sample {sample.id} was set up wrongly: {fact.text} does not hold")
    return pair if all(evaluate(a.term, start) for a in problem.assumptions()) else None


@dataclass(frozen=True)
class Mismatch:
    """The two functions returned with different observable results."""

    what: str
    left: int
    right: int
    address: int | None = None


def compare(problem: Problem, pair: Pair) -> Mismatch | None:
    """Compare what a caller can see after both functions returned."""
    if pair.left.status != RETURNED or pair.right.status != RETURNED:
        return None
    left, right = pair.left.last, pair.right.last
    region = problem.contract.region
    if region is not None and region.observable:
        ours, theirs = left.memory[PUBLIC], right.memory[PUBLIC]
        base = pair.sample.inputs[str(region.base.param)]
        for address in ours.differences(theirs):
            if base <= address < base + len(pair.sample.contents):
                return Mismatch(f"byte {address - base} of {region.name}", ours[address], theirs[address], address)
    if problem.contract.returns is not None:
        keep = mask(problem.contract.returns)
        a, b = (t.registers[p.abi.result] & keep for t, p in zip((left, right), problem.parties, strict=True))
        if a != b:
            return Mismatch("return value", a, b)
    return None


def trace_to_json(trace: Trace, abi_registers: tuple[str, ...]) -> dict:
    """A trace with full registers at entry and only the changes after that."""
    rows = []
    before: Mapping[str, int] = {}
    heaps: Mapping[str, HeapValue] = trace.snapshots[0].memory
    visits: dict[str, int] = {}
    for index, here in enumerate(trace.snapshots):
        visits[here.location] = visits.get(here.location, 0) + 1
        row: dict = {"row": index, "at": here.location, "visit": visits[here.location]}
        row["registers"] = {n: hex(v) for n, v in here.registers.items() if n in (*abi_registers, "pc") and before.get(n) != v}
        for region, heap in here.memory.items():
            if changed := heap.differences(heaps[region]):
                row[f"{region} writes"] = {hex(a): f"{heap[a]:02x}" for a in changed}
        rows.append(row)
        before, heaps = here.registers, here.memory
    return {"status": trace.status, "detail": trace.detail, "rows": rows}


def pair_to_json(problem: Problem, pair: Pair) -> dict:
    sample = pair.sample
    return {
        "test": sample.id,
        "split": sample.split,
        "inputs": {name: hex(value) for name, value in sample.inputs.items()},
        "contents": sample.contents.hex(),
        "left": trace_to_json(pair.left, problem.parties[0].abi.registers),
        "right": trace_to_json(pair.right, problem.parties[1].abi.registers),
    }


__all__ = [
    "ENTRY", "FOUND", "HELD_OUT", "PATTERNS", "TRAINING", "Mismatch", "Pair", "Sample", "Setup", "TestPlan",
    "compare", "observe", "pair_to_json", "plan_samples", "prepare",
]  # fmt: skip
