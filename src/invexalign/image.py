"""What a program file holds: segments, symbols, relocations and machine code.

pyelftools reads the file and Capstone decodes the instructions. Everything in this
project that needs bytes of a program takes them from here, so there is one answer to
the questions where a function lies, what is mapped there and what may be written.

Addresses are the ones the file was linked for. Whoever loads it elsewhere adds the
same distance to all of them.
"""

from __future__ import annotations

import functools
import hashlib
import io
import itertools
from collections.abc import Iterator
from dataclasses import dataclass

import capstone
from capstone import x86 as cs_x86
from elftools.common.exceptions import ELFError
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection
from elftools.elf.sections import SymbolTableSection

ISAS = {"EM_X86_64": "x86_64", "EM_AARCH64": "aarch64"}


class ImageError(ValueError):
    """The file is not one that we can read, or does not hold what was asked for."""


@dataclass(frozen=True)
class Segment:
    """A part of the file that is mapped into memory."""

    address: int
    #: Bytes in memory. Those beyond ``contents`` are zero when the program starts.
    size: int
    contents: bytes
    offset: int
    #: Some of ``r``, ``w`` and ``x``.
    permissions: str

    @property
    def end(self) -> int:
        return self.address + self.size


@dataclass(frozen=True)
class Symbol:
    name: str
    #: ``function`` or ``object``.
    kind: str
    address: int
    size: int


@dataclass(frozen=True)
class Relocation:
    """A place that the loader fills in."""

    address: int
    kind: int
    symbol: str
    addend: int


@dataclass(frozen=True)
class Image:
    sha256: str
    isa: str
    #: ``ET_EXEC`` lies where it was linked for, ``ET_DYN`` can be loaded anywhere.
    kind: str
    entry: int
    segments: tuple[Segment, ...]
    symbols: tuple[Symbol, ...]
    relocations: tuple[Relocation, ...]

    def symbol(self, name: str, kind: str = "function") -> Symbol:
        """The one function or variable with this name."""
        found = {(s.address, s.size): s for s in self.symbols if s.name == name and s.kind == kind}
        if len(found) != 1:
            raise ImageError(f"{len(found) or 'no'} {kind}s are called {name!r}")
        return next(iter(found.values()))

    def segment(self, address: int, size: int = 1) -> Segment:
        """The segment that holds ``size`` bytes from ``address`` on."""
        for segment in self.segments:
            if segment.address <= address and address + size <= segment.end:
                return segment
        raise ImageError(f"no segment holds {size} bytes at {address:#x}")

    def read(self, address: int, size: int) -> bytes:
        """What lies there when the program starts."""
        segment = self.segment(address, size)
        first = address - segment.address
        return segment.contents[first : first + size].ljust(size, b"\0")

    def code(self, function: Symbol) -> bytes:
        """The machine code of a function, exactly as long as its symbol says."""
        segment = self.segment(function.address, function.size)
        if "x" not in segment.permissions:
            raise ImageError(f"{function.name} does not lie in executable memory")
        first = function.address - segment.address
        if first + function.size > len(segment.contents):
            raise ImageError(f"{function.name} is longer than the file")
        return segment.contents[first : first + function.size]


def load(data: bytes) -> Image:
    """Read a 64-bit little-endian ELF file."""
    try:
        return _load(data)
    except (ELFError, KeyError, ValueError, UnicodeDecodeError) as problem:
        raise ImageError(f"not a program file that we can read: {problem}") from problem


def _load(data: bytes) -> Image:
    file = ELFFile(io.BytesIO(data))
    if file.elfclass != 64 or not file.little_endian:
        raise ImageError("only 64-bit little-endian files are supported")
    segments = []
    for part in file.iter_segments("PT_LOAD"):
        flags = part["p_flags"]
        permissions = "".join(letter for letter, bit in (("r", 4), ("w", 2), ("x", 1)) if flags & bit)
        contents = part.data()
        if len(contents) != part["p_filesz"]:
            raise ImageError("a segment is longer than the file")
        segments.append(Segment(part["p_vaddr"], part["p_memsz"], contents, part["p_offset"], permissions))
    segments.sort(key=lambda s: s.address)
    for one, following in itertools.pairwise(segments):
        if one.end > following.address:
            raise ImageError(f"two segments overlap at {following.address:#x}")
    symbols, relocations = [], []
    for section in file.iter_sections():
        if isinstance(section, SymbolTableSection):
            for entry in section.iter_symbols():
                kind = {"STT_FUNC": "function", "STT_OBJECT": "object"}.get(entry["st_info"]["type"])
                if kind and entry["st_shndx"] != "SHN_UNDEF" and entry["st_size"]:
                    symbols.append(Symbol(entry.name, kind, entry["st_value"], entry["st_size"]))
        elif isinstance(section, RelocationSection):
            names = file.get_section(section["sh_link"])
            for entry in section.iter_relocations():
                name = names.get_symbol(entry["r_info_sym"]).name if entry["r_info_sym"] else ""
                addend = entry["r_addend"] if section.is_RELA() else 0
                relocations.append(Relocation(entry["r_offset"], entry["r_info_type"], name, addend))
    return Image(
        sha256=hashlib.sha256(data).hexdigest(),
        isa=ISAS[file["e_machine"]],
        kind=file["e_type"],
        entry=file["e_entry"],
        segments=tuple(segments),
        symbols=tuple(sorted(set(symbols), key=lambda s: (s.address, s.size, s.name))),
        relocations=tuple(relocations),
    )


# ------------------------------------------------------------------- decoding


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
    address_only = found.id in (cs_x86.X86_INS_LEA, cs_x86.X86_INS_NOP)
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
