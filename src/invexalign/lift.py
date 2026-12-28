"""From a function in an ELF file to its blocks.

The control-flow graph is built from the machine code itself. Every address
that some branch leads to starts a block. An instruction that the tool does not
support, or that tests an undefined flag, gets a block of its own with a single
exit to a location that starts with ``!``. So nothing is dropped: a proof has to
show that no input gets there.
"""

from __future__ import annotations

import importlib.metadata
import logging
import pathlib
import platform
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from itertools import zip_longest
from typing import Any

import angr

from . import instructions as listing
from .case import CaseError
from .isa import Abi
from .machine import ENTRY, Block, Exit, Function, entry_block
from .semantics import Effect, Refused, execute, location
from .terms import TRUE, Term

#: Where position-independent images go, left and right. They differ, so that two
#: functions which return an address of their own never agree by accident.
IMAGE_BASES = (0x400000, 0x10000000)

_ARCHITECTURES = {"x86_64": "AMD64", "aarch64": "AARCH64"}


def lift(binary: pathlib.Path, symbol: str, abi: Abi, base: int = IMAGE_BASES[0], memory: Mapping[str, range] | None = None) -> Function:
    """Read one function from an ELF file."""
    return lift_symbol(open_binary(binary, abi, base), symbol, abi, memory)


def lift_symbol(project: angr.Project, symbol: str, abi: Abi, memory: Mapping[str, range] | None = None) -> Function:
    """Read one function from an image that is already open.

    ``memory`` names the ranges at fixed addresses that the contract speaks about.
    Code that uses any other fixed address is refused, unless it only reads
    bytes that nothing can write.
    """
    return _Lifter(project, symbol, abi, memory or {}).function()


def versions() -> dict[str, str]:
    """The versions of everything that decides what the semantics look like."""
    packages = ("angr", "pyvex", "archinfo", "cle", "capstone")
    return {"python": platform.python_version()} | {name: importlib.metadata.version(name) for name in packages}


def open_binary(binary: pathlib.Path, abi: Abi, base: int) -> angr.Project:
    """Load one image, alone, at a fixed address."""
    try:
        header = binary.read_bytes()[:20]
    except OSError as problem:
        raise CaseError(f"cannot read {binary}: {problem.strerror}") from problem
    if header[:6] != b"\x7fELF\x02\x01":
        raise CaseError(f"{binary} is not a little-endian 64-bit ELF file")
    movable = header[16:18] == b"\x03\x00"
    logging.getLogger("cle").setLevel(logging.ERROR)
    project = angr.Project(str(binary), auto_load_libs=False, main_opts={"base_addr": base} if movable else {})
    if project.arch.name != _ARCHITECTURES[abi.isa]:
        raise CaseError(f"{binary} holds {project.arch.name} code, not {abi.isa}")
    return project


@dataclass(frozen=True)
class _Code:
    """A decoded block. An unsupported instruction has no ``irsb``."""

    instructions: tuple[listing.Instruction, ...]
    irsb: Any = None
    targets: tuple[int, ...] = ()


