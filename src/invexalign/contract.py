"""What the caller promises, and what both functions owe in return.

A :class:`Contract` speaks about named logical inputs. A :class:`Problem` ties
it to two functions and their calling conventions, and from there on every
statement is a :class:`Fact`: a Boolean term over the two machine states.

Extents are computed in a width that cannot overflow (65 bits for a 64-bit base
and a 32-bit count of 4-byte words), so a buffer that wraps around the end of
the address space is excluded and not silently folded.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field

from .isa import Abi
from .machine import PUBLIC, STACK, Access, Function, Runner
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
    extract,
    implies,
    low,
    ne,
    not_,
    or_,
    read,
    scaled,
    select,
    ule,
    ult,
    var,
    variables,
    zext,
)  # fmt: skip

#: The one address at which a goal about whole heaps is tested. It is free, so
#: an unsatisfiable query rules out a difference at every address.
WITNESS = var("k", 64)


@dataclass(frozen=True)
class Fact:
    """A statement about one pair of machine states."""

    kind: str
    term: Term
    text: str
    #: What its failure looks like. For heaps, a difference at one free address.
    violation: Term = field(default=TRUE)

    def __post_init__(self) -> None:
        if self.violation is TRUE:
            object.__setattr__(self, "violation", not_(self.term))


# ------------------------------------------------------------------- contract


@dataclass(frozen=True)
class Input:
    name: str
    bits: int


@dataclass(frozen=True)
class Region:
    """The caller-visible buffer: ``count`` items of ``stride`` bytes at ``base``."""

    name: str
    base: Term
    count: Term
    stride: int
    align: int
    writable: bool = True
    observable: bool = True

    @property
    def width(self) -> int:
        """Wide enough for base + count * stride, whatever the inputs."""
        assert isinstance(self.count.sort, int)
        return max(65, self.count.sort + self.stride.bit_length() + 1)

    def bounds(self) -> tuple[Term, Term]:
        """The first address and the one past the last, widened."""
        first = zext(self.base, self.width)
        return first, add(first, scaled(zext(self.count, self.width), self.stride))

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
    region: Region | None = None
    #: Width of the return value, or None for a function that returns nothing.
    returns: int | None = None
    #: Extra conditions on the inputs, as (text, term).
    assume: tuple[tuple[str, Term], ...] = ()
    #: Inputs that the contract must allow, as (text, term).
    must_admit: tuple[tuple[str, Term], ...] = ()
    #: Private stack bytes each function may use below its entry stack pointer.
    stack: int = 4096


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
        return var(f"{self.label}.{name}", 64)

    def initially(self, register: str) -> Term:
        """A register's value at entry. If nothing writes it, that is its value everywhere."""
        name = f"{self.label}.{register}"
        return var(name if name not in self.moving else f"{name}0", 64)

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
        found = [Assertion(term, f"contract: {text}") for text, term in self.contract.assume]
        region = self.contract.region
        if region is not None:
            _, end = region.bounds()
            if region.align > 1:
                bits = region.align.bit_length() - 1
                found.append(Assertion(eq(low(region.base, bits), bv(0, bits)), f"contract: {region.name} is {region.align}-byte aligned"))
            found.append(Assertion(ult(end, bv(1 << 64, region.width)), f"contract: {region.name} does not wrap around the address space"))
        for party in self.parties:
            found += self._environment(party)
        return found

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
        region = self.contract.region
        if region is not None:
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
            for register in (party.abi.stack_pointer, *party.abi.callee_saved, party.abi.link_register):
                if register:
                    yield Fact("abi", eq(party.now(register), party.initially(register)), f"{party.label}.{register} has its entry value")
            if party.abi.return_slot:
                stack = var(f"{party.label}.{STACK}", "Heap")
                yield Fact("abi", eq(read(stack, party.stack0, 8), party.return_address), f"{party.label}: the return address is on the stack")
            for register, value in party.abi.fixed.items():
                yield Fact("abi", eq(party.now(register), bv(value, 64)), f"{party.label}.{register} = {value}")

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
            for register in abi.callee_saved:
                yield Fact("callee-saved", eq(party.now(register), party.initially(register)), f"{side} preserves {register}")
            for register, value in abi.fixed.items():
                yield Fact("callee-saved", eq(party.now(register), bv(value, 64)), f"{side} leaves {register} = {value}")

    def heaps_equal(self, text: str = "public memory is equal") -> Fact:
        left, right = self.heaps
        return Fact("heap", eq(left, right), text, violation=ne(select(left, WITNESS), select(right, WITNESS)))

    def _output_memory(self) -> Fact:
        """Equality of every observable byte."""
        left, right = self.heaps
        region = self.contract.region
        if region is None:
            return self.heaps_equal("public memory is equal")
        if not region.observable:
            return Fact("output memory", TRUE, "nothing in memory is observable")
        observable = region.contains(WITNESS, 1)
        differs = and_(observable, ne(select(left, WITNESS), select(right, WITNESS)))
        return Fact("output memory", eq(left, right), f"every byte of {region.name} is equal", violation=differs)

    # ................................................................ safety

    def permits(self, party: Party, access: Access) -> Term:
        """The condition for an access to be allowed by the contract."""
        if access.region == PUBLIC:
            region = self.contract.region
            if region is None or (access.kind == "store" and not region.writable):
                return FALSE
            return region.contains(access.address, access.size)
        first = zext(add(party.stack0, bv(-self.contract.stack, 64)), 65)
        slot = party.abi.return_slot if access.kind == "load" else 0
        end = add(zext(party.stack0, 65), bv(slot, 65))
        address = zext(access.address, 65)
        return and_(ule(first, address), ule(add(address, bv(access.size, 65)), end))

    def outside_changed(self, before: Term, after: Term) -> Term:
        """Some byte outside the writable public region is different."""
        changed = ne(select(before, WITNESS), select(after, WITNESS))
        region = self.contract.region
        if region is None or not region.writable:
            return changed
        return and_(not_(region.contains(WITNESS, 1)), changed)


__all__ = ["WITNESS", "Contract", "Fact", "Input", "Party", "Problem", "Region", "extract", "implies"]
