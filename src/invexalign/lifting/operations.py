"""VEX operations for which angr's engine has no meaning, or not the right one.

Integer operations, on one number or on the lanes of a vector, mean what angr says
(``semantics.FROM_ANGR``). Two kinds are left for this file:

* Vector operations that angr does not know, such as averages and most of the narrowing ones (X41).
* Floating point. angr rounds to the nearest number whatever the processor's
  control register says (X43), turns the sign of a NaN around (X44), and makes 0 of a number
  that is too large for an integer (X45). Some operations it does not know (X46).

The numbers are those of the examples in ``docs/exceptions.md``.

The lifter refuses operations that neither this module nor angr supports.
``tests/lifting/test_operations.py`` checks which operations the instruction samples use.
``tests/lifting/test_instructions.py`` compares the results with a processor or an emulator.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ..smt import floats
from ..smt import terms as t
from ..smt.terms import Term

# ----------------------------------------------------------------------- lanes


def split(value: Term, width: int) -> list[Term]:
    """The lanes of a vector, lowest first."""
    assert isinstance(value.sort, int)
    return [t.extract(at + width - 1, at, value) for at in range(0, value.sort, width)]


def join(lanes: Sequence[Term]) -> Term:
    """A vector from its lanes, lowest first."""
    return t.concat(*reversed(lanes))


def _each(width: int, function: Callable[..., Term], *vectors: Term) -> Term:
    return join([function(*lanes) for lanes in zip(*(split(v, width) for v in vectors), strict=True)])


def _mask(condition: Term, width: int) -> Term:
    return t.ite(condition, t.bv(-1, width), t.bv(0, width))


def _saturate(value: Term, from_signed: bool, width: int, to_signed: bool) -> Term:
    """Clamp a wide number into ``width`` bits."""
    assert isinstance(value.sort, int)
    lowest = -(1 << width - 1) if to_signed else 0
    highest = (1 << width - 1) - 1 if to_signed else (1 << width) - 1
    top = t.bv(highest, value.sort)
    clamped = t.ite((t.slt if from_signed else t.ult)(top, value), top, value)
    if from_signed:
        bottom = t.bv(lowest, value.sort)
        clamped = t.ite(t.slt(value, bottom), bottom, clamped)
    return t.low(clamped, width)


def _average(a: Term, b: Term) -> Term:
    width = a.sort
    assert isinstance(width, int)
    total = t.add(t.add(t.zext(a, width + 1), t.zext(b, width + 1)), t.bv(1, width + 1))
    return t.extract(width, 1, total)


def _count_ones(value: Term) -> Term:
    width = value.sort
    assert isinstance(width, int)
    total = t.bv(0, width)
    for n in range(width):
        total = t.add(total, t.zext(t.extract(n, n, value), width))
    return total


def _leading_zeros(value: Term) -> Term:
    width = value.sort
    assert isinstance(width, int)
    count = t.bv(width, width)
    for n in range(width):
        count = t.ite(t.eq(t.extract(n, n, value), t.bv(1, 1)), t.bv(width - 1 - n, width), count)
    return count


def _leading_signs(value: Term) -> Term:
    """How many bits after the first one are equal to it."""
    width = value.sort
    assert isinstance(width, int)
    return t.sub(_leading_zeros(t.bvxor(value, t.ashr(value, t.bv(1, width)))), t.bv(1, width))


def _by_signed_amount(signed: bool, value: Term, amount: Term) -> Term:
    """Shift left, or right if the amount is negative. Only its low byte counts."""
    width = value.sort
    assert isinstance(width, int)
    amount = t.sext(t.low(amount, 8), max(width, 9))
    left, right = t.shl(t.zext(value, amount.sort), amount), t.neg(amount)  # type: ignore[arg-type]
    shifted = (t.ashr if signed else t.lshr)((t.sext if signed else t.zext)(value, amount.sort), right)  # type: ignore[arg-type]
    return t.low(t.ite(t.slt(amount, t.bv(0, amount.sort)), shifted, left), width)  # type: ignore[arg-type]


# --------------------------------------------------------------------- floats

_COMPARE: dict[str, Callable[[Term, Term], Term]] = {
    "EQ": floats.equal, "LT": floats.less, "LE": floats.less_or_equal, "UN": floats.unordered,
}  # fmt: skip


def _compared(a: Term, b: Term) -> Term:
    """VEX's code for how two numbers compare."""
    unordered, less, equal = (function(a, b) for function in (floats.unordered, floats.less, floats.equal))
    return t.ite(unordered, t.bv(0x45, 32), t.ite(less, t.bv(0x01, 32), t.ite(equal, t.bv(0x40, 32), t.bv(0, 32))))


