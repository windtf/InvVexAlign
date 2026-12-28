"""Running machine code on this machine's own processor.

The state that a run starts from becomes a small static executable. It has one
segment for every stretch of memory, and a little code of our own that loads the
registers, jumps to the function, and writes registers and memory to a pipe once
the function comes back. So the code under test runs at any address it needs,
apart from this process, and a fault is just the way in which it ends.

This executes the code for real. Only use it on binaries you trust.
"""

from __future__ import annotations

import os
import pathlib
import platform
import struct
import subprocess
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

PAGE = 4096
READ, WRITE, EXECUTE = 4, 2, 1

#: In the order in which instructions number them.
GENERAL = ("rax", "rcx", "rdx", "rbx", "rsp", "rbp", "rsi", "rdi", *(f"r{n}" for n in range(8, 16)))
VECTORS = tuple(f"ymm{n}" for n in range(16))
_STACK = GENERAL.index("rsp")


class Unavailable(Exception):
    """This machine cannot run this code, or not at these addresses."""


@dataclass(frozen=True)
class Area:
    """A stretch of memory with its contents."""

    address: int
    data: bytes
    access: int = READ | WRITE


@dataclass(frozen=True)
class Finished:
    """The machine when the function has come back, or the signal that ended it."""

    registers: Mapping[str, int] = field(default_factory=dict)
    flags: int = 0
    #: What every writable area holds, by address.
    memory: Mapping[int, bytes] = field(default_factory=dict)
    #: Whether the other bytes on the pages of the writable areas are as they were.
    neighbours_intact: bool = True
    signal: int = 0


def available() -> bool:
    return platform.system() == "Linux" and platform.machine() == "x86_64" and "avx" in _features()


def _features() -> set[str]:
    try:
        lines = pathlib.Path("/proc/cpuinfo").read_text().splitlines()
    except OSError:
        return set()
    return next((set(line.split()) for line in lines if line.startswith("flags")), set())


def call(areas: Sequence[Area], registers: Mapping[str, int], start: int, stop: int, *, flags: int = 0, mxcsr: int = 0x1F80, seconds: float = 20) -> Finished:
    """Jump to ``start`` with these registers, and stop when control reaches ``stop``."""
    if not available():
        raise Unavailable(f"this is not an x86-64 Linux machine with AVX but {platform.system()} on {platform.machine()}")
    pages = _Pages(areas)
    ours, watched = pages.free(3 * PAGE), pages.writable()
    code = _code(ours, ours + 2 * PAGE, start, watched)
    values = [registers[name] for name in GENERAL], [registers.get(name, 0) for name in VECTORS]
    pages.place(ours, code.ljust(2 * PAGE, b"\xcc"), READ | EXECUTE)
    pages.place(ours + 2 * PAGE, _state(ours + 2 * PAGE, *values, flags | 2, mxcsr), READ | WRITE)
    pages.place(stop, b"\xff\x25\0\0\0\0" + struct.pack("<Q", ours + PAGE), READ | EXECUTE)
    output = _execute(pages.executable(ours), seconds)
    if isinstance(output, int):
        return Finished(signal=output)
    return _read(output, areas, pages, watched)


# --------------------------------------------------------------------- memory


