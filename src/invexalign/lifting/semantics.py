"""What one block of machine code does, worked out by angr.

angr's own VEX engine executes the block. This module changes only the places
where an analysis could lose possible behaviours:

* Every way out of the block is written down with its guard. angr would ask its
  solver, and drop an exit that looks impossible or is of a kind it ignores.
* A memory plugin takes the place of angr's, so a symbolic address is never
  narrowed down to some of its values. A load returns a fresh symbol, and the
  block's ordered list of loads and stores says what that symbol stands for.
* Whatever the engine would approximate is refused: helper calls it does not
  model exactly, atomic operations, register files with a symbolic index.
* Integer operations mean what angr says, on one number and on the lanes of a vector.
  Floating point, and what angr does not know, is in :mod:`invexalign.lifting.operations`.
  An operation that is in neither place is refused.
* A place where the processor would fault becomes a :class:`~invexalign.model.machine.Check`, and a
  value that its manual leaves open an :class:`~invexalign.model.machine.Open`.
* Where VEX's code differs from the processor in a way that is known, the
  :class:`~invexalign.lifting.instructions.Correction` of the instruction is applied.

The results are :class:`~invexalign.model.machine.Block` objects, which no longer
depend on angr. A number such as X47 is that of a row in ``docs/exceptions.md``,
with an example that shows why angr's or VEX's own way would be wrong.
"""

from __future__ import annotations

import re
import struct
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass
from signal import SIGFPE, SIGSEGV, Signals
from typing import Any, NoReturn

from angr import SimState, claripy, sim_options
from angr.engines.vex.heavy.heavy import HeavyVEXMixin
from angr.errors import SimError
from angr.state_plugins.plugin import SimStatePlugin
from pyvex.const import get_type_size
from pyvex.expr import op_arg_types

from ..model.contract import within
from ..model.isa import FLAG_WORD, FLAGS, Abi, place
from ..model.machine import CONSTANTS, EXIT, MISALIGNED_STACK, PUBLIC, STACK, UNEXPECTED_FLAGS, Check, Event, Exit, Load, Open, Store, merge_exits
from ..smt import floats
from ..smt import terms as t
from ..smt.terms import Term
from . import instructions as listing
from . import operations
from .instructions import NOTHING, Correction

#: The register in which VEX records which operation last set the flags.
FLAG_OPERATION = "cc_op"

#: Helper functions that angr models exactly, and the position of the argument
#: that holds the flag operation. A few have no such argument.
_HELPERS: dict[str, int | None] = {
    "amd64g_calculate_mmx_pmaddwd": None,
    "amd64g_calculate_RCL": None,
    "amd64g_calculate_RCR": None,
    "amd64g_calculate_condition": 1,
    "amd64g_calculate_rflags_all": 0,
    "amd64g_calculate_rflags_c": 0,
    "arm64g_calculate_condition": 0,
    "arm64g_calculate_flags_nzcv": 0,
    "arm64g_calculate_flag_n": 0,
    "arm64g_calculate_flag_z": 0,
    "arm64g_calculate_flag_c": 0,
    "arm64g_calculate_flag_v": 0,
}
#: The helper that puts all flags into the word that the processor keeps them in.
_ALL_FLAGS = {"x86_64": "amd64g_calculate_rflags_all", "aarch64": "arm64g_calculate_flags_nzcv"}


_LANES = r"(?:8|16|32|64)"
_COUNT = r"x(?:1|2|4|8|16|32)"
#: Integer operations that angr's engine computes exactly, on one number or lane by lane.
#: ``tests/lifting/test_operations.py`` proves the vector ones equal to definitions of our own.
FROM_ANGR = re.compile(
    rf"""Iop_(?:
    (?:Add|Sub|Mul|And|Or|Xor|Shl|Shr|Sar|CmpEQ|CmpNE|CmpNEZ|CasCmpEQ|CasCmpNE|ExpCmpNE|Not|Neg|Left)(?:8|16|32|64)
    | Cmp(?:LT|LE)(?:8|16|32|64)[SU] | Mull[SU](?:8|16|32|64) | MullU32 | MullS32
    | (?:DivMod(?:U|S)(?:64to32|128to64|32to32|64to64)) | Div[SU](?:32|64)
    | C[lt]z(?:Nat)?(?:32|64) | (?:And|Or|Xor|Not)1
    | (?:1|8|16|32)[SU]to(?:8|16|32|64) | (?:128|64|32|16)(?:HI)?to(?:64|32|16|8|1)
    | (?:8|16|32|64)HLto(?:16|32|64|128) | 32to1 | 64to1

    | (?:Add|Sub|Mul|Shl|Shr|Sar|ShlN|ShrN|SarN|CmpEQ|CmpNEZ|Abs|Clz|PopCount){_LANES}{_COUNT}
    | (?:CmpGT|Max|Min|MulHi|Mull|QAdd|QSub){_LANES}[SU]{_COUNT}
    | (?:And|Or|Xor|Not)V(?:128|256) | (?:Shl|Shr|Slice)V128
    | Interleave(?:HI|LO){_LANES}{_COUNT} | Cat(?:Odd|Even)Lanes{_LANES}{_COUNT} | (?:Dup|GetElem|SetElem){_LANES}{_COUNT}
    | QNarrowBin{_LANES}[SU]to{_LANES}[SU]{_COUNT} | Perm(?:8x8|8x16|32x4|32x8) | PermOrZero8x(?:8|16) | GetMSBs8x(?:8|16)
    | SetV128lo(?:32|64) | (?:32|64)UtoV128 | 64HLtoV128 | V128HLtoV256 | 64x4toV256
    | V128(?:HI)?to64 | V128to32 | V256to(?:V128|64)_\d | Reverse32sIn64_x2
    )""",
    re.VERBOSE,
)


