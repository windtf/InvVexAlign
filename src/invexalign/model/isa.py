"""The registers of each instruction set, and what its calling convention promises.

This is all the proof rules know about an ISA. Instructions themselves are the
lifter's business.

A register has a name and a width, and its narrower views are names for some of its
bits: ``edi`` for the low half of ``rdi``, ``xmm3`` for the low half of ``ymm3``, and
``ah`` for the second byte of ``rax``. Each condition flag has a name too.
Everything that handles a register's value, from the lifter to a replay, takes
names and widths from here, and this module takes them from archinfo's tables, by
way of :mod:`invexalign.model.registers`. Only the choice of registers is made here.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace

from .registers import REGISTERS

#: How the lifter records condition flags: which operation set them, and on what.
FLAGS = ("cc_op", "cc_dep1", "cc_dep2", "cc_ndep")
#: The flags as the processor keeps them, in one word. A function that has to leave some of them
#: for its caller gets this register on the way out.
FLAG_WORD = "flags"
#: Where that word is when a function is entered, and the flag operation that goes with it.
FLAGS_AT_ENTRY, FLAGS_AS_THEY_ARE = "cc_dep1", 0


@dataclass(frozen=True)
class Place:
    """Some neighbouring bits of a register: ``width`` of them, from number ``low`` on."""

    register: str
    low: int
    width: int

    @property
    def bits(self) -> int:
        """A number that has a one for each of these bits."""
        return (1 << self.width) - 1 << self.low

    def of(self, value: int) -> int:
        """These bits, when that is what the register holds."""
        return value >> self.low & (1 << self.width) - 1

    def put(self, value: int, bits: int) -> int:
        """What the register holds after these bits have changed."""
        return value & ~((1 << self.width) - 1 << self.low) | (bits & (1 << self.width) - 1) << self.low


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


def _views(isa: str, registers: Iterable[str]) -> dict[str, Place]:
    """Every name for a part of one of these registers."""
    found = {}
    whole = {place(isa, name): name for name in registers}
    for first, _, parts in REGISTERS[isa].values():
        for (start, size), register in whole.items():
            for part, (within, width) in parts.items():
                if width < size and start <= first + within and first + within + width <= start + size:
                    found[part] = Place(register, 8 * (first + within - start), 8 * width)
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
    #: Names for parts of a register, as in ``esi`` for the low half of ``rsi``.
    parts: Mapping[str, Place] = field(default_factory=dict)
    #: The condition flags, and which bit each of them is in the processor's own word.
    flags: Mapping[str, int] = field(default_factory=dict)
    #: The flags that carry an input or a result. No other flag has a known value when a function
    #: is entered, and nobody looks at one after it has returned.
    flags_in: frozenset[str] = frozenset()
    flags_out: frozenset[str] = frozenset()
    #: Whether the function has to put the stack pointer back.
    restores_stack: bool = True
    #: What this one function need not preserve, although the convention asks for it: whole registers that the case
    #: names, and the bits of a register that carry a result. It has to preserve all the other bits of that register.
    waived: tuple[str, ...] = ()
    results_in: Mapping[str, int] = field(default_factory=dict)

    @property
    def return_slot(self) -> int:
        """Bytes at the entry stack pointer that hold the return address."""
        return 0 if self.link_register else 8

    def find(self, name: str) -> Place:
        """What a name stands for: a register, a part of one, or a condition flag."""
        if name in self.registers:
            return Place(name, 0, self.registers[name])
        if name in self.parts:
            return self.parts[name]
        if name in self.flags:
            return Place(FLAG_WORD, self.flags[name], 1)
        raise ValueError(f"{name!r} is not a register of {self.isa}")

    def view(self, name: str) -> tuple[str, int]:
        """Resolve a register name to a full register and the number of its low bits that are meant."""
        found = self.find(name)
        if found.low or found.register == FLAG_WORD:
            raise ValueError(f"{name!r} is not at the start of a register of {self.isa}")
        return found.register, found.width

    def flags_among(self, word: int) -> set[str]:
        """The names of the flags that are set in the processor's own word."""
        return {name for name, bit in self.flags.items() if word >> bit & 1}

    def _pieces(self, carrying: bool) -> dict[str, Place]:
        """The registers to preserve, cut where a result begins or ends: the pieces that carry one, or all the others."""
        found = {}
        for name in self.callee_saved:
            register, width = self.view(name)
            taken = self.results_in.get(register, 0)
            for low, size in _stretches([n for n in range(width) if bool(taken >> n & 1) is carrying]):
                bits = f"bits {low} to {low + size - 1}" if size > 1 else f"bit {low}"
                found[name if size == width else f"{bits} of {name}"] = Place(register, low, size)
        return found

    @property
    def preserved(self) -> dict[str, Place]:
        """Everything that the function has to preserve, by a name for people."""
        return self._pieces(carrying=False)

    @property
    def exceptions(self) -> list[str]:
        """Everything that the function may change, although the convention asks for the opposite."""
        return [*self.waived, *self._pieces(carrying=True)]

    def changed(self, clobbers: Collection[str], flags_in: Collection[str], flags_out: Collection[str], results: Iterable[Place] = ()) -> Abi:
        """The same convention for a function that may overwrite some more registers, that passes flags, and that leaves results in these places."""
        kept = tuple(name for name in self.callee_saved if name not in clobbers)
        carrying: dict[str, int] = {}
        for place in results:
            if any(self.view(name)[0] == place.register for name in kept):
                carrying[place.register] = carrying.get(place.register, 0) | place.bits
        if not (clobbers or flags_in or flags_out or carrying):
            return self
        return replace(
            self,
            callee_saved=kept,
            flags_in=frozenset(flags_in),
            flags_out=frozenset(flags_out),
            restores_stack=self.restores_stack and self.stack_pointer not in clobbers,
            waived=tuple(clobbers),
            results_in=carrying,
        )


