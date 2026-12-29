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

``diagnostic`` has the rules of ``strict``. It marks a contract that stands in for
another one, to find out what stops a proof, so its results never count as an
answer to the original question.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field

from .isa import Abi
from .machine import CONSTANTS, PUBLIC, STACK, Access, Function, Runner
from .smtlib import Assertion
from .terms import (
    FALSE,
    TRUE,
    Term,
    add,
    and_,
    bv,
    bvand,
    eq,
    low,
    ne,
    not_,
    or_,
    read,
    scaled,
    select,
    sub,
    ule,
    ult,
    var,
    variables,
    zext,
)  # fmt: skip

#: The one address at which a goal about whole heaps is tested. It is free, so
#: an unsatisfiable query rules out a difference at every address.
WITNESS = var("k", 64)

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
    if term.op == "=" and term.args[0].sort == "Heap":
        left, right = term.args
        return ne(select(left, WITNESS), select(right, WITNESS))
    return not_(term)


# ------------------------------------------------------------------- contract


@dataclass(frozen=True)
class Input:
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
    #: Extra conditions on the inputs, as (text, term).
    assume: tuple[tuple[str, Term], ...] = ()
    #: Inputs that the contract must allow, as (text, term).
    must_admit: tuple[tuple[str, Term], ...] = ()
    #: Private stack bytes each function may use below its entry stack pointer.
    stack: int = 4096
    #: Pairs of regions that do not overlap, by name. Any others may.
    apart: tuple[tuple[str, str], ...] = ()
    profile: str = STRICT

    def region(self, name: str) -> Region:
        return next(r for r in self.regions if r.name == name)

    @property
    def compared(self) -> Term:
        """That there is something to compare after both functions: a result, or a byte that they may write and the caller sees.

        The historical profile compares all of memory.
        """
        if self.returns is not None or self.profile == HISTORICAL:
            return TRUE
        return or_(*(ne(r.count, bv(0, r.count.sort)) for r in self.regions if r.writable and r.observable))  # type: ignore[arg-type]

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
    #: Which register, or half of one, carries each logical input.
    arguments: Mapping[str, str]

    @property
    def moving(self) -> frozenset[str]:
        """State variables that some instruction of the function writes."""
        return frozenset(f"{self.label}.{name}" for name in self.function.written())

    def now(self, name: str) -> Term:
        return var(f"{self.label}.{name}", self.abi.registers.get(name, 64))

    def initially(self, register: str) -> Term:
        """A register's value at entry. If nothing writes it, that is its value everywhere."""
        name = f"{self.label}.{register}"
        return var(name if name not in self.moving else f"{name}0", self.abi.registers[register])

    @property
    def kept(self) -> dict[str, tuple[str, int]]:
        """What the function has to leave as it found it: each name, its register and how many low bits."""
        link = self.abi.link_register
        names = (self.abi.stack_pointer, *self.abi.callee_saved, *((link,) if link else ()))
        return {name: self.abi.view(name) for name in names}

    @property
    def stack0(self) -> Term:
        return self.initially(self.abi.stack_pointer)

    @property
    def return_address(self) -> Term:
        link = self.abi.link_register
        return self.initially(link) if link else var(f"{self.label}.return", 64)


