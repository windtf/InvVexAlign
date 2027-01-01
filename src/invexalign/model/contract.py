"""What the caller promises, and what both functions owe in return.

A :class:`Contract` speaks about named logical inputs. A :class:`Problem` ties
it to two functions and their calling conventions, and from there on every
statement is a :class:`Fact`: a Boolean term over the two machine states.

Extents are computed in a width that cannot overflow (65 bits for a 64-bit base
and a 32-bit count of 4-byte words), so a region that wraps around the end of
the address space is excluded and not silently folded.

A contract has one of three profiles, which say what the equivalence claim may take
for granted. Under ``strict``, it is about calls that respect the whole contract:
the stack pointer is aligned, and the regions, the private stacks and the code do
not overlap. The claim includes that both functions stay inside the memory they are
given.

``historical`` is the contract of the PLDI 2019 checker. The only assumptions are
the ones about the inputs, and a function's own stack frame is an array of its
own, whatever the addresses. Public memory is compared at every address. That
the functions stay inside their memory is then a separate claim, with the
assumptions that it needs.

Under this profile a contract can also say that a stack frame is memory like any other,
which the two functions have in common, or that nobody looks at memory afterwards. And it
can be about the moment before the functions return, which is all that the checker of 2019
speaks about. Then a program may overwrite its return address or lose its stack pointer.

``diagnostic`` has the rules of ``strict``. It marks a contract that stands in for
another one, to find out what stops a proof, so its results never count as an
answer to the original question.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field

from ..smt import floats
from ..smt.smtlib import Assertion
from ..smt.terms import (
    FALSE,
    HEAP,
    TRUE,
    Term,
    add,
    and_,
    bv,
    bvand,
    demanded,
    eq,
    extract,
    low,
    ne,
    not_,
    or_,
    postorder,
    read,
    scaled,
    select,
    sub,
    substitute,
    ule,
    ult,
    var,
    variables,
    zext,
)  # fmt: skip
from .isa import FLAG_WORD, FLAGS_AS_THEY_ARE, FLAGS_AT_ENTRY, Abi, Place
from .machine import CONSTANTS, PUBLIC, STACK, Access, Calls, Function, Runner

#: The one address at which a goal about whole heaps is tested. It is free, so
#: an unsatisfiable query rules out a difference at every address.
WITNESS = var("k", 64)
#: What a condition calls the memory that both functions start from.
MEMORY = "memory"
#: The kind of the facts that say what such a condition does.
ASSUMED = "contract"
#: The name of the result that is in the register where the calling convention has it.
RETURN_VALUE = "return value"

STRICT, HISTORICAL, DIAGNOSTIC = PROFILES = "strict", "historical", "diagnostic"


@dataclass(frozen=True)
class Fact:
    """A statement about one pair of machine states."""

    kind: str
    term: Term
    text: str
    #: What its failure looks like.
    violation: Term = field(default=TRUE)

    def __post_init__(self) -> None:
        if self.violation is TRUE:
            object.__setattr__(self, "violation", _failure(self.term))


def _failure(term: Term) -> Term:
    """How a statement fails. Two heaps that are not equal have different bytes at some address, which gets a name."""
    if term.op == "=" and term.args[0].sort == HEAP:
        left, right = term.args
        return ne(select(left, WITNESS), select(right, WITNESS))
    return not_(term)


# ------------------------------------------------------------------- contract


@dataclass(frozen=True)
class Input:
    name: str
    bits: int


@dataclass(frozen=True)
class Result:
    """What a function leaves in a register for its caller."""

    name: str
    bits: int


@dataclass(frozen=True)
class Region:
    """Memory that the caller can see: ``count`` items of ``stride`` bytes at ``base``."""

    name: str
    #: An input, or a constant for memory at a fixed address.
    base: Term
    count: Term
    stride: int
    align: int
    writable: bool = True
    observable: bool = True

    @property
    def place(self) -> range | None:
        """The addresses of a region that is always in one place."""
        if not (self.base.is_const and self.count.is_const):
            return None
        first = int(self.base.value)
        return range(first, first + int(self.count.value) * self.stride)

    @property
    def width(self) -> int:
        """Wide enough for base + count * stride, whatever the inputs."""
        assert isinstance(self.count.sort, int)
        return max(65, self.count.sort + self.stride.bit_length() + 1)

    @property
    def size(self) -> Term:
        """How many bytes it has, widened."""
        return scaled(zext(self.count, self.width), self.stride)

    def bounds(self) -> tuple[Term, Term]:
        """The first address and the one past the last, widened."""
        first = zext(self.base, self.width)
        return first, add(first, self.size)

    def contains(self, address: Term, size: int) -> Term:
        first, end = self.bounds()
        a = zext(address, self.width)
        return and_(ule(first, a), ule(add(a, bv(size, self.width)), end))

    def contains_around(self, address: Term, size: int) -> Term:
        """The same if the region may reach over the end of the address space. Distances from its base are counted around it."""
        distance = zext(sub(address, self.base), self.width)
        return ule(add(distance, bv(size, self.width)), self.size)

    def avoids(self, start: Term, stop: Term) -> Term:
        """No byte of the region is in ``[start, stop)``. An empty region avoids all."""
        first, end = self.bounds()
        return or_(eq(first, end), ule(end, zext(start, self.width)), ule(zext(stop, self.width), first))


@dataclass(frozen=True)
class Contract:
    inputs: tuple[Input, ...]
    regions: tuple[Region, ...] = ()
    #: Width of the return value, or None for a function that returns nothing.
    returns: int | None = None
    #: Extra conditions on the inputs, and on the memory at entry, as (text, term).
    assume: tuple[tuple[str, Term], ...] = ()
    #: Conditions that have to hold when both functions are done, about the inputs and what each function leaves behind.
    ensure: tuple[tuple[str, Term], ...] = ()
    #: Inputs that the contract must allow, as (text, term).
    must_admit: tuple[tuple[str, Term], ...] = ()
    #: Private stack bytes each function may use below its entry stack pointer.
    stack: int = 4096
    #: Pairs of regions that do not overlap, by name. Any others may.
    apart: tuple[tuple[str, str], ...] = ()
    profile: str = STRICT
    #: Results besides the return value.
    results: tuple[Result, ...] = ()
    #: Whether the caller looks at memory afterwards, and whether a stack frame is memory like any other,
    #: at the same place for both functions. Only a historical contract can differ from the usual here.
    compares_memory: bool = True
    shared_stack: bool = False
    #: A historical contract can also say nothing about some runs: about those in which the index register of an
    #: access to memory has a value outside of a range, those that enter some block more often than a number, and
    #: those that add or multiply two NaNs.
    indices: range | None = None
    rounds: int | None = None
    two_nans: bool = True
    #: Whether both functions are compared just before their return instructions, whatever these would do.
    before_return: bool = False
    #: How many bytes from the entry stack pointer on belong to a function as well. Usually its return address is there.
    stack_above: int = 0
    #: Names of inputs that no function gets, such as how much memory follows a string.
    unseen: frozenset[str] = frozenset()

    @property
    def passed(self) -> tuple[Input, ...]:
        """The inputs that both functions get."""
        return tuple(i for i in self.inputs if i.name not in self.unseen)

    @property
    def outputs(self) -> tuple[Result, ...]:
        """Every result that the caller looks at, the return value first."""
        return (*((Result(RETURN_VALUE, self.returns),) if self.returns is not None else ()), *self.results)

    def asked(self, label: str, conditions: Iterable[tuple[str, Term]] | None = None) -> dict[str, int]:
        """The bits of each register or memory of one function that conditions are about, as masks. Usually the conditions at the end."""
        needed = demanded((term, 1) for _, term in (self.ensure if conditions is None else conditions))
        return {what: bits for name, bits in needed.items() for side, _, what in (name.partition("."),) if side == label and what}

    def grants(self, condition: Term) -> bool:
        """Whether a condition that saved evidence takes for granted is one that this contract promises."""
        if self.indices is not None:
            parts = {part for term in (condition, *condition.args) for part in (term, *term.args) if part.sort == 64}
            if condition.is_const or any(within(part, self.indices) is condition for part in parts):
                return True
        return not self.two_nans and (condition.is_const or floats.speaks_of_nans(condition))

    @property
    def left_out(self) -> tuple[str, ...]:
        """What is promised about whole runs, in words."""
        found = []
        if self.indices is not None:
            found.append(f"every index register is from {self.indices.start:#x} to {self.indices.stop - 1:#x} at each access to memory")
        if self.rounds is not None:
            found.append(f"no block of either function runs more than {self.rounds} times")
        if not self.two_nans:
            found.append("no addition or multiplication of floating-point numbers has two operands that are NaNs")
        return tuple(found)

    @property
    def on_inputs(self) -> tuple[tuple[str, Term], ...]:
        """The extra conditions that are about the inputs alone, and hold throughout."""
        names = {i.name for i in self.inputs}
        return tuple((text, term) for text, term in self.assume if variables(term).keys() <= names)

    @property
    def on_entry(self) -> tuple[tuple[str, Term], ...]:
        """The extra conditions about memory and registers at entry. A function may change what they are about."""
        names = {i.name for i in self.inputs}
        return tuple((text, term) for text, term in self.assume if not variables(term).keys() <= names)

    def region(self, name: str) -> Region:
        return next(r for r in self.regions if r.name == name)

    @property
    def compared(self) -> Term:
        """That there is something to look at after both functions: a result, a byte that they may write and the caller sees, or a condition.

        The historical profile compares all of memory, unless nobody looks at it. A condition counts only if the functions
        could leave something behind that breaks it. One that holds whatever they do asks for nothing.
        """
        historical = self.profile == HISTORICAL
        if self.outputs or (historical and self.compares_memory):
            return TRUE
        found = [] if historical else [ne(r.count, bv(0, r.count.sort)) for r in self.regions if r.writable and r.observable]  # type: ignore[arg-type]
        if self.ensure:
            # The registers at the end are not those at entry, about which the question has conditions under the same names.
            every, inputs = and_(*(term for _, term in self.ensure)), {i.name for i in self.inputs}
            at_end = {name: var(f"{name} at the end", state.sort) for name, state in variables(every).items() if name not in inputs}
            found.append(not_(substitute(every, at_end)))
        return or_(*found)

    @property
    def fixed(self) -> dict[str, range]:
        """The regions at fixed addresses."""
        return {r.name: place for r in self.regions if (place := r.place) is not None}

    def areas(self, kind: str) -> list[Region]:
        """Where a load or a store may go. Regions at fixed addresses that touch form one area, so an access may cross from one into the next."""
        usable = [r for r in self.regions if r.writable or kind == "load"]
        found = [r for r in usable if r.place is None]
        fixed = merged(place for r in usable if (place := r.place) is not None)
        names = {place: listed([r for r in usable if r.place is not None and r.place.start in place]) for place in fixed}
        return found + [Region(names[p], bv(p.start, 64), bv(len(p), 32 if len(p) < 1 << 32 else 64), 1, 1, kind == "store") for p in fixed]


# -------------------------------------------------------------------- problem


@dataclass(frozen=True)
class Party:
    """One of the two functions, with its calling convention."""

    label: str
    function: Function
    abi: Abi
    #: Which register, part of one, or flag carries each logical input.
    arguments: Mapping[str, str]
    #: The same for each result. One that is not listed is where the calling convention has the return value.
    results: Mapping[str, str] = field(default_factory=dict)
    calls: Calls | None = None

    @property
    def moving(self) -> frozenset[str]:
        """State variables that some instruction of the function writes."""
        return frozenset(f"{self.label}.{name}" for name in self.function.written())

    def now(self, name: str) -> Term:
        return var(f"{self.label}.{name}", self.abi.registers.get(name, 64))

    def carries(self, item: Input) -> Place:
        """Where a logical input is, down to the bits that it has."""
        place = self.abi.find(self.arguments[item.name])
        return Place(place.register, place.low, min(place.width, item.bits))

    def leaves(self, result: Result) -> Place:
        """Where a result is, down to the bits that count."""
        place = self.abi.find(self.results.get(result.name, self.abi.result))
        return Place(place.register, place.low, min(place.width, result.bits))

    def entry_name(self, place: Place) -> str:
        """The register that holds these bits when the function is entered."""
        return FLAGS_AT_ENTRY if place.register == FLAG_WORD else place.register

    def part(self, register: str, place: Place) -> Term:
        """Some bits of what a register holds now."""
        return extract(place.low + place.width - 1, place.low, self.now(register))

    def initially(self, register: str) -> Term:
        """A register's value at entry. If nothing writes it, that is its value everywhere."""
        name = f"{self.label}.{register}"
        return var(name if name not in self.moving else f"{name}0", self.abi.registers[register])

    def unchanged(self, place: Place) -> Term:
        """These bits are what they were at entry."""
        return eq(self.part(place.register, place), extract(place.low + place.width - 1, place.low, self.initially(place.register)))

    def _own(self, saved: Mapping[str, Place]) -> dict[str, Place]:
        """Some registers, between the stack pointer and the return address if a register holds it."""
        abi = self.abi
        return {abi.stack_pointer: abi.find(abi.stack_pointer), **saved, **({abi.link_register: abi.find(abi.link_register)} if abi.link_register else {})}

    @property
    def found(self) -> dict[str, Place]:
        """Every register whose value at entry matters when the function returns, by name."""
        return self._own({name: self.abi.find(name) for name in self.abi.callee_saved})

    @property
    def kept(self) -> dict[str, Place]:
        """What the function has to leave as it found it, by name. That can be less than a register, if some of its bits carry a result."""
        return self._own(self.abi.preserved)

    @property
    def stack0(self) -> Term:
        return self.initially(self.abi.stack_pointer)

    @property
    def return_address(self) -> Term:
        link = self.abi.link_register
        return self.initially(link) if link else var(f"{self.label}.return", 64)