def _stretches(numbers: Sequence[int]) -> list[tuple[int, int]]:
    """Ascending numbers as stretches without a gap: the first one, and how many."""
    starts = [n for n in numbers if n - 1 not in numbers]
    ends = [n for n in numbers if n + 1 not in numbers]
    return [(first, last - first + 1) for first, last in zip(starts, ends, strict=True)]


_X86 = (
    *(f"r{r}" for r in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp")),
    *(f"r{n}" for n in range(8, 16)),
    *FLAGS,
    "d",
    "sseround",
    *(f"ymm{n}" for n in range(16)),
    "fs",
    "gs",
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
    # For fs and gs this is where the segment starts. Linux lets a program choose any address of its own.
    shared={"sseround": 4, "fs": (1 << 47) - 4096, "gs": (1 << 47) - 4096},
    ignored=tuple(f"zmm{n}hy" for n in range(16)),
    parts=_views("x86_64", _X86),
    flags={"cf": 0, "pf": 2, "af": 4, "zf": 6, "sf": 7, "of": 11},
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
    flags={"nf": 31, "zf": 30, "cf": 29, "vf": 28},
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
    parts={"nw": Place("n", 0, 32), "rw": Place("r", 0, 32), "iw": Place("i", 0, 32)},
)

ABIS = {(abi.isa, abi.name): abi for abi in (SYSV, AAPCS64, TOY)}


def whole(isa: str, name: str) -> str:
    """The register that another name stands for a part of."""
    return next(abi for abi in ABIS.values() if abi.isa == isa).find(name).register


def find(isa: str, name: str) -> Abi:
    try:
        return ABIS[isa, name]
    except KeyError:
        known = ", ".join(f"{i}/{n}" for i, n in ABIS if i != "toy")
        raise ValueError(f"no support for ABI {name!r} on {isa!r} (have {known})") from None
