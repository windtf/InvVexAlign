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
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass, replace
from itertools import zip_longest
from typing import Any

import angr
import pyvex
from cle.backends.elf.symbol_type import ELFSymbolType
from cle.backends.symbol import SymbolType

from ..model.case import CaseError
from ..model.contract import HISTORICAL, Contract
from ..model.isa import FLAGS_AS_THEY_ARE, SYSV, Abi, place
from ..model.machine import ENTRY, EXIT, PUBLIC, STACK, Block, Call, Exit, Function, Load, Refusal, Store, entry_block, note_on_constant
from ..smt.terms import TRUE, Term, add, bv, signed, sub, var, variables
from . import instructions as listing
from . import undecoded
from .semantics import Effect, Refused, execute, location

__all__ = ["IMAGE_BASES", "lift", "lift_again", "lift_symbol", "open_binary", "versions"]

#: Where position-independent images go, left and right. They differ, so that two
#: functions which return an address of their own never agree by accident.
IMAGE_BASES = (0x400000, 0x10000000)

#: Every question lists the contents of the tables that a function uses. Larger ones are left alone.
LARGEST_TABLE = 4096

_ARCHITECTURES = {"x86_64": "AMD64", "aarch64": "AARCH64"}
#: Two of the kinds of ELF files.
OBJECT_FILE, LIBRARY = 1, 3
_CALL_ARGUMENTS = (*SYSV.arguments, "r10", *(f"ymm{i}" for i in range(8)))
_CALLER_SAVED = ("rax", *SYSV.arguments, "r10", "r11", *(f"ymm{n}" for n in range(16)))
_CLONES = (".isra", ".constprop", ".part", ".cold")
_MAX_STACK_OFFSET = 1 << 40


def lift(
    binary: pathlib.Path, symbol: str, abi: Abi, base: int = IMAGE_BASES[0], contract: Contract | None = None, cuts: Iterable[int] = (), *, calls: bool = False
) -> Function:
    """Read one function from an ELF file."""
    return lift_symbol(open_binary(binary, abi, base), symbol, abi, contract, cuts, calls=calls)


def lift_symbol(project: angr.Project, symbol: str, abi: Abi, contract: Contract | None = None, cuts: Iterable[int] = (), *, calls: bool = False) -> Function:
    """Read one function from an image that is already open.

    Code that uses a fixed address is refused, unless the contract names the memory there
    or it only reads bytes that nothing can write.

    A block begins wherever a branch leads, and also at each offset in ``cuts``. That changes
    how the function is written down, and not what it does.
    """
    if calls and abi.isa != SYSV.isa:
        raise CaseError("calls require x86-64 code")
    if calls and contract and contract.shared_stack:
        raise CaseError("calls require a private stack")
    return _Lifter(project, symbol, abi, contract or Contract(()), cuts, calls=calls).function()


def lift_again(binary: pathlib.Path, symbol: str, abi: Abi, base: int, contract: Contract, saved: Function) -> Function:
    """Read a function again that somebody has read before, so that the two can be compared.

    An earlier version of this program began more blocks. That does not change what a function does, so if the saved one
    is not what this version makes of the file by itself, each block may also begin where the saved one has it. But a
    border can hide why this version refuses an instruction. Whether a store goes to a fixed address, for example, may
    only show from the instruction before it. So what this version refuses by itself, the other reading has to refuse.
    """
    project = open_binary(binary, abi, base)
    alone = lift_symbol(project, symbol, abi, contract)
    if alone.to_json() == saved.to_json():
        return alone
    alike = lift_symbol(project, symbol, abi, contract, saved.beginnings())
    refused, too = ({(r.address, r.reason) for r in function.refusals} for function in (alone, alike))
    return alike if refused <= too else alone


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
    kind = int.from_bytes(header[16:18], "little")
    if kind == OBJECT_FILE:
        how = f"ld.lld -shared -o {binary.stem}.so {binary.name}"
        raise CaseError(f"{binary} is an object file, so its parts have no addresses yet. Link it first, for example with: {how}")
    movable = kind == LIBRARY
    logging.getLogger("cle").setLevel(logging.ERROR)
    undecoded.install()
    project = angr.Project(str(binary), auto_load_libs=False, translation_cache=False, main_opts={"base_addr": base} if movable else {})
    if project.arch.name != _ARCHITECTURES[abi.isa]:
        raise CaseError(f"{binary} holds {project.arch.name} code, not {abi.isa}")
    check_registers(project.arch, abi)
    return project