def _narrowest(a: Term, b: Term) -> tuple[Term, Term]:
    """Widening two numbers does not change how they compare."""
    if a.op == b.op == "apply" and a.param == b.param == "float32-to-float64":
        return a.args[0], b.args[0]
    return a, b


@dataclass(frozen=True)
class Machine:
    """What a floating-point operation depends on besides its operands."""

    isa: str
    #: The rounding mode in the processor's control register. Only x86 needs it:
    #: there, VEX does not say that arithmetic uses it.
    mode: Term | None = None
    #: Whether a multiplication with an addition changes the sign of the product, and of the other summand. None if the lifted code says so.
    negated: tuple[bool, bool | None] | None = None

    def rounding(self, stated: Term | None) -> Term:
        chosen = self.mode if self.mode is not None else stated
        if chosen is None:
            raise ValueError("the rounding mode is not known")
        return t.low(chosen, floats.MODE_BITS)

    def smaller(self, a: Term, b: Term) -> Term:
        """x86's minimum. The second operand wins if they are equal or if one is a NaN."""
        return t.ite(floats.less(a, b), a, b)

    def larger(self, a: Term, b: Term) -> Term:
        return t.ite(floats.less(b, a), a, b)


def _stated(mode: Term) -> Term:
    return t.low(mode, floats.MODE_BITS)


# ----------------------------------------------------------------- dispatching

Handler = Callable[..., Term]
_TABLE: list[tuple[re.Pattern[str], Handler]] = []


def _operation(pattern: str) -> Callable[[Handler], Handler]:
    """Register the meaning of every operation whose whole name fits a pattern."""

    def register(handler: Handler) -> Handler:
        _TABLE.append((re.compile(pattern), handler))
        return handler

    return register


def find(name: str) -> Callable[[Machine, Sequence[Term]], Term] | None:
    """The meaning of a VEX operation, or None if it is not one of these."""
    for pattern, handler in _TABLE:
        if match := pattern.fullmatch(name.removeprefix("Iop_")):
            return lambda machine, operands, handler=handler, match=match: handler(machine, *match.groups(), *operands)
    return None


@_operation("Avg(8(?!Ux8)|16)Ux(?:8|16|32)")
def _averages(_: Machine, width: str, a: Term, b: Term) -> Term:
    return _each(int(width), _average, a, b)


@_operation("Sh(8|16|32|64)([SU])x(?:2|4|8|16)")
def _shifted_by_lanes(_: Machine, width: str, sign: str, a: Term, b: Term) -> Term:
    return _each(int(width), lambda x, y: _by_signed_amount(sign == "S", x, y), a, b)


@_operation("Cnt8x16")
def _ones(_: Machine, a: Term) -> Term:
    return _each(8, _count_ones, a)


@_operation("Cls(8(?=x16)|16(?=x8)|32)x(?:4|8|16)")
def _signs(_: Machine, width: str, a: Term) -> Term:
    return _each(int(width), _leading_signs, a)


