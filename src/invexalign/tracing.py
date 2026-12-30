"""Every access to memory of a run on this processor.

A run on the processor shows what a function leaves behind. It does not show a load whose
value nobody uses, or a store that is undone later. So the run is repeated one instruction
at a time. Before each one, the kernel hands over the registers, Capstone says which
places in memory the instruction names, and the two together give the addresses. The
lifted code has no part in this.

Then the processor has its say. It can watch four bytes at a time, and report whether an
instruction touched them. For every access, these are its first and its last byte, which
have to be touched, and the bytes on both sides of it, which must not. In another run it
only reports stores, so a load that also stores does not pass for a load. One thing stays
unseen: a store that also loads what it is about to replace.

The order is that of the instructions. One that loads and stores is said to load first.

Watching a run must not change it. So each watched run is held against the one that nobody
watched, and against the first watched one. If they differ, or if the processor contradicts
the account, that is a :class:`Contradiction`. It is something that was seen, and it counts
against the whole run. Only if nobody could look is there an :class:`Untraceable`, and then
the trace is merely missing. A program for another processor never has one: QEMU does not
let anybody watch it like this.
"""

from __future__ import annotations

import ctypes
import errno
import functools
import itertools
import os
import platform
import signal
import struct
import subprocess
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .instructions import x86_places
from .native import Area, Contradiction, Finished, Garbled, Unavailable, call, runner

#: As many instructions as anybody waits for.
INSTRUCTIONS = 100_000
#: How many bytes the processor can watch at a time.
WATCHED = 4
#: Requests to ``ptrace``.
_PEEK, _POKE, _CONTINUE, _STEP, _REGISTERS, _DETACH, _OPTIONS = 3, 6, 7, 9, 12, 17, 0x4200
#: The traced process ends with this one.
_END_WITH_US = 0x100000
#: What the kernel calls the registers, in its order.
_NAMES = "r15 r14 r13 r12 rbp rbx r11 r10 r9 r8 rax rcx rdx rsi rdi orig_rax rip cs eflags rsp ss fs_base gs_base ds es fs gs".split()
#: Where the first debug register is in ``struct user``. The seventh says what happened, and the eighth what to look for.
_DEBUG = 848
#: What it can look for at an address: that the instruction there is next, that something is stored there, or that it is touched at all.
_EXECUTION, _STORE, _TOUCH = 0, 1, 3
#: The flag that makes the processor stop after each instruction.
_TRAP = 0x100
#: What uses memory without an operand that says so. Neither Capstone nor the processor would tell us that something is missing.
_SILENT = frozenset(
    "clzero enter int int1 int3 into iret iretd iretq lcall maskmovdqu maskmovq monitor monitorx popf pushf retf retfq "
    "syscall sysenter sysexit sysret vmaskmovdqu xlatb".split()
)
_LONGEST = 15
_WORD = (1 << 64) - 1


#: The three pairs of observations that have to agree.
UNWATCHED_AND_WATCHED, TWICE_WATCHED, SAID_AND_SEEN = (
    "a run that nobody watched, and a watched one",
    "two watched runs",
    "what an instruction says that it touches, and what the processor saw",
)


class Untraceable(Exception):
    """Nobody could look at this run, and this is why."""


#: Whether it is a store, the first address, and the size.
Access = tuple[bool, int, int]


@dataclass(frozen=True)
class Step:
    """One instruction of a run."""

    address: int
    size: int
    accesses: tuple[Access, ...]


