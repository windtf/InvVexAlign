"""Concrete runs of both functions on the same logical inputs.

Each :class:`Sample` fixes the logical inputs, the memory that both functions start
from, and two independent environments: stack addresses, return addresses and junk in
every register the calling convention leaves unspecified. The two functions never see
each other's memory.

The planned samples fall into three groups that share no input. The search learns from
the **training** runs and tests its guesses on the **held-out** ones. It never sees the
**blind** ones: they are run once a proof is complete, which they must not contradict.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import random
from collections import Counter
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from functools import cached_property

from .contract import HISTORICAL, Party, Problem, Region, merged
from .isa import FLAGS
from .machine import CONSTANTS, ENTRY, PUBLIC, RETURNED, STACK, UNFINISHED, Layout, Path, Trace, run
from .terms import HeapValue, evaluate, mask

TRAINING, HELD_OUT, BLIND, FOUND = "training", "held-out", "blind", "found by the solver"
PATTERNS = ("random", "zeros", "ones", "alternating")
CORNERS = (0, 1, 2, 3, 0x7F, 0x80, 0xFF, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, 0x7FFFFFFFFFFFFFFF, 0x8000000000000000, mask(64))
#: Numbers below this one replace larger ones in a test that takes too long.
SMALL = 61


@dataclass(frozen=True)
class TestPlan:
    """How to choose concrete inputs. Limits here never limit a proof."""

    __test__ = False  # not a test case, whatever pytest makes of the name

    seed: int = 20190622
    #: Values for the number of items in a region, for functions over a buffer.
    training: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 8, 9)
    held_out: tuple[int, ...] = (6, 7, 12, 13, 21, 32)
    blind: tuple[int, ...] = (0, 1, 10, 11, 17, 34)
    #: Addresses to try for a buffer, modulo 8.
    residues: tuple[int, ...] = (0, 4)
    patterns: tuple[str, ...] = PATTERNS
    #: Number of random inputs per split, for functions whose memory is always the same size.
    samples: int = 24
    #: Values to draw from for particular inputs, where random ones would mostly
    #: break the contract.
    values: Mapping[str, tuple[int, ...]] = field(default_factory=dict)
    #: A file of entry states that somebody else chose, for each split ``samples`` of them.
    states: StateFile | None = None
    #: Longest run, in blocks. A test that needs more gives way to one with smaller numbers.
    limit: int = 4000


@dataclass(frozen=True)
class StateFile:
    """Entry states in JSON: a list ``states``, each with a ``name``, its ``inputs`` and stretches of ``memory``."""

    path: pathlib.Path
    sha256: str

    def read(self) -> list[Given]:
        try:
            data = self.path.read_bytes()
        except OSError as problem:
            raise ValueError(f"cannot read {self.path}: {problem.strerror}") from problem
        if (found := hashlib.sha256(data).hexdigest()) != self.sha256:
            raise ValueError(f"{self.path} has SHA-256 {found}, but the case asks for {self.sha256}")
        states = [
            Given(
                state["name"],
                {name: int(value, 16) for name, value in state["inputs"].items()},
                {int(first, 16): bytes.fromhex(held) for first, held in state["memory"].items()},
            )
            for state in json.loads(data)["states"]
        ]
        # A name says in the evidence which state a run started from.
        if again := [name for name, uses in Counter(state.name for state in states).items() if uses > 1]:
            raise ValueError(f"{self.path} has more than one state called {again[0]!r}")
        return states


@dataclass(frozen=True)
class Given:
    """One entry state from a file."""

    name: str
    inputs: Mapping[str, int]
    #: Public memory, as far as it is known: the bytes from each of these addresses on.
    memory: Mapping[int, bytes]


@dataclass(frozen=True)
class Noise:
    """A byte for every address, without a pattern that a program could rely on."""

    number: int

    def __call__(self, address: int) -> int:
        return (address * 2654435761 ^ self.number) >> 13 & 0xFF

    def __str__(self) -> str:
        return f"((address * 2654435761) ^ {self.number}) >> 13 & 255"


@dataclass(frozen=True)
class Sample:
    """One test: values for the logical inputs and for everything unspecified."""

    id: str
    split: str
    inputs: Mapping[str, int]
    #: The bytes of a region at entry, by its name.
    contents: Mapping[str, bytes] = field(default_factory=dict)
    seed: str = ""
    #: Values for particular entry registers, by state variable (``L.rax``).
    #: Any register not listed gets junk that depends only on the seed.
    registers: Mapping[str, int] = field(default_factory=dict)
    #: Single bytes at entry that ``contents`` does not have, by address: the public
    #: ones under ``public``, those of a private stack under the name of its side.
    cells: Mapping[str, Mapping[int, int]] = field(default_factory=dict)
    #: What every other public byte holds.
    background: int | Noise = 0
    #: What the stack of a side holds where ``cells`` says nothing. Without a rule here the seed gives one.
    stacks: Mapping[str, int | Noise] = field(default_factory=dict)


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

    @property
    def finished(self) -> bool:
        return UNFINISHED not in (self.left.status, self.right.status)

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
    """All planned samples. An input that comes up twice is only used the first time."""
    groups = ((TRAINING, plan.training), (HELD_OUT, plan.held_out), (BLIND, plan.blind))
    given = plan.states.read() if plan.states else []
    random.Random(f"{plan.seed}/states").shuffle(given)
    found: dict[object, Sample] = {}
    for number, (split, counts) in enumerate(groups):
        theirs = (_given(problem, plan, split, state) for state in given[number * plan.samples :][: plan.samples])
        for sample in (*theirs, *_samples(problem, plan, split, counts)):
            cells = tuple((name, tuple(here.items())) for name, here in sample.cells.items())
            found.setdefault((tuple(sample.inputs.items()), tuple(sample.contents.items()), cells), sample)
    return list(found.values())


def _given(problem: Problem, plan: TestPlan, split: str, state: Given) -> Sample:
    """A state from a file, with a value for everything that it leaves open."""
    seed = f"{plan.seed}/{state.name}"
    inputs = {i.name: state.inputs[i.name] & mask(i.bits) for i in problem.contract.inputs}
    cells = {(first + i) % 2**64: b for first, held in state.memory.items() for i, b in enumerate(held)}
    memory = HeapValue(cells, _background(problem, seed))
    places = {r.name: extent(r, inputs) for r in problem.contract.regions}
    contents = {name: bytes(memory[address % 2**64] for address in place) for name, place in places.items()}
    others = {address: b for address, b in cells.items() if not any(address in place for place in places.values())}
    return Sample(f"{split}-{state.name}", split, inputs, contents, seed, cells={PUBLIC: others} if others else {}, background=_background(problem, seed))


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
            seed = f"{plan.seed}/{split}/{number}"
            yield Sample(f"{split}-{number}", split, values, _contents(contract.regions, values, pattern, draw), seed, background=_background(problem, seed))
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
                seed = f"{plan.seed}/{name}"
                yield Sample(name, split, values, _contents(contract.regions, values, pattern, draw), seed, background=_background(problem, seed))


def smaller(problem: Problem, plan: TestPlan, sample: Sample) -> Iterator[Sample]:
    """The same test with a small number for one input after the other, and at last for all of them.

    This is for a run that takes too long, since a random number is often how many times a loop
    goes round. Where a region lies, how long it is and what the plan itself chose do not change.
    """
    chosen = {str(term.param) for r in problem.contract.regions for term in (r.base, r.count) if not term.is_const} | set(plan.values)
    free = [name for name, value in sample.inputs.items() if name not in chosen and value >= SMALL]
    for names in dict.fromkeys((*((name,) for name in free), tuple(free))):
        if names:
            yield replace(sample, id=f"{sample.id}-small", inputs={**sample.inputs, **{name: sample.inputs[name] % SMALL for name in names}})


def _background(problem: Problem, seed: str) -> int | Noise:
    """What memory holds outside the regions. Nobody can look there under a strict contract."""
    return Noise(random.Random(f"{seed}/public").getrandbits(32)) if problem.contract.profile == HISTORICAL else 0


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
    # No caller has code between two instructions, so nothing can depend on a return address there.
    return_address = sample.registers.get(str(party.return_address.param), return_address) & -abi.code_align
    stack: dict[int, int] = {}
    if abi.link_register:
        registers[abi.link_register] = return_address
    else:
        stack = {stack0 + i: b for i, b in enumerate(return_address.to_bytes(abi.return_slot, "little"))}
    noise = sample.stacks.get(party.label, Noise(draw.getrandbits(32)))
    layout = {
        PUBLIC: open_memory(problem, sample.inputs),
        STACK: ((stack0 - depth, stack0, True), (stack0 - depth, stack0 + abi.return_slot, False)),
    }
    memory = {PUBLIC: public_memory(problem, sample), STACK: HeapValue({**sample.cells.get(party.label, {}), **stack}, noise)}
    if tables := party.function.tables:
        layout[CONSTANTS] = tuple((first, first + len(data), False) for first, data in tables)
        memory[CONSTANTS] = HeapValue({first + i: b for first, data in tables for i, b in enumerate(data)})
    return Setup(registers, memory, layout, stack0, return_address)


def return_slot(party: Party, setup: Setup) -> range:
    """The bytes of the stack that hold the return address, if there are any."""
    return range(setup.stack0, setup.stack0 + party.abi.return_slot)


def same_start(problem: Problem, one: Sample, other: Sample) -> bool:
    """Whether two tests begin in the same state of the machine, whatever they are called and however a file writes that state down.

    That is about every register that a processor has, the return address and every byte that a function may use. Nothing depends on
    any other byte. The variables in which VEX keeps the flags exist only there, and no function that is lifted reads them at its start.
    """
    for party in problem.parties:
        ours, theirs = (prepare(problem, party, sample) for sample in (one, other))
        if (ours.return_address, ours.layout) != (theirs.return_address, theirs.layout):
            return False
        if any(ours.registers[name] != theirs.registers[name] for name in party.abi.registers if name not in FLAGS):
            return False
        if not all(_same_bytes(ours.memory[name], theirs.memory[name], places) for name, places in ours.layout.items()):
            return False
    return True


def _same_bytes(one: HeapValue, other: HeapValue, places: Iterable[tuple[int, int, bool]]) -> bool:
    if _same_rule(one.background, other.background):
        listed = one.contents().keys() | other.contents().keys()
        return all(one[address] == other[address] for address in listed if any(first <= address < end for first, end, _ in places))
    # Two rules that are not the same soon give two different bytes, so this stops early wherever it could take long.
    return all(one[address] == other[address] for first, end, _ in places for address in range(first, end))


def _same_rule(one: object, other: object) -> bool:
    """Whether two rules give the same byte for every address. Of its number a rule uses only eight bits."""
    if isinstance(one, Noise) and isinstance(other, Noise):
        return (one.number ^ other.number) >> 13 & 0xFF == 0
    return one == other


def public_memory(problem: Problem, sample: Sample) -> HeapValue:
    """The memory that both functions start from."""
    found = dict(sample.cells.get(PUBLIC, {}))
    for region in problem.contract.regions:
        if (contents := sample.contents.get(region.name)) is not None:
            found |= {address % 2**64: b for address, b in zip(extent(region, sample.inputs), contents, strict=True)}
    return HeapValue(found, sample.background)


def open_memory(problem: Problem, inputs: Mapping[str, int]) -> tuple[tuple[int, int, bool], ...]:
    """Which public addresses a function may use, and whether it may write there."""
    if problem.contract.profile == HISTORICAL:
        return ((0, 1 << 64, True),)
    regions = problem.contract.regions
    writable = merged(extent(r, inputs) for r in regions if r.writable)
    readable = [place for place in merged(extent(r, inputs) for r in regions) if place not in writable]
    return tuple((place.start, place.stop, places is writable) for places in (writable, readable) for place in places)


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
    return pair if all(evaluate(a.term, start) for a in problem.domain()) else None


@dataclass(frozen=True)
class Mismatch:
    """The two functions returned with different observable results."""

    what: str
    left: int
    right: int
    address: int | None = None


@dataclass(frozen=True)
class Output:
    """What a function leaves behind: the public bytes that are not as they were, and its return value."""

    changed: Mapping[int, int]
    value: int


def output_of(problem: Problem, party: Party, trace: Trace) -> Output:
    before, after = trace.snapshots[0].memory[PUBLIC], trace.last.memory[PUBLIC]
    return Output({address: after[address] for address in after.differences(before)}, trace.last.registers[party.abi.result])


def compare(problem: Problem, pair: Pair) -> Mismatch | None:
    """Compare what a caller can see after both functions returned."""
    if pair.left.status != RETURNED or pair.right.status != RETURNED:
        return None
    left, right = (output_of(problem, party, trace) for party, trace in zip(problem.parties, (pair.left, pair.right), strict=True))
    return first_difference(problem, pair.sample.inputs, pair.left.snapshots[0].memory[PUBLIC], left, right)


def first_difference(problem: Problem, inputs: Mapping[str, int], before: HeapValue, left: Output, right: Output) -> Mismatch | None:
    """The first thing that a caller sees differ: the lowest address in memory, and then the return value."""
    contract = problem.contract
    places = [(r, extent(r, inputs)) for r in contract.regions]
    for address in sorted(left.changed.keys() | right.changed.keys()):
        ours, theirs = (side.changed.get(address, before[address]) for side in (left, right))
        if ours == theirs:
            continue
        region, place = next(((r, p) for r, p in places if address in p), (None, range(0)))
        if contract.profile == HISTORICAL or (region is not None and region.observable):
            what = f"byte {address - place.start} of {region.name}" if region else f"the byte at {address:#x}"
            return Mismatch(what, ours, theirs, address)
    if contract.returns is not None:
        ours, theirs = (side.value & mask(contract.returns) for side in (left, right))
        if ours != theirs:
            return Mismatch("return value", ours, theirs)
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
        **memory_to_json(sample),
        "left": trace_to_json(pair.left, _shown(problem.parties[0])),
        "right": trace_to_json(pair.right, _shown(problem.parties[1])),
    }


def _shown(party: Party) -> set[str]:
    """The registers worth writing down: all the ordinary ones, and the others if the function uses them."""
    abi = party.abi
    return {"pc"} | {name for name, bits in abi.registers.items() if (bits == 64 and name not in abi.shared) or name in party.function.used}


def contents_to_json(contents: Mapping[str, bytes]) -> str | dict[str, str]:
    """The memory of a sample. A lone buffer needs no name."""
    if contents.keys() == {"buffer"}:
        return contents["buffer"].hex()
    return {name: data.hex() for name, data in contents.items()}


def contents_from_json(problem: Problem, saved: str | Mapping[str, str]) -> dict[str, bytes]:
    if isinstance(saved, str):
        return {r.name: bytes.fromhex(saved) for r in problem.contract.regions}
    return {name: bytes.fromhex(data) for name, data in saved.items()}


def memory_to_json(sample: Sample) -> dict:
    """The memory of a sample, with a rule for every byte that is not listed."""
    found: dict = {"contents": contents_to_json(sample.contents)}
    if cells := {name: {hex(first): data.hex() for first, data in stretches(here)} for name, here in sample.cells.items() if here}:
        found["further bytes"] = cells
    return {**found, "every other byte": rule_to_json(sample.background)}


def memory_from_json(problem: Problem, saved: Mapping) -> dict:
    """The fields of a sample that :func:`memory_to_json` wrote down."""
    cells = {name: _by_address(here) for name, here in saved.get("further bytes", {}).items()}
    if "every other byte" in saved:
        background = rule_from_json(saved["every other byte"])
    elif problem.contract.profile == HISTORICAL:
        raise ValueError("it does not say what memory holds outside the regions")
    else:  # a strict contract lets nobody look there
        background = 0
    return {"contents": contents_from_json(problem, saved["contents"]), "cells": cells, "background": background}


def _by_address(stretches_: Mapping[str, str]) -> dict[int, int]:
    """The bytes of some stretches. No byte is there twice, because then a reader could take the other one."""
    found: dict[int, int] = {}
    for first, data in stretches_.items():
        start = number_from_json(first, 64)
        for address, byte in enumerate(bytes.fromhex(data), start):
            if address in found or address >> 64:
                raise ValueError(f"it has {'two entries for the byte' if address in found else 'a byte'} at {address:#x}")
            found[address] = byte
    return found


def number_from_json(text: str, bits: int) -> int:
    """A number of so many bits, as ``hex`` writes it. Written in another way it could pass for another number, and mean the same."""
    value = int(text, 16)
    if value < 0 or value >> bits or hex(value) != text:
        raise ValueError(f"{text!r} is not how it writes a number of {bits} bits")
    return value


def rule_to_json(rule: int | Noise) -> dict:
    """What an address holds that no list mentions: the same byte everywhere, or one that depends on the address."""
    return {"rule": str(rule), "number": rule.number if isinstance(rule, Noise) else rule}


def rule_from_json(saved: Mapping) -> int | Noise:
    number = saved["number"]
    if type(number) is int:  # for Python, true is a number, too
        if saved["rule"] == str(Noise(number)):
            return Noise(number)
        if saved["rule"] == str(number) and 0 <= number < 256:
            return number
    raise ValueError(f"this rule for the memory is not one that we know: {saved['rule']} with {number!r}")


def stretches(cells: Mapping[int, int]) -> list[tuple[int, bytes]]:
    """Single bytes as stretches of neighbours."""
    found: list[tuple[int, bytearray]] = []
    for address in sorted(cells):
        if found and found[-1][0] + len(found[-1][1]) == address:
            found[-1][1].append(cells[address])
        else:
            found.append((address, bytearray((cells[address],))))
    return [(first, bytes(data)) for first, data in found]


__all__ = [
    "BLIND", "ENTRY", "FOUND", "HELD_OUT", "PATTERNS", "TRAINING", "Given", "Mismatch", "Noise", "Output", "Pair", "Sample", "Setup", "StateFile", "TestPlan",
    "compare", "contents_to_json", "extent", "first_difference", "memory_from_json", "memory_to_json", "number_from_json", "observe", "open_memory",
    "output_of", "pair_to_json", "plan_samples", "prepare", "public_memory", "return_slot", "rule_from_json", "rule_to_json", "same_start",
    "stretches",
]  # fmt: skip