class Refused(Exception):
    """An instruction is outside what this tool models."""

    def __init__(self, reason: str, address: int, detail: str = ""):
        super().__init__(f"{reason} at {address:#x}")
        self.reason = reason
        self.address = address
        #: More about it, such as the statement of VEX's code that nobody here vouches for.
        self.detail = detail


# --------------------------------------------------------------- translation

_BINARY: dict[str, Callable[[Term, Term], Term]] = {
    "__sub__": t.sub, "__floordiv__": t.udiv, "__mod__": t.urem, "SDiv": t.sdiv, "SMod": t.srem,
    "__lshift__": t.shl, "LShR": t.lshr, "__rshift__": t.ashr, "RotateLeft": t.rotate_left, "RotateRight": t.rotate_right,
    "__eq__": t.eq, "__ne__": t.ne,
    "ULT": t.ult, "ULE": t.ule, "UGT": t.ugt, "UGE": t.uge, "SLT": t.slt, "SLE": t.sle, "SGT": t.sgt, "SGE": t.sge,
}  # fmt: skip
#: These take any number of operands, and are associative.
_FOLDED: dict[str, Callable[[Term, Term], Term]] = {
    "__add__": t.add, "__mul__": t.mul, "__and__": t.bvand, "__or__": t.bvor, "__xor__": t.bvxor,
}  # fmt: skip


class Untranslatable(ValueError):
    """An expression has no counterpart in the proof language."""


class Translator:
    """Turns Claripy expressions into terms, operator by operator.

    Shared subexpressions stay shared. An operator or a variable that is not
    known here is an error and never a guess.
    """

    def __init__(self, widths: Mapping[str, int]):
        #: What each Claripy symbol stands for, usually a variable of that name.
        self.variables: dict[str, Term] = {name: t.var(name, bits) for name, bits in widths.items()}
        #: By identity. Claripy has one object per expression, as long as it is
        #: alive, and keeping it here keeps it alive.
        self._done: dict[int, tuple[object, Term]] = {}

    def symbol(self, prefix: str, term: Term) -> Any:
        """A Claripy symbol that stands for a term."""
        name = f"{prefix}{sum(known.startswith(prefix) for known in self.variables)}"
        self.variables[name] = term
        return claripy.BVS(name, term.sort, explicit_name=True)

    def __call__(self, expression: Any) -> Term:
        waiting = [expression]
        while waiting:
            node = waiting[-1]
            children = [a for a in node.args if isinstance(a, claripy.ast.Base)]
            if missing := [c for c in children if id(c) not in self._done]:
                waiting += missing
                continue
            waiting.pop()
            if id(node) not in self._done:
                self._done[id(node)] = node, self._translate(node, [self._done[id(c)][1] for c in children])
        return self._done[id(expression)][1]

    def _translate(self, node: Any, operands: list[Term]) -> Term:
        op, args = node.op, node.args
        if op in _BINARY and len(operands) == 2:
            return _BINARY[op](*operands)
        if op in _FOLDED and len(operands) >= 2:
            total = operands[0]
            for operand in operands[1:]:
                total = _FOLDED[op](total, operand)
            return total
        match op:
            case "BVV":
                return t.bv(args[0], args[1])
            case "BoolV":
                return t.boolean(args[0])
            case "BVS":
                known = self.variables.get(args[0])
                if known is None or known.sort != args[1]:
                    raise Untranslatable(f"unknown variable {args[0]} of {args[1]} bits")
                return known
            case "If":
                return t.ite(*operands)
            case "And":
                return t.and_(*operands)
            case "Or":
                return t.or_(*operands)
            case "Not":
                return t.not_(*operands)
            case "Extract":
                return t.extract(args[0], args[1], operands[0])
            case "Concat":
                return t.concat(*operands)
            case "ZeroExt":
                return t.zext(operands[0], node.length)
            case "SignExt":
                return t.sext(operands[0], node.length)
            case "__invert__":
                return t.bvnot(operands[0])
            case "__neg__":
                return t.neg(operands[0])
            case "Reverse":
                return t.concat(*(t.extract(i + 7, i, operands[0]) for i in range(0, node.length, 8)))
        raise Untranslatable(f"no translation for {op} with {len(args)} arguments")