def check_registers(arch: Any, abi: Abi) -> None:
    """Our table of registers and the lifter's own must say the same."""
    for name in abi.registers:
        if arch.registers.get(name) != place(abi.isa, name):
            raise CaseError(f"{name} is at {place(abi.isa, name)} in registers.py, but the lifter has it at {arch.registers.get(name)}")


@dataclass(frozen=True)
class _Code:
    """A decoded block. An unsupported instruction has no ``irsb``."""

    instructions: tuple[listing.Instruction, ...]
    irsb: Any = None
    targets: tuple[int, ...] = ()
    callee: str | None = None
    tail: bool = False
    call_target: int | None = None


class _Lifter:
    def __init__(self, project: angr.Project, symbol: str, abi: Abi, contract: Contract, cuts: Iterable[int], *, calls: bool):
        self.calls = calls
        self.project = project
        self.memory = contract.fixed
        self.historical = contract.profile == HISTORICAL
        #: Whether the code uses a fixed address that the contract does not name.
        self.elsewhere = False
        self.shared_stack = contract.shared_stack
        self.indices = contract.indices
        self.two_nans = contract.two_nans
        self.before_return = contract.before_return
        self.abi = abi
        self.image = project.loader.main_object
        self.symbol = symbol
        found = self.image.get_symbol(symbol)
        if found is None or not found.is_function or found.is_import or not found.size:
            raise CaseError(f"{self.image.binary} has no function {symbol!r} of known size")
        self.code = range(found.rebased_addr, found.rebased_addr + found.size)
        self.cuts = {self.code.start + offset for offset in cuts} & set(self.code)
        #: The parts of the image that nothing may write, because proofs take their contents for granted.
        self.fixed = tuple((s.min_addr, s.max_addr + 1) for s in self.image.segments if not s.is_writable or s.is_executable)
        for name, taken in self.memory.items():
            if any(first < taken.stop and taken.start < end for first, end in self.fixed):
                raise CaseError(f"{name} at {taken.start:#x} lies over code or constants of {self.image.binary}")
        #: Instructions that cannot be used, by address, and why.
        self.refused: dict[int, Refused] = {}
        #: What the code reads from parts of the image that nothing may write, by address.
        self.constants: dict[int, bytes] = {}
        #: The tables of constants that the code may look things up in. Under a historical contract, all of memory
        #: is one array with contents that nobody knows, as the PLDI 2019 checker has it.
        self.tables = [] if contract.profile == HISTORICAL else self._tables()
        self.used: set[range] = set()

    def function(self) -> Function:
        # A refusal changes the graph, so start over with what is known.
        while True:
            try:
                blocks = self._control_flow()
                if self.calls:
                    self._check_call_targets(blocks)
                self._check_flags(blocks)
                effects = self._effects(blocks)
            except Refused as problem:
                if problem.address in self.refused or problem.address not in self.code:
                    raise AssertionError(f"cannot make progress on {problem}") from problem
                self.refused[problem.address] = problem
                self.constants.clear()
                self.used.clear()
                self.elsewhere = False
                continue
            break
        if self.calls and any(block.callee for block in blocks.values()):
            self._call_frames(blocks, effects)
        first = self._name(self.code.start)
        return Function(
            isa=self.abi.isa,
            symbol=self.symbol,
            blocks={ENTRY: entry_block(first)} | {self._name(a): self._block(a, blocks[a], effects.get(a)) for a in sorted(blocks)},
            image=(self.image.min_addr, self.image.max_addr + 1),
            address=self.code.start,
            notes=tuple(note_on_constant(at, data) for at, data in sorted(self.constants.items())),
            fixed=self.fixed if self.memory or self.elsewhere else (),
            constants=tuple(sorted(self.constants.items())),
            tables=tuple((place.start, self._bytes(place.start, len(place))) for place in sorted(self.used, key=lambda place: place.start)),
            code=self._bytes(self.code.start, len(self.code)),
            refusals=tuple(self._refusal(a) for a in sorted(self.refused) if a in blocks),
            features=tuple(sorted({name for code in blocks.values() if code.irsb for i in code.instructions for name in listing.features(self.abi.isa, i)})),
        )

    def _name(self, address: int) -> str:
        return location(address, self.code.start)

    def _bytes(self, address: int, size: int) -> bytes:
        return bytes(self.project.loader.memory.load(address, size))

    def _refusal(self, address: int) -> Refusal:
        problem, rest = self.refused[address], self._bytes(address, self.code.stop - address)
        line = next(self._disassemble(address, rest, 1), None)
        text = f"{line.mnemonic} {line.op_str}".strip() if line else ""
        code = bytes(line.bytes) if line else rest[:15]
        irsb = self.project.factory.block(address, size=len(code), opt_level=0).vex
        lifted = tuple(row.strip() for row in str(irsb).splitlines()[1:-1] if row.strip()) if irsb.instruction_addresses else ()
        return Refusal(self._name(address), address, code, text, problem.reason, problem.detail, lifted)

    def _block(self, address: int, code: _Code, effect: Effect | None) -> Block:
        name = self._name(address)
        lines = tuple((self._name(i.address), self._text(i, code)) for i in code.instructions)
        if effect is None:
            return Block(name, lines, exits=(Exit(TRUE, f"!{self.refused[address].reason}@{name}", {}, 0),))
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
        leaders: set[int] = {self.code.start, *self.cuts}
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
        # VEX must not even see a refused instruction, since one can make it drop the whole block (X04).
        end = min((a for a in self.refused if a > address), default=self.code.stop)
        code = self._bytes(address, end - address)
        if address in self.refused:
            return _Code(tuple(self._disassemble(address, code, 1)))
        # Level 0 leaves VEX's own optimiser out of the proof.
        irsb = self.project.factory.block(address, size=len(code), opt_level=0, extra_stop_points=sorted(leaders - {address})).vex
        lines = tuple(self._disassemble(address, code[: irsb.size], 0))
        # Where VEX gives up on an instruction, it leaves a mark without a length.
        marks = [n for n, statement in enumerate(irsb.statements) if statement.tag == "Ist_IMark" and statement.len]
        starts = [irsb.statements[n].addr for n in marks]
        for number, (line, at) in enumerate(zip_longest(lines, starts)):
            # Two decoders have to agree on where every instruction begins.
            if line is None or at is None or line.address != at:
                raise Refused("undecodable", at or line.address)
            if self.calls:
                target = listing.x86_tail_call_target(line)
                tail = target is not None and target not in self.code
                if not tail:
                    target = listing.x86_call_target(line)
                if target is not None:
                    if at != address:
                        leaders.add(at)
                        return self._decode(address, leaders)
                    return self._call(line, target, tail=tail)
            if reason := listing.refusal(self.abi.isa, line):
                raise Refused(reason, at)
            code_of_line = irsb.statements[marks[number] : marks[number + 1] if number + 1 < len(marks) else None]
            if difference := listing.audit(self.abi.isa, line, code_of_line, irsb.tyenv, self.project.arch.ip_offset):
                raise Refused(line.mnemonic.replace(" ", "-"), at, difference)
        if irsb.jumpkind == "Ijk_NoDecode" or not starts:
            raise Refused("undecodable", irsb.next.con.value if starts else self._undecodable(address, code))
        if irsb.jumpkind == "Ijk_Ret" and self.before_return:
            if (end := lines[-1]).address == address:
                return _Code(lines, self._nothing(end))
            leaders.add(end.address)
            return self._decode(address, leaders)
        return _Code(lines, irsb, tuple(dict.fromkeys(target for target in _ways_out(irsb) if target in self.code)))

    def _call(self, line: listing.Instruction, target: int, *, tail: bool) -> _Code:
        if (tail and self.before_return) or (target in self.code and target != self.code.start):
            raise Refused("call", line.address)
        offset = target - self.image.mapped_base
        symbols = self.image.symbols.irange_key(offset, offset)
        names = {s.name for s in symbols if s.subtype == ELFSymbolType.STT_FUNC and not s.is_import}
        if len(names) > 1:
            raise Refused("call", line.address, "more than one function has this address")
        callee = names.pop() if names else self.image.reverse_plt.get(target)
        if not callee or any(suffix in callee for suffix in _CLONES):
            raise Refused("call", line.address)
        following = line.address + line.size
        targets = (following,) if not tail and following in self.code else ()
        return _Code((line,), targets=targets, callee=callee, tail=tail, call_target=target)

    def _check_call_targets(self, blocks: dict[int, _Code]) -> None:
        targets: dict[str, int] = {self.symbol: self.code.start}
        for address in sorted(blocks):
            block = blocks[address]
            if not block.callee:
                continue
            assert block.call_target is not None
            if targets.setdefault(block.callee, block.call_target) != block.call_target:
                raise Refused("call", address, "more than one function has this name")

    def _nothing(self, line: listing.Instruction) -> pyvex.IRSB:
        """What a return instruction does if the contract is only about what comes before it."""
        mark, here = pyvex.stmt.IMark(line.address, line.size, 0), pyvex.expr.Const(pyvex.const.U64(line.address))
        arch = self.project.arch
        return pyvex.IRSB.empty_block(arch, line.address, [mark], here, pyvex.IRTypeEnv(arch), "Ijk_Ret", size=line.size)

    def _undecodable(self, address: int, code: bytes) -> int:
        """The first instruction that VEX cannot take, when it does not say so itself (X04)."""
        for line in self._disassemble(address, code, 0):
            if not self.project.factory.block(line.address, size=line.size, opt_level=0).vex.instruction_addresses:
                return line.address
        return address

    def _disassemble(self, address: int, code: bytes, count: int) -> Iterator[listing.Instruction]:
        return self.project.arch.capstone.disasm(code, address, count)

    # ................................................................. flags

    def _check_flags(self, blocks: dict[int, _Code]) -> None:
        """Refuse code that tests a flag, or returns one, which may be undefined or the caller's."""
        undefined = {self.code.start: listing.FLAGS[self.abi.isa] - listing.flag_names(self.abi.isa, self.abi.flags_in)}
        returned = listing.flag_names(self.abi.isa, self.abi.flags_out)
        waiting = [self.code.start]
        while waiting:
            address = waiting.pop()
            now = undefined[address]
            block = blocks[address]
            if block.callee:
                now = listing.FLAGS[self.abi.isa]
                if block.tail and returned:
                    raise Refused(f"undefined-flag-{min(returned)}", address)
            elif block.irsb is None:
                continue
            else:
                for line in block.instructions:
                    use = listing.flag_use(self.abi.isa, line)
                    leaves = block.irsb.jumpkind == "Ijk_Ret" and line is block.instructions[-1]
                    if bad := (use.tests | returned if leaves else use.tests) & now:
                        raise Refused(f"undefined-flag-{min(bad)}", line.address)
                    now = (now - use.sets) | use.spoils
            for target in block.targets:
                if not now <= undefined.get(target, frozenset()) or target not in undefined:
                    undefined[target] = undefined.get(target, frozenset()) | now
                    waiting.append(target)

    # ............................................................. semantics

    def _effects(self, blocks: dict[int, _Code]) -> dict[int, Effect]:
        """Execute every block, tracking which operation may have set the flags and what may point into the frame."""
        addresses = {self._name(address): address for address in blocks}
        flags = FLAGS_AS_THEY_ARE if self.abi.flags_in else None
        operations: dict[int, frozenset[int | None]] = {self.code.start: frozenset((flags,))}
        frames: dict[int, frozenset[str]] = {self.code.start: frozenset(() if self.shared_stack else (self.abi.stack_pointer,))}
        near: dict[int, frozenset[tuple[str, range]]] = {self.code.start: frozenset()}
        effects: dict[int, Effect] = {}
        waiting = [self.code.start]
        while waiting:
            address = waiting.pop()
            block = blocks[address]
            if block.callee:
                if block.tail:
                    effect = self._tail_call_effect(address, block.callee)
                else:
                    effect = self._call_effect(address, block.callee, address + block.instructions[0].size)
            elif block.irsb is None:
                continue
            else:
                effect = execute(
                    self.project,
                    self.abi,
                    block.irsb,
                    self.code,
                    self._constant,
                    operations[address],
                    ordinary=self._ordinary,
                    frame=None if self.shared_stack else frames[address],
                    corrections={i.address: listing.correction(self.abi.isa, i) for i in block.instructions},
                    tables=lambda value, known=near[address]: self._look_up(value, known),
                    indices=self._indices(block),
                    two_nans=self.two_nans,
                )
            effects[address] = effect
            for leave in effect.exits:
                target = addresses.get(leave.target)
                if target is None:
                    continue
                found = effect.flag_operations.get(leave.target, frozenset())
                kept = {name for name in frames[address] if name not in leave.registers}
                frame = kept | {name for name, value in leave.registers.items() if _points_into(value, frames[address])}
                places = {(name, place) for name, place in near[address] if name not in leave.registers}
                places |= {(name, place) for name, value in leave.registers.items() for place in self._near(value, near[address])}
                if target not in operations or not (found <= operations[target] and frame <= frames[target] and places <= near[target]):
                    operations[target] = operations.get(target, frozenset()) | found
                    frames[target] = frames.get(target, frozenset()) | frame
                    near[target] = near.get(target, frozenset()) | places
                    waiting.append(target)
        return effects

    def _call_effect(self, address: int, callee: str, following: int) -> Effect:
        at = self._name(address)
        target = self._name(following) if following in self.code else f"!call-falls-off@{at}"
        slot = sub(var(self.abi.stack_pointer, 64), bv(8, 64))
        saved = Store(at, slot, bv(following, 64), STACK)
        call = self._call_event(at, callee)
        return Effect((saved, call), (Exit(TRUE, target, call.results, 2),), {target: frozenset({None})})

    def _tail_call_effect(self, address: int, callee: str) -> Effect:
        at, sp = self._name(address), self.abi.stack_pointer
        ret_pc = var("load0", 64)
        saved = Load(at, var(sp, 64), 8, ret_pc, STACK)
        call = self._call_event(at, callee)
        results = {**call.results, "pc": ret_pc, sp: add(var(sp, 64), bv(8, 64))}
        return Effect((saved, call), (Exit(TRUE, EXIT, results, 2),), {EXIT: frozenset({None})})

    def _call_event(self, at: str, callee: str) -> Call:
        results = {name: var(f"call_reg_{name}", bits) for name, bits in self.abi.registers.items() if name in _CALLER_SAVED}
        return Call(at, callee, (), results, (PUBLIC,))

    def _call_frames(self, blocks: dict[int, _Code], effects: dict[int, Effect]) -> None:
        addresses = {self._name(address): address for address in effects}
        frames = {self.code.start: {self.abi.stack_pointer}}
        waiting = [self.code.start]
        while waiting:
            address = waiting.pop()
            before = frames[address]
            for leave in effects[address].exits:
                target = addresses.get(leave.target)
                if target is None:
                    continue
                after = before - leave.registers.keys()
                after.update(name for name, term in leave.registers.items() if variables(term).keys() & before)
                if target not in frames or not after <= frames[target]:
                    frames.setdefault(target, set()).update(after)
                    waiting.append(target)

        registers = tuple(name for name in _CALL_ARGUMENTS if name in self.abi.registers)
        arguments = {}
        escapes = False
        for address, effect in effects.items():
            frame = frames[address]
            for event in effect.events:
                if isinstance(event, Call):
                    arguments[address] = tuple(name for name in registers if name in frame)
                elif isinstance(event, Store):
                    escapes |= bool(variables(event.value).keys() & frame)

        if not arguments:
            return
        non_tail = {address for address in arguments if not blocks[address].tail}
        forget_stack = escapes or any(arguments.values()) or self._may_read_below_call_rsp(effects, addresses, non_tail)
        forgets = (PUBLIC, STACK) if forget_stack else (PUBLIC,)
        for address, frame in arguments.items():
            effect = effects[address]
            return_address, call = effect.events
            assert isinstance(call, Call)
            effects[address] = replace(effect, events=(return_address, replace(call, frame=frame, forgets=forgets)))

    def _may_read_below_call_rsp(self, effects: dict[int, Effect], addresses: dict[str, int], calls: Collection[int]) -> bool:
        if not calls:
            return False
        sp = self.abi.stack_pointer
        offsets = {self.code.start: 0}
        waiting = [self.code.start]
        while waiting:
            address = waiting.pop()
            for leave in effects[address].exits:
                delta = _rsp_delta(leave.registers[sp], sp) if sp in leave.registers else 0
                if delta is None:
                    return True
                target = addresses.get(leave.target)
                if target is None:
                    continue
                offset = offsets[address] + delta
                if abs(offset) > _MAX_STACK_OFFSET:
                    return True
                if target not in offsets:
                    offsets[target] = offset
                    waiting.append(target)
                elif offsets[target] != offset:
                    return True

        max_call_rsp = max(offsets[address] for address in calls)
        for address, effect in effects.items():
            for event in effect.events:
                if isinstance(event, Load) and event.region == STACK:
                    delta = _rsp_delta(event.address, sp)
                    if delta is None or abs(offsets[address] + delta) > _MAX_STACK_OFFSET or offsets[address] + delta < max_call_rsp:
                        return True
        return False

    def _indices(self, block: _Code) -> dict[int, tuple[str, range]]:
        """The index registers that the contract makes a promise about, by the address of the instruction."""
        if self.indices is None:
            return {}
        return {i.address: (name, self.indices) for i in block.instructions if (name := listing.index_register(self.abi.isa, i))}

    def _ordinary(self, address: int, size: int) -> bool:
        """Whether a range at a fixed address is memory like any other.

        It is if the contract names it. Under a historical contract, everything is but code and constants.
        """
        if any(address in place and address + size - 1 in place for place in self.memory.values()):
            return True
        if not self.historical or any(address < end and first < address + size for first, end in self.fixed):
            return False
        self.elsewhere = True
        return True

    def _constant(self, address: int, size: int) -> bytes | None:
        """The bytes of a range of the image that is never written."""
        segment = self.image.find_segment_containing(address)
        if segment is None or segment.is_writable or not segment.contains_addr(address + size - 1):
            return None
        data = self._bytes(address, size)
        self.constants[address] = max(self.constants.get(address, b""), data, key=len)
        return data

    # ........................................................... tables of constants

    def _tables(self) -> list[range]:
        """Every variable that lies where nothing may write, and all of a small segment without any."""
        found = []
        for first, end in self.fixed:
            named = {(s.rebased_addr, s.size) for s in self.image.symbols if s.type == SymbolType.TYPE_OBJECT and s.size and first <= s.rebased_addr < end}
            found += [range(start, start + size) for start, size in sorted(named) if start + size <= end]
            if not named and not self.image.find_segment_containing(first).is_executable:
                found.append(range(first, end))
        return [place for place in found if len(place) <= LARGEST_TABLE]

    def _look_up(self, address: Term, known: Collection[tuple[str, range]]) -> list[range]:
        """The tables that an access may be about."""
        found = self._near(address, known)
        self.used |= found
        return sorted(found, key=lambda place: place.start)

    def _near(self, value: Term, known: Collection[tuple[str, range]]) -> set[range]:
        """The tables that a value looks like an address in, from the first byte to the one after the last.

        This is a guess, like the one below. An access that goes elsewhere is one to public memory.
        """
        if not self.tables:
            return set()
        if value.is_const and value.sort == 64:
            return {place for place in self.tables if place.start <= int(value.value) <= place.stop}
        if value.op == "var":
            return {place for name, place in known if name == value.param}
        if value.op in ("bvadd", "ite"):
            return set().union(*(self._near(part, known) for part in value.args if part.sort == 64))
        return self._near(value.args[0], known) if value.op == "bvsub" else set()