class Problem:
    """Two functions and a contract: all that the proof rules need to know."""

    def __init__(self, contract: Contract, left: Party, right: Party):
        self.contract = contract
        self.parties = (left, right)
        self.runners = tuple(Runner(p.function, p.label, p.abi.registers) for p in self.parties)
        self.heaps = tuple(r.symbol(PUBLIC, "Heap") for r in self.runners)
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
            _, end = region.bounds()
            if region.align > 1:
                bits = region.align.bit_length() - 1
                found.append(Assertion(eq(low(region.base, bits), bv(0, bits)), f"contract: {region.name} is {region.align}-byte aligned"))
            found.append(Assertion(ult(end, bv(1 << 64, region.width)), f"contract: {region.name} does not wrap around the address space"))
        for one, other in contract.apart:
            found.append(Assertion(_apart(contract.region(one), contract.region(other)), f"contract: {one} and {other} do not overlap"))
        for party in self.parties:
            found += self._environment(party)
        return [a for a in found if a.term is not TRUE]

    def premises(self) -> list[Assertion]:
        """What the contract says about the inputs alone."""
        return [Assertion(term, f"contract: {text}") for text, term in self.contract.assume]

    def domain(self) -> list[Assertion]:
        """What the equivalence claim takes for granted."""
        return self.premises() if self.contract.profile == HISTORICAL else self.assumptions()

    def _environment(self, party: Party) -> Iterator[Assertion]:
        abi, stack0, side = party.abi, party.stack0, party.label
        depth, slot = self.contract.stack, abi.return_slot
        yield Assertion(eq(bvand(stack0, bv(15, 64)), bv(abi.stack_residue, 64)), f"{side}: stack pointer is {abi.stack_residue} modulo 16 at entry")
        yield Assertion(
            and_(ule(bv(depth, 64), stack0), ule(stack0, bv(-1 - slot, 64))),
            f"{side}: {depth} bytes of private stack below the stack pointer do not wrap",
        )
        lowest, highest = add(stack0, bv(-depth, 64)), add(stack0, bv(slot, 64))
        first, last = party.function.image
        if last > first:
            outside = or_(ule(highest, bv(first, 64)), ule(bv(last, 64), lowest))
            yield Assertion(outside, f"{side}: private stack is disjoint from the code image")
        for region in self.contract.regions:
            place = region.place
            if place is not None and first <= place.start and place.stop <= last:
                continue  # inside the image, so the line above covers it
            yield Assertion(region.avoids(lowest, highest), f"{side}: {region.name} is disjoint from the private stack")
            if last > first:
                yield Assertion(region.avoids(bv(first, 64), bv(last, 64)), f"{side}: {region.name} is disjoint from the code image")

    # ............................................................ entry, exit

    def _entry_facts(self) -> Iterator[Fact]:
        yield self.heaps_equal("both functions start from the same public memory")
        for party in self.parties:
            for item in self.contract.inputs:
                name = party.arguments[item.name]
                register, width = party.abi.view(name)
                held = low(party.now(register), min(width, item.bits))
                yield Fact("argument", eq(held, var(item.name, item.bits)), f"{party.label}.{name} = {item.name}")
            for name, (register, width) in party.kept.items():
                same = eq(low(party.now(register), width), low(party.initially(register), width))
                yield Fact("abi", same, f"{party.label}.{name} has its entry value")
            if party.function.tables:
                yield Fact("constants", _held(party), f"{party.label}'s tables of constants hold what its image does")
            if party.abi.return_slot:
                stack = var(f"{party.label}.{STACK}", "Heap")
                yield Fact("abi", eq(read(stack, party.stack0, 8), party.return_address), f"{party.label}: the return address is on the stack")
            for register, value in party.abi.fixed.items():
                yield Fact("abi", eq(party.now(register), bv(value, 64)), f"{party.label}.{register} = {value}")
        yield from self._shared_facts()

    def _shared_facts(self) -> Iterator[Fact]:
        """Modes that the caller has set, which are the same for both functions if they have the same ISA."""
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
        if self.contract.returns is not None:
            width = self.contract.returns
            left, right = (low(p.now(p.abi.result), width) for p in self.parties)
            yield Fact("return value", eq(left, right), f"the {width}-bit return values are equal")
        for party in self.parties:
            abi, side = party.abi, party.label
            yield Fact("return", eq(party.now("pc"), party.return_address), f"{side} returns to its caller")
            popped = add(party.stack0, bv(abi.return_slot, 64))
            yield Fact("stack", eq(party.now(abi.stack_pointer), popped), f"{side} restores the stack pointer")
            for name in abi.callee_saved:
                register, width = abi.view(name)
                same = eq(low(party.now(register), width), low(party.initially(register), width))
                yield Fact("callee-saved", same, f"{side} preserves {name}")
            for register, value in abi.fixed.items():
                yield Fact("callee-saved", eq(party.now(register), bv(value, 64)), f"{side} leaves {register} = {value}")

    def heaps_equal(self, text: str = "public memory is equal") -> Fact:
        left, right = self.heaps
        return Fact("heap", eq(left, right), text)

    def _output_memory(self) -> Fact:
        """Equality of every observable byte."""
        left, right = self.heaps
        regions = self.contract.regions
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
            return or_(*(area.contains(access.address, access.size) for area in self.contract.areas(access.kind)))
        if access.region == CONSTANTS:
            offsets = ((sub(access.address, bv(first, 64)), len(data) - access.size) for first, data in party.function.tables)
            return or_(*(ule(offset, bv(last, 64)) for offset, last in offsets if last >= 0))
        first = zext(add(party.stack0, bv(-self.contract.stack, 64)), 65)
        slot = party.abi.return_slot if access.kind == "load" else 0
        end = add(zext(party.stack0, 65), bv(slot, 65))
        address = zext(access.address, 65)
        return and_(ule(first, address), ule(add(address, bv(access.size, 65)), end))

    def in_frame(self, party: Party, access: Access) -> Term:
        """Whether an access lies in the function's own stack frame, counting from the stack pointer at entry.

        Unlike :meth:`permits`, this says nothing about where the frame is.
        """
        depth = self.contract.stack
        slot = party.abi.return_slot if access.kind == "load" else 0
        if access.size > depth + slot:  # the difference below would wrap
            return FALSE
        offset = sub(access.address, add(party.stack0, bv(-depth, 64)))
        return ule(offset, bv(depth + slot - access.size, 64))

    def outside_changed(self, before: Term, after: Term) -> Term:
        """Some byte outside the writable public regions is different."""
        changed = ne(select(before, WITNESS), select(after, WITNESS))
        inside = [area.contains(WITNESS, 1) for area in self.contract.areas("store")]
        return and_(*(not_(i) for i in inside), changed)


def _held(party: Party) -> Term:
    """The contents of the tables that a function looks things up in, byte by byte."""
    memory = var(f"{party.label}.{CONSTANTS}", "Heap")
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


def listed(regions: Iterable[Region]) -> str:
    """The names of some regions, for a sentence."""
    *rest, last = (r.name for r in regions)
    return f"{', '.join(rest)} and {last}" if rest else last


__all__ = ["DIAGNOSTIC", "HISTORICAL", "PROFILES", "STRICT", "WITNESS", "Contract", "Fact", "Input", "Party", "Problem", "Region", "merged"]