class _Lifter:
    def __init__(self, project: angr.Project, symbol: str, abi: Abi, memory: Mapping[str, range]):
        self.project = project
        self.memory = memory
        self.abi = abi
        self.image = project.loader.main_object
        self.symbol = symbol
        found = self.image.get_symbol(symbol)
        if found is None or not found.is_function or found.is_import or not found.size:
            raise CaseError(f"{self.image.binary} has no function {symbol!r} of known size")
        self.code = range(found.rebased_addr, found.rebased_addr + found.size)
        #: The parts of the image that nothing may write, because proofs take their contents for granted.
        self.fixed = tuple((s.min_addr, s.max_addr + 1) for s in self.image.segments if not s.is_writable or s.is_executable)
        for name, place in memory.items():
            if any(first < place.stop and place.start < end for first, end in self.fixed):
                raise CaseError(f"{name} at {place.start:#x} lies over code or constants of {self.image.binary}")
        #: Instructions that cannot be used, by address, and why.
        self.refused: dict[int, str] = {}
        self.notes: set[str] = set()

    def function(self) -> Function:
        # A refusal changes the graph, so start over with what is known.
        while True:
            try:
                blocks = self._control_flow()
                self._check_flags(blocks)
                effects = self._effects(blocks)
            except Refused as problem:
                if problem.address in self.refused or problem.address not in self.code:
                    raise AssertionError(f"cannot make progress on {problem}") from problem
                self.refused[problem.address] = problem.reason
                self.notes.clear()
                continue
            break
        first = self._name(self.code.start)
        return Function(
            isa=self.abi.isa,
            symbol=self.symbol,
            blocks={ENTRY: entry_block(first)} | {self._name(a): self._block(a, blocks[a], effects.get(a)) for a in sorted(blocks)},
            image=(self.image.min_addr, self.image.max_addr + 1),
            address=self.code.start,
            notes=tuple(sorted(self.notes)),
            fixed=self.fixed if self.memory else (),
        )

    def _name(self, address: int) -> str:
        return location(address, self.code.start)

    def _block(self, address: int, code: _Code, effect: Effect | None) -> Block:
        name = self._name(address)
        lines = tuple((self._name(i.address), self._text(i, code)) for i in code.instructions)
        if effect is None:
            return Block(name, lines, exits=(Exit(TRUE, f"!{self.refused[address]}@{name}", {}, 0),))
        return Block(name, lines, effect.events, effect.exits)

    def _text(self, line: listing.Instruction, code: _Code) -> str:
        """An instruction as people read it, with branch targets named like blocks."""
        text = f"{line.mnemonic} {line.op_str}".strip()
        if line is code.instructions[-1]:
            for target in code.targets:
                if text.endswith(f"{target:#x}"):
                    return text.removesuffix(f"{target:#x}").removesuffix("#") + self._name(target)
        return text

    # .......................................................... control flow

    def _control_flow(self) -> dict[int, _Code]:
        """Decode from the first instruction until no branch leads anywhere new."""
        leaders: set[int] = {self.code.start}
        while True:
            found: dict[int, _Code] = {}
            waiting = [self.code.start]
            while waiting:
                address = waiting.pop()
                if address not in found:
                    found[address] = self._decode(address, leaders)
                    waiting += found[address].targets
            if leaders.issuperset(found):
                return found
            leaders.update(found)

    def _decode(self, address: int, leaders: set[int]) -> _Code:
        """Decode up to the next branch, leader or refused instruction."""
        # VEX must not even see a refused instruction, since one can make it drop the whole block.
        end = min((a for a in self.refused if a > address), default=self.code.stop)
        code = self.project.loader.memory.load(address, end - address)
        if address in self.refused:
            return _Code(tuple(self._disassemble(address, code, 1)))
        # Level 0 leaves VEX's own optimiser out of the proof.
        irsb = self.project.factory.block(address, size=len(code), opt_level=0, extra_stop_points=sorted(leaders - {address})).vex
        starts = irsb.instruction_addresses
        lines = tuple(self._disassemble(address, code[: irsb.size], 0))
        for line, at in zip_longest(lines, starts):
            # Two decoders have to agree on where every instruction begins.
            if line is None or at is None or line.address != at:
                raise Refused("undecodable", at or line.address)
            if reason := listing.refusal(self.abi.isa, line):
                raise Refused(reason, at)
        if irsb.jumpkind == "Ijk_NoDecode" or not starts:
            raise Refused("undecodable", irsb.next.con.value if starts else self._undecodable(address, code))
        return _Code(lines, irsb, tuple(target for target in irsb.constant_jump_targets if target in self.code))

    def _undecodable(self, address: int, code: bytes) -> int:
        """The first instruction that VEX cannot take, when it does not say so itself."""
        for line in self._disassemble(address, code, 0):
            if not self.project.factory.block(line.address, size=line.size, opt_level=0).vex.instruction_addresses:
                return line.address
        return address

    def _disassemble(self, address: int, code: bytes, count: int) -> Iterator[listing.Instruction]:
        return self.project.arch.capstone.disasm(code, address, count)

    # ................................................................. flags

    def _check_flags(self, blocks: dict[int, _Code]) -> None:
        """Refuse code that tests a flag which may be undefined or the caller's."""
        undefined = {self.code.start: listing.FLAGS[self.abi.isa]}
        waiting = [self.code.start]
        while waiting:
            address = waiting.pop()
            now = undefined[address]
            if blocks[address].irsb is None:
                continue
            for line in blocks[address].instructions:
                use = listing.flag_use(self.abi.isa, line)
                if bad := use.tests & now:
                    raise Refused(f"undefined-flag-{min(bad)}", line.address)
                now = (now - use.sets) | use.spoils
            for target in blocks[address].targets:
                if not now <= undefined.get(target, frozenset()) or target not in undefined:
                    undefined[target] = undefined.get(target, frozenset()) | now
                    waiting.append(target)

    # ............................................................. semantics

    def _effects(self, blocks: dict[int, _Code]) -> dict[int, Effect]:
        """Execute every block, tracking which operation may have set the flags and what may point into the frame."""
        addresses = {self._name(address): address for address in blocks}
        operations: dict[int, frozenset[int | None]] = {self.code.start: frozenset((None,))}
        frames: dict[int, frozenset[str]] = {self.code.start: frozenset((self.abi.stack_pointer,))}
        effects: dict[int, Effect] = {}
        waiting = [self.code.start]
        while waiting:
            address = waiting.pop()
            block = blocks[address]
            if block.irsb is None:
                continue
            effect = execute(
                self.project,
                self.abi,
                block.irsb,
                self.code,
                self._constant,
                operations[address],
                [i.address for i in block.instructions if listing.stack_pointer_is_base(self.abi.isa, i)],
                ordinary=self._ordinary,
                frame=frames[address],
                aligned_at=frozenset(i.address for i in block.instructions if listing.needs_alignment(self.abi.isa, i)),
            )
            effects[address] = effect
            for leave in effect.exits:
                target = addresses.get(leave.target)
                if target is None:
                    continue
                found = effect.flag_operations.get(leave.target, frozenset())
                kept = {name for name in frames[address] if name not in leave.registers}
                frame = kept | {name for name, value in leave.registers.items() if _points_into(value, frames[address])}
                if target not in operations or not (found <= operations[target] and frame <= frames[target]):
                    operations[target] = operations.get(target, frozenset()) | found
                    frames[target] = frames.get(target, frozenset()) | frame
                    waiting.append(target)
        return effects

    def _ordinary(self, address: int, size: int) -> bool:
        """Whether a range at a fixed address belongs to the memory that the contract names."""
        return any(address in place and address + size - 1 in place for place in self.memory.values())

    def _constant(self, address: int, size: int) -> bytes | None:
        """The bytes of a range of the image that is never written."""
        segment = self.image.find_segment_containing(address)
        if segment is None or segment.is_writable or not segment.contains_addr(address + size - 1):
            return None
        self.notes.add(f"reads {size} constant bytes of its own image at {address:#x}")
        return bytes(self.project.loader.memory.load(address, size))


def _points_into(value: Term, frame: frozenset[str]) -> bool:
    """Whether a value looks like an address in the function's own stack frame.

    This is a guess, which decides in which heap an access is modelled. The
    proof has to show that the access really stays in the frame.
    """
    if value.op == "var":
        return value.param in frame
    if value.op in ("bvadd", "ite"):
        return any(_points_into(part, frame) for part in value.args)
    if value.op in ("bvsub", "bvand"):
        return _points_into(value.args[0], frame)
    return False