def names_of_state(label: str, abi: Abi, flag_word: str = "") -> dict[str, Term]:
    """What a condition calls the state of one function: its registers, the parts of them, its memory, and the flags if one register holds them."""
    found = {name: var(f"{label}.{name}", bits) for name, bits in abi.registers.items()}
    for name, place in abi.parts.items():
        found[name] = extract(place.low + place.width - 1, place.low, found[place.register])
    if flag_word:
        found |= {name: extract(bit, bit, var(f"{label}.{flag_word}", 64)) for name, bit in abi.flags.items()}
    found |= {name: var(f"{label}.{name}", HEAP) for name in (PUBLIC, STACK)}
    return {f"{label}.{name}": term for name, term in found.items()}


class Problem:
    """Two functions and a contract: all that the proof rules need to know."""

    def __init__(self, contract: Contract, left: Party, right: Party):
        self.contract = contract
        self.parties = (left, right)
        self.runners = tuple(Runner(p.function, p.label, p.abi.registers, p.calls) for p in self.parties)
        self.heaps = tuple(r.symbol(PUBLIC, HEAP) for r in self.runners)
        self.moving = left.moving | right.moving
        start = [fact for fact in self._entry_facts() if fact.term is not TRUE]
        #: Facts about things that nothing writes, so they hold at every location.
        self.everywhere = tuple(f for f in start if not self.moving & variables(f.term).keys())
        #: The remaining facts that hold when both functions are entered.
        self.at_entry = tuple(f for f in start if self.moving & variables(f.term).keys())
        #: What must hold when both have returned.
        self.at_exit = tuple(f for f in self._exit_facts() if f.term is not TRUE)

    # .......................................................... contract terms

    def assumptions(self) -> list[Assertion]:
        """The contract, as conditions on the inputs and the two environments."""
        contract = self.contract
        found = self.premises()
        for region in contract.regions:
            if region.align > 1:
                bits = region.align.bit_length() - 1
                found.append(Assertion(eq(low(region.base, bits), bv(0, bits)), f"contract: {region.name} is {region.align}-byte aligned"))
            _, end = region.bounds()
            found.append(Assertion(ult(end, bv(1 << 64, region.width)), f"contract: {region.name} does not wrap around the address space"))
        for one, other in contract.apart:
            found.append(Assertion(_apart(contract.region(one), contract.region(other)), f"contract: {one} and {other} do not overlap"))
        for party in self.parties:
            found += self._environment(party)
        return [a for a in found if a.term is not TRUE]

    def premises(self) -> list[Assertion]:
        """What the contract says about the inputs alone."""
        return [Assertion(term, f"contract: {text}") for text, term in self.contract.on_inputs]

    def domain(self) -> list[Assertion]:
        """What the equivalence claim takes for granted."""
        return self.premises() if self.contract.profile == HISTORICAL else self.assumptions()

    def _environment(self, party: Party) -> Iterator[Assertion]:
        residue, side = party.abi.stack_residue, party.label
        depth, slot = self.contract.stack, self.frame(party, writes=False)[1]
        fits = and_(ule(bv(depth, 64), party.stack0), ule(party.stack0, bv(-1 - slot, 64)))
        lowest, highest = self._stack_extent(party)
        apart = list(self._apart_from_image(party))
        yield Assertion(eq(bvand(party.stack0, bv(15, 64)), bv(residue, 64)), f"{side}: stack pointer is {residue} modulo 16 at entry")
        yield Assertion(fits, f"{side}: {depth} bytes of private stack below the stack pointer do not wrap")
        yield from (assertion for region, assertion in apart if region is None)
        for region in self.contract.regions:
            if not _lies_in_image(region, party.function):
                yield Assertion(region.avoids(lowest, highest), f"{side}: {region.name} is disjoint from the private stack")
            yield from (assertion for other, assertion in apart if other is region)

    def _stack_extent(self, party: Party) -> tuple[Term, Term]:
        """The first byte of a function's stack, and the one past the last that it may read."""
        return add(party.stack0, bv(-self.contract.stack, 64)), add(party.stack0, bv(self.frame(party, writes=False)[1], 64))

    def _apart_from_image(self, party: Party) -> Iterator[tuple[Region | None, Assertion]]:
        """That the stack, which stands as None, and each region lie apart from the image of a function.

        Memory at a fixed address can be a variable in the image. Such a region only has to leave the code and the constants alone.
        """
        function, side = party.function, party.label
        lowest, highest = self._stack_extent(party)
        own = [(place, f"its {kind} at {place.start:#x}") for kind, place in function.granted]
        image = range(*function.image)
        whole = [*([(image, "the code image")] if image else []), *((place, what) for place, what in own if not function.covered_by_image(place))]
        for place, what in whole:
            outside = or_(ule(highest, bv(place.start, 64)), ule(bv(place.stop, 64), lowest))
            yield None, Assertion(outside, f"{side}: private stack is disjoint from {what}")
        for region in self.contract.regions:
            for place, what in own if _lies_in_image(region, function) else whole:
                yield region, Assertion(region.avoids(bv(place.start, 64), bv(place.stop, 64)), f"{side}: {region.name} is disjoint from {what}")

    def halved(self) -> list[Input]:
        """The inputs of 64 bits of which a function takes the lower half alone, as it does with a C ``int``."""
        taken = set()
        for party in self.parties:
            halves = {t.args[0].param for t in postorder(*party.function.terms) if t.op == "extract" and t.param == (31, 0) and t.args[0].op == "var"}
            carried = {item.name: party.carries(item) for item in self.contract.passed if item.bits == 64}
            taken |= {name for name, place in carried.items() if place.low == 0 and party.entry_name(place) in halves}
        return [item for item in self.contract.inputs if item.name in taken]

    def frame(self, party: Party, writes: bool = True) -> tuple[int, int]:
        """Where the frame of a function starts and ends, seen from its stack pointer at entry. It may also read its return address."""
        contract = self.contract
        return -contract.stack, contract.stack_above if contract.before_return or writes else party.abi.return_slot

    # ............................................................ entry, exit

    def _entry_facts(self) -> Iterator[Fact]:
        yield self.heaps_equal("both functions start from the same public memory")
        for text, term in self.contract.on_entry:
            yield Fact(ASSUMED, substitute(term, {MEMORY: self.heaps[0]}), f"contract: {text}")
        for party in self.parties:
            for item in self.contract.passed:
                place = party.carries(item)
                held = party.part(party.entry_name(place), place)
                yield Fact("argument", eq(held, var(item.name, item.bits)), f"{party.label}.{party.arguments[item.name]} = {item.name}")
            if party.abi.flags_in:
                yield Fact("abi", eq(party.now("cc_op"), bv(FLAGS_AS_THEY_ARE, 64)), f"{party.label}: the flags are as the caller left them")
            for name, place in party.found.items():
                yield Fact("abi", party.unchanged(place), f"{party.label}.{name} has its entry value")
            if party.function.tables:
                yield Fact("constants", _held(party), f"{party.label}'s tables of constants hold what its image does")
            if party.abi.return_slot and not self.contract.before_return:
                stack = var(f"{party.label}.{PUBLIC if self.contract.shared_stack else STACK}", HEAP)
                yield Fact("abi", eq(read(stack, party.stack0, 8), party.return_address), f"{party.label}: the return address is on the stack")
            for register, value in party.abi.fixed.items():
                yield Fact("abi", eq(party.now(register), bv(value, 64)), f"{party.label}.{register} = {value}")
        yield from self._shared_facts()

    def _shared_facts(self) -> Iterator[Fact]:
        """A common stack, and modes that the caller has set, which are the same for both functions if they have the same ISA."""
        if self.contract.shared_stack:
            left, right = self.parties
            text = f"{right.label}.{right.abi.stack_pointer} = {left.label}.{left.abi.stack_pointer}"
            yield Fact("abi", eq(right.now(right.abi.stack_pointer), left.now(left.abi.stack_pointer)), text)
        users: dict[tuple[str, str], list[Party]] = {}
        for party in self.parties:
            for register, count in party.abi.shared.items():
                if register in party.function.used:
                    yield Fact("abi", ult(party.now(register), bv(count, 64)), f"{party.label}.{register} < {count}")
                    users.setdefault((party.abi.isa, register), []).append(party)
        for (_, register), found in users.items():
            if len(found) == 2:
                left, right = found
                yield Fact("abi", eq(right.now(register), left.now(register)), f"{right.label}.{register} = {left.label}.{register}")

    def _exit_facts(self) -> Iterator[Fact]:
        yield self._output_memory()
        for result in self.contract.outputs:
            left, right = (p.part(place.register, place) for p in self.parties for place in (p.leaves(result),))
            text = f"the {result.bits}-bit return values are equal" if result.name == RETURN_VALUE else f"{result.name} is equal, {result.bits} bits"
            yield Fact("return value", eq(left, right), text)
        for text, term in self.contract.ensure:
            yield Fact("condition", term, f"contract: {text}")
        for party in self.parties:
            abi, side, slot = party.abi, party.label, party.abi.return_slot
            if self.contract.before_return:
                slot = 0
            else:
                yield Fact("return", eq(party.now("pc"), party.return_address), f"{side} returns to its caller")
            if abi.restores_stack:
                popped = add(party.stack0, bv(slot, 64))
                yield Fact("stack", eq(party.now(abi.stack_pointer), popped), f"{side} restores the stack pointer")
            for name, place in abi.preserved.items():
                yield Fact("callee-saved", party.unchanged(place), f"{side} preserves {name}")
            for register, value in abi.fixed.items():
                yield Fact("callee-saved", eq(party.now(register), bv(value, 64)), f"{side} leaves {register} = {value}")

    def heaps_equal(self, text: str = "public memory is equal") -> Fact:
        left, right = self.heaps
        return Fact("heap", eq(left, right), text)

    def _output_memory(self) -> Fact:
        """Equality of every observable byte."""
        left, right = self.heaps
        regions = self.contract.regions
        if not self.contract.compares_memory:
            return Fact("output memory", TRUE, "nobody looks at memory")
        if not regions or self.contract.profile == HISTORICAL:
            return self.heaps_equal("public memory is equal")
        seen = [r for r in regions if r.observable]
        if not seen:
            return Fact("output memory", TRUE, "nothing in memory is observable")
        observable = or_(*(r.contains(WITNESS, 1) for r in seen))
        differs = and_(observable, ne(select(left, WITNESS), select(right, WITNESS)))
        return Fact("output memory", eq(left, right), f"every byte of {listed(seen)} is equal", violation=differs)

    # ................................................................ safety

    def permits(self, party: Party, access: Access) -> Term:
        """The condition for an access to be allowed by the contract."""
        if access.region == PUBLIC:
            named = [area.contains(access.address, access.size) for area in self.contract.areas(access.kind)]
            return or_(*named, *([self.in_frame(party, access)] if self.contract.shared_stack else []))
        if access.region == CONSTANTS:
            offsets = ((sub(access.address, bv(first, 64)), len(data) - access.size) for first, data in party.function.tables)
            return or_(*(ule(offset, bv(last, 64)) for offset, last in offsets if last >= 0))
        below, above = self.frame(party, writes=access.kind != "load")
        first = zext(add(party.stack0, bv(below, 64)), 65)
        end = add(zext(party.stack0, 65), bv(above, 65))
        address = zext(access.address, 65)
        return and_(ule(first, address), ule(add(address, bv(access.size, 65)), end))

    def in_frame(self, party: Party, access: Access) -> Term:
        """Whether an access lies in the function's own stack frame, counting from the stack pointer at entry.

        Unlike :meth:`permits`, this says nothing about where the frame is.
        """
        below, above = self.frame(party, writes=access.kind != "load")
        offset = sub(access.address, add(party.stack0, bv(below, 64)))
        return ule(offset, bv(above - below - access.size, 64)) if access.size <= above - below else FALSE

    def overwrites(self, party: Party, access: Access) -> Term:
        """Whether an access touches a byte of the code or of the constants that the proof takes from the function's file."""

        def touches(place: range) -> Term:
            first_that_reaches_it = bv(place.start - access.size + 1, 64)
            return ult(sub(access.address, first_that_reaches_it), bv(len(place) + access.size - 1, 64))

        return or_(*(touches(place) for place in merged(place for _, place in party.function.granted)))

    def handed_over(self, party: Party, access: Access) -> Term:
        """Whether an access lies in memory that the caller chose: a buffer that a function may write, or a stack that both functions share.

        A historical claim takes for granted that no caller hands over the code itself. This says so for one access, and leaves out no input.
        A buffer may go on at the first address after the last one, because such a contract does not rule that out.
        """
        inside = [r.contains_around(access.address, access.size) for r in self.contract.regions if not r.base.is_const and r.writable]
        return or_(*inside, *([self.in_frame(party, access)] if self.contract.shared_stack else []))

    def outside_changed(self, before: Term, after: Term) -> Term:
        """Some byte outside the writable public regions is different."""
        changed = ne(select(before, WITNESS), select(after, WITNESS))
        inside = [area.contains(WITNESS, 1) for area in self.contract.areas("store")]
        return and_(*(not_(i) for i in inside), changed)


