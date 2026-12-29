"""Running machine code on a real processor, or under QEMU.

The state that a run starts from becomes a small static executable, with every stretch
of memory that the function may use, and a little code of our own. That code maps the
memory where it belongs, loads the registers, jumps to the function, and writes registers
and memory to a pipe once the function comes back. So the code under test runs at any
address it needs, apart from this process, and a fault is just the way in which it ends.

The same executable also runs under ``qemu-x86_64`` or ``qemu-aarch64``, which is how
a machine can run code for the other instruction set. An address that the emulator needs
for itself is no longer free there, and then there is no run.

This executes the code for real. Only use it on binaries you trust.
"""

from __future__ import annotations

import functools
import os
import pathlib
import platform
import shutil
import signal
import struct
import subprocess
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import BinaryIO

PAGE = 4096
READ, WRITE, EXECUTE = 4, 2, 1


class Unavailable(Exception):
    """This machine cannot run this code, or not at these addresses."""


class Garbled(Unavailable):
    """The process did start. But it ended in a way, or sent something, that our own code never would."""


class Contradiction(Exception):
    """Two observations of the same run do not agree. One of them is wrong, and nobody knows which.

    This is something that was seen, and not a lack of sight. So whoever gets it may not go on with either of the two.
    """

    def __init__(self, stage: str, first: object, second: object, difference: str):
        super().__init__(f"{difference} ({stage})")
        #: Which two observations these are.
        self.stage = stage
        self.first, self.second, self.difference = first, second, difference


@dataclass(frozen=True)
class Area:
    """A stretch of memory with its contents. Where two overlap, the later one counts."""

    address: int
    data: bytes
    access: int = READ | WRITE


@dataclass(frozen=True)
class Finished:
    """The machine when the function has come back, or the signal that ended it."""

    registers: Mapping[str, int] = field(default_factory=dict)
    flags: int = 0
    #: Every byte on a writable page that is not what it was, by address.
    changed: Mapping[int, int] = field(default_factory=dict)
    signal: int = 0

    def differs(self, other: Finished) -> str:
        """The first thing in which another run of the same code from the same state ended differently, or nothing."""
        if self.signal != other.signal:
            return f"it {_ended(self.signal)} the first time, and it {_ended(other.signal)} the second time"
        for name in (name for name in self.registers if self.registers[name] != other.registers.get(name)):
            return f"{name} was {self.registers[name]:#x} the first time and {other.registers.get(name, 0):#x} the second time"
        if self.flags != other.flags:
            return f"the flags were {self.flags:#x} the first time and {other.flags:#x} the second time"
        for address in sorted(self.changed.keys() | other.changed.keys()):
            a, b = (f"{run.changed[address]:#04x}" if address in run.changed else "as before" for run in (self, other))
            if a != b:
                return f"the byte at {address:#x} was {a} the first time and {b} the second time"
        return "" if self == other else "the two runs left different registers behind"


def _ended(number: int) -> str:
    if number < 0:
        return "did not come back in time"
    return f"was ended by signal {number}" if number else "returned"


def runner(isa: str) -> tuple[str, ...]:
    """The command that starts a program for an ISA: nothing if this processor can, or else QEMU."""
    if platform.system() != "Linux":
        raise Unavailable(f"this is not Linux but {platform.system()}")
    if platform.machine() == isa:
        if isa == "x86_64" and "avx" not in features():
            raise Unavailable("this processor does not have AVX")
        return ()
    name = f"qemu-{isa}"
    found = os.environ.get(name.replace("-", "_").upper()) or shutil.which(name) or shutil.which(f"{name}-static")
    if not found:
        raise Unavailable(f"this machine does not run {isa} code, and {name} is not installed")
    # QEMU looks for room around the program, and may find the wrong place if addresses are random.
    return "setarch", platform.machine(), "-R", found