# -------------------------------------------------------------------- memory


class SymbolicMemory(SimStatePlugin):
    """Memory as the ordered list of loads and stores so far (X47).

    It stands where angr's own memory would, and is asked for every access
    before any address is turned into a number. The list is an immutable tuple,
    so copies of a state share nothing that one of them could change.
    """

    def __init__(
        self,
        translate: Translator,
        constants: Callable[[int, int], bytes | None],
        stack: Term,
        start: int,
        events: tuple[Event, ...] = (),
        ordinary: Callable[[int, int], bool] = lambda address, size: False,
        frame: Collection[str] | None = (),
        corrections: Mapping[int, Correction] | None = None,
        tables: Callable[[Term], Collection[range]] = lambda address: (),
    ):
        super().__init__()
        self.translate = translate
        #: The contents of a range of the image that nothing can write, if it is one.
        self.constants = constants
        self.stack = stack
        self.start = start
        self.events = events
        #: Whether a range at a fixed address is memory like any other, because the contract says so.
        self.ordinary = ordinary
        #: Registers that may point into the function's own stack frame. None if that is memory like any other.
        self.frame = frozenset() if frame is None else frozenset((str(stack.param), *frame))
        #: Where the processor does something else than the lifted code says, by the address of the instruction.
        self.corrections = corrections or {}
        #: The tables of constants that an address may point into.
        self.tables = tables
        #: What an instruction that is about one bit works on.
        self.operand: Any = None
        #: The instructions whose address was looked at. All copies share them.
        self.looked_at: set[int] = set()

    @SimStatePlugin.memo
    def copy(self, _memo: object) -> SymbolicMemory:
        settings = self.ordinary, self.frame or None, self.corrections, self.tables
        fresh = SymbolicMemory(self.translate, self.constants, self.stack, self.start, self.events, *settings)
        fresh.operand, fresh.looked_at = self.operand, self.looked_at
        return fresh

    def merge(self, *_: object, **__: object) -> NoReturn:
        raise NotImplementedError("states with symbolic memory are never merged")

    def widen(self, _: object) -> NoReturn:
        raise NotImplementedError("states with symbolic memory are never widened")

    @property
    def correction(self) -> Correction:
        """What there is to know about the instruction that is being executed."""
        return self.corrections.get(self.state.scratch.ins_addr, NOTHING)

    def load(self, addr: Any, size: int, endness: str, condition: Any = None, **_: object) -> Any:
        """Read ``size`` bytes. If ``condition`` is false, the result means nothing."""
        here = self.correction
        if here.bit_number is None:
            return self._load(addr, here.widening * size, endness, condition)[8 * size - 1 : 0]  # X06, X07
        if here.word:  # X09, and X08 if there is none
            bits = 8 * here.word
            self.operand = self._load(addr - self._before(bits)[bits - 1 : 3].zero_extend(67 - bits), here.word, endness, condition)
        if 8 * size == len(self.operand):
            return self.operand
        return claripy.LShR(self.operand, self._before(len(self.operand)))[7:0]

    def _before(self, bits: int) -> Any:
        """How many bits of an operand lie before the byte with the bit that an instruction is about."""
        number = self.state.registers.load(*self.correction.bit_number)
        within = number[bits.bit_length() - 2 : 3]
        return claripy.Concat(claripy.BVV(0, bits - 3 - len(within)), within, claripy.BVV(0, 3))

    def _with_byte(self, value: Any) -> Any:
        """The operand of such an instruction with this byte in it."""
        bits, before = len(self.operand), self._before(len(self.operand))
        return self.operand & ~(claripy.BVV(0xFF, bits) << before) | value.zero_extend(bits - 8) << before

    def _load(self, addr: Any, size: int, endness: str, condition: Any) -> Any:
        guard = self._check(endness, condition)
        # The processor looks at the address first, and it faults on a constant as on everything else.
        self._expect_aligned(addr, size, guard)
        if addr.op == "BVV" and not self.ordinary(addr.args[0], size):
            return claripy.BVV(int.from_bytes(self._constant(addr.args[0], size), "little"), 8 * size)
        address, region = self.translate(addr), self._region(addr)
        tables = self.tables(address) if region == PUBLIC else ()
        if not tables:
            return self._read(address, size, region, guard)
        # Whether it is a constant or not depends on the address, so there are two loads, and one of them does not happen.
        inside = t.or_(*(t.ule(t.sub(address, t.bv(place.start, 64)), t.bv(len(place) - size, 64)) for place in tables if size <= len(place)))
        return self._read(address, size, CONSTANTS, t.and_(guard, inside)) | self._read(address, size, PUBLIC, t.and_(guard, t.not_(inside)))

    def _read(self, address: Term, size: int, region: str, guard: Term) -> Any:
        """Load from one memory. The result is zero if the guard is false."""
        name = f"load{sum(isinstance(e, Load) for e in self.events)}"
        self.translate.variables[name] = result = t.var(name, 8 * size)
        otherwise = None if guard is t.TRUE else t.bv(0, 8 * size)
        self._record(Load(self._here(), address, size, result, region, guard, otherwise, self._reached()))
        return claripy.BVS(name, 8 * size, explicit_name=True)

    def store(self, addr: Any, data: Any, endness: str, condition: Any = None, **_: object) -> None:
        here = self.correction
        if here.bit_number is not None:  # X08, X09
            self.operand = self._with_byte(data) if len(data) == 8 else data
            if not here.word:
                return
            bits = 8 * here.word
            addr, data = addr - self._before(bits)[bits - 1 : 3].zero_extend(67 - bits), self.operand
        guard = self._check(endness, condition)
        value = self.translate(data)
        if addr.op == "BVV" and not self.ordinary(addr.args[0], value.sort // 8):  # type: ignore[operator]
            raise Refused("store-to-fixed-address", self.state.scratch.ins_addr)
        self._expect_aligned(addr, value.sort // 8, guard)  # type: ignore[operator]
        self._record(Store(self._here(), self.translate(addr), value, self._region(addr), guard, self._reached()))

    def expect(self, condition: Term, fault: str, guard: Term = t.TRUE, *, granted: bool = False, signal: Signals = SIGSEGV) -> None:
        """Note that the processor faults here unless a condition holds, or that the contract grants the condition.

        If the guard is false, nothing happens here.
        """
        check = Check(self._here(), condition, fault, t.and_(self._reached(), guard), granted, signal)
        if condition is not t.TRUE and check.reached is not t.FALSE and check not in self.events:
            self._record(check)

    def open(self, usual: Term) -> Any:
        """A value that the manual leaves open, where the lifted code has ``usual``."""
        name = f"open{sum(isinstance(e, Open) for e in self.events)}"
        self.translate.variables[name] = result = t.var(name, usual.sort)
        self._record(Open(self._here(), result, usual, self._reached()))
        return claripy.BVS(name, usual.sort, explicit_name=True)

    def _expect_aligned(self, addr: Any, size: int, guard: Term) -> None:  # X05
        if (multiple := self.correction.alignment) > 1:
            bits = multiple.bit_length() - 1
            self.expect(t.eq(t.low(self.translate(addr), bits), t.bv(0, bits)), f"a {size}-byte access has to be aligned", guard)
            self.looked_at.add(self.state.scratch.ins_addr)

    def _check(self, endness: str, condition: Any) -> Term:
        if endness != "Iend_LE":
            raise Refused("big-endian-access", self.state.scratch.ins_addr)
        return t.TRUE if condition is None else self.translate(condition)

    def _constant(self, address: int, size: int) -> bytes:
        data = self.constants(address, size)
        if data is None:
            raise Refused("load-from-fixed-address", self.state.scratch.ins_addr)
        return data

    def _record(self, event: Event) -> None:
        self.events = (*self.events, event)

    def _here(self) -> str:
        return location(self.state.scratch.ins_addr, self.start)

    def _reached(self) -> Term:
        return self.translate(self.state.scratch.guard)

    def _region(self, addr: Any) -> str:
        """The region as far as this block can tell. The proof has to confirm it."""
        return STACK if self.frame & t.variables(self.translate(addr)).keys() else PUBLIC


def location(address: int, start: int) -> str:
    return f"+{address - start:#x}"


# -------------------------------------------------------------------- engine


@dataclass(frozen=True)
class _Leaving:
    """An exit as the engine reports it, in angr's own expressions."""

    at: int
    guard: Any
    #: An address, or the name of an unsupported behaviour.
    target: Any
    jumpkind: str
    registers: dict[str, Any]
    after: int


class RecordingEngine(HeavyVEXMixin):
    """angr's VEX engine, with every exit written down and nothing approximated."""

    def __init__(self, project: Any, abi: Abi, flag_operations: Collection[int | None], indices: Mapping[int, tuple[str, range]], two_nans: bool):
        super().__init__(project)
        self.abi = abi
        #: For some instructions by address, the index register and the values that the contract allows it to have there.
        self.indices = indices
        #: Whether both operands of an addition or a multiplication may be NaNs, and which of those have been seen.
        self.two_nans = two_nans
        self._combined: set[Term] = set()
        #: What the flag operation can be when the block starts. None stands for
        #: whatever the function's caller left there.
        self.flag_operations = flag_operations
        self.exits: list[_Leaving] = []
        #: Instructions that change fewer bytes of a register than VEX says, and how many.
        self.changes_at: Mapping[int, int] = {}
        #: The last instruction for which VEX wrote down that a misaligned address faults.
        self._can_fault: int | None = None
        #: The last instruction that turned an integer of 64 bits into a float, and that integer.
        self._converted: tuple[int, Any] = -1, None
        #: Instructions that exchange a register with memory.
        self.exchanges: set[int] = set()
        #: Whether what is written now is a result, and not a flag or the program counter.
        self._writes_result = False

        #: The bytes of VEX's register file that stand for something in this model.
        self.modelled = [range(self.arch.ip_offset, self.arch.ip_offset + 8)]
        for name in (*FLAGS, *(n for n in (*abi.registers, *abi.ignored) if n not in FLAGS)):
            offset, size = place(abi.isa, name)
            self.modelled.append(range(offset, offset + size))

    @property
    def correction(self) -> Correction:
        return self.state.memory.correction

    # ................................................................. exits

    def _handle_vex_stmt_IMark(self, stmt: Any) -> None:
        self._see_to_the_fault()
        super()._handle_vex_stmt_IMark(stmt)
        if self.state.scratch.ins_addr in self.indices:
            name, allowed = self.indices[self.state.scratch.ins_addr]
            index = self.state.memory.translate(self._register(name))
            self.state.memory.expect(within(index, allowed), f"{name} is not an index that the contract allows", granted=True)
        if self.correction.stack_is_base:  # X19
            stack = self._register(self.abi.stack_pointer)
            self._side_exit(stack[3:0] != 0, MISALIGNED_STACK, "Ijk_Boring")

    def _perform_vex_stmt_Exit(self, guard: Any, target: Any, jumpkind: str) -> None:  # X48
        # VEX writes some faults and a second try at an exchange (X20) as a jump back to the instruction itself.
        if jumpkind == "Ijk_SigSEGV":  # a misaligned address, and only for some instructions
            self._can_fault = self.state.scratch.ins_addr
            return
        if jumpkind == "Ijk_SigFPE_IntDiv" and self.correction.quotient:  # a division by zero, for which there is one at the division
            return
        if self.state.scratch.ins_addr in self.exchanges and (guard != 0).is_false():
            return
        self._side_exit(guard != 0, target, jumpkind)

    def _see_to_the_fault(self) -> None:
        """An instruction that can fault has ended. The memory must have looked at its address."""
        if self._can_fault is not None and self._can_fault not in self.state.memory.looked_at:
            raise Refused("alignment-check", self._can_fault)
        self._can_fault = None

    def _side_exit(self, guard: Any, target: Any, jumpkind: str) -> None:
        self._leave(guard, target, jumpkind)
        self.state.scratch.guard = claripy.And(self.state.scratch.guard, claripy.Not(guard))

    def _perform_vex_defaultexit(self, expr: Any, jumpkind: str) -> None:
        self._see_to_the_fault()
        self._leave(claripy.true(), expr, jumpkind)

    def _leave(self, guard: Any, target: Any, jumpkind: str) -> None:
        if jumpkind not in ("Ijk_Boring", "Ijk_Ret"):
            self._refuse(jumpkind.removeprefix("Ijk_").replace("_", "-").lower())
        registers = {name: self._register(name) for name in self.abi.registers}
        if jumpkind == "Ijk_Ret" and self.abi.flags_out:
            registers[FLAG_WORD] = self._perform_vex_expr_CCall(_ALL_FLAGS[self.abi.isa], "Ity_I64", [registers[name] for name in FLAGS])
        reached = claripy.And(self.state.scratch.guard, guard)
        self.exits.append(_Leaving(self.state.scratch.ins_addr, reached, target, jumpkind, registers, len(self.state.memory.events)))

    def _register(self, name: str) -> Any:
        return self.state.registers.load(*place(self.abi.isa, name))

    def _refuse(self, reason: str) -> NoReturn:
        raise Refused(reason, self.state.scratch.ins_addr)

    @property
    def statement(self) -> str:
        """The statement of VEX's code that is being executed."""
        at = self.stmt_idx
        return str(self.irsb.statements[at]) if isinstance(at, int) and 0 <= at < len(self.irsb.statements) else ""

    # ................................................................. flags

    def _perform_vex_expr_CCall(self, func_name: str, ty: Any, args: list, func: Any = None) -> Any:
        """Work out flags, one flag operation at a time.

        angr evaluates a helper only for a known flag operation, and for
        some symbolic ones it silently assumes one (X49). So give it known ones only.
        """
        if meaning := operations.HELPERS.get(func_name):
            return self._as_expression(meaning(*(self.state.memory.translate(a) for a in args)))
        if func_name not in _HELPERS:
            self._refuse(f"helper-{func_name}")
        position = _HELPERS[func_name]
        evaluate = super()._perform_vex_expr_CCall
        if position is None:
            return evaluate(func_name, ty, args)

        def each(operation: Any) -> Any:
            if operation.op == "If":
                condition, then, otherwise = operation.args
                return claripy.If(condition, each(then), each(otherwise))
            if operation.op != "BVV":
                self._refuse("flags-of-unknown-origin")
            return evaluate(func_name, ty, [*args[:position], operation, *args[position + 1 :]])

        operation = args[position]
        if FLAG_OPERATION not in operation.variables:
            return each(claripy.excavate_ite(operation))
        # The caller's flags may be carried along, but never tested: `lift`
        # refuses an instruction that tests a flag which might still be the
        # caller's. So what they are taken to be cannot matter.
        before = claripy.BVS(FLAG_OPERATION, 64, explicit_name=True)
        result = claripy.BVV(0, 64)
        for known in sorted(k for k in self.flag_operations if k is not None):
            now = claripy.replace(operation, before, claripy.BVV(known, 64))
            result = claripy.If(before == known, each(claripy.excavate_ite(now)), result)
        return result

    # ................................................ registers and operations

    def _handle_vex_stmt_Put(self, stmt: Any) -> None:
        self._audit(stmt.offset, listing.changed_bytes(self.correction, stmt.data.result_size(self.irsb.tyenv)), "writes")
        self._writes_result = not any(stmt.offset in place for place in self.modelled[: 1 + len(FLAGS)])
        super()._handle_vex_stmt_Put(stmt)

    def _perform_vex_stmt_Put(self, offset: Any, data: Any, **kwargs: Any) -> None:
        if (size := listing.changed_bytes(self.correction, len(data))) < len(data) // 8:  # X12, X13
            data = data[8 * size - 1 : 0]
        super()._perform_vex_stmt_Put(offset, self._unless_open(data) if self._writes_result else data, **kwargs)

    def _perform_vex_stmt_Store(self, addr: Any, data: Any, endness: str, **kwargs: Any) -> None:
        super()._perform_vex_stmt_Store(addr, self._unless_open(data), endness, **kwargs)

    def _unless_open(self, data: Any) -> Any:
        """The result of an instruction, or anything at all when the manual leaves it open (X14, X15)."""
        match self.correction.open:
            case "":
                return data
            case listing.EMPTY_SOURCE:  # the zero flag says so, and it is written first
                condition = self._register("cc_dep1")[6:6] == 1
            case listing.LONG_SHIFT:
                condition = claripy.UGT(self._register("cl")[4:0], len(data))
            case _:
                return self.state.memory.open(self.state.memory.translate(data))
        return claripy.If(condition, self.state.memory.open(self.state.memory.translate(data)), data)

    def _handle_vex_expr_Get(self, expr: Any) -> Any:
        self._audit(expr.offset, expr.result_size(self.irsb.tyenv) // 8, "reads")
        return super()._handle_vex_expr_Get(expr)

    def _audit(self, offset: int, size: int, verb: str) -> None:
        """Refuse to touch a part of the register file that no register here stands for."""
        if not any(offset in here and offset + size - 1 in here for here in self.modelled):
            self._refuse(f"{verb}-{self.arch.register_names.get(offset, f'state-{offset}')}")

    # Floating-point numbers are only ever bits here.
    def _handle_vex_const(self, const: Any) -> Any:
        if const.type in ("Ity_F32", "Ity_F64"):
            return claripy.BVV(struct.pack(">f" if const.type == "Ity_F32" else ">d", const.value))
        return super()._handle_vex_const(const)

    def _perform_vex_expr_Get(self, offset: Any, ty: str, **kwargs: Any) -> Any:
        return super()._perform_vex_expr_Get(offset, ty.replace("Ity_F", "Ity_I"), **kwargs)

    def _perform_vex_expr_Load(self, addr: Any, ty: str, endness: str, **kwargs: Any) -> Any:
        return super()._perform_vex_expr_Load(addr, ty.replace("Ity_F", "Ity_I"), endness, **kwargs)

    def _perform_vex_expr_Op(self, op: str, args: list) -> Any:
        here = self.state.scratch.ins_addr
        if op == "Iop_I64StoF64":
            self._converted = here, args[-1]
        elif op == "Iop_F64toF32" and self._converted[0] == here:
            # `cvtsi2ss` of 64 bits. VEX goes by way of a wider float and rounds twice. The processor rounds once (X18).
            op, args = "Iop_I64StoF32", [args[0], self._converted[1]]
        if self.correction.quotient and op.startswith("Iop_DivMod"):  # X11
            dividend, divisor = (self.state.memory.translate(a) for a in args)
            fits = operations.quotient_fits(op.startswith("Iop_DivModS"), self.correction.quotient, dividend, divisor)
            self.state.memory.expect(fits, "a division by zero, or a quotient that does not fit", signal=SIGFPE)
            if fits is t.FALSE:  # nothing comes after this, whatever the result
                return claripy.BVV(0, get_type_size(op_arg_types(op)[0]))
        if FROM_ANGR.fullmatch(op):
            try:
                return super()._perform_vex_expr_Op(op, args)
            except SimError:
                self._refuse(f"operation-{op.removeprefix('Iop_')}")
        fused = self.correction.fused
        if fused and fused[1] is not None and op.startswith("Iop_Neg"):  # X16, X17
            return args[0]
        meaning = operations.find(op)
        if meaning is None:
            self._refuse(f"operation-{op.removeprefix('Iop_')}")
        translate = self.state.memory.translate
        mode = translate(self._register("sseround")) if "sseround" in self.abi.registers else None
        result = meaning(operations.Machine(self.abi.isa, mode, fused), [translate(a) for a in args])
        if not self.two_nans:
            self._expect_numbers(result)
        return self._as_expression(result)

    def _expect_numbers(self, result: Term) -> None:
        """Note that the contract promises something about each new addition and multiplication."""
        for term in floats.commutative(result):
            _, a, b = term.args
            if a is not b and term not in self._combined:
                self._combined.add(term)
                self.state.memory.expect(floats.at_most_one_nan(a, b), "the contract allows only one of two operands to be a NaN", granted=True)

    def _as_expression(self, result: Term) -> Any:
        """A term for angr to carry along: a symbol that stands for it, unless it is a number."""
        return claripy.BVV(result.value, result.sort) if result.is_const else self.state.memory.translate.symbol("vector", result)

    # ............................................................ refusals

    def _perform_vex_stmt_Dirty_call(self, func_name: str, ty: Any, args: list, func: Any = None) -> Any:
        self._refuse(f"helper-{func_name}")

    def _handle_vex_stmt_LLSC(self, stmt: Any) -> None:
        self._refuse("exclusive-access")

    def _handle_vex_stmt_CAS(self, stmt: Any) -> None:
        """The store of an exchange (X20). VEX has just loaded the old value, and nothing else runs that could have changed it."""
        if stmt.dataHi is not None:
            self._refuse("atomic-access")
        self.exchanges.add(self.state.scratch.ins_addr)
        address, new, old = (self._handle_vex_expr(e) for e in (stmt.addr, stmt.dataLo, stmt.expdLo))
        self._perform_vex_stmt_Store(address, new, stmt.endness)
        self._perform_vex_stmt_WrTmp(stmt.oldLo, old)

    def _handle_vex_stmt_PutI(self, stmt: Any) -> None:
        self._refuse("indexed-register")

    # angr evaluates the last three to a constant zero.
    def _refuse_expression(self, expr: Any) -> Any:
        self._refuse(f"expression-{type(expr).__name__}")

    _handle_vex_expr_GetI = _refuse_expression
    _handle_vex_expr_GSPTR = _refuse_expression
    _handle_vex_expr_VECRET = _refuse_expression
    _handle_vex_expr_Binder = _refuse_expression


# --------------------------------------------------------------- whole blocks


@dataclass(frozen=True)
class Effect:
    """The transfer function of one block."""

    events: tuple[Event, ...]
    exits: tuple[Exit, ...]
    #: What the flag operation can be on the way out, for each target.
    flag_operations: dict[str, frozenset[int | None]]


def fresh_state(project: Any, abi: Abi, memory: SymbolicMemory) -> Any:
    """A state in which every register is a symbol with the register's name."""
    state = SimState(project=project, mode="symbolic", options={sim_options.DO_CCALLS}, plugins={"memory": memory})
    for name, bits in (*abi.registers.items(), *((name, 8 * place(abi.isa, name)[1]) for name in abi.ignored)):
        value = claripy.BVS(name, bits, explicit_name=True)
        # VEX keeps vector registers with their lowest byte first.
        state.registers.store(place(abi.isa, name)[0], value, endness=project.arch.register_endness)
    return state


def execute(
    project: Any,
    abi: Abi,
    irsb: Any,
    code: range,
    constants: Callable[[int, int], bytes | None],
    flag_operations: Collection[int | None],
    *,
    ordinary: Callable[[int, int], bool] = lambda address, size: False,
    frame: Collection[str] | None = (),
    corrections: Mapping[int, Correction] | None = None,
    tables: Callable[[Term], Collection[range]] = lambda address: (),
    indices: Mapping[int, tuple[str, range]] | None = None,
    two_nans: bool = True,
) -> Effect:
    """Run one block of the function that occupies ``code``, from an arbitrary state."""
    translate = Translator({**abi.registers, **{name: 8 * place(abi.isa, name)[1] for name in abi.ignored}})
    memory = SymbolicMemory(translate, constants, translate.variables[abi.stack_pointer], code.start, (), ordinary, frame, corrections, tables)
    engine = RecordingEngine(project, abi, flag_operations, indices or {}, two_nans)
    try:
        outcome = engine.process(fresh_state(project, abi, memory), irsb=irsb, force_addr=irsb.addr)
    except Refused as problem:
        problem.detail = problem.detail or engine.statement
        raise
    if not outcome.processed or not engine.exits:
        raise Refused("engine-gave-up", irsb.addr)
    final = engine.state.memory
    before = translate.variables[FLAG_OPERATION]
    exits = []
    operations: dict[str, frozenset[int | None]] = {}
    for leaving in engine.exits:
        target = _target(leaving, code)
        returned = {"pc": translate(leaving.target)} if target == EXIT else {}
        now = {name: translate(value) for name, value in leaving.registers.items()}
        changed = {name: value for name, value in now.items() if value is not translate.variables.get(name)}
        exits.append(Exit(translate(leaving.guard), target, changed | returned, leaving.after))
        found = _constants(now[FLAG_OPERATION], before, flag_operations)
        operations[target] = operations.get(target, frozenset()) | found
    if used := [name for name in abi.ignored if _uses(name, final.events, exits)]:
        raise Refused(f"reads-{used[0]}", irsb.addr)
    if _uses(FLAG_OPERATION, final.events, exits) and None not in flag_operations:
        # Which operations may have set the flags is this lifter's own finding.
        # An extra exit makes the proof confirm it.
        expected = t.or_(*(t.eq(before, t.bv(k, 64)) for k in flag_operations if k is not None))
        exits = [Exit(t.and_(expected, e.guard), e.target, e.registers, e.after) for e in exits]
        exits.append(Exit(t.not_(expected), f"{UNEXPECTED_FLAGS}@{location(irsb.addr, code.start)}", {}, 0))
    return Effect(final.events, merge_exits(exits), operations)


def _uses(name: str, events: Iterable[Event], exits: Iterable[Exit]) -> bool:
    """Whether what a block does depends on something at its start."""
    roots = [leave.guard for leave in exits] + [value for leave in exits for value in leave.registers.values()]
    roots += [term for event in events for term in event.terms]
    return name in t.variables(*roots)


def _target(leaving: _Leaving, code: range) -> str:
    """The location that an exit leads to."""
    if leaving.jumpkind == "Ijk_Ret":
        return EXIT
    if isinstance(leaving.target, str):
        return f"{leaving.target}@{location(leaving.at, code.start)}"
    if leaving.target.op != "BVV":
        raise Refused("indirect-jump", leaving.at)
    address = leaving.target.args[0]
    if address not in code:
        return f"!leaves-the-function@{location(leaving.at, code.start)}"
    return location(address, code.start)


def _constants(operation: Term, before: Term, known: Collection[int | None]) -> frozenset[int | None]:
    """Every value a flag operation can have, given what it can be before."""
    if operation is before:
        return frozenset(known)
    if operation.is_const:
        assert isinstance(operation.param, int)
        return frozenset((operation.param,))
    if operation.op == "ite":
        return _constants(operation.args[1], before, known) | _constants(operation.args[2], before, known)
    raise Untranslatable("the flag operation is not one of a few constants")
