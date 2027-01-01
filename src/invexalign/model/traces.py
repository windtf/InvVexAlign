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
from itertools import combinations, cycle, islice

from ..smt import floats
from ..smt.terms import HeapValue, evaluate, mask
from .contract import ASSUMED, HISTORICAL, Party, Problem, Region, merged
from .isa import FLAGS, FLAGS_AS_THEY_ARE, FLAGS_AT_ENTRY
from .machine import CONSTANTS, ENTRY, LEFT_OUT, PUBLIC, RETURNED, STACK, UNFINISHED, Fault, Function, Layout, Path, Trace, run

TRAINING, HELD_OUT, BLIND, FOUND = "training", "held-out", "blind", "found by the solver"
PATTERNS = ("random", "zeros", "ones", "alternating")
#: Floating-point numbers of similar size. Of two random ones, the smaller is often too small to change their sum.
NUMBERS = "numbers"
#: Zeros, infinities, NaNs, and the largest and smallest floating-point numbers.
EDGES = "edges"
#: All 256 bytes one after the other, in some order, and then again. A case can ask for it if each byte sends a loop another way.
EVERY = "every byte"
CORNERS = (0, 1, 2, 3, 0x7F, 0x80, 0xFF, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, 0x7FFFFFFFFFFFFFFF, 0x8000000000000000, mask(64))
#: Numbers below this one replace larger ones in a test that takes too long.
SMALL = 61
#: How often the inputs of a test are drawn again because the contract rules them out.
TRIES = 100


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


def complete(sample: Sample) -> tuple:
    """The state that a test starts from, without what it leaves to chance, such as the junk in a register that nobody reads."""
    chosen = tuple((place, tuple(sorted(held.items()))) for place, held in sorted(sample.cells.items()) if held)
    return tuple(sample.inputs.items()), tuple(sample.contents.items()), chosen, tuple(sample.registers.items()), tuple(sample.stacks.items())


def plan_samples(problem: Problem, plan: TestPlan) -> list[Sample]:
    """All planned samples. An input that comes up twice is only used the first time."""
    groups = ((TRAINING, plan.training), (HELD_OUT, plan.held_out), (BLIND, plan.blind))
    given = plan.states.read() if plan.states else []
    random.Random(f"{plan.seed}/states").shuffle(given)
    found: dict[object, Sample] = {}
    fill = _Filler(problem, plan)
    for number, (split, counts) in enumerate(groups):
        theirs = (_given(problem, plan, split, state) for state in given[number * plan.samples :][: plan.samples])
        for sample in (*theirs, *_samples(problem, plan, split, counts, fill)):
            found.setdefault(complete(sample), sample)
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


