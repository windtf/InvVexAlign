"""What a library, an independent judge and this project say about one instruction.

``fixtures/src/exceptions.c`` has the instructions, one per function. ``tools/exceptions.py`` asks the questions.
"""

from __future__ import annotations

import contextlib
import functools
import logging
import pathlib
import re
import sys
from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]

import angr  # noqa: E402
import archinfo  # noqa: E402
import pyvex  # noqa: E402
import unicorn  # noqa: E402
from angr import claripy, sim_options  # noqa: E402
from pyvex import lifting  # noqa: E402
from unicorn import arm64_const, x86_const  # noqa: E402

from invexalign import image, isa, native, tracing  # noqa: E402
from invexalign.lift import IMAGE_BASES, lift_symbol, open_binary  # noqa: E402
from invexalign.machine import PUBLIC, STACK, Function, Open, run  # noqa: E402
from invexalign.terms import HeapValue, bvnot  # noqa: E402
from invexalign.undecoded import Undecoded  # noqa: E402

BUILD = ROOT / "fixtures" / "build"
X86, ARM = "x86_64", "aarch64"
ABIS = {X86: isa.SYSV, ARM: isa.AAPCS64}

#: Where the examples find their memory, the top of the stack, and the address that they return to.
BUFFER, TOP, BACK = 0x10000, 0x7FF000000FF8, 0x600000000000
SIZE = 64

for _name in ("angr", "cle", "pyvex"):
    logging.getLogger(_name).setLevel(logging.CRITICAL)


@dataclass(frozen=True)
class Start:
    """The machine when an example begins. The first argument points to 64 bytes, unless it says something else."""

    registers: Mapping[str, int] = field(default_factory=dict)
    memory: bytes = b""
    flags: int = 0
    #: How to round, as MXCSR counts: to the nearest number, down, up, or towards zero.
    mode: int = 0

    @property
    def everything(self) -> dict[str, int]:
        return {name: self.registers.get(name, 0) for name in WIDTHS} | {"rdi": self.registers.get("rdi", BUFFER), "rsp": TOP}


#: Every register is zero, but the first argument points to memory.
PLAIN = Start()


@dataclass(frozen=True)
class After:
    """The machine after an example."""

    registers: Mapping[str, int] = field(default_factory=dict)
    memory: bytes = b""
    signal: int = 0
    #: Why there is no result.
    problem: str = ""
    #: What the instruction loads and stores.
    accesses: tuple[tuple[bool, int, int], ...] = ()

    def __getitem__(self, name: str) -> int:
        """A register, or the lower half of a vector register."""
        return self.registers[name] if name in self.registers else self.registers[f"y{name[1:]}"] & (1 << 128) - 1


#: Every register that an example starts with, and how many bits it has.
WIDTHS = {name: bits for name, bits in isa.SYSV.registers.items() if bits in (64, 256) and name not in {*isa.FLAGS, *isa.SYSV.shared, *isa.SYSV.fixed}}


# ----------------------------------------------------------------- the parties


@functools.cache
def library(name: str) -> image.Image:
    return image.load((BUILD / name / "exceptions.so").read_bytes())


def lines(symbol: str, name: str = X86) -> list[Any]:
    """The instructions of an example, as Capstone has them."""
    place = library(name).symbol(symbol)
    decoder = {X86: archinfo.ArchAMD64, ARM: archinfo.ArchAArch64}[name]().capstone
    return list(decoder.disasm(library(name).read(place.address, place.size), IMAGE_BASES[0] + place.address))


@contextlib.contextmanager
def nothing_of_ours() -> Iterator[None]:
    """pyvex without the instructions that we have added to it."""
    everywhere = {name: list(some) for name, some in lifting.lifters.items()}
    for some in lifting.lifters.values():
        some[:] = [one for one in some if one is not Undecoded]
    try:
        yield
    finally:
        for name, some in everywhere.items():
            lifting.lifters[name][:] = some


def vex(line: Any, name: str = X86) -> pyvex.IRSB:
    """VEX's code for one instruction."""
    arch = {X86: archinfo.ArchAMD64, ARM: archinfo.ArchAArch64}[name]()
    with nothing_of_ours():
        return pyvex.lift(bytes(line.bytes), line.address, arch, max_inst=1, opt_level=0)


