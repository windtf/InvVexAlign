"""The registers of each instruction set, and what its calling convention promises.

This is all the proof rules know about an ISA. Instructions themselves are the
lifter's business.

A register has a name and a width, and its narrower views are names for its low
bits: ``edi`` for the low half of ``rdi``, ``xmm3`` for the low half of ``ymm3``.
Everything that handles a register's value, from the lifter to a replay, takes
names and widths from here, and this module takes them from archinfo's tables, by
way of :mod:`invexalign.registers`. Only the choice of registers is made here.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from .registers import REGISTERS

#: How the lifter records condition flags: which operation set them, and on what.
FLAGS = ("cc_op", "cc_dep1", "cc_dep2", "cc_ndep")


def place(isa: str, name: str) -> tuple[int, int]:
    """Where VEX keeps a register or a part of one: its first byte and its size in bytes."""
    for register, (first, size, parts) in REGISTERS[isa].items():
        if name == register:
            return first, size
        if name in parts:
            within, width = parts[name]
            return first + within, width
    raise ValueError(f"{name!r} is not a register of {isa}")


def _widths(isa: str, names: Iterable[str]) -> dict[str, int]:
    return {name: 8 * place(isa, name)[1] for name in names}


def _views(isa: str, registers: Iterable[str]) -> dict[str, tuple[str, int]]:
    """Every name for the low bits of one of these registers."""
    found = {}
    whole = {place(isa, name): name for name in registers}
    for first, _, parts in REGISTERS[isa].values():
        for (start, size), register in whole.items():
            for part, (within, width) in parts.items():
                if first + within == start and width < size:
                    found[part] = register, 8 * width
    return found


@dataclass(frozen=True)
class Abi:
    """Entry and return rules for one ISA."""

    isa: str
    name: str
    #: Every register, and how many bits it has.
    registers: Mapping[str, int]
    arguments: tuple[str, ...]
    result: str
    stack_pointer: str
    #: Registers, or low parts of registers, that a function has to preserve.
    callee_saved: tuple[str, ...]
    #: The stack pointer modulo 16 when the function is entered.
    stack_residue: int
    #: The register that holds the return address, if it is not on the stack.
    link_register: str | None = None
    #: The address of an instruction is a multiple of this.
    code_align: int = 1
    #: State that has one agreed value at entry and at return.
    fixed: Mapping[str, int] = field(default_factory=dict)
    #: State that the caller sets alike for both functions, such as the rounding mode,
    #: with the number of values it can have.
    shared: Mapping[str, int] = field(default_factory=dict)
    #: State that only instructions outside of this model read, such as a flag that says whether some
    #: earlier result was clipped, or the part of a vector register that only AVX-512 can see.
    #: Writing to it has no effect here.
    ignored: tuple[str, ...] = ()
    #: Names for the low bits of a register, as in ``esi`` for ``rsi``.
    parts: Mapping[str, tuple[str, int]] = field(default_factory=dict)

    @property
    def return_slot(self) -> int:
        """Bytes at the entry stack pointer that hold the return address."""
        return 0 if self.link_register else 8

    def view(self, name: str) -> tuple[str, int]:
        """Resolve a register name to a full register and the number of its low bits that are meant."""
        if name in self.registers:
            return name, self.registers[name]
        if name in self.parts:
            return self.parts[name]
        raise ValueError(f"{name!r} is not a register of {self.isa}")


_X86 = (
    *(f"r{r}" for r in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp")),
    *(f"r{n}" for n in range(8, 16)),
    *FLAGS,
    "d",
    "sseround",
    *(f"ymm{n}" for n in range(16)),
)
_ARM = (*(f"x{n}" for n in range(31)), "sp", *FLAGS, *(f"q{n}" for n in range(32)))

SYSV = Abi(
    isa="x86_64",
    name="sysv",
    registers=_widths("x86_64", _X86),
    arguments=("rdi", "rsi", "rdx", "rcx", "r8", "r9"),
    result="rax",
    stack_pointer="rsp",
    callee_saved=("rbx", "rbp", "r12", "r13", "r14", "r15"),
    stack_residue=8,  # aligned before the call pushed the return address
    fixed={"d": 1},  # the direction flag is clear: string operations go upwards
    shared={"sseround": 4},
    ignored=tuple(f"zmm{n}hy" for n in range(16)),
    parts=_views("x86_64", _X86),
)

AAPCS64 = Abi(
    isa="aarch64",
    name="aapcs64",
    registers=_widths("aarch64", _ARM),
    arguments=tuple(f"x{n}" for n in range(8)),
    result="x0",
    stack_pointer="sp",
    callee_saved=(*(f"x{n}" for n in range(19, 30)), *(f"d{n}" for n in range(8, 16))),
    stack_residue=0,
    link_register="x30",
    code_align=4,
    ignored=("qcflag",),
    parts=_views("aarch64", _ARM),
)

#: A register machine for tests that need no binary at all.
TOY = Abi(
    isa="toy",
    name="toy",
    registers=dict.fromkeys(("a", "n", "i", "p", "r", "t", "sp", "ra"), 64),
    arguments=("a", "n"),
    result="r",
    stack_pointer="sp",
    callee_saved=(),
    stack_residue=0,
    link_register="ra",
    parts={"nw": ("n", 32), "rw": ("r", 32), "iw": ("i", 32)},
)

ABIS = {(abi.isa, abi.name): abi for abi in (SYSV, AAPCS64, TOY)}


def find(isa: str, name: str) -> Abi:
    try:
        return ABIS[isa, name]
    except KeyError:
        known = ", ".join(f"{i}/{n}" for i, n in ABIS if i != "toy")
        raise ValueError(f"no support for ABI {name!r} on {isa!r} (have {known})") from None
