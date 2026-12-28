"""What VEX's vector and floating-point operations compute.

angr's engine takes care of ordinary integer arithmetic. The operations here are
written out lane by lane in this project's own terms, because a proof has to be
able to look into the lanes, and because VEX leaves out details that matter, such
as the rounding mode of most SSE instructions.

An operation that is not listed is refused. ``tests/test_instructions.py`` runs
every instruction that uses one next to a processor or an emulator.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from . import floats
from . import terms as t
from .terms import Term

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


def _extend(signed: bool, value: Term, width: int) -> Term:
    return (t.sext if signed else t.zext)(value, width)


def _less(signed: bool, a: Term, b: Term) -> Term:
    return (t.slt if signed else t.ult)(a, b)


def _smaller(signed: bool, a: Term, b: Term) -> Term:
    return t.ite(_less(signed, a, b), a, b)


def _larger(signed: bool, a: Term, b: Term) -> Term:
    return t.ite(_less(signed, a, b), b, a)


def _saturate(value: Term, from_signed: bool, width: int, to_signed: bool) -> Term:
    """Clamp a wide number into ``width`` bits."""
    assert isinstance(value.sort, int)
    lowest = -(1 << width - 1) if to_signed else 0
    highest = (1 << width - 1) - 1 if to_signed else (1 << width) - 1
    top = t.bv(highest, value.sort)
    clamped = t.ite(_less(from_signed, top, value), top, value)
    if from_signed:
        bottom = t.bv(lowest, value.sort)
        clamped = t.ite(t.slt(value, bottom), bottom, clamped)
    return t.low(clamped, width)


def _high_product(signed: bool, a: Term, b: Term) -> Term:
    width = a.sort
    assert isinstance(width, int)
    return t.extract(2 * width - 1, width, t.mul(_extend(signed, a, 2 * width), _extend(signed, b, 2 * width)))


def _long_product(signed: bool, a: Term, b: Term) -> Term:
    width = a.sort
    assert isinstance(width, int)
    return t.mul(_extend(signed, a, 2 * width), _extend(signed, b, 2 * width))


def _average(signed: bool, a: Term, b: Term) -> Term:
    width = a.sort
    assert isinstance(width, int)
    total = t.add(t.add(_extend(signed, a, width + 1), _extend(signed, b, width + 1)), t.bv(1, width + 1))
    return t.extract(width, 1, total)


def _saturating(operator: Callable[[Term, Term], Term], signed: bool, a: Term, b: Term) -> Term:
    width = a.sort
    assert isinstance(width, int)
    exact = operator(_extend(signed, a, width + 2), _extend(signed, b, width + 2))
    return _saturate(exact, True, width, signed)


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


def _by_signed_amount(signed: bool, value: Term, amount: Term) -> Term:
    """Shift left, or right if the amount is negative. Only its low byte counts."""
    width = value.sort
    assert isinstance(width, int)
    amount = t.sext(t.low(amount, 8), max(width, 9))
    left, right = t.shl(t.zext(value, amount.sort), amount), t.neg(amount)  # type: ignore[arg-type]
    shifted = (t.ashr if signed else t.lshr)(_extend(signed, value, amount.sort), right)  # type: ignore[arg-type]
    return t.low(t.ite(t.slt(amount, t.bv(0, amount.sort)), shifted, left), width)  # type: ignore[arg-type]


def _pick(table: Sequence[Term], index: Term) -> Term:
    """The lane that an index names. It has just enough bits to name each of them."""
    if len(table) == 1:
        return table[0]
    assert isinstance(index.sort, int)
    top = index.sort - 1
    half = len(table) // 2
    rest = t.extract(top - 1, 0, index) if top else index
    return t.ite(t.eq(t.extract(top, top, index), t.bv(1, 1)), _pick(table[half:], rest), _pick(table[:half], rest))


# ------------------------------------------------------------ integer families

_LANEWISE: dict[str, Callable[[Term, Term], Term]] = {
    "Add": t.add, "Sub": t.sub, "Mul": t.mul,
    "Shl": t.shl, "Shr": t.lshr, "Sar": t.ashr,
    "CmpEQ": lambda a, b: _mask(t.eq(a, b), a.sort),  # type: ignore[arg-type]
}  # fmt: skip

#: These come in a signed and an unsigned version.
_SIGNED: dict[str, Callable[[bool, Term, Term], Term]] = {
    "CmpGT": lambda s, a, b: _mask(_less(s, b, a), a.sort),  # type: ignore[arg-type]
    "Max": _larger, "Min": _smaller, "MulHi": _high_product, "Avg": _average,
    "QAdd": lambda s, a, b: _saturating(t.add, s, a, b),
    "QSub": lambda s, a, b: _saturating(t.sub, s, a, b),
    "Sh": _by_signed_amount,
}  # fmt: skip

_ONE_BY_ONE: dict[str, Callable[[Term], Term]] = {
    "Abs": lambda a: t.ite(t.slt(a, t.bv(0, a.sort)), t.neg(a), a),  # type: ignore[arg-type]
    "CmpNEZ": lambda a: _mask(t.ne(a, t.bv(0, a.sort)), a.sort),  # type: ignore[arg-type]
    "Cnt": _count_ones, "PopCount": _count_ones, "Clz": _leading_zeros,
}  # fmt: skip


def _same_shift(function: Callable[[Term, Term], Term], width: int, value: Term, amount: Term) -> Term:
    """Shift every lane by one amount."""
    by = t.zext(t.low(amount, min(amount.sort, width)), width)  # type: ignore[type-var]
    if amount.sort > width:  # type: ignore[operator]
        fits = t.ult(amount, t.bv(width, amount.sort))  # type: ignore[arg-type]
        by = t.ite(fits, by, t.bv(width, width))
    return _each(width, lambda a: function(a, by), value)


def _interleave(width: int, a: Term, b: Term, high: bool) -> Term:
    x, y = split(a, width), split(b, width)
    half = len(x) // 2
    return join([lane for n in range(half) for lane in (y[n + half * high], x[n + half * high])])


def _alternate(width: int, a: Term, b: Term, odd: bool) -> Term:
    x, y = split(a, width), split(b, width)
    return join([lane for n in range(odd, len(x), 2) for lane in (y[n], x[n])])


def _every_other(width: int, a: Term, b: Term, odd: bool) -> Term:
    return join([*split(b, width)[odd::2], *split(a, width)[odd::2]])


def _pairwise(function: Callable[[Term, Term], Term], width: int, a: Term, b: Term) -> Term:
    found = []
    for vector in (b, a):
        lanes = split(vector, width)
        found += [function(lanes[n], lanes[n + 1]) for n in range(0, len(lanes), 2)]
    return join(found)


def _shuffle(width: int, data: Term, control: Term, zero: bool = False) -> Term:
    table = split(data, width)
    bits = len(table).bit_length() - 1
    found = []
    for index in split(control, width):
        lane = _pick(table, t.low(index, bits))
        top = t.extract(width - 1, width - 1, index)
        found.append(t.ite(t.eq(top, t.bv(1, 1)), t.bv(0, width), lane) if zero else lane)
    return join(found)


def _reverse(small: int, large: int, value: Term) -> Term:
    return _each(large, lambda lane: join(split(lane, small)[::-1]), value)


def _long(signed: bool, width: int, value: Term) -> Term:
    return join([_extend(signed, lane, 2 * width) for lane in split(value, width)])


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


_LANE = r"(8|16|32|64)"
_COUNT = r"x(?:1|2|4|8|16|32)"


@_operation(f"(Add|Sub|Mul|Shl|Shr|Sar|CmpEQ){_LANE}{_COUNT}")
def _lanewise(_: Machine, name: str, width: str, a: Term, b: Term) -> Term:
    return _each(int(width), _LANEWISE[name], a, b)


@_operation(f"(CmpGT|Max|Min|MulHi|Avg|QAdd|QSub|Sh){_LANE}([SU]){_COUNT}")
def _signed_lanewise(_: Machine, name: str, width: str, sign: str, a: Term, b: Term) -> Term:
    return _each(int(width), lambda x, y: _SIGNED[name](sign == "S", x, y), a, b)


@_operation(f"(Abs|CmpNEZ|Cnt|PopCount|Clz){_LANE}{_COUNT}")
def _single(_: Machine, name: str, width: str, a: Term) -> Term:
    return _each(int(width), _ONE_BY_ONE[name], a)


@_operation(f"(ShlN|ShrN|SarN){_LANE}{_COUNT}")
def _uniform_shift(_: Machine, name: str, width: str, a: Term, amount: Term) -> Term:
    return _same_shift({"ShlN": t.shl, "ShrN": t.lshr, "SarN": t.ashr}[name], int(width), a, amount)


@_operation("(And|Or|Xor)V(?:128|256)")
def _bitwise(_: Machine, name: str, a: Term, b: Term) -> Term:
    return {"And": t.bvand, "Or": t.bvor, "Xor": t.bvxor}[name](a, b)


@_operation("NotV(?:128|256)")
def _not(_: Machine, a: Term) -> Term:
    return t.bvnot(a)


@_operation("(Shl|Shr)V128")
def _whole_shift(_: Machine, name: str, a: Term, amount: Term) -> Term:
    if amount.is_const:  # whole bytes, so take the bits from where they are
        by = int(amount.value)
        if by >= 128:
            return t.bv(0, 128)
        if by == 0:
            return a
        zeros = t.bv(0, by)
        return t.concat(t.extract(127 - by, 0, a), zeros) if name == "Shl" else t.concat(zeros, t.extract(127, by, a))
    return {"Shl": t.shl, "Shr": t.lshr}[name](a, t.zext(amount, 128))


@_operation(f"Interleave(HI|LO){_LANE}{_COUNT}")
def _interleaved(_: Machine, half: str, width: str, a: Term, b: Term) -> Term:
    return _interleave(int(width), a, b, half == "HI")


@_operation(f"Interleave(Odd|Even)Lanes{_LANE}{_COUNT}")
def _alternated(_: Machine, which: str, width: str, a: Term, b: Term) -> Term:
    return _alternate(int(width), a, b, which == "Odd")


@_operation(f"Cat(Odd|Even)Lanes{_LANE}{_COUNT}")
def _gathered(_: Machine, which: str, width: str, a: Term, b: Term) -> Term:
    return _every_other(int(width), a, b, which == "Odd")


@_operation(f"PwAdd{_LANE}{_COUNT}")
def _pairwise_sum(_: Machine, width: str, a: Term, b: Term) -> Term:
    return _pairwise(t.add, int(width), a, b)


@_operation(f"Pw(Max|Min){_LANE}([SU]){_COUNT}")
def _pairwise_choice(_: Machine, name: str, width: str, sign: str, a: Term, b: Term) -> Term:
    return _pairwise(lambda x, y: _SIGNED[name](sign == "S", x, y), int(width), a, b)


@_operation(f"PwAddL{_LANE}([SU]){_COUNT}")
def _long_pairwise_sum(_: Machine, width: str, sign: str, a: Term) -> Term:
    lanes = split(_long(sign == "S", int(width), a), 2 * int(width))
    return join([t.add(lanes[n], lanes[n + 1]) for n in range(0, len(lanes), 2)])


@_operation(f"Mull{_LANE}([SU]){_COUNT}")
def _long_multiply(_: Machine, width: str, sign: str, a: Term, b: Term) -> Term:
    pairs = zip(split(a, int(width)), split(b, int(width)), strict=True)
    return join([_long_product(sign == "S", x, y) for x, y in pairs])


@_operation(f"MullEven{_LANE}([SU]){_COUNT}")
def _long_multiply_even(_: Machine, width: str, sign: str, a: Term, b: Term) -> Term:
    pairs = zip(split(a, int(width))[::2], split(b, int(width))[::2], strict=True)
    return join([_long_product(sign == "S", x, y) for x, y in pairs])


@_operation(f"Widen{_LANE}([SU])to(?:16|32|64){_COUNT}")
def _widen(_: Machine, width: str, sign: str, a: Term) -> Term:
    return _long(sign == "S", int(width), a)


@_operation(f"Narrow(Bin|Un){_LANE}to(?:8|16|32){_COUNT}")
def _narrow(_: Machine, form: str, width: str, a: Term, b: Term | None = None) -> Term:
    lanes = [*(split(b, int(width)) if b is not None else ()), *split(a, int(width))]
    return join([t.low(lane, int(width) // 2) for lane in lanes])


@_operation(f"QNarrow(Bin|Un){_LANE}([SU])to(?:8|16|32)([SU]){_COUNT}")
def _saturating_narrow(_: Machine, form: str, width: str, old: str, new: str, a: Term, b: Term | None = None) -> Term:
    lanes = [*(split(b, int(width)) if b is not None else ()), *split(a, int(width))]
    return join([_saturate(lane, old == "S", int(width) // 2, new == "S") for lane in lanes])


@_operation(f"Perm(OrZero)?{_LANE}{_COUNT}")
def _permuted(_: Machine, zero: str | None, width: str, data: Term, control: Term) -> Term:
    return _shuffle(int(width), data, control, zero is not None)


@_operation("Reverse(1|8|16|32)sIn(8|16|32|64)_x(?:1|2|4|8|16)")
def _reversed(_: Machine, small: str, large: str, a: Term) -> Term:
    return _reverse(int(small), int(large), a)


@_operation(f"GetMSBs{_LANE}{_COUNT}")
def _signs(_: Machine, width: str, a: Term) -> Term:
    return join([t.extract(int(width) - 1, int(width) - 1, lane) for lane in split(a, int(width))])


@_operation(r"Dup(8|16|32)x(\d+)")
def _repeated(_: Machine, width: str, count: str, a: Term) -> Term:
    return join([a] * int(count))


@_operation(f"GetElem{_LANE}{_COUNT}")
def _taken(_: Machine, width: str, a: Term, index: Term) -> Term:
    lanes = split(a, int(width))
    return lanes[int(index.value)] if index.is_const else _pick(lanes, t.low(index, len(lanes).bit_length() - 1))


@_operation(f"SetElem{_LANE}{_COUNT}")
def _placed(_: Machine, width: str, a: Term, index: Term, value: Term) -> Term:
    lanes = split(a, int(width))
    lanes[int(index.value)] = value
    return join(lanes)


@_operation("SliceV128")
def _slice(_: Machine, upper: Term, lower: Term, start: Term) -> Term:
    by = 8 * int(start.value)
    return lower if by == 0 else t.concat(t.extract(by - 1, 0, upper), t.extract(127, by, lower))


@_operation("SetV128lo(32|64)")
def _low_part_set(_: Machine, width: str, a: Term, value: Term) -> Term:
    return t.concat(t.extract(127, int(width), a), value)


@_operation("ZeroHI(64|96|112|120)ofV128")
def _high_part_cleared(_: Machine, width: str, a: Term) -> Term:
    return t.zext(t.low(a, 128 - int(width)), 128)


@_operation("(?:32|64)UtoV128")
def _padded(_: Machine, a: Term) -> Term:
    return t.zext(a, 128)


@_operation("64HLtoV128|V128HLtoV256|64x4toV256")
def _assembled(_: Machine, *parts: Term) -> Term:
    return t.concat(*parts)


@_operation("V128to(32|64)")
def _low_part(_: Machine, width: str, a: Term) -> Term:
    return t.low(a, int(width))


@_operation("V128HIto64")
def _high_part(_: Machine, a: Term) -> Term:
    return t.extract(127, 64, a)


@_operation(r"V256to(V128|64)_(\d)")
def _part(_: Machine, kind: str, number: str, a: Term) -> Term:
    return split(a, 128 if kind == "V128" else 64)[int(number)]


# ............................................................ floating point


@_operation("(Add|Sub|Mul|Div)(32|64)F0x[24]")
def _scalar_in_vector(machine: Machine, name: str, width: str, a: Term, b: Term) -> Term:
    lanes, others = split(a, int(width)), split(b, int(width))
    return join([floats.arithmetic(machine.isa, name.lower(), machine.rounding(None), lanes[0], others[0]), *lanes[1:]])


@_operation("Sqrt(32|64)F0x[24]")
def _scalar_root(machine: Machine, width: str, a: Term) -> Term:
    lanes = split(a, int(width))
    return join([floats.arithmetic(machine.isa, "sqrt", machine.rounding(None), lanes[0]), *lanes[1:]])


@_operation(r"(Add|Sub|Mul|Div)(32|64)Fx\d")
def _vector_arithmetic(machine: Machine, name: str, width: str, mode: Term, a: Term, b: Term) -> Term:
    return _each(int(width), lambda x, y: floats.arithmetic(machine.isa, name.lower(), machine.rounding(mode), x, y), a, b)


@_operation(r"Sqrt(32|64)Fx\d")
def _vector_root(machine: Machine, width: str, mode: Term, a: Term) -> Term:
    return _each(int(width), lambda x: floats.arithmetic(machine.isa, "sqrt", machine.rounding(mode), x), a)


@_operation("(Add|Sub|Mul|Div)F(32|64)")
def _scalar_arithmetic(machine: Machine, name: str, width: str, mode: Term, a: Term, b: Term) -> Term:
    return floats.arithmetic(machine.isa, name.lower(), machine.rounding(mode), a, b)


@_operation("SqrtF(32|64)")
def _root(machine: Machine, width: str, mode: Term, a: Term) -> Term:
    return floats.arithmetic(machine.isa, "sqrt", machine.rounding(mode), a)


@_operation(r"Cmp(EQ|LT|LE|UN)(32|64)F(0?)x\d")
def _float_comparison(_: Machine, name: str, width: str, lowest: str, a: Term, b: Term) -> Term:
    w = int(width)
    lanes = [_mask(_COMPARE[name](x, y), w) for x, y in zip(split(a, w), split(b, w), strict=True)]
    return join([lanes[0], *split(a, w)[1:]] if lowest else lanes)


@_operation(r"(Min|Max)(32|64)F(0?)x\d")
def _float_choice(machine: Machine, name: str, width: str, lowest: str, a: Term, b: Term) -> Term:
    if machine.isa != "x86_64":
        raise ValueError("only x86's minimum and maximum are known")
    w = int(width)
    choose = machine.smaller if name == "Min" else machine.larger
    lanes = [choose(x, y) for x, y in zip(split(a, w), split(b, w), strict=True)]
    return join([lanes[0], *split(a, w)[1:]] if lowest else lanes)


@_operation("CmpF(?:32|64)")
def _float_order(_: Machine, a: Term, b: Term) -> Term:
    return _compared(*_narrowest(a, b))


@_operation(r"(Neg|Abs)(?:F(32|64)|(32|64)Fx\d)")
def _float_sign(_: Machine, name: str, scalar: str | None, vector: str | None, a: Term) -> Term:
    change = floats.negated if name == "Neg" else floats.absolute
    return change(a) if scalar else _each(int(vector), change, a)  # type: ignore[arg-type]


@_operation("I(?:32|64)StoF(32|64)")
def _integer_to_float(_: Machine, width: str, *operands: Term) -> Term:
    mode = _stated(operands[0]) if len(operands) == 2 else t.bv(floats.NEAREST, floats.MODE_BITS)
    return floats.from_integer(mode, operands[-1], int(width))


@_operation("F(?:32|64)toI(32|64)S")
def _float_to_integer(machine: Machine, width: str, mode: Term, a: Term) -> Term:
    return floats.to_integer(machine.isa, _stated(mode), a, int(width))


@_operation("F32toF64")
def _float_widened(_: Machine, a: Term) -> Term:
    return floats.widen(a)


@_operation("F64toF32")
def _float_narrowed(_: Machine, mode: Term, a: Term) -> Term:
    return floats.narrow(_stated(mode), a)


@_operation(r"I32StoF32x\d")
def _integers_to_floats(_: Machine, mode: Term, a: Term) -> Term:
    return _each(32, lambda x: floats.from_integer(_stated(mode), x, 32), a)


@_operation(r"F32toI32Sx\d")
def _floats_to_integers(machine: Machine, mode: Term, a: Term) -> Term:
    return _each(32, lambda x: floats.to_integer(machine.isa, _stated(mode), x, 32), a)


@_operation("Reinterp(?:F32asI32|I32asF32|F64asI64|I64asF64|V128asI128|I128asV128)")
def _reinterpreted(_: Machine, a: Term) -> Term:
    return a