def _samples(problem: Problem, plan: TestPlan, split: str, counts: tuple[int, ...], fill: _Filler) -> Iterator[Sample]:
    contract = problem.contract
    draw = random.Random(f"{plan.seed}/{split}")
    #: Each with the largest number that the base of its regions has to be a multiple of.
    bases: dict[str, int] = {}
    for region in contract.regions:
        if not region.base.is_const:
            name = str(region.base.param)
            bases[name] = max(16, region.align, bases.get(name, 0))
    lengths = list(dict.fromkeys(str(r.count.param) for r in contract.regions if not r.count.is_const))
    tops = _stack_pointers(problem)
    halved = [item for item in problem.halved() if item.name not in (*bases, *lengths, *tops)]
    vectors = [i for i in contract.passed if any(p.abi.registers.get(p.carries(i).register, 0) > 64 for p in problem.parties)]

    def numbers(values: dict[str, int], pattern: str) -> dict[str, int]:
        """The same inputs with floating-point numbers in the vector registers, if memory has them, too."""
        if pattern not in (NUMBERS, EDGES):
            return values
        found = values | {i.name: int.from_bytes(fill(pattern, i.bits // 8, draw), "little") for i in vectors}
        return found if all(evaluate(term, found) for _, term in contract.on_inputs) else values

    def littered(values: dict[str, int]) -> dict[str, int]:
        """The same inputs with something above those of which a function reads the lower half, where a caller may leave it."""
        found = values | {i.name: values[i.name] & mask(32) | draw.getrandbits(32) << 32 for i in halved}
        return found if all(evaluate(term, found) for _, term in contract.on_inputs) else values

    if not bases:
        for number in range(plan.samples):
            corner = number % 3 != 2
            values = {i.name: (draw.choice(CORNERS) if corner else draw.getrandbits(max(64, i.bits))) & mask(i.bits) for i in contract.inputs}
            if contract.regions:
                chosen, again = _in_turn(plan, number)
                values |= chosen
                pattern = fill.pattern(again, number)
            else:
                pattern = fill.pattern(number, number // len(fill.usual))
                values |= _chosen(plan, draw)
            values |= {name: _top(draw) + residue for name, residue in tops.items()}
            if number % 2:
                values = littered(values)
            values = numbers(values, pattern)
            seed = f"{plan.seed}/{split}/{number}"
            contents = {r.name: fill(pattern, len(extent(r, values)), draw) for r in contract.regions}
            yield Sample(f"{split}-{number}", split, values, contents, seed, background=_background(problem, seed))
        return
    sizes = counts if lengths else [int(contract.regions[0].count.value)]
    for size in sizes:
        for residue in plan.residues:
            for pattern in fill.patterns:
                name = f"{split}-{size}-{residue}-{pattern}"
                for _ in range(TRIES):
                    values = {i.name: draw.getrandbits(i.bits) for i in contract.inputs} | _chosen(plan, draw)
                    values |= {name: _top(draw) + residue for name, residue in tops.items()}
                    for base, align in bases.items():
                        values[base] = (draw.randrange(0x10000000, 0x700000000000) & -align) + residue
                    for place, length in enumerate(lengths):
                        values[length] = size if place == 0 else draw.choice(counts)
                    if all(evaluate(term, values) for _, term in contract.on_inputs):
                        break
                values = numbers(littered(values), pattern)
                seed = f"{plan.seed}/{name}"
                contents = {r.name: fill(pattern, len(extent(r, values)), draw) for r in contract.regions}
                yield Sample(name, split, values, contents, seed, background=_background(problem, seed))


def _stack_pointers(problem: Problem) -> dict[str, int]:
    """The inputs that are in a stack pointer, each with what it usually is modulo 16."""
    inputs = problem.contract.passed
    return {i.name: p.abi.stack_residue for p in problem.parties for i in inputs if p.carries(i).register == p.abi.stack_pointer}


def _top(draw: random.Random) -> int:
    """Where a stack may be in a process: a multiple of 16."""
    return draw.randrange(0x7FF000000000, 0x7FFFFF000000) & ~0xF


def smaller(problem: Problem, plan: TestPlan, sample: Sample, first: Collection[str] = ()) -> Iterator[Sample]:
    """The same test with a small number for some inputs: for the ``first``, then for one after the other, and at last for all.

    This is for a run that takes too long, since a random number is often how many times a loop
    goes round. Where a region lies, how long it is and what the plan itself chose do not change.
    """
    small = {name: value % SMALL for name, value in _free(problem, plan, sample) if value >= SMALL}
    for names in dict.fromkeys((tuple(name for name in small if name in first), *((name,) for name in small), tuple(small))):
        if names:
            yield replace(sample, id=f"{sample.id}-small", inputs={**sample.inputs, **{name: small[name] for name in names}})


def rounder(problem: Problem, plan: TestPlan, sample: Sample) -> Iterator[Sample]:
    """The same test with some inputs that are multiples of 64, as few as possible.

    This is for a run that ends because an address is not aligned. Any input can be part of an address.
    """
    better = {name: value & -64 for name, value in _free(problem, plan, sample) if value % 64}
    subsets = (names for count in range(1, len(better) + 1) for names in combinations(better, count))
    for names in islice(subsets, TRIES):
        yield replace(sample, id=f"{sample.id}-round", inputs={**sample.inputs, **{name: better[name] for name in names}})


def _free(problem: Problem, plan: TestPlan, sample: Sample) -> list[tuple[str, int]]:
    """The inputs that nobody has chosen: not where a region or a stack lies, not how long it is, and not what the plan has values for."""
    chosen = {str(term.param) for r in problem.contract.regions for term in (r.base, r.count) if not term.is_const}
    chosen |= {*plan.values, *_stack_pointers(problem)}
    return [(name, value) for name, value in sample.inputs.items() if name not in chosen]


def _background(problem: Problem, seed: str) -> int | Noise:
    """What memory holds outside the regions. Nobody can look there under a strict contract."""
    return Noise(random.Random(f"{seed}/public").getrandbits(32)) if problem.contract.profile == HISTORICAL else 0


def extent(region: Region, inputs: Mapping[str, int]) -> range:
    """The addresses of a region, for given inputs."""
    first, count = evaluate(region.base, inputs), evaluate(region.count, inputs)
    return range(first, first + count * region.stride)  # type: ignore[operator, arg-type]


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


class _Filler:
    """Fills memory, and vector registers if the functions compute with floating-point numbers."""

    def __init__(self, problem: Problem, plan: TestPlan):
        operations = [term for p in problem.parties for block in p.function.blocks.values() for term in block.arithmetic]
        #: How wide the numbers are that the functions compute with, or 0 if they do not.
        self.width = min(floats.widths(operations), default=0)
        numbers = (NUMBERS, EDGES) if self.width and plan.patterns == PATTERNS else ()
        self.patterns = (*plan.patterns, *numbers)
        #: What most tests have. The others take the patterns in turn.
        self.usual = (*(numbers or ("random",)), None)
        edges = list(floats.edges(self.width, floats.estimates(operations))) if self.width else []
        random.Random(f"{plan.seed}/{EDGES}").shuffle(edges)
        self.edges = cycle(edges)

    def pattern(self, number: int, turn: int) -> str:
        return self.usual[number % len(self.usual)] or self.patterns[turn % len(self.patterns)]

    def __call__(self, pattern: str, size: int, draw: random.Random) -> bytes:
        match pattern:
            case "numbers":
                return b"".join(floats.of_similar_size(draw, self.width) for _ in range(-(-size * 8 // self.width)))[:size]
            case "edges":
                return b"".join(edge.to_bytes(self.width // 8, "little") for edge in islice(self.edges, -(-size * 8 // self.width)))[:size]
            case "zeros":
                return bytes(size)
            case "ones":
                return b"\xff" * size
            case "alternating":
                return (b"\x55\x55\x55\x55\xaa\xaa\xaa\xaa" * (size // 8 + 1))[:size]
            case "random":
                return draw.randbytes(size)
            case "every byte":
                first, step = draw.randrange(256), draw.randrange(1, 256, 2)
                return bytes((first + step * place) % 256 for place in range(size))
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
    contract = problem.contract
    where = both if contract.shared_stack else draw
    stack0 = _top(where) + abi.stack_residue
    return_address = where.randrange(0x10000, 0x7F0000000000)
    registers[abi.stack_pointer] = stack0
    if abi.flags_in:
        registers |= {"cc_op": FLAGS_AS_THEY_ARE, FLAGS_AT_ENTRY: registers[FLAGS_AT_ENTRY] & flag_mask(party)}
    for item in contract.passed:
        place = party.carries(item)
        name = party.entry_name(place)
        registers[name] = place.put(registers[name], sample.inputs[item.name])
    registers |= abi.fixed
    registers |= {name: sample.registers[v] for name in registers if (v := f"{party.label}.{name}") in sample.registers}
    stack0 = registers[abi.stack_pointer]
    # No caller has code between two instructions, so nothing can depend on a return address there.
    return_address = sample.registers.get(str(party.return_address.param), return_address) & -abi.code_align
    if abi.link_register:
        registers[abi.link_register] = return_address
    # Before the return, there is nothing special about the place of the address.
    slot = b"" if contract.before_return else return_address.to_bytes(8, "little")[: abi.return_slot]
    stack = {stack0 + i: b for i, b in enumerate(slot)}
    noise = sample.stacks.get(party.label, Noise(draw.getrandbits(32)))
    public, private = public_memory(problem, sample), HeapValue({**sample.cells.get(party.label, {}), **stack}, noise)
    layout = {
        PUBLIC: open_memory(problem, sample.inputs),
        STACK: tuple((stack0 + first, stack0 + end, writes) for writes in (True, False) for first, end in (problem.frame(party, writes),)),
    }
    if contract.shared_stack:
        layout[STACK] = ()
        public = public.stored(stack0, *slot)
    memory = {PUBLIC: public, STACK: private}
    if tables := party.function.tables:
        layout[CONSTANTS] = tuple((first, first + len(data), False) for first, data in tables)
        memory[CONSTANTS] = HeapValue({first + i: b for first, data in tables for i, b in enumerate(data)})
    return Setup(registers, memory, layout, stack0, return_address)


def flag_mask(party: Party) -> int:
    """The bits of the processor's flag word that have a name."""
    return sum(1 << bit for bit in party.abi.flags.values())


def return_slot(party: Party, setup: Setup) -> range:
    """The bytes of the stack that hold the return address, if there are any."""
    return range(setup.stack0, setup.stack0 + party.abi.return_slot)


def return_slots(problem: Problem, sample: Sample) -> dict[str, list[range]]:
    """The same for a test, by the name that ``cells`` has for the memory where they are."""
    found: dict[str, list[range]] = {PUBLIC: []}
    for party in problem.parties:
        here = found.setdefault(PUBLIC if problem.contract.shared_stack else party.label, [])
        if not problem.contract.before_return:
            here.append(return_slot(party, prepare(problem, party, sample)))
    return found


def same_start(problem: Problem, one: Sample, other: Sample) -> bool:
    """Whether two tests begin in the same state of the machine, whatever they are called and however a file writes that state down.

    That is about every register that a processor has, the return address and every byte that a function may use. Nothing depends on
    any other byte. The variables in which VEX keeps the flags exist only there, and no function that is lifted reads them at its start,
    unless its contract passes flags to it. Then the flags with a name count.
    """
    for party in problem.parties:
        ours, theirs = (prepare(problem, party, sample) for sample in (one, other))
        if (ours.return_address, ours.layout) != (theirs.return_address, theirs.layout):
            return False
        if any(ours.registers[name] != theirs.registers[name] for name in party.abi.registers if name not in FLAGS):
            return False
        if party.abi.flags_in and (ours.registers["cc_dep1"] ^ theirs.registers["cc_dep1"]) & flag_mask(party):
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


def start(problem: Problem, party: Party, setup: Setup, limit: int) -> Trace:
    """Run one function from the state that was made for it."""
    caller = None if problem.contract.before_return else setup.return_address
    return run(party.function, setup.registers, setup.memory, setup.layout, limit, caller, party.calls)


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
        traces.append(start(problem, party, setup, limit))
    if any(trace.status == LEFT_OUT or too_often(problem, (s.location for s in trace.snapshots)) for trace in traces):
        return None
    # Every public address may be used under a historical contract, so only an access over the end of the address
    # space strays. It faults on every processor, and the contract takes for granted that nothing does.
    if problem.contract.profile == HISTORICAL and any(trace.strayed == PUBLIC for trace in traces):
        return None
    pair = Pair(sample, ghosts, *traces)
    first = pair.environment((problem.parties[0].label, problem.parties[1].label), 0, 0)
    broken = [fact for fact in (*problem.everywhere, *problem.at_entry) if not evaluate(fact.term, first)]
    if wrong := next((fact for fact in broken if fact.kind != ASSUMED), None):
        raise AssertionError(f"sample {sample.id} was set up wrongly: {wrong.text} does not hold")
    return pair if not broken and all(evaluate(a.term, first) for a in problem.domain()) else None


def too_often(problem: Problem, run: Iterable[str]) -> bool:
    """Whether a run enters some block more often than the contract is about."""
    return (rounds := problem.contract.rounds) is not None and max(Counter(run).values()) > rounds


def left_out(problem: Problem, function: Function, beginning: Path) -> bool:
    """Whether the contract is about no run with this beginning, because each enters some block too often before it returns."""
    if (rounds := problem.contract.rounds) is None:
        return False
    if too_often(problem, beginning):
        return True
    entered = Counter(beginning)
    reached = [beginning[-1]]
    for here in reached:
        if here not in function.blocks:  # it returns, or nobody knows what it does
            return False
        reached += [there for there in dict.fromkeys(function.successors(here)) if there not in reached and entered[there] < rounds]
    return True


#: How a condition at the end begins that does not hold.
CONDITION = "condition: "


@dataclass(frozen=True)
class Mismatch:
    """The first thing that a caller sees differ after both functions have returned."""

    what: str
    #: Two values. For a condition, what it is and what it should be.
    left: int
    right: int
    address: int | None = None

    def __str__(self) -> str:
        if self.what.startswith(CONDITION):
            return f"the condition {self.what.removeprefix(CONDITION)!r} does not hold at the end"
        return f"{self.what} is {self.left:#x} on the left and {self.right:#x} on the right"


@dataclass(frozen=True)
class Contrast:
    """A fault that stops only one function, or two faults with different signals.

    No caller gets two results then, so this is a finding of its own and no difference between results.
    """

    left: Fault | None
    right: Fault | None

    def __str__(self) -> str:
        left, right = (f"is stopped by {fault}" if fault else "returns" for fault in (self.left, self.right))
        return f"the left function {left} and the right one {right}"


@dataclass(frozen=True)
class Output:
    """What a function leaves behind: the public bytes that are not as they were, and its results by name."""

    changed: Mapping[int, int]
    values: Mapping[str, int]
    #: What conditions at the end are about: the bits of the registers that count, and the private stack.
    asked: Mapping[str, int] = field(default_factory=dict)
    stack: HeapValue | None = None
    #: The bytes of that stack that the function has changed.
    pushed: Mapping[int, int] = field(default_factory=dict)


#: How a run ends that says something about the function: with an output, or with a fault.
Ending = Output | Fault


def ending_of(problem: Problem, party: Party, trace: Trace) -> Ending | None:
    return output_of(problem, party, trace) if trace.status == RETURNED else trace.fault


def stopped(problem: Problem, pair: Pair) -> bool:
    """Whether a fault stops one of the runs, or both. Then there are no two results. A strict contract does not allow any fault."""
    return problem.contract.profile == HISTORICAL and not (pair.left.fault is None and pair.right.fault is None)


def output_of(problem: Problem, party: Party, trace: Trace) -> Output:
    first, last = trace.snapshots[0].memory, trace.last.memory
    changed = {address: last[PUBLIC][address] for address in last[PUBLIC].differences(first[PUBLIC])}
    return left_behind(problem, party, changed, trace.last.registers, first[STACK], last[STACK])


def left_behind(problem: Problem, party: Party, changed: Mapping[int, int], registers: Mapping[str, int], before: HeapValue, stack: HeapValue) -> Output:
    """What the caller finds in memory and in the registers of a function that has returned."""
    places = {result.name: party.leaves(result) for result in problem.contract.outputs}
    values = {name: place.of(registers[place.register]) for name, place in places.items()}
    asked = problem.contract.asked(party.label)
    kept = {name: registers[name] & bits for name, bits in asked.items() if name not in (PUBLIC, STACK)}
    if STACK not in asked:
        return Output(changed, values, kept)
    return Output(changed, values, kept, stack, {address: stack[address] for address in stack.differences(before)})


def compare(problem: Problem, pair: Pair) -> Mismatch | None:
    """Compare what a caller finds after both functions have returned. If one of them has not, there is nothing to compare."""
    left, right = (ending_of(problem, party, trace) for party, trace in zip(problem.parties, (pair.left, pair.right), strict=True))
    if not (isinstance(left, Output) and isinstance(right, Output)):
        return None
    return first_difference(problem, pair.sample.inputs, pair.left.snapshots[0].memory[PUBLIC], left, right)


def contrast(problem: Problem, pair: Pair) -> Contrast | None:
    """Whether the runs end differently because of a fault."""
    return contrasted(*(ending_of(problem, party, trace) for party, trace in zip(problem.parties, (pair.left, pair.right), strict=True)))


def contrasted(left: Ending | None, right: Ending | None) -> Contrast | None:
    """The same for two endings. If one function did not come to its end, nobody knows what that would have been."""
    if left is None or right is None:
        return None
    ours, theirs = (ending if isinstance(ending, Fault) else None for ending in (left, right))
    return Contrast(ours, theirs) if (ours and ours.signal) != (theirs and theirs.signal) else None


def first_difference(problem: Problem, inputs: Mapping[str, int], before: HeapValue, left: Output, right: Output) -> Mismatch | None:
    """The first thing that is wrong: the lowest address in memory, after memory the results, and after these the conditions at the end."""
    contract = problem.contract
    places = [(r, extent(r, inputs)) for r in contract.regions]
    for address in sorted(left.changed.keys() | right.changed.keys()) if contract.compares_memory else ():
        ours, theirs = (side.changed.get(address, before[address]) for side in (left, right))
        if ours == theirs:
            continue
        region, place = next(((r, p) for r, p in places if address in p), (None, range(0)))
        if contract.profile == HISTORICAL or (region is not None and region.observable):
            what = f"byte {address - place.start} of {region.name}" if region else f"the byte at {address:#x}"
            return Mismatch(what, ours, theirs, address)
    for name in left.values:
        if left.values[name] != right.values[name]:
            return Mismatch(name, left.values[name], right.values[name])
    state: dict[str, object] = {**inputs}
    for party, side in zip(problem.parties, (left, right), strict=True):
        found = {**side.asked, PUBLIC: before.updated(side.changed), STACK: side.stack}
        state |= {f"{party.label}.{name}": value for name, value in found.items()}
    broken = next((text for text, term in contract.ensure if not evaluate(term, state)), None)
    return Mismatch(f"{CONDITION}{broken}", 0, 1) if broken is not None else None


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
    "BLIND", "ENTRY", "FOUND", "HELD_OUT", "PATTERNS", "TRAINING", "Contrast", "Ending", "Given", "Mismatch", "Noise", "Output", "Pair", "Sample",
    "Setup", "StateFile", "TestPlan", "compare", "contents_to_json", "contrast", "contrasted", "ending_of", "extent", "first_difference",
    "left_behind", "memory_from_json", "memory_to_json", "number_from_json", "observe", "open_memory", "output_of", "pair_to_json", "plan_samples",
    "prepare", "public_memory", "return_slot", "return_slots", "rounder", "rule_from_json", "rule_to_json", "same_start", "smaller", "start",
    "stopped", "stretches",
]  # fmt: skip