def follow(
    isa: str,
    areas: Sequence[Area],
    registers: Mapping[str, int],
    start: int,
    stop: int,
    *,
    control: int | None = None,
    seconds: float = 20,
    first: Finished | None = None,
) -> tuple[Finished, tuple[Step, ...]]:
    """Run a function as :func:`invexalign.native.call` does, and list its instructions with what each one loads and stores.

    ``first`` is how it ended when nobody watched. Every watched run has to end like that.
    """
    if runner(isa) or (platform.system(), platform.machine()) != ("Linux", "x86_64"):
        raise Untraceable(f"nothing here watches {isa} code while it runs")
    end = time.monotonic() + seconds
    runs: list[tuple[Finished, tuple[Step, ...]]] = []
    for number in itertools.count():
        tracer = _Tracer(start, stop, number, end)
        try:
            seen = call(isa, areas, registers, start, stop, control=control, seconds=seconds, tracer=tracer)
        except Garbled as problem:
            if first is None:
                raise Untraceable(str(problem)) from problem
            raise Contradiction(UNWATCHED_AND_WATCHED, first, str(problem), f"it returned the first time, and the second time {problem}") from problem
        except Unavailable as problem:
            raise Untraceable(str(problem)) from problem
        if seen.signal < 0:
            raise Untraceable("it did not come back in time while it was watched")
        runs.append((seen, tuple(tracer.steps)))
        (end_before, steps_before), (end_now, steps_now) = runs[0], runs[-1]
        if difference := end_before.differs(end_now) or _apart(steps_before, steps_now):
            raise Contradiction(TWICE_WATCHED, *((end_before, end_now) if end_before != end_now else (steps_before, steps_now)), difference)
        if first is not None and (difference := first.differs(seen)):
            raise Contradiction(UNWATCHED_AND_WATCHED, first, seen, difference)
        if number + 1 >= tracer.rounds:
            return runs[0]
    raise AssertionError


def _apart(before: Sequence[Step], now: Sequence[Step]) -> str:
    """The first instruction in which two runs went different ways."""
    for number, (a, b) in enumerate(itertools.zip_longest(before, now), start=1):
        if a != b:
            return f"instruction {number} was {_told(a)} the first time and {_told(b)} the second time"
    return ""


def _told(step: Step | None) -> str:
    if step is None:
        return "not there"
    touched = ", ".join(f"{'a store' if writes else 'a load'} of {size} bytes at {address:#x}" for writes, address, size in step.accesses)
    return f"the one at {step.address:#x} with {touched or 'no loads and stores'}"