class _Pages:
    """The memory of the new process, page by page."""

    def __init__(self, areas: Iterable[Area]):
        self.contents: dict[int, bytearray] = {}
        self.access: dict[int, int] = {}
        for area in areas:
            self.place(area.address, area.data, area.access)

    def place(self, address: int, data: bytes, access: int) -> None:
        if not 0 < address <= address + len(data) <= 1 << 47:
            raise Unavailable(f"no process can use the address {address:#x}")
        for page in range(address // PAGE, (address + len(data) - 1) // PAGE + 1) if data else ():
            self.contents.setdefault(page, bytearray(noise(page)))
            self.access[page] = self.access.get(page, 0) | access
            first = max(address, page * PAGE)
            piece = data[first - address : (page + 1) * PAGE - address]
            self.contents[page][first % PAGE : first % PAGE + len(piece)] = piece

    def free(self, size: int) -> int:
        """Somewhere with room for our own code."""
        address = 1 << 32
        while any(page in self.contents for page in range(address // PAGE, (address + size) // PAGE)):
            address += size
        return address

    def runs(self) -> list[tuple[int, int, int]]:
        """Neighbouring pages with the same access: first page, one past the last, access."""
        found: list[tuple[int, int, int]] = []
        for page in sorted(self.contents):
            if found and found[-1][1] == page and found[-1][2] == self.access[page]:
                found[-1] = found[-1][0], page + 1, found[-1][2]
            else:
                found.append((page, page + 1, self.access[page]))
        return found

    def writable(self) -> list[tuple[int, int]]:
        """Address and size of everything that the function may write to."""
        return [(first * PAGE, (end - first) * PAGE) for first, end, access in self.runs() if access & WRITE]

    def executable(self, entry: int) -> bytes:
        """An ELF file that a new process starts from."""
        runs = self.runs()
        count = len(runs) + 1
        offset = -(-(64 + 56 * count) // PAGE) * PAGE
        header = b"\x7fELF\x02\x01\x01".ljust(16, b"\0") + struct.pack("<HHIQQQIHHHHHH", 2, 62, 1, entry, 64, 0, 0, 64, 56, count, 0, 0, 0)
        header += struct.pack("<IIQQQQQQ", 0x6474E551, READ | WRITE, 0, 0, 0, 0, 0, 16)  # an ordinary stack, which nothing uses
        body = bytearray()
        for first, end, access in runs:
            size = (end - first) * PAGE
            header += struct.pack("<IIQQQQQQ", 1, access, offset + len(body), first * PAGE, first * PAGE, size, size, PAGE)
            for page in range(first, end):
                body += self.contents[page]
        return header.ljust(offset, b"\0") + body


def noise(page: int) -> bytes:
    """What fills a page around the areas on it."""
    return bytes((7 * i + 3 * page + 1) & 0xFF for i in range(PAGE))


# ----------------------------------------------------------------------- code

#: Where each part of the state is, from the start of our data page. The values to
#: load come first, and the ones that were found have the same layout.
_GENERAL, _VECTORS, _FLAGS, _MXCSR, _SIZE = 0, 128, 640, 648, 656
_FOUND = 1024
#: A small stack of our own grows down from the middle of the page, and the last word points to it.
_SCRATCH, _POINTER = 3072, PAGE - 8


def _state(address: int, general: Sequence[int], vectors: Sequence[int], flags: int, mxcsr: int) -> bytes:
    words = b"".join(value.to_bytes(8, "little") for value in general) + b"".join(value.to_bytes(32, "little") for value in vectors)
    return (words + struct.pack("<QQ", flags, mxcsr)).ljust(_POINTER, b"\0") + struct.pack("<Q", address + _SCRATCH)


class _Assembler:
    """Just enough of x86-64 to load and save every register."""

    def __init__(self, base: int):
        self.base = base
        self.out = bytearray()

    def at(self, opcode: bytes, register: int, place: int) -> None:
        """An instruction with one register, or part of an opcode, and one memory operand at a fixed place."""
        self.out += opcode + bytes([(register & 7) << 3 | 5])
        self.out += struct.pack("<i", place - (self.base + len(self.out) + 4))

    def general(self, opcode: int, register: int, place: int) -> None:
        self.at(bytes([0x48 | (register >> 3) << 2, opcode]), register, place)

    def vector(self, opcode: int, register: int, place: int) -> None:
        self.at(bytes([0xC5, 0x7E if register >= 8 else 0xFE, opcode]), register, place)


def _code(ours: int, data: int, start: int, writable: Sequence[tuple[int, int]]) -> bytes:
    """Two pages: how a run begins, and what happens when it comes back."""
    begin = _Assembler(ours)
    target = ours + PAGE - 8
    begin.at(b"\x0f\xae", 2, data + _MXCSR)  # ldmxcsr
    for n in range(16):
        begin.vector(0x6F, n, data + _VECTORS + 32 * n)  # vmovdqu ymm, [...]
    begin.general(0x8B, _STACK, data + _POINTER)  # mov rsp, [...]
    begin.at(b"\xff", 6, data + _FLAGS)  # push [...]
    begin.out += b"\x9d"  # popfq
    for n in range(16):
        begin.general(0x8B, n, data + _GENERAL + 8 * n)
    begin.at(b"\xff", 4, target)  # jmp [...]

    end = _Assembler(ours + PAGE)
    for n in range(16):
        end.general(0x89, n, data + _FOUND + _GENERAL + 8 * n)
    end.general(0x8B, _STACK, data + _POINTER)
    end.out += b"\x9c"  # pushfq
    end.at(b"\x8f", 0, data + _FOUND + _FLAGS)  # pop [...]
    for n in range(16):
        end.vector(0x7F, n, data + _FOUND + _VECTORS + 32 * n)
    for address, size in ((data + _FOUND, _SIZE), *writable):
        # write(1, address, size)
        end.out += b"\xb8\x01\0\0\0\xbf\x01\0\0\0\x48\xbe" + struct.pack("<Q", address) + b"\xba" + struct.pack("<I", size) + b"\x0f\x05"
    end.out += b"\xb8\xe7\0\0\0\x31\xff\x0f\x05"  # exit_group(0)
    if len(end.out) > PAGE:
        raise Unavailable("there are too many separate areas of memory")
    return bytes(begin.out).ljust(PAGE - 8, b"\xcc") + struct.pack("<Q", start) + bytes(end.out)


# -------------------------------------------------------------------- running


def _execute(image: bytes, seconds: float) -> bytes | int:
    """What the new process writes, or the signal that stopped it."""
    with tempfile.TemporaryDirectory(prefix="invexalign-") as folder:
        path = pathlib.Path(folder) / "run"
        path.write_bytes(image)
        path.chmod(0o700)
        try:
            done = subprocess.run([os.fspath(path)], stdin=subprocess.DEVNULL, capture_output=True, timeout=seconds)
        except subprocess.TimeoutExpired:
            return -1
        except OSError as problem:
            raise Unavailable(f"the system does not start this process: {problem.strerror}") from problem
    if done.returncode > 0:
        raise Unavailable(f"the new process ended with status {done.returncode}")
    return done.stdout if done.returncode == 0 else -done.returncode


def _read(output: bytes, areas: Sequence[Area], pages: _Pages, watched: Sequence[tuple[int, int]]) -> Finished:
    general = struct.unpack_from("<16Q", output, _GENERAL)
    vectors = [int.from_bytes(output[_VECTORS + 32 * n : _VECTORS + 32 * n + 32], "little") for n in range(16)]
    (flags,) = struct.unpack_from("<Q", output, _FLAGS)
    after: dict[int, bytearray] = {}
    at = _SIZE
    for address, size in watched:
        for page in range(address // PAGE, (address + size) // PAGE):
            after[page] = bytearray(output[at : at + PAGE])
            at += PAGE
    memory = {}
    for area in areas:
        if area.access & WRITE:
            whole = range(area.address, area.address + len(area.data))
            memory[area.address] = bytes(after[a // PAGE][a % PAGE] for a in whole)
    for area in areas:
        for a in range(area.address, area.address + len(area.data)) if area.access & WRITE else ():
            after[a // PAGE][a % PAGE] = pages.contents[a // PAGE][a % PAGE]
    intact = all(after[page] == pages.contents[page] for page in after)
    return Finished(dict(zip((*GENERAL, *VECTORS), (*general, *vectors), strict=True)), flags, memory, intact)