@_operation("NarrowUn(16|32|64)to(?:8|16|32)x(?:2|4|8)")
def _narrow(_: Machine, width: str, a: Term) -> Term:
    return _each(int(width), lambda lane: t.low(lane, int(width) // 2), a)


@_operation("QNarrowUn(16|32|64)([SU])to(?:8|16|32)([SU])x(?:2|4|8)")
def _saturating_narrow(_: Machine, width: str, old: str, new: str, a: Term) -> Term:
    return _each(int(width), lambda lane: _saturate(lane, old == "S", int(width) // 2, new == "S"), a)


@_operation("Reverse(1sIn8_x16|8sIn16_x8|8sIn32_x4|8sIn64_x2|16sIn32_x4|16sIn64_x2)")
def _reversed(_: Machine, which: str, a: Term) -> Term:
    small, large = map(int, re.findall(r"\d+", which)[:2])
    return _each(large, lambda lane: join(split(lane, small)[::-1]), a)


@_operation("ZeroHI(64|96|112|120)ofV128")
def _high_part_cleared(_: Machine, width: str, a: Term) -> Term:
    return t.zext(t.low(a, 128 - int(width)), 128)


# ............................................................ floating point


@_operation("(Add|Sub|Mul|Div)(32|64)F0x[24]")
def _scalar_in_vector(machine: Machine, name: str, width: str, a: Term, b: Term) -> Term:
    lanes, others = split(a, int(width)), split(b, int(width))
    return join([floats.arithmetic(machine.isa, name.lower(), machine.rounding(None), lanes[0], others[0]), *lanes[1:]])


@_operation("Sqrt(32|64)F0x[24]")
def _scalar_root(machine: Machine, width: str, a: Term) -> Term:
    lanes = split(a, int(width))
    return join([floats.arithmetic(machine.isa, "sqrt", machine.rounding(None), lanes[0]), *lanes[1:]])


@_operation("(Add|Sub|Mul|Div)(32(?=Fx[48])|64(?=Fx[24]))Fx[248]")
def _vector_arithmetic(machine: Machine, name: str, width: str, mode: Term, a: Term, b: Term) -> Term:
    return _each(int(width), lambda x, y: floats.arithmetic(machine.isa, name.lower(), machine.rounding(mode), x, y), a, b)


@_operation("Sqrt(32|64)Fx[248]")
def _vector_root(machine: Machine, width: str, *operands: Term) -> Term:
    """VEX leaves out the rounding mode for registers of 256 bits."""
    mode = machine.rounding(operands[0] if len(operands) == 2 else None)
    return _each(int(width), lambda x: floats.arithmetic(machine.isa, "sqrt", mode, x), operands[-1])


@_operation("(Recip|RSqrt)Est32F(0?)x[48]")
def _estimate(machine: Machine, name: str, lowest: str, a: Term) -> Term:
    """An approximation of 1/x or of 1/sqrt(x), which each kind of processor makes in its own way."""
    if machine.isa != "x86_64":
        raise ValueError("only x86's estimates are known")
    lanes = split(a, 32)
    found = [floats.arithmetic(machine.isa, name.lower(), machine.rounding(None), x) for x in lanes[: 1 if lowest else None]]
    return join([*found, *lanes[len(found) :]])


def _negated_number(x: Term) -> Term:
    """What a multiplication with an addition subtracts. A NaN comes out as it went in (X16, X17)."""
    return t.ite(floats.is_nan(x), x, floats.negated(x))


@_operation("MAddF(32|64)")
def _fused(machine: Machine, width: str, mode: Term, a: Term, b: Term, c: Term) -> Term:
    product, summand = machine.negated or (False, False)
    a, c = (_negated_number(x) if changes else x for x, changes in ((a, product), (c, summand)))
    return floats.arithmetic(machine.isa, "fma", machine.rounding(mode), a, b, c)


@_operation("Cmp(EQ|LT|LE|UN)(32(?=F0?x4)|64)F(0?)x[24]")
def _float_comparison(_: Machine, name: str, width: str, lowest: str, a: Term, b: Term) -> Term:
    w = int(width)
    lanes = [_mask(_COMPARE[name](x, y), w) for x, y in zip(split(a, w), split(b, w), strict=True)]
    return join([lanes[0], *split(a, w)[1:]] if lowest else lanes)


@_operation("(Min|Max)(32(?=F0?x[48])|64)F(0?)x[248]")
def _float_choice(machine: Machine, name: str, width: str, lowest: str, a: Term, b: Term) -> Term:
    if machine.isa != "x86_64":
        raise ValueError("only x86's minimum and maximum are known")
    w = int(width)
    choose = machine.smaller if name == "Min" else machine.larger
    lanes = [choose(x, y) for x, y in zip(split(a, w), split(b, w), strict=True)]
    return join([lanes[0], *split(a, w)[1:]] if lowest else lanes)


@_operation("CmpF64")
def _float_order(_: Machine, a: Term, b: Term) -> Term:
    return _compared(*_narrowest(a, b))


@_operation("NegF(?:32|64)")
def _subtracted(machine: Machine, a: Term) -> Term:
    if not machine.negated:
        raise ValueError("a change of the sign is only known as a part of a multiplication with an addition")
    return _negated_number(a)


@_operation("I(?:32(?=StoF64)|64)StoF(32|64)")
def _integer_to_float(_: Machine, width: str, *operands: Term) -> Term:
    mode = _stated(operands[0]) if len(operands) == 2 else t.bv(floats.NEAREST, floats.MODE_BITS)
    return floats.from_integer(mode, operands[-1], int(width))


@_operation("F64toI(32|64)S")
def _float_to_integer(machine: Machine, width: str, mode: Term, a: Term) -> Term:
    return floats.to_integer(machine.isa, _stated(mode), a, int(width))


@_operation("F32toF64")
def _float_widened(_: Machine, a: Term) -> Term:
    return floats.widen(a)


@_operation("F64toF32")
def _float_narrowed(_: Machine, mode: Term, a: Term) -> Term:
    return floats.narrow(_stated(mode), a)


@_operation("I32StoF32x[48]")
def _integers_to_floats(_: Machine, mode: Term, a: Term) -> Term:
    return _each(32, lambda x: floats.from_integer(_stated(mode), x, 32), a)


@_operation("F32toI32Sx[48]")
def _floats_to_integers(machine: Machine, mode: Term, a: Term) -> Term:
    return _each(32, lambda x: floats.to_integer(machine.isa, _stated(mode), x, 32), a)


@_operation("PwExtUSMulQAdd8x16")
def _mixed_multiply_add(_: Machine, a: Term, b: Term) -> Term:
    """Multiply unsigned bytes by signed ones, and add the products in pairs."""
    products = [t.mul(t.zext(x, 18), t.sext(y, 18)) for x, y in zip(split(a, 8), split(b, 8), strict=True)]
    return join([_saturate(t.add(products[n], products[n + 1]), True, 16, True) for n in range(0, len(products), 2)])


@_operation("Reinterp(?:F64asI64|I64asF64)")
def _reinterpreted(_: Machine, a: Term) -> Term:
    return a


def quotient_fits(signed: bool, width: int, dividend: Term, divisor: Term) -> Term:
    """Whether a processor divides a number of twice ``width`` bits by one of ``width`` bits without a fault (X11).

    It needs a divisor that is not zero, and a quotient that fits.
    """
    long = 2 * width
    n, d = t.low(dividend, long), t.low(divisor, width)
    if not signed:
        return t.ult(t.extract(long - 1, width, n), d)
    # The quotient is rounded towards zero, and has to lie from -2**(width - 1) to one less than the opposite. Multiplied by the divisor:
    d = t.sext(d, long)
    s, zero = t.shl(d, t.bv(width - 1, long)), t.bv(0, long)
    upwards = t.and_(t.slt(zero, d), t.slt(t.sub(t.neg(s), d), n), t.slt(n, s))
    downwards = t.and_(t.slt(d, zero), t.slt(s, n), t.slt(n, t.sub(t.neg(s), d)))
    return t.or_(upwards, downwards)


# ........................................................... helper functions


def _sum_of_distances(a: Term, b: Term) -> Term:
    total = t.bv(0, 64)
    for x, y in zip(split(a, 8), split(b, 8), strict=True):
        total = t.add(total, t.zext(t.ite(t.ult(x, y), t.sub(y, x), t.sub(x, y)), 64))
    return total


#: VEX calls a C function for this, which angr does not know (X42). It only computes.
HELPERS: dict[str, Callable[..., Term]] = {"amd64g_calculate_mmx_psadbw": _sum_of_distances}