def vex_accesses(line: Any) -> tuple[int, int]:
    """How many bytes VEX's code for an instruction loads and stores."""
    code = vex(line)
    loads = stores = 0
    for statement in code.statements:
        if statement.tag in ("Ist_Store", "Ist_CAS"):
            stores += (statement.data if statement.tag == "Ist_Store" else statement.dataLo).result_size(code.tyenv) // 8
        loads += sum(e.result_size(code.tyenv) // 8 for e in statement.expressions if e.tag == "Iex_Load")
    return loads, stores


@functools.cache
def alone() -> angr.Project:
    """The examples, open in angr."""
    return angr.Project(str(BUILD / X86 / "exceptions.so"), auto_load_libs=False, main_opts={"base_addr": IMAGE_BASES[0]})


def in_angr(project: angr.Project, address: int, registers: Mapping[str, int], memory: Mapping[int, bytes], back: int, flags: int, mode: int) -> Any:
    """Run a function in angr with its own settings. Gives the state at the end, or says why there is none."""
    options = {sim_options.ZERO_FILL_UNCONSTRAINED_MEMORY, sim_options.ZERO_FILL_UNCONSTRAINED_REGISTERS}
    state = project.factory.blank_state(addr=address, add_options=options)
    for name, value in {**registers, "sseround": mode}.items():
        offset, size = isa.place(X86, name)
        state.registers.store(offset, claripy.BVV(value, 8 * size), endness="Iend_LE")
    state.regs.cc_op, state.regs.cc_dep1, state.regs.cc_dep2, state.regs.cc_ndep = 0, flags, 0, 0
    for at, data in memory.items():
        state.memory.store(at, data)
    with nothing_of_ours():
        for _ in range(40):
            try:
                found = project.factory.successors(state)
            except angr.errors.SimIRSBNoDecodeError:
                return "cannot decode it"
            except (angr.errors.AngrError, angr.errors.SimError) as problem:
                unknown = re.search(r"Iop_\w+|amd64g_\w+", str(problem))
                return f"does not know {unknown[0]}" if unknown else str(problem)
            ways = found.flat_successors or found.unconstrained_successors
            if len(ways) != 1:
                return f"there are {len(ways)} ways on"
            state = ways[0]
            if state.solver.eval(state.regs.rip) == back:
                return state
    return "it does not come back"


def value_in(state: Any, name: str) -> int | None:
    """A register in angr, if it has a fixed value."""
    found = state.registers.load(*isa.place(X86, name), endness="Iend_LE")
    return None if found.symbolic else state.solver.eval(found)


def by_angr(symbol: str, start: Start = PLAIN) -> After:
    """The whole example in angr, with nothing of ours."""
    address = IMAGE_BASES[0] + library(X86).symbol(symbol).address
    memory = {BUFFER: start.memory.ljust(SIZE, b"\0"), TOP: BACK.to_bytes(8, "little")}
    state = in_angr(alone(), address, start.everything, memory, BACK, start.flags, start.mode)
    if isinstance(state, str):
        return After(problem=state)
    return After({name: value_in(state, name) for name in WIDTHS}, state.solver.eval(state.memory.load(BUFFER, SIZE), cast_to=bytes))


def _areas(start: Start) -> list[native.Area]:
    segments = [native.Area(IMAGE_BASES[0] + s.address, s.contents, native.READ | native.EXECUTE) for s in library(X86).segments]
    stack = native.Area(TOP - 0xFF8, bytes(0xFF8) + BACK.to_bytes(8, "little"))
    return [*segments, stack, native.Area(BUFFER, start.memory.ljust(SIZE, b"\0"))]


def by_processor(symbol: str, start: Start = PLAIN, at: int = 0, *, watched: bool = True) -> After:
    """The whole example on this processor, and what the instruction at a position in it loads and stores."""
    address, areas = IMAGE_BASES[0] + library(X86).symbol(symbol).address, _areas(start)
    settings = {"flags": start.flags, "control": 0x1F80 | start.mode << 13}
    if watched:
        end, steps = tracing.follow(X86, areas, start.everything, address, BACK, **settings)
    else:
        end, steps = native.call(X86, areas, start.everything, address, BACK, **settings), []
    memory = bytes(end.changed.get(BUFFER + n, byte) for n, byte in enumerate(start.memory.ljust(SIZE, b"\0")))
    accesses = steps[at].accesses if len(steps) > at and steps[at].confirmed else ()
    return After({**end.registers, "flags": end.flags}, memory, end.signal, accesses=accesses)


@functools.cache
def _opened(name: str) -> angr.Project:
    return open_binary(BUILD / name / "exceptions.so", ABIS[name], IMAGE_BASES[0])


def lifted(symbol: str, name: str = X86) -> Any:
    return lift_symbol(_opened(name), symbol, ABIS[name])


def _with_other_numbers(function: Function) -> Function:
    """The function with something else in place of every value that the manual leaves open."""

    def other(event: Any) -> Any:
        return replace(event, usual=bvnot(event.usual)) if isinstance(event, Open) else event

    return replace(function, blocks={name: replace(b, events=tuple(map(other, b.events))) for name, b in function.blocks.items()})


def by_us(symbol: str, start: Start = PLAIN, at: int = 0, *, other: bool = False) -> After:
    """The whole example as the lifter reads it."""
    function = lifted(symbol)
    if function.unsupported:
        return After(problem=f"refuses it: {function.unsupported[0].partition(' at ')[0]}")
    if other:
        function = _with_other_numbers(function)
    contents = {BUFFER + n: byte for n, byte in enumerate(start.memory.ljust(SIZE, b"\0"))}
    stack = {TOP + n: byte for n, byte in enumerate(BACK.to_bytes(8, "little"))}
    layout = {PUBLIC: ((BUFFER, BUFFER + SIZE, True),), STACK: ((TOP - 0xFF8, TOP + 8, True),)}
    registers = {**dict.fromkeys(isa.FLAGS, 0), "cc_dep1": start.flags, **isa.SYSV.fixed, **dict.fromkeys(isa.SYSV.shared, start.mode), **start.everything}
    trace = run(function, registers, {PUBLIC: HeapValue(contents), STACK: HeapValue(stack)}, layout, 20)
    if trace.fault:
        return After(signal=trace.fault.signal)
    here = f"+{lines(symbol)[at].address - lines(symbol)[0].address:#x}"
    accesses = tuple((touch.writes, touch.address, touch.size) for touch in trace.touches if touch.at == here)
    end = trace.last
    return After({name: end.registers[name] for name in WIDTHS}, bytes(end.memory[PUBLIC][BUFFER + n] for n in range(SIZE)), accesses=accesses)


def on_arm(symbol: str, registers: Mapping[str, int], *, all_but: Collection[int] | None = None) -> After:
    """The first instruction of an example for AArch64 in an emulator, or all but some and the return. It says itself what is loaded and stored."""
    names = arm64_const
    machine = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    machine.reg_write(names.UC_ARM64_REG_CPACR_EL1, 3 << 20)  # allow vector instructions
    some = lines(symbol, ARM)
    some = some[:1] if all_but is None else [line for n, line in enumerate(some[:-1]) if n not in all_but]
    code = b"".join(bytes(line.bytes) for line in some)
    for at, data in ((0x400000, code), (BUFFER, bytes(SIZE))):
        machine.mem_map(at, 0x1000)
        machine.mem_write(at, data)
    for name, value in registers.items():
        machine.reg_write(getattr(names, f"UC_ARM64_REG_{name.upper()}"), value)
    seen: list[tuple[bool, int, int]] = []
    machine.hook_add(
        unicorn.UC_HOOK_MEM_READ | unicorn.UC_HOOK_MEM_WRITE,
        lambda _, kind, address, size, *__: seen.append((kind == unicorn.UC_MEM_WRITE, address, size)),
    )
    machine.emu_start(0x400000, 0x400000 + len(code))
    found = {f"{kind}{n}": machine.reg_read(getattr(names, f"UC_ARM64_REG_{kind.upper()}{n}")) for kind in "xq" for n in range(8)}
    return After(found, accesses=tuple(seen))


def in_unicorn(symbol: str, start: Start = PLAIN, model: int | None = None) -> After:
    """The first instruction of an example for x86-64 in the same emulator, perhaps as an older processor."""
    names = x86_const
    machine = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_64)
    if model is not None:
        machine.ctl_set_cpu_model(model)
    code = bytes(lines(symbol)[0].bytes)
    for at, data in ((0x400000, code), (BUFFER, start.memory.ljust(SIZE, b"\0"))):
        machine.mem_map(at, 0x1000)
        machine.mem_write(at, data)
    machine.reg_write(names.UC_X86_REG_MXCSR, 0x1F80)
    everything = {name: number for name in WIDTHS if (number := getattr(names, f"UC_X86_REG_{name.upper()}", None))}
    for name, number in everything.items():
        machine.reg_write(number, start.everything[name])
    try:
        machine.emu_start(0x400000, 0x400000 + len(code))
    except unicorn.UcError as problem:
        return After(problem="does not know it" if problem.errno == unicorn.UC_ERR_INSN_INVALID else str(problem))
    return After({name: machine.reg_read(number) for name, number in everything.items()})
