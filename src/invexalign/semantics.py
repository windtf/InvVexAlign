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

The results are :class:`~invexalign.machine.Block` objects, which no longer
depend on angr.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass
from typing import Any, NoReturn

from angr import SimState, claripy, sim_options
from angr.engines.vex.heavy.heavy import HeavyVEXMixin
from angr.state_plugins.plugin import SimStatePlugin

from . import terms as t
from .isa import Abi
from .machine import EXIT, MISALIGNED_STACK, PUBLIC, STACK, UNEXPECTED_FLAGS, Exit, Load, Store, merge_exits
from .terms import Term

#: The register in which VEX records which operation last set the flags.
FLAG_OPERATION = "cc_op"

#: Helper functions that angr models exactly, and the position of the argument
#: that holds the flag operation.
_HELPERS = {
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


class Refused(Exception):
    """An instruction is outside what this tool models."""

    def __init__(self, reason: str, address: int):
        super().__init__(f"{reason} at {address:#x}")
        self.reason = reason
        self.address = address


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

    def __init__(self, variables: Iterable[str]):
        self.variables = {name: t.var(name, 64) for name in variables}
        #: By identity. Claripy has one object per expression, as long as it is
        #: alive, and keeping it here keeps it alive.
        self._done: dict[int, tuple[object, Term]] = {}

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
    """Memory as the ordered list of loads and stores so far.

    It stands where angr's own memory would, and is asked for every access
    before any address is turned into a number. The list is an immutable tuple,
    so copies of a state share nothing that one of them could change.
    """

    def __init__(self, translate: Translator, constants: Callable[[int, int], bytes | None], stack: Term, start: int, events: tuple[Load | Store, ...] = ()):
        super().__init__()
        self.translate = translate
        #: The contents of a range of the image that nothing can write, if it is one.
        self.constants = constants
        self.stack = stack
        self.start = start
        self.events = events

    @SimStatePlugin.memo
    def copy(self, _memo: object) -> SymbolicMemory:
        return SymbolicMemory(self.translate, self.constants, self.stack, self.start, self.events)

    def merge(self, *_: object, **__: object) -> NoReturn:
        raise NotImplementedError("states with symbolic memory are never merged")

    def widen(self, _: object) -> NoReturn:
        raise NotImplementedError("states with symbolic memory are never widened")

    def load(self, addr: Any, size: int, endness: str, condition: Any = None, **_: object) -> Any:
        """Read ``size`` bytes. If ``condition`` is false, the result means nothing."""
        guard = self._check(endness, condition)
        if addr.op == "BVV":
            return claripy.BVV(int.from_bytes(self._constant(addr.args[0], size), "little"), 8 * size)
        name = f"load{sum(isinstance(e, Load) for e in self.events)}"
        self.translate.variables[name] = result = t.var(name, 8 * size)
        otherwise = None if guard is t.TRUE else t.bv(0, 8 * size)
        self._record(Load(self._here(), self.translate(addr), size, result, self._region(addr), guard, otherwise, self._reached()))
        return claripy.BVS(name, 8 * size, explicit_name=True)

    def store(self, addr: Any, data: Any, endness: str, condition: Any = None, **_: object) -> None:
        guard = self._check(endness, condition)
        if addr.op == "BVV":
            raise Refused("store-to-fixed-address", self.state.scratch.ins_addr)
        self._record(Store(self._here(), self.translate(addr), self.translate(data), self._region(addr), guard, self._reached()))

    def _check(self, endness: str, condition: Any) -> Term:
        if endness != "Iend_LE":
            raise Refused("big-endian-access", self.state.scratch.ins_addr)
        return t.TRUE if condition is None else self.translate(condition)

    def _constant(self, address: int, size: int) -> bytes:
        data = self.constants(address, size)
        if data is None:
            raise Refused("load-from-fixed-address", self.state.scratch.ins_addr)
        return data

    def _record(self, event: Load | Store) -> None:
        self.events = (*self.events, event)

    def _here(self) -> str:
        return location(self.state.scratch.ins_addr, self.start)

    def _reached(self) -> Term:
        return self.translate(self.state.scratch.guard)

    def _region(self, addr: Any) -> str:
        """The region as far as this block can tell. The proof has to confirm it."""
        return STACK if self.stack.param in t.variables(self.translate(addr)) else PUBLIC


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

    def __init__(self, project: Any, abi: Abi, flag_operations: Collection[int | None]):
        super().__init__(project)
        self.abi = abi
        #: What the flag operation can be when the block starts. None stands for
        #: whatever the function's caller left there.
        self.flag_operations = flag_operations
        #: Instructions that trap if the stack pointer is not a multiple of 16.
        self.aligned_stack_at: frozenset[int] = frozenset()
        self.exits: list[_Leaving] = []

    # ................................................................. exits

    def _handle_vex_stmt_IMark(self, stmt: Any) -> None:
        super()._handle_vex_stmt_IMark(stmt)
        if stmt.addr in self.aligned_stack_at:
            stack = self._register(self.abi.stack_pointer)
            self._side_exit(stack[3:0] != 0, MISALIGNED_STACK, "Ijk_Boring")

    def _perform_vex_stmt_Exit(self, guard: Any, target: Any, jumpkind: str) -> None:
        self._side_exit(guard != 0, target, jumpkind)

    def _side_exit(self, guard: Any, target: Any, jumpkind: str) -> None:
        self._leave(guard, target, jumpkind)
        self.state.scratch.guard = claripy.And(self.state.scratch.guard, claripy.Not(guard))

    def _perform_vex_defaultexit(self, expr: Any, jumpkind: str) -> None:
        self._leave(claripy.true(), expr, jumpkind)

    def _leave(self, guard: Any, target: Any, jumpkind: str) -> None:
        if jumpkind not in ("Ijk_Boring", "Ijk_Ret"):
            self._refuse(jumpkind.removeprefix("Ijk_").replace("_", "-").lower())
        registers = {name: self._register(name) for name in self.abi.registers}
        reached = claripy.And(self.state.scratch.guard, guard)
        self.exits.append(_Leaving(self.state.scratch.ins_addr, reached, target, jumpkind, registers, len(self.state.memory.events)))

    def _register(self, name: str) -> Any:
        offset, size = self.arch.registers[name]
        return self.state.registers.load(offset, size)

    def _refuse(self, reason: str) -> NoReturn:
        raise Refused(reason, self.state.scratch.ins_addr)

    # ................................................................. flags

    def _perform_vex_expr_CCall(self, func_name: str, ty: Any, args: list, func: Any = None) -> Any:
        """Work out flags, one flag operation at a time.

        angr evaluates a helper only for a known flag operation, and for
        some symbolic ones it silently assumes one. So give it known ones only.
        """
        if func_name not in _HELPERS:
            self._refuse(f"helper-{func_name}")
        position = _HELPERS[func_name]
        evaluate = super()._perform_vex_expr_CCall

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

    # ............................................................ refusals

    def _perform_vex_stmt_Dirty_call(self, func_name: str, ty: Any, args: list, func: Any = None) -> Any:
        self._refuse(f"helper-{func_name}")

    def _handle_vex_stmt_LLSC(self, stmt: Any) -> None:
        self._refuse("exclusive-access")

    def _handle_vex_stmt_CAS(self, stmt: Any) -> None:
        self._refuse("atomic-access")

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

    events: tuple[Load | Store, ...]
    exits: tuple[Exit, ...]
    #: What the flag operation can be on the way out, for each target.
    flag_operations: dict[str, frozenset[int | None]]


def fresh_state(project: Any, abi: Abi, memory: SymbolicMemory) -> Any:
    """A state in which every register is a symbol with the register's name."""
    state = SimState(project=project, mode="symbolic", options={sim_options.DO_CCALLS}, plugins={"memory": memory})
    for name in abi.registers:
        offset, size = project.arch.registers[name]
        assert size == 8, name
        state.registers.store(offset, claripy.BVS(name, 64, explicit_name=True))
    return state


def execute(
    project: Any,
    abi: Abi,
    irsb: Any,
    code: range,
    constants: Callable[[int, int], bytes | None],
    flag_operations: Collection[int | None],
    aligned_stack_at: Iterable[int] = (),
) -> Effect:
    """Run one block of the function that occupies ``code``, from an arbitrary state."""
    translate = Translator(abi.registers)
    memory = SymbolicMemory(translate, constants, translate.variables[abi.stack_pointer], code.start)
    engine = RecordingEngine(project, abi, flag_operations)
    engine.aligned_stack_at = frozenset(aligned_stack_at)
    outcome = engine.process(fresh_state(project, abi, memory), irsb=irsb, force_addr=irsb.addr)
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
        changed = {name: value for name, value in now.items() if value is not translate.variables[name]}
        exits.append(Exit(translate(leaving.guard), target, changed | returned, leaving.after))
        found = _constants(now[FLAG_OPERATION], before, flag_operations)
        operations[target] = operations.get(target, frozenset()) | found
    if _depends_on(before, final.events, exits) and None not in flag_operations:
        # Which operations may have set the flags is this lifter's own finding.
        # An extra exit makes the proof confirm it.
        expected = t.or_(*(t.eq(before, t.bv(k, 64)) for k in flag_operations if k is not None))
        exits = [Exit(t.and_(expected, e.guard), e.target, e.registers, e.after) for e in exits]
        exits.append(Exit(t.not_(expected), f"{UNEXPECTED_FLAGS}@{location(irsb.addr, code.start)}", {}, 0))
    return Effect(final.events, merge_exits(exits), operations)


def _depends_on(before: Term, events: Iterable[Load | Store], exits: Iterable[Exit]) -> bool:
    """Whether what a block does depends on the flag operation at its start."""
    roots = [leave.guard for leave in exits] + [value for leave in exits for value in leave.registers.values()]
    for event in events:
        roots += [event.address, event.guard, event.reached] + ([event.value] if isinstance(event, Store) else [])
    return before.param in t.variables(*roots)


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