def _rsp_delta(term: Term, sp: str) -> int | None:
    base = var(sp, 64)
    if term is base:
        return 0
    if term.op in ("bvadd", "bvsub") and term.args[0] is base and term.args[1].is_const:
        if term.op == "bvsub" and term.args[1].value == 1 << 63:
            return None
        delta = signed(term.args[1].value, 64)
        step = delta if term.op == "bvadd" else -delta
        return None if abs(step) > _MAX_STACK_OFFSET else step
    return None


def _ways_out(irsb: Any) -> Iterator[int]:
    """The addresses that control can go to from a block.

    VEX also writes a fault as a jump, back to the instruction that causes it, and so it does with a
    second try at an exchange, in case another thread was faster. These are not ways out.
    """
    retries = {s.tmp for s in irsb.statements if s.tag == "Ist_WrTmp" and s.data.tag == "Iex_Binop" and s.data.op.startswith("Iop_CasCmpNE")}
    for statement in irsb.statements:
        if statement.tag == "Ist_Exit" and statement.jumpkind == "Ijk_Boring" and getattr(statement.guard, "tmp", None) not in retries:
            yield statement.dst.value
    if irsb.jumpkind == "Ijk_Boring" and irsb.next.tag == "Iex_Const":
        yield irsb.next.con.value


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
