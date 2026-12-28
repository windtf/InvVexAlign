"""The registers of each instruction set, and what its calling convention promises.

This is all the proof rules know about an ISA. Instructions themselves are the
lifter's business.

A register has a name and a width, and its narrower views are names for its low
bits: ``edi`` for the low half of ``rdi``, ``xmm3`` for the low half of ``ymm3``.
Everything that handles a register's value, from the lifter to a replay, takes
the width from here.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

#: How the lifter records condition flags: which operation set them, and on what.
FLAGS = ("cc_op", "cc_dep1", "cc_dep2", "cc_ndep")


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
    #: State that has one agreed value at entry and at return.
    fixed: Mapping[str, int] = field(default_factory=dict)
    #: State that the caller sets alike for both functions, such as the rounding mode,
    #: with the number of values it can have.
    shared: Mapping[str, int] = field(default_factory=dict)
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


def _wide(names: Iterable[str], bits: int = 64) -> dict[str, int]:
    return dict.fromkeys(names, bits)


_OLD = ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp")
_X86_PARTS = {
    **{f"e{r}": (f"r{r}", 32) for r in _OLD},
    **{r: (f"r{r}", 16) for r in _OLD},
    **{f"{r[0]}l": (f"r{r}", 8) for r in _OLD[:4]},
    **{f"{r}l": (f"r{r}", 8) for r in _OLD[4:]},
    **{f"r{n}{letter}": (f"r{n}", bits) for letter, bits in (("d", 32), ("w", 16), ("b", 8)) for n in range(8, 16)},
    **{f"xmm{n}": (f"ymm{n}", 128) for n in range(16)},
}

SYSV = Abi(
    isa="x86_64",
    name="sysv",
    registers={
        **_wide(f"r{r}" for r in _OLD),
        **_wide(f"r{n}" for n in range(8, 16)),
        **_wide((*FLAGS, "d", "sseround")),
        **_wide((f"ymm{n}" for n in range(16)), 256),
    },
    arguments=("rdi", "rsi", "rdx", "rcx", "r8", "r9"),
    result="rax",
    stack_pointer="rsp",
    callee_saved=("rbx", "rbp", "r12", "r13", "r14", "r15"),
    stack_residue=8,  # aligned before the call pushed the return address
    fixed={"d": 1},  # the direction flag is clear: string operations go upwards
    shared={"sseround": 4},
    parts=_X86_PARTS,
)

AAPCS64 = Abi(
    isa="aarch64",
    name="aapcs64",
    registers={
        **_wide(f"x{n}" for n in range(31)),
        **_wide(("sp", *FLAGS)),
        **_wide((f"q{n}" for n in range(32)), 128),
    },
    arguments=tuple(f"x{n}" for n in range(8)),
    result="x0",
    stack_pointer="sp",
    callee_saved=(*(f"x{n}" for n in range(19, 30)), *(f"d{n}" for n in range(8, 16))),
    stack_residue=0,
    link_register="x30",
    parts={
        **{f"w{n}": (f"x{n}", 32) for n in range(31)},
        **{f"{letter}{n}": (f"q{n}", bits) for letter, bits in (("d", 64), ("s", 32), ("h", 16), ("b", 8)) for n in range(32)},
    },
)

#: A register machine for tests that need no binary at all.
TOY = Abi(
    isa="toy",
    name="toy",
    registers=_wide(("a", "n", "i", "p", "r", "t", "sp", "ra")),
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
