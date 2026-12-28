"""Concrete runs of both functions on the same logical inputs.

Each :class:`Sample` fixes the logical inputs, the buffer's contents, and two
independent environments: stack addresses, return addresses and junk in every
register the calling convention leaves unspecified. The two functions never see
each other's memory.
"""

from __future__ import annotations

import random
from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass, field
from functools import cached_property

from .contract import REFERENCE, Party, Problem, Region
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
    #: Values for the number of items in a region, for functions over a buffer.
    training: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 8, 9)
    held_out: tuple[int, ...] = (6, 7, 12, 13, 21, 32)
    #: Addresses to try for a buffer, modulo 8.
    residues: tuple[int, ...] = (0, 4)
    patterns: tuple[str, ...] = PATTERNS
    #: Number of random inputs per split, for functions whose memory is always the same size.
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
    #: The bytes of each region at entry, by name.
    contents: Mapping[str, bytes] = field(default_factory=dict)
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

    @cached_property
    def memories(self) -> tuple[list[int], list[int]]:
        """A number for public memory at each step of both runs, the same for equal memories."""
        numbers: dict[tuple, int] = {}
        found = []
        for trace in (self.left, self.right):
            start = last = trace.snapshots[0].memory[PUBLIC]  # both runs start from the same
            here = numbers.setdefault((), 0)
            steps = []
            for snapshot in trace.snapshots:
                memory = snapshot.memory[PUBLIC]
                if memory is not last:
                    here, last = numbers.setdefault(tuple((a, memory[a]) for a in memory.differences(start)), len(numbers)), memory
                steps.append(here)
            found.append(steps)
        return found[0], found[1]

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
    draw = random.Random(f"{plan.seed}/{split}")
    bases = [str(r.base.param) for r in contract.regions if not r.base.is_const]
    lengths = list(dict.fromkeys(str(r.count.param) for r in contract.regions if not r.count.is_const))
    if not bases:
        for number in range(plan.samples):
            corner = number % 3 != 2
            values = {i.name: (draw.choice(CORNERS) if corner else draw.getrandbits(64)) & mask(i.bits) for i in contract.inputs}
            # Every other test has nothing special about its memory.
            pattern = "random" if number % 2 == 0 else plan.patterns[number // 2 % len(plan.patterns)]
            if contract.regions:
                chosen, again = _in_turn(plan, number)
                values |= chosen
                pattern = "random" if again % 2 == 0 else plan.patterns[number % len(plan.patterns)]
            else:
                values |= _chosen(plan, draw)
            yield Sample(f"{split}-{number}", split, values, _contents(contract.regions, values, pattern, draw), f"{plan.seed}/{split}/{number}")
        return
    sizes = counts if lengths else [int(contract.regions[0].count.value)]
    for size in sizes:
        for residue in plan.residues:
            for pattern in plan.patterns:
                name = f"{split}-{size}-{residue}-{pattern}"
                values = {i.name: draw.getrandbits(i.bits) for i in contract.inputs} | _chosen(plan, draw)
                for base in dict.fromkeys(bases):
                    values[base] = (draw.randrange(0x10000000, 0x700000000000) & ~0xF) + residue
                for place, length in enumerate(lengths):
                    values[length] = size if place == 0 else draw.choice(counts)
                yield Sample(name, split, values, _contents(contract.regions, values, pattern, draw), f"{plan.seed}/{name}")


def extent(region: Region, inputs: Mapping[str, int]) -> range:
    """The addresses of a region, for given inputs."""
    first, count = evaluate(region.base, inputs), evaluate(region.count, inputs)
    return range(first, first + count * region.stride)  # type: ignore[operator, arg-type]


def _contents(regions: tuple[Region, ...], inputs: Mapping[str, int], pattern: str, draw: random.Random) -> dict[str, bytes]:
    return {r.name: _fill(pattern, len(extent(r, inputs)), draw) for r in regions}


def _chosen(plan: TestPlan, draw: random.Random) -> dict[str, int]:
    return {name: draw.choice(pool) for name, pool in plan.values.items()}


def _in_turn(plan: TestPlan, number: int) -> tuple[dict[str, int], int]:
    """Every value of the first pool in turn, then the same with the next value of the second, and so on.

    Also how often all combinations have been used before.
    """
    values = {}
    for name, pool in plan.values.items():
        number, place = divmod(number, len(pool))
        values[name] = pool[place]
    return values, number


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
    registers = {name: draw.getrandbits(64) for name, bits in abi.registers.items() if bits == 64 and name not in abi.shared}
    # Later additions to the register file have a source of their own, so that the older tests stay the same.
    more = random.Random(f"{sample.seed}/{party.label}/more")
    registers |= {name: more.getrandbits(bits) for name, bits in abi.registers.items() if name not in registers}
    both = random.Random(f"{sample.seed}/shared")
    registers |= {name: both.randrange(count) for name, count in abi.shared.items()}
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
    public: dict[int, int] = {}
    ranges = []
    for region in problem.contract.regions:
        place, contents = extent(region, sample.inputs), sample.contents[region.name]
        public |= {address % 2**64: b for address, b in zip(place, contents, strict=True)}
        ranges.append((place.start, place.stop, region.writable))
    layout = {
        PUBLIC: tuple(ranges),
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
    everything = problem.contract.profile == REFERENCE
    places = [(r, extent(r, pair.sample.inputs)) for r in problem.contract.regions if r.observable or everything]
    ours, theirs = left.memory[PUBLIC], right.memory[PUBLIC]
    for address in ours.differences(theirs) if places else ():
        for region, place in places:
            if address in place:
                return Mismatch(f"byte {address - place.start} of {region.name}", ours[address], theirs[address], address)
    if problem.contract.returns is not None:
        keep = mask(problem.contract.returns)
        a, b = (t.registers[p.abi.result] & keep for t, p in zip((left, right), problem.parties, strict=True))
        if a != b:
            return Mismatch("return value", a, b)
    return None


def trace_to_json(trace: Trace, names: Collection[str]) -> dict:
    """A trace with the named registers at entry and only the changes after that."""
    rows = []
    before: Mapping[str, int] = {}
    heaps: Mapping[str, HeapValue] = trace.snapshots[0].memory
    visits: dict[str, int] = {}
    for index, here in enumerate(trace.snapshots):
        visits[here.location] = visits.get(here.location, 0) + 1
        row: dict = {"row": index, "at": here.location, "visit": visits[here.location]}
        row["registers"] = {n: hex(v) for n, v in here.registers.items() if n in names and before.get(n) != v}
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
        "contents": contents_to_json(sample.contents),
        "left": trace_to_json(pair.left, _shown(problem.parties[0])),
        "right": trace_to_json(pair.right, _shown(problem.parties[1])),
    }


def _shown(party: Party) -> set[str]:
    """The registers worth writing down: all the ordinary ones, and the others if the function uses them."""
    abi = party.abi
    return {"pc"} | {name for name, bits in abi.registers.items() if (bits == 64 and name not in abi.shared) or name in party.function.used}


def contents_to_json(contents: Mapping[str, bytes]) -> str | dict[str, str]:
    """The memory of a sample. A lone buffer needs no name."""
    if not contents.keys() - {"buffer"}:
        return contents.get("buffer", b"").hex()
    return {name: data.hex() for name, data in contents.items()}


def contents_from_json(problem: Problem, saved: str | Mapping[str, str]) -> dict[str, bytes]:
    if isinstance(saved, str):
        return {r.name: bytes.fromhex(saved) for r in problem.contract.regions}
    return {name: bytes.fromhex(data) for name, data in saved.items()}


__all__ = [
    "ENTRY", "FOUND", "HELD_OUT", "PATTERNS", "TRAINING", "Mismatch", "Pair", "Sample", "Setup", "TestPlan",
    "compare", "contents_from_json", "contents_to_json", "extent", "observe", "pair_to_json", "plan_samples", "prepare",
]  # fmt: skip