def describe(isa: str) -> str:
    """What runs code for an ISA here, with its version."""
    command = runner(isa)
    if not command:
        return f"{platform.machine()} processor, Linux {platform.release()}"
    try:
        said = subprocess.run([command[-1], "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired) as problem:
        raise Unavailable(f"{command[-1]} does not run: {problem}") from problem
    return said.partition("\n")[0].strip()


def features() -> set[str]:
    """What this processor can do, in the kernel's words."""
    try:
        lines = pathlib.Path("/proc/cpuinfo").read_text().splitlines()
    except OSError:
        return set()
    return next((set(line.split()) for line in lines if line.startswith("flags")), set())


def call(
    isa: str,
    areas: Sequence[Area],
    registers: Mapping[str, int],
    start: int,
    stop: int,
    *,
    flags: int = 0,
    control: int | None = None,
    seconds: float = 20,
    tracer: Tracer | None = None,
) -> Finished:
    """Jump to ``start`` with these registers, and stop when control reaches ``stop``.

    ``flags`` are the condition flags as RFLAGS or NZCV has them, and ``control`` is the value
    of MXCSR or FPCR. On AArch64, x17 always holds ``start``: something has to. A ``tracer``
    gets the process while it waits just before that jump, and has to let it go in the end.
    """
    command, stub = runner(isa), _STUBS[isa]
    pages = _Pages(areas)
    ours, watched = pages.free(3 * PAGE, stop), pages.writable()
    data = ours + 2 * PAGE
    pages.place(stop, stub.bridge(stop, ours + PAGE), READ | EXECUTE)
    code = stub.code(ours, data, start, pages.runs(), watched, tracer is not None)
    state = stub.state(data, registers, flags, stub.control if control is None else control)
    output = _execute(command, _executable(ours, stub.machine, [(ours, code, READ | EXECUTE), (data, state, READ | WRITE)], pages), seconds, tracer)
    if isinstance(output, int):
        return Finished(signal=output)
    return stub.read(output, pages, watched)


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

    def free(self, size: int, near: int) -> int:
        """Somewhere with room for our own code, close enough for a short jump from an address."""
        for step in range(1, 1 << 12):
            for address in (near // PAGE * PAGE + step * size, near // PAGE * PAGE - step * size):
                if address > 1 << 16 and not any(page in self.contents for page in range(address // PAGE - 1, (address + size) // PAGE + 1)):
                    return address
        raise Unavailable(f"there is no free memory near {near:#x}")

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

    def image(self) -> bytes:
        """All pages in a row, as :meth:`runs` lists them."""
        return b"".join(bytes(self.contents[page]) for page in sorted(self.contents))


#: Where the memory of a run starts in its file, behind the headers and our own three pages.
_CONTENTS = 4 * PAGE


def _executable(entry: int, machine: int, ours: Sequence[tuple[int, bytes, int]], pages: _Pages) -> bytes:
    """An ELF file that a new process starts from. Only our own pages are segments: our code maps the others."""
    header = b"\x7fELF\x02\x01\x01".ljust(16, b"\0") + struct.pack("<HHIQQQIHHHHHH", 2, machine, 1, entry, 64, 0, 0, 64, 56, len(ours) + 1, 0, 0, 0)
    header += struct.pack("<IIQQQQQQ", 0x6474E551, READ | WRITE, 0, 0, 0, 0, 0, 16)  # an ordinary stack, which nothing uses
    body = b""
    for address, data, access in ours:
        data = data.ljust(-(-len(data) // PAGE) * PAGE, b"\0")
        header += struct.pack("<IIQQQQQQ", 1, access, PAGE + len(body), address, address, len(data), len(data), PAGE)
        body += data
    return (header.ljust(PAGE, b"\0") + body).ljust(_CONTENTS, b"\0") + pages.image()


def noise(page: int) -> bytes:
    """What fills a page around the areas on it."""
    return _noise(3 * page + 1 & 0xFF)


@functools.cache
def _noise(first: int) -> bytes:
    return bytes((7 * i + first) & 0xFF for i in range(PAGE))


# ------------------------------------------------------------ our own code

#: The state to start from is at the start of our data page, and the one that was found has the same form.
_FOUND = 1024
#: The exit statuses that say that some address is not free, and that the kernel lets nobody trace this process.
_NO_ROOM, _NO_TRACE = 77, 78
#: How many processes get a try. Linux gives each one a stack and a vDSO at random places, and rarely at one that the run needs.
_STARTS = 5


class _Stub:
    """The code that surrounds a run. There is one for each ISA."""

    #: The number of the ISA in an ELF file.
    machine: int
    #: In the order in which the state has them.
    general: tuple[str, ...]
    vectors: tuple[str, ...]
    vector_size: int
    #: What the control register holds when a program starts.
    control: int

    @property
    def at_vectors(self) -> int:
        return 8 * len(self.general)

    @property
    def at_flags(self) -> int:
        return self.at_vectors + self.vector_size * len(self.vectors)

    @property
    def at_control(self) -> int:
        return self.at_flags + 8

    @property
    def size(self) -> int:
        return self.at_control + 8

    def state(self, address: int, registers: Mapping[str, int], flags: int, control: int) -> bytes:
        words = [registers[name].to_bytes(8, "little") for name in self.general]
        words += [registers.get(name, 0).to_bytes(self.vector_size, "little") for name in self.vectors]
        return b"".join(words) + struct.pack("<QQ", flags, control)

    def read(self, output: bytes, pages: _Pages, watched: Sequence[tuple[int, int]]) -> Finished:
        """The state that the code has written to the pipe."""
        if len(output) != self.size + sum(size for _, size in watched):
            raise Garbled(f"the new process wrote only {len(output)} bytes")
        registers = {name: int.from_bytes(output[8 * n : 8 * n + 8], "little") for n, name in enumerate(self.general)}
        for n, name in enumerate(self.vectors):
            first = self.at_vectors + self.vector_size * n
            registers[name] = int.from_bytes(output[first : first + self.vector_size], "little")
        flags = int.from_bytes(output[self.at_flags : self.at_flags + 8], "little")
        changed = {}
        at = self.size
        for address, size in watched:
            for page in range(address // PAGE, (address + size) // PAGE):
                after, before = output[at : at + PAGE], pages.contents[page]
                if after != before:
                    changed |= {page * PAGE + i: b for i, (a, b) in enumerate(zip(before, after, strict=True)) if a != b}
                at += PAGE
        return Finished(registers, flags, changed)

    def code(self, ours: int, data: int, start: int, runs: Sequence[tuple[int, int, int]], writable: Sequence[tuple[int, int]], traced: bool) -> bytes:
        """Two pages: how a run begins, and what happens when it comes back."""
        maps, offset = b"", _CONTENTS
        for first, last, access in runs:
            size = (last - first) * PAGE
            # The numbers for reading and for execution are the other way round here than in an ELF file.
            maps += self.map(first * PAGE, size, access & WRITE | access >> 2 | (access & EXECUTE) << 2, offset)
            offset += size
        maps += self.wait() if traced else b""
        begin, end = self.begin(ours, data, start, maps), self.end(ours + PAGE, data, [(data + _FOUND, self.size), *writable])
        if max(len(begin), len(end)) > PAGE:
            raise Unavailable("there are too many separate areas of memory")
        return begin.ljust(PAGE, b"\0") + end

    def map(self, address: int, size: int, access: int, offset: int) -> bytes:
        """``mmap`` a piece of the file on standard input, and leave with status ``_NO_ROOM`` if it ends up elsewhere."""
        raise NotImplementedError

    def wait(self) -> bytes:
        """Ask the parent process to trace this one, and stop."""
        raise Unavailable("there is no tracer for this instruction set")

    def begin(self, here: int, data: int, start: int, maps: bytes) -> bytes:
        raise NotImplementedError

    def end(self, here: int, data: int, writable: Sequence[tuple[int, int]]) -> bytes:
        raise NotImplementedError

    def bridge(self, stop: int, end: int) -> bytes:
        """What lies at the return address."""
        raise NotImplementedError


class _X86(_Stub):
    machine = 62
    #: In the order in which instructions number them.
    general = ("rax", "rcx", "rdx", "rbx", "rsp", "rbp", "rsi", "rdi", *(f"r{n}" for n in range(8, 16)))
    vectors = tuple(f"ymm{n}" for n in range(16))
    vector_size = 32
    control = 0x1F80
    #: A small stack of our own grows down from the middle of the page, and the last word points to it.
    _scratch, _pointer = 3072, PAGE - 8

    def state(self, address: int, registers: Mapping[str, int], flags: int, control: int) -> bytes:
        found = super().state(address, registers, flags | 2, control)
        return found.ljust(self._pointer, b"\0") + struct.pack("<Q", address + self._scratch)

    def bridge(self, stop: int, end: int) -> bytes:
        return b"\xff\x25\0\0\0\0" + struct.pack("<Q", end)  # jmp [rip]

    def map(self, address: int, size: int, access: int, offset: int) -> bytes:
        call = b"\x48\xbf" + struct.pack("<Q", address) + b"\xbe" + struct.pack("<I", size) + b"\xba" + struct.pack("<I", access)
        call += b"\x41\xba\x02\0\0\0\x45\x31\xc0\x41\xb9" + struct.pack("<I", offset) + b"\xb8\x09\0\0\0\x0f\x05"  # r10d = MAP_PRIVATE, r8d = 0
        # cmp rax, rdi; je over; exit_group(_NO_ROOM)
        return call + b"\x48\x39\xf8\x74\x0c\xb8\xe7\0\0\0\xbf" + struct.pack("<I", _NO_ROOM) + b"\x0f\x05"

    def wait(self) -> bytes:
        # ptrace(PTRACE_TRACEME); test eax, eax; je over; exit_group(_NO_TRACE); over: int3
        return b"\x31\xff\xb8\x65\0\0\0\x0f\x05\x85\xc0\x74\x0c\xb8\xe7\0\0\0\xbf" + struct.pack("<I", _NO_TRACE) + b"\x0f\x05\xcc"

    def begin(self, here: int, data: int, start: int, maps: bytes) -> bytes:
        code, rsp = _X86Code(here), self.general.index("rsp")
        code.out += maps
        target = here + PAGE - 8
        code.at(b"\x0f\xae", 2, data + self.at_control)  # ldmxcsr
        for n in range(16):
            code.vector(0x6F, n, data + self.at_vectors + 32 * n)  # vmovdqu ymm, [...]
        code.general(0x8B, rsp, data + self._pointer)  # mov rsp, [...]
        code.at(b"\xff", 6, data + self.at_flags)  # push [...]
        code.out += b"\x9d"  # popfq
        for n in range(16):
            code.general(0x8B, n, data + 8 * n)
        code.at(b"\xff", 4, target)  # jmp [...]
        return bytes(code.out).ljust(PAGE - 8, b"\xcc") + struct.pack("<Q", start)

    def end(self, here: int, data: int, writable: Sequence[tuple[int, int]]) -> bytes:
        code, found = _X86Code(here), data + _FOUND
        for n in range(16):
            code.general(0x89, n, found + 8 * n)
        code.general(0x8B, self.general.index("rsp"), data + self._pointer)
        code.out += b"\x9c"  # pushfq
        code.at(b"\x8f", 0, found + self.at_flags)  # pop [...]
        code.at(b"\x0f\xae", 3, found + self.at_control)  # stmxcsr
        for n in range(16):
            code.vector(0x7F, n, found + self.at_vectors + 32 * n)
        for address, size in writable:
            # write(1, address, size)
            code.out += b"\xb8\x01\0\0\0\xbf\x01\0\0\0\x48\xbe" + struct.pack("<Q", address) + b"\xba" + struct.pack("<I", size) + b"\x0f\x05"
        code.out += b"\xb8\xe7\0\0\0\x31\xff\x0f\x05"  # exit_group(0)
        return bytes(code.out)


class _X86Code:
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


class _Arm(_Stub):
    machine = 183
    general = (*(f"x{n}" for n in range(31)), "sp")
    vectors = tuple(f"q{n}" for n in range(32))
    vector_size = 16
    control = 0

    def bridge(self, stop: int, end: int) -> bytes:
        return struct.pack("<I", 0x14000000 | (end - stop >> 2 & 0x3FFFFFF))  # b

    def map(self, address: int, size: int, access: int, offset: int) -> bytes:
        arguments = (address, size, access, 2, 0, offset)  # 2 is MAP_PRIVATE
        out = [word for n, value in enumerate(arguments) for word in _arm_constant(n, value)]
        out += [*_arm_constant(9, address), *_arm_constant(8, 222), 0xD4000001]
        leave = [*_arm_constant(0, _NO_ROOM), *_arm_constant(8, 94), 0xD4000001]  # exit_group
        out += [0xCB090009, 0xB4000009 | (len(leave) + 1) << 5, *leave]  # sub x9, x0, x9; cbz x9, over
        return struct.pack(f"<{len(out)}I", *out)

    def begin(self, here: int, data: int, start: int, maps: bytes) -> bytes:
        out = list(struct.unpack(f"<{len(maps) // 4}I", maps))

        def load(opcode: int, register: int, place: int) -> None:
            """``ldr`` from an address close by."""
            out.append(opcode | (place - (here + 4 * len(out)) >> 2 & 0x7FFFF) << 5 | register)

        load(0x58000000, 0, data + self.at_control)
        out.append(0xD51B4400)  # msr fpcr, x0
        load(0x58000000, 0, data + self.at_flags)
        out.append(0xD51B4200)  # msr nzcv, x0
        load(0x58000000, 0, data + 8 * 31)
        out.append(0x9100001F)  # mov sp, x0
        for n in range(32):
            load(0x9C000000, n, data + self.at_vectors + 16 * n)
        for n in range(31):
            load(0x58000000, n, here + PAGE - 8 if n == 17 else data + 8 * n)
        out.append(0xD61F0000 | 17 << 5)  # br x17
        return struct.pack(f"<{len(out)}I", *out).ljust(PAGE - 8, b"\0") + struct.pack("<Q", start)

    def end(self, here: int, data: int, writable: Sequence[tuple[int, int]]) -> bytes:
        distance = data + _FOUND - (here + 4)
        out = [0xD51BD040, 0x10000000 | (distance & 3) << 29 | (distance >> 2 & 0x7FFFF) << 5]  # msr tpidr_el0, x0; adr x0, ...

        def save(register: int, place: int) -> None:
            out.append(0xF9000000 | place // 8 << 10 | register)  # str x, [x0, #place]

        for n in range(1, 31):
            save(n, 8 * n)
        for read, place in ((0xD53BD041, 0), (0x910003E1, 8 * 31), (0xD53B4201, self.at_flags), (0xD53B4401, self.at_control)):
            out.append(read)  # x1 = tpidr_el0, sp, nzcv, fpcr
            save(1, place)
        out += [0x3D800000 | (self.at_vectors // 16 + n) << 10 | n for n in range(32)]  # str q, [x0, ...]
        for address, size in writable:
            # write(1, address, size)
            out += [*_arm_constant(0, 1), *_arm_constant(1, address), *_arm_constant(2, size), *_arm_constant(8, 64), 0xD4000001]
        out += [*_arm_constant(0, 0), *_arm_constant(8, 94), 0xD4000001]  # exit_group(0)
        return struct.pack(f"<{len(out)}I", *out)


def _arm_constant(register: int, value: int) -> list[int]:
    """``movz`` and as many ``movk`` as it takes."""
    parts = [(shift, value >> 16 * shift & 0xFFFF) for shift in range(4)]
    first, *more = [part for part in parts if part[1]] or parts[:1]
    return [0xD2800000 | first[0] << 21 | first[1] << 5 | register, *(0xF2800000 | shift << 21 | part << 5 | register for shift, part in more)]


_STUBS: Mapping[str, _Stub] = {"x86_64": _X86(), "aarch64": _Arm()}


# -------------------------------------------------------------------- running


#: Follows a process that has asked for it, and detaches from it.
Tracer = Callable[["subprocess.Popen[bytes]"], None]


def _execute(command: Sequence[str], image: bytes, seconds: float, tracer: Tracer | None) -> bytes | int:
    """What the new process writes, or the signal that stopped it."""
    with tempfile.TemporaryDirectory(prefix="invexalign-") as folder:
        path = pathlib.Path(folder) / "run"
        path.write_bytes(image)
        path.chmod(0o700)
        try:
            for _ in range(1 if command else _STARTS):  # QEMU would find the same addresses taken
                with path.open("rb") as contents:
                    if tracer:
                        done = _follow([*command, os.fspath(path)], contents, seconds, tracer)
                    else:
                        done = subprocess.run([*command, os.fspath(path)], stdin=contents, capture_output=True, timeout=seconds)
                if done.returncode != _NO_ROOM:
                    break
        except subprocess.TimeoutExpired:
            return -1
        except OSError as problem:
            raise Unavailable(f"the system does not start this process: {problem.strerror}") from problem
    if done.returncode == _NO_ROOM:
        raise Unavailable(f"some address that the function needs is taken{' by the emulator' if command else ''}")
    if done.returncode == _NO_TRACE and tracer:
        raise Unavailable("the kernel lets nobody trace a process here")
    if done.returncode > 128 and command:  # how `setarch` and QEMU pass on a signal
        return done.returncode - 128
    if done.returncode > 0:
        raise Garbled(f"the new process ended with status {done.returncode} {done.stderr.decode(errors='replace').strip()[:200]}".rstrip())
    return done.stdout if done.returncode == 0 else -done.returncode


def _follow(command: Sequence[str], contents: BinaryIO, seconds: float, tracer: Tracer) -> subprocess.CompletedProcess[bytes]:
    with subprocess.Popen(command, stdin=contents, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        try:
            tracer(process)
            output, errors = process.communicate(timeout=seconds)
        except BaseException:
            if process.returncode is None:
                os.kill(process.pid, signal.SIGKILL)
                while os.WIFSTOPPED(status := os.waitpid(process.pid, 0)[1]):  # it may have stopped once more before
                    pass
                process.returncode = os.waitstatus_to_exitcode(status)
            raise
    return subprocess.CompletedProcess(command, process.returncode, output, errors)
