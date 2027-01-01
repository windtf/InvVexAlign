"""x86-64 machine code as typed instructions, decoded by Capstone.

This is for comparing code with a listing and for showing it to people. The lifter has
its own way through Capstone, by way of angr.
"""

from __future__ import annotations

import functools
from collections.abc import Iterator
from dataclasses import dataclass

import capstone
from capstone import x86 as cs_x86

from .image import Image, ImageError


@dataclass(frozen=True)
class Register:
    name: str
    #: In bytes, like every other size here.
    size: int

    def __str__(self) -> str:
        return f"%{self.name}"


@dataclass(frozen=True)
class Constant:
    """A constant in an instruction, as the value that the operation uses, sign extension included."""

    value: int
    size: int

    def __str__(self) -> str:
        return f"${self.value:#x} ({8 * self.size} bits)"


@dataclass(frozen=True)
class Memory:
    """``offset + base + index * scale``, and how many bytes are accessed there. ``lea`` accesses none."""

    offset: int
    base: str | None
    index: str | None
    scale: int
    size: int
    segment: str | None = None
    #: The encoding gives the distance from the next instruction. ``offset`` is the address that comes out.
    relative: bool = False

    def __str__(self) -> str:
        registers = ",".join([f"%{self.base}" if self.base else "", *([f"%{self.index}", str(self.scale)] if self.index else [])])
        access = f"{self.size} bytes at " if self.size else ""
        return f"{access}{f'%{self.segment}:' if self.segment else ''}{self.offset:#x}{f'({registers})' if registers else ''}"


@dataclass(frozen=True)
class Target:
    """Where a branch or call goes."""

    address: int

    def __str__(self) -> str:
        return f"{self.address:#x}"


Operand = Register | Constant | Memory | Target


@dataclass(frozen=True)
class Instruction:
    address: int
    encoding: bytes
    #: In AT&T notation, with the suffix that tells the width.
    name: str
    operands: tuple[Operand, ...]
    #: As a disassembler prints it. Only for people.
    text: str
    #: Legacy prefixes in the encoding: lock or repeat, segment, operand size, address size.
    prefixes: tuple[int, int, int, int]
    padding: bool

    @property
    def end(self) -> int:
        return self.address + len(self.encoding)

    def __str__(self) -> str:
        return f"{self.name} {', '.join(map(str, self.operands))}".strip()


@functools.cache
def _x86() -> capstone.Cs:
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    decoder.detail = True
    decoder.syntax = capstone.CS_OPT_SYNTAX_ATT
    return decoder


def decode(code: bytes, address: int) -> Iterator[Instruction]:
    """Every instruction in a piece of x86-64 code. All bytes must belong to one."""
    at = 0
    while at < len(code):
        found = next(_x86().disasm(code[at : at + 15], address + at, 1), None)
        if found is None:
            raise ImageError(f"{address + at:#x}: no instruction starts with {code[at : at + 15].hex(' ')}")
        yield Instruction(
            address=address + at,
            encoding=bytes(found.bytes),
            name=found.mnemonic,
            operands=tuple(_operand(found, o) for o in found.operands),
            text=f"{found.mnemonic} {found.op_str}".strip(),
            prefixes=tuple(found.prefix),
            padding=found.id == cs_x86.X86_INS_NOP,
        )
        at += found.size


def _operand(found: capstone.CsInsn, operand: cs_x86.X86Op) -> Operand:
    def name(register: int) -> str | None:
        return found.reg_name(register) if register else None

    if operand.type == cs_x86.X86_OP_REG:
        return Register(found.reg_name(operand.reg), operand.size)
    if operand.type == cs_x86.X86_OP_IMM:
        if found.group(capstone.CS_GRP_JUMP) or found.group(capstone.CS_GRP_CALL):
            return Target(operand.imm & (1 << 64) - 1)
        return Constant(operand.imm & (1 << 8 * operand.size) - 1, operand.size)
    place = operand.mem
    relative = name(place.base) == "rip"
    start = found.address + found.size if relative else 0
    address_only = found.id in (cs_x86.X86_INS_LEA, cs_x86.X86_INS_NOP)  # docs/exceptions.md, X26
    return Memory(
        offset=(start + place.disp) & (1 << 64) - 1,
        base=None if relative else name(place.base),
        index=name(place.index),
        scale=place.scale if place.index else 1,
        size=0 if address_only else operand.size,
        segment=name(place.segment),
        relative=relative,
    )


def disassembly(image: Image) -> str:
    """All functions of an x86-64 image, for people to read. It comes from the bytes and proves nothing by itself."""
    parts = []
    for function in image.symbols:
        if function.kind == "function":
            rows = [f"{i.address:x}:  {i.encoding.hex(' '):<45}  {i.text}" for i in decode(image.code(function), function.address)]
            parts.append("\n".join([f"{function.address:x} <{function.name}>, {function.size} bytes", *rows]) + "\n")
    return "\n".join(parts)
