"""x86-64 instructions that VEX cannot decode, written down as VEX code of our own.

There are three: ``lea`` into a register of 16 bits, ``pop`` in the encoding that can also
name memory, if it moves 16 bits or its target is a register after all, and ``movq`` between
two vector registers in the encoding of a store. pyvex asks this module for any instruction
that VEX gives up on. What comes out goes the same way as VEX's own code: it is audited
against Capstone's account, executed by angr, and tested next to a processor.

``docs/exceptions.md`` has an example of each, under the number in the comment.
"""

from __future__ import annotations

import functools
from typing import Any

from pyvex import lifting
from pyvex.const import vex_int_class
from pyvex.errors import LiftingException
from pyvex.lifting.lifter import Lifter
from pyvex.lifting.util import JumpKind, Type
from pyvex.lifting.util.vex_helper import IRSBCustomizer

from ..model.isa import place
from .instructions import NO_INDEX

_REGISTER, _MEMORY = 1, 3
_WORD = {2: Type.int_16, 8: Type.int_64}


class Undecoded(Lifter):
    """Writes the VEX code of one instruction. pyvex goes on with VEX after it."""

    REQUIRE_DATA_PY = True

    def _lift(self) -> Any:
        line = next(self.arch.capstone.disasm(bytes(self.data[: self.max_bytes]), self.addr, 1), None)
        meaning = _MEANINGS.get(line.mnemonic) if line else None
        if line is None or meaning is None or line.prefix[0] or line.prefix[1]:  # no lock and no segment
            raise LiftingException("nothing is known about this instruction")
        code = IRSBCustomizer(self.irsb)
        code.imark(line.address, line.size)
        meaning(code, line)
        after = vex_int_class(64)(line.address + line.size)
        self.irsb.next, self.irsb.jumpkind = code.mkconst(after.value, after.type), JumpKind.NoDecode
        return self.irsb


def _get(code: IRSBCustomizer, name: str, kind: str) -> Any:
    return code.rdreg(place("x86_64", name)[0], kind)


def _put(code: IRSBCustomizer, name: str, value: Any) -> None:
    code.put(value, place("x86_64", name)[0])


def _number(code: IRSBCustomizer, value: int) -> Any:
    return code.mkconst(value % 2**64, Type.int_64)


def _address(code: IRSBCustomizer, line: Any, operand: Any) -> Any:
    """The address of an operand in memory, or what ``lea`` takes for one."""
    at = operand.mem
    total = _number(code, at.disp)
    if at.base:
        name = line.reg_name(at.base)
        total = code.op_add(_number(code, line.address + line.size) if name in ("rip", "eip") else _get(code, name, Type.int_64), total)
    if (index := line.reg_name(at.index) if at.index else None) not in NO_INDEX:
        scale = code.mkconst(at.scale.bit_length() - 1, Type.int_8)
        total = code.op_add(total, code.op_shl(_get(code, index, Type.int_64), scale))
    return total if line.addr_size == 8 else code.cast_to(code.cast_to(total, Type.int_32), Type.int_64)


def _lea(code: IRSBCustomizer, line: Any) -> None:  # X01
    target, source = line.operands
    if target.size != 2:
        raise LiftingException("VEX knows this one")
    _put(code, line.reg_name(target.reg), code.cast_to(_address(code, line, source), Type.int_16))


def _pop(code: IRSBCustomizer, line: Any) -> None:  # X02
    target = line.operands[0]
    top = _get(code, "rsp", Type.int_64)
    value = code.load(top, _WORD[target.size])
    # An address that is relative to the stack pointer counts from the new one, and `pop rsp` ends with the loaded value.
    _put(code, "rsp", code.op_add(top, _number(code, target.size)))
    if target.type == _REGISTER:
        _put(code, line.reg_name(target.reg), value)
    else:
        code.store(_address(code, line, target), value)


def _movq(code: IRSBCustomizer, line: Any) -> None:  # X03
    target, source = line.operands
    if target.type != _REGISTER or source.type != _REGISTER or not line.reg_name(target.reg).startswith("xmm"):
        raise LiftingException("VEX knows this one")
    low = _get(code, line.reg_name(source.reg), Type.int_64)
    _put(code, line.reg_name(target.reg), code.op_unary(lambda _: "Iop_64UtoV128")(low))


_MEANINGS = {"lea": _lea, "pop": _pop, "movq": _movq}


@functools.cache
def install() -> None:
    """Have pyvex ask this module, once and for all."""
    lifting.register(Undecoded, "AMD64")
