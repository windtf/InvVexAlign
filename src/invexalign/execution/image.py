"""What a program file holds: segments, symbols, relocations and machine code.

pyelftools reads the file. Everything in this project that needs bytes of a program
takes them from here, so there is one answer to the questions where a function lies,
what is mapped there and what may be written.

Addresses are the ones the file was linked for. Whoever loads it elsewhere adds the
same distance, the load bias, to all of them.
"""

from __future__ import annotations

import hashlib
import io
import itertools
from dataclasses import dataclass

from elftools.common.exceptions import ELFError
from elftools.elf.constants import SH_FLAGS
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

    @property
    def writable(self) -> bool:
        return "w" in self.permissions


@dataclass(frozen=True)
class Symbol:
    name: str
    #: ``function`` or ``object``.
    kind: str
    address: int
    size: int


@dataclass(frozen=True)
class Relocation:
    """A place whose contents depend on where something else lies."""

    address: int
    kind: int
    symbol: str
    addend: int
    #: Whether it is left for the loader. The linker has settled the others.
    dynamic: bool = False


#: The kind of a dynamic relocation that asks for the load bias plus a constant, for each ISA.
_RELATIVE = {"x86_64": 8, "aarch64": 1027}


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

    @property
    def lowest(self) -> int:
        """The first address of the first segment, which is what a loader places."""
        return self.segments[0].address

    def mapped(self, bias: int) -> tuple[list[tuple[Segment, bytes]], list[range]]:
        """Every segment with its bytes after loading, and the addresses of what only a full loader can fill in."""
        memory = [(s, bytearray(s.contents.ljust(s.size, b"\0"))) for s in self.segments]
        unknown = []
        for relocation in self.relocations:
            if not relocation.dynamic:
                continue
            if relocation.kind != _RELATIVE[self.isa]:
                unknown.append(range(relocation.address + bias, relocation.address + bias + 8))
                continue
            for segment, contents in memory:
                if segment.address <= relocation.address and relocation.address + 8 <= segment.end:
                    first = relocation.address - segment.address
                    contents[first : first + 8] = ((relocation.addend + bias) % (1 << 64)).to_bytes(8, "little")
        return [(segment, bytes(contents)) for segment, contents in memory], unknown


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
    if not segments:
        raise ImageError("it has nothing to load")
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
                dynamic = bool(section["sh_flags"] & SH_FLAGS.SHF_ALLOC)
                relocations.append(Relocation(entry["r_offset"], entry["r_info_type"], name, addend, dynamic))
    return Image(
        sha256=hashlib.sha256(data).hexdigest(),
        isa=ISAS[file["e_machine"]],
        kind=file["e_type"],
        entry=file["e_entry"],
        segments=tuple(segments),
        symbols=tuple(sorted(set(symbols), key=lambda s: (s.address, s.size, s.name))),
        relocations=tuple(relocations),
    )
