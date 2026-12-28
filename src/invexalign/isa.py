"""What each instruction set's calling convention promises.

This is all the proof rules know about an ISA. Instructions themselves are the
lifter's business.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

#: How the lifter records condition flags: which operation set them, and on what.
FLAGS = ("cc_op", "cc_dep1", "cc_dep2", "cc_ndep")


@dataclass(frozen=True)
class Abi:
    """Entry and return rules for one ISA. Every register is 64 bits wide."""

    isa: str
    name: str
    registers: tuple[str, ...]
    arguments: tuple[str, ...]
    result: str
    stack_pointer: str
    callee_saved: tuple[str, ...]
    #: The stack pointer modulo 16 when the function is entered.
    stack_residue: int
    #: The register that holds the return address, if it is not on the stack.
    link_register: str | None = None
    #: State that has one agreed value at entry and at return.
    fixed: Mapping[str, int] = field(default_factory=dict)
    #: Names for the low half of a register, as in ``esi`` for ``rsi``.
    halves: Mapping[str, str] = field(default_factory=dict)

    @property
    def return_slot(self) -> int:
        """Bytes at the entry stack pointer that hold the return address."""
        return 0 if self.link_register else 8

    def view(self, name: str) -> tuple[str, int]:
        """Resolve a register name to a full register and a width."""
        if name in self.registers:
            return name, 64
        if name in self.halves:
            return self.halves[name], 32
        raise ValueError(f"{name!r} is not an integer register of {self.isa}")


_X86_LOW = {f"e{r}": f"r{r}" for r in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp")}
_X86_HIGH = {f"r{n}d": f"r{n}" for n in range(8, 16)}

SYSV = Abi(
    isa="x86_64",
    name="sysv",
    registers=(
        "rax", "rbx", "rcx", "rdx", "rsi", "rdi", "rbp", "rsp",
        *(f"r{n}" for n in range(8, 16)), *FLAGS, "d",
    ),
    arguments=("rdi", "rsi", "rdx", "rcx", "r8", "r9"),
    result="rax",
    stack_pointer="rsp",
    callee_saved=("rbx", "rbp", "r12", "r13", "r14", "r15"),
    stack_residue=8,  # aligned before the call pushed the return address
    fixed={"d": 1},  # the direction flag is clear: string operations go upwards
    halves=_X86_LOW | _X86_HIGH,
)  # fmt: skip

AAPCS64 = Abi(
    isa="aarch64",
    name="aapcs64",
    registers=(*(f"x{n}" for n in range(31)), "sp", *FLAGS),
    arguments=tuple(f"x{n}" for n in range(8)),
    result="x0",
    stack_pointer="sp",
    callee_saved=tuple(f"x{n}" for n in range(19, 30)),
    stack_residue=0,
    link_register="x30",
    halves={f"w{n}": f"x{n}" for n in range(31)},
)

#: A register machine for tests that need no binary at all.
TOY = Abi(
    isa="toy",
    name="toy",
    registers=("a", "n", "i", "p", "r", "t", "sp", "ra"),
    arguments=("a", "n"),
    result="r",
    stack_pointer="sp",
    callee_saved=(),
    stack_residue=0,
    link_register="ra",
    halves={"nw": "n", "rw": "r", "iw": "i"},
)

ABIS = {(abi.isa, abi.name): abi for abi in (SYSV, AAPCS64, TOY)}


def find(isa: str, name: str) -> Abi:
    try:
        return ABIS[isa, name]
    except KeyError:
        known = ", ".join(f"{i}/{n}" for i, n in ABIS if i != "toy")
        raise ValueError(f"no support for ABI {name!r} on {isa!r} (have {known})") from None