class _Tracer:
    """Follows one process from the first instruction of the function until it returns."""

    def __init__(self, start: int, stop: int, number: int, end: float):
        self.start, self.stop, self.end = start, stop, end
        #: Which of the questions about each instruction the processor gets this time, in groups of four, and how many groups there are.
        self.number, self.rounds = number, 1
        self.steps: list[Step] = []
        self.watched: Sequence[tuple[int, int]] = []

    def __call__(self, process: subprocess.Popen[bytes]) -> None:
        try:
            self._follow(process)
        except OSError as problem:
            if problem.errno == errno.ESRCH and process.returncode is None:  # somebody has killed it, and that is how it ended
                gone, status = os.waitpid(process.pid, os.WNOHANG)
                if gone and not os.WIFSTOPPED(status):
                    process.returncode = os.waitstatus_to_exitcode(status)
                    return
            raise Untraceable(f"the kernel does not let anybody follow it: {problem.strerror}") from problem

    def _follow(self, process: subprocess.Popen[bytes]) -> None:
        if self._wait(process) != signal.SIGTRAP:
            return  # it has ended already, and its status says how
        _ptrace(_OPTIONS, process.pid, 0, _END_WITH_US)
        self._watch(process.pid, [(self.start, _EXECUTION)])
        _ptrace(_CONTINUE, process.pid)
        if (stopped_by := self._wait(process)) != signal.SIGTRAP:
            if process.returncode == 0:
                raise Untraceable("a breakpoint at its start did not stop it")
            if stopped_by:
                _ptrace(_DETACH, process.pid, 0, stopped_by)
            return  # it has ended before it began, and its status says how
        if (at := _registers(process.pid)["rip"]) != self.start:
            raise Contradiction(
                SAID_AND_SEEN, {"breakpoint": hex(self.start)}, {"stopped at": hex(at)}, f"a breakpoint at {self.start:#x} stopped it at {at:#x}"
            )
        with open(f"/proc/{process.pid}/mem", "rb", buffering=0) as memory:
            while (registers := _registers(process.pid))["rip"] != self.stop:
                if len(self.steps) == INSTRUCTIONS or (len(self.steps) % 256 == 0 and time.monotonic() > self.end):
                    raise Untraceable(f"it had not come back after {len(self.steps)} instructions")
                at = registers["rip"]
                instruction = _decoded(os.pread(memory.fileno(), _LONGEST, at), at)
                step = Step(at, instruction.size, tuple(accesses(instruction, registers)))
                questions = _questions(step.accesses)
                self.rounds = max(self.rounds, -(-len(questions) // WATCHED))
                asked = questions[WATCHED * self.number : WATCHED * (self.number + 1)]
                self._watch(process.pid, [(address, kind) for address, kind, _ in asked])
                _ptrace(_STEP, process.pid)
                if not (stopped_by := self._wait(process)):
                    return
                if stopped_by != signal.SIGTRAP:
                    self._watch(process.pid, [])
                    _ptrace(_DETACH, process.pid, 0, stopped_by)
                    return
                self._ask(instruction, at, asked, _ptrace(_PEEK, process.pid, _DEBUG + 8 * 6))
                self.steps.append(step)
        self._watch(process.pid, [])
        if registers["eflags"] & _TRAP:  # after a popf, the kernel no longer knows that this flag is its own
            _ptrace(_POKE, process.pid, 8 * _NAMES.index("eflags"), registers["eflags"] & ~_TRAP)
        _ptrace(_DETACH, process.pid)

    def _ask(self, instruction: Any, at: int, asked: Sequence[tuple[int, int, bool]], status: int) -> None:
        """Hold what the processor saw against what the instruction says. ``status`` is the register that has a bit for each watchpoint."""
        for n, (address, kind, expected) in enumerate(asked):
            if (seen := bool(status >> n & 1)) == expected:
                continue
            said, what = f"{instruction.mnemonic} {instruction.op_str}".strip(), "stores to" if kind == _STORE else "touches"
            first = {
                "instruction": said,
                "address": hex(at),
                "instructions before it": len(self.steps),
                "byte": hex(address),
                "question": f"{what} it",
                "expected": expected,
            }
            second = {"seen": seen, "watchpoint": n, "status register": hex(status), "watched run": self.number + 1}
            told = f"{said!r} at {at:#x} {what if expected else f'never {what}'} {address:#x}"
            raise Contradiction(SAID_AND_SEEN, first, second, f"the processor does not agree that {told}")

    def _wait(self, process: subprocess.Popen[bytes]) -> int:
        """The signal that has stopped it. If it has ended, ``process`` knows how, and the answer is 0."""
        _, status = os.waitpid(process.pid, 0)
        if os.WIFSTOPPED(status):
            return os.WSTOPSIG(status)
        process.returncode = os.waitstatus_to_exitcode(status)
        return 0

    def _watch(self, pid: int, places: Sequence[tuple[int, int]]) -> None:
        """Give the debug registers these bytes to look at, each for one kind of event."""
        if places == self.watched:
            return
        control = sum(1 << 2 * n | kind << 16 + 4 * n for n, (_, kind) in enumerate(places))
        try:
            if self.watched:
                _ptrace(_POKE, pid, _DEBUG + 8 * 7, 0)
            for n, (address, _) in enumerate(places):
                _ptrace(_POKE, pid, _DEBUG + 8 * n, address)
            if places:
                _ptrace(_POKE, pid, _DEBUG + 8 * 7, control)
        except OSError as problem:
            raise Untraceable(f"this machine does not let anybody watch an address: {problem.strerror}") from problem
        self.watched = places


def _questions(touched: Sequence[Access]) -> list[tuple[int, int, bool]]:
    """Which bytes to watch, for what, and whether the instruction should do it."""
    found = {}
    for kind in (_TOUCH, _STORE):
        places = [range(address, address + size) for writes, address, size in touched if writes or kind == _TOUCH]
        for _, address, size in touched:
            for at in (address, address + size - 1, *((address - 1, address + size) if kind == _TOUCH else ())):
                found[at, kind] = any(at in place for place in places)
    return [(at, kind, expected) for (at, kind), expected in found.items()]


# ------------------------------------------------------------- the instructions


@functools.cache
def _decoder() -> Any:
    try:
        import capstone
    except ImportError as problem:
        raise Untraceable("capstone is not installed") from problem
    found = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    found.detail = True
    return found


@functools.lru_cache(4096)
def _decoded(code: bytes, address: int) -> Any:
    found = next(_decoder().disasm(code, address, 1), None)
    if found is None:
        raise Untraceable(f"nobody knows the instruction at {address:#x}: {code.hex(' ')}")
    return found


def accesses(instruction: Any, registers: Mapping[str, int]) -> list[Access]:
    """What an instruction loads, and then what it stores, by its operands and the registers before it."""
    name, stack = instruction.mnemonic, registers["rsp"]
    if name in _SILENT or (" " in name and name != "repz ret"):
        raise Untraceable(f"nobody has said what {name!r} does to memory")
    if name in ("popfq", "pushfq"):  # the lifter does not accept them, so it has no account of them
        return [(False, stack, 8)] if name == "popfq" else [(True, stack - 8, 8)]
    pops, loaded, stored = False, [], []
    for place, size, loads, stores in x86_places(instruction):
        if place is None:
            pops = loads
            address = (registers["rbp"] if name == "leave" else stack) if loads else stack - size
        else:
            # A pop counts the stack pointer up before it uses it in an address.
            address = _address(instruction, place, {**registers, "rsp": stack + 8} if pops else registers)
        loaded += [(False, address, size)] * loads
        stored += [(True, address, size)] * stores
    return loaded + stored


def _address(instruction: Any, place: Any, registers: Mapping[str, int]) -> int:
    def value(number: int) -> int:
        name = instruction.reg_name(number) if number else None
        if name in (None, "riz", "eiz"):
            return 0
        if name in ("rip", "eip"):
            return instruction.address + instruction.size
        return _general(name, registers)

    address = value(place.base) + value(place.index) * place.scale + place.disp
    address &= (1 << 8 * instruction.addr_size) - 1
    segment = instruction.reg_name(place.segment) if place.segment else None
    return (address + (registers[f"{segment}_base"] if segment in ("fs", "gs") else 0)) & _WORD


def _general(name: str, registers: Mapping[str, int]) -> int:
    """A general register, or the lower half of one."""
    if name in registers:
        return registers[name]
    whole = f"r{name[1:]}" if name.startswith("e") else name.removesuffix("d")
    if whole not in registers:
        raise Untraceable(f"an address depends on {name}")
    return registers[whole] & 0xFFFFFFFF


# ------------------------------------------------------------------- the kernel


@functools.cache
def _libc() -> Any:
    found = ctypes.CDLL(None, use_errno=True)
    found.ptrace.restype = ctypes.c_long
    found.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_ulong, ctypes.c_ulong]
    return found


def _ptrace(request: int, pid: int, address: int = 0, data: int = 0) -> int:
    ctypes.set_errno(0)
    found = _libc().ptrace(request, pid, address, data)
    if found == -1 and (number := ctypes.get_errno()):
        raise OSError(number, os.strerror(number))
    return found & _WORD


def _registers(pid: int) -> dict[str, int]:
    space = ctypes.create_string_buffer(8 * len(_NAMES))
    _ptrace(_REGISTERS, pid, 0, ctypes.addressof(space))
    return dict(zip(_NAMES, struct.unpack(f"<{len(_NAMES)}Q", space.raw), strict=True))


__all__ = ["INSTRUCTIONS", "SAID_AND_SEEN", "TWICE_WATCHED", "UNWATCHED_AND_WATCHED", "Access", "Step", "Untraceable", "accesses", "follow"]