def _lies_in_image(region: Region, function: Function) -> bool:
    return region.place is not None and function.covered_by_image(region.place)


def _held(party: Party) -> Term:
    """The contents of the tables that a function looks things up in, byte by byte."""
    memory = var(f"{party.label}.{CONSTANTS}", HEAP)
    contents = ((first + i, byte) for first, data in party.function.tables for i, byte in enumerate(data))
    return and_(*(eq(select(memory, bv(address, 64)), bv(byte, 8)) for address, byte in contents))


def _apart(one: Region, other: Region) -> Term:
    """Two regions have no byte in common.

    Neither of them holds the first byte of the other. Distances are taken around the address
    space, so this needs no wider numbers: ``x`` is one of the ``n`` bytes from ``b`` on if and
    only if ``x - b < n``.
    """
    width = max(one.width, other.width)
    none = bv(0, width)

    def misses(region: Region, base: Term) -> Term:
        return ule(zext(region.size, width), zext(sub(base, region.base), width))

    empty = (eq(zext(r.size, width), none) for r in (one, other))
    return or_(*empty, and_(misses(one, other.base), misses(other, one.base)))


def merged(places: Iterable[range]) -> list[range]:
    """The same addresses in as few stretches as possible."""
    found: list[range] = []
    for place in sorted((p for p in places if p), key=lambda p: p.start):
        if found and place.start <= found[-1].stop:
            found[-1] = range(found[-1].start, max(found[-1].stop, place.stop))
        else:
            found.append(place)
    return found


def within(index: Term, allowed: range) -> Term:
    """That an index register has one of the values that the contract allows."""
    return and_(ule(bv(allowed.start, 64), index), ule(index, bv(allowed.stop - 1, 64)))


def listed(regions: Iterable[Region]) -> str:
    """The names of some regions, for a sentence."""
    *rest, last = (r.name for r in regions)
    return f"{', '.join(rest)} and {last}" if rest else last


__all__ = [
    "ASSUMED", "DIAGNOSTIC", "HISTORICAL", "MEMORY", "PROFILES", "RETURN_VALUE", "STRICT", "WITNESS",
    "Contract", "Fact", "Input", "Party", "Problem", "Region", "Result", "merged",
]  # fmt: skip
