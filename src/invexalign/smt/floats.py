"""Floating-point arithmetic as operations that proofs leave open.

A proof never looks inside an addition or a conversion. It knows that the same
operation on the same bits, in the same rounding mode, gives the same bits, and
beyond that only a few :func:`laws`: the order of two summands or factors does not
matter unless both are NaNs, ``a - b`` is ``a + -b`` unless ``b`` is a NaN, and an
integer never turns into a NaN. All of this is true of every processor of the family,
whatever the rounding mode is. Other laws that seem familiar are false: ``(a + b) + c``
is not ``a + (b + c)``, and ``a + 0`` is not ``a`` if ``a`` is a negative zero.

Moving, comparing and negating numbers is exact, so those are ordinary
bitvector formulas.

The other half of this module computes the operations for concrete runs. The two
instruction sets differ in which NaN comes out and in how a number that does not
fit is converted, so those operations come once for each. ``docs/exceptions.md``
says why angr's floats do for neither half (X43 to X46).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from math import isqrt
from random import Random

from .terms import Term, and_, apply, bv, bvand, bvor, bvxor, eq, extract, ite, not_, operation, or_, postorder, ult

#: Rounding modes, as VEX and MXCSR number them.
NEAREST, DOWN, UP, ZERO = range(4)
MODE_BITS = 2


@dataclass(frozen=True)
class Format:
    """An IEEE 754 interchange format."""

    bits: int
    fraction: int

    @property
    def exponent(self) -> int:
        return self.bits - self.fraction - 1

    @property
    def bias(self) -> int:
        return (1 << self.exponent - 1) - 1

    @property
    def infinity(self) -> int:
        return (1 << self.exponent) - 1 << self.fraction

    @property
    def sign(self) -> int:
        return 1 << self.bits - 1

    @property
    def quiet(self) -> int:
        return 1 << self.fraction - 1

    def is_nan(self, x: int) -> bool:
        return x & ~self.sign > self.infinity

    def is_signalling(self, x: int) -> bool:
        return self.is_nan(x) and not x & self.quiet

    def is_infinite(self, x: int) -> bool:
        return x & ~self.sign == self.infinity

    def unpack(self, x: int) -> tuple[int, int]:
        """A finite number as an integer times a power of two."""
        field, fraction = (x & ~self.sign) >> self.fraction, x & (1 << self.fraction) - 1
        magnitude = fraction | (1 << self.fraction if field else 0)
        return -magnitude if x & self.sign else magnitude, max(field, 1) - self.bias - self.fraction

    def round(self, mode: int, negative: bool, magnitude: int, power: int, inexact: bool = False) -> int:
        """The number closest to ``magnitude * 2**power``, or a little more than that if ``inexact``."""
        sign = self.sign if negative else 0
        if magnitude == 0:
            return sign
        # Two spare bits: one for the half, one for everything below it.
        shift = max(magnitude.bit_length() - (self.fraction + 1), 1 - self.bias - self.fraction - power) - 2
        if shift > 0:
            inexact |= bool(magnitude & (1 << shift) - 1)
            kept = magnitude >> shift
        else:
            kept = magnitude << -shift
        kept = kept << 1 | inexact
        power += shift + 2
        rest, kept = kept & 7, kept >> 3
        up = {NEAREST: rest > 4 or (rest == 4 and kept & 1), DOWN: negative and rest, UP: not negative and rest, ZERO: False}[mode]
        kept += bool(up)
        if kept >> self.fraction + 1:
            kept, power = kept >> 1, power + 1
        field = power + self.bias + self.fraction if kept >> self.fraction else 0
        if field >= (1 << self.exponent) - 1:
            overflows = mode == NEAREST or (mode == UP and not negative) or (mode == DOWN and negative)
            return sign | (self.infinity if overflows else self.infinity - 1)
        return sign | field << self.fraction | kept & (1 << self.fraction) - 1


F32, F64 = Format(32, 23), Format(64, 52)
_FORMATS = {32: F32, 64: F64}


# ------------------------------------------------------------ concrete results


@dataclass(frozen=True)
class _Rules:
    """What an instruction set does with NaNs and with integers that do not fit."""

    name: str
    #: The sign of the NaN that an invalid operation makes.
    negative_nan: bool
    #: Whether a signalling NaN wins over a quiet one, wherever it stands.
    signalling_first: bool
    #: Whether a conversion to an integer goes to the nearest one that fits.
    saturates: bool

    def invalid(self, f: Format) -> int:
        return f.infinity | f.quiet | (f.sign if self.negative_nan else 0)

    def nan(self, f: Format, *operands: int) -> int | None:
        """The NaN that comes out, if one went in."""
        nans = [x for x in operands if f.is_nan(x)]
        if self.signalling_first:
            nans.sort(key=lambda x: not f.is_signalling(x))
        return nans[0] | f.quiet if nans else None

    def to_integer(self, f: Format, bits: int, mode: int, x: int) -> int:
        """Convert to a signed integer."""
        lowest, highest = -(1 << bits - 1), (1 << bits - 1) - 1
        if f.is_nan(x):
            return 0 if self.saturates else 1 << bits - 1
        beyond = lowest - 1 if x & f.sign else highest + 1
        value = beyond if f.is_infinite(x) else _to_integer(f, mode, x)
        if not lowest <= value <= highest:
            value = (lowest if value < lowest else highest) if self.saturates else lowest
        return value & (1 << bits) - 1


_X86 = _Rules("x86", negative_nan=True, signalling_first=False, saturates=False)
_ARM = _Rules("arm", negative_nan=False, signalling_first=True, saturates=True)


def _to_integer(f: Format, mode: int, x: int) -> int:
    value, power = f.unpack(x)
    if power >= 0:
        return value << power
    whole, rest, half = value >> -power, value & (1 << -power) - 1, 1 << -power - 1
    match mode:
        case 0:
            return whole + (rest > half or (rest == half and whole & 1))
        case 1:
            return whole
        case 2:
            return whole + bool(rest)
    return whole + (value < 0 and bool(rest))


def _sum(rules: _Rules, f: Format, mode: int, a: int, b: int) -> int:
    if (nan := rules.nan(f, a, b)) is not None:
        return nan
    if f.is_infinite(a) or f.is_infinite(b):
        if f.is_infinite(a) and f.is_infinite(b) and a != b:
            return rules.invalid(f)
        return a if f.is_infinite(a) else b
    (x, p), (y, q) = f.unpack(a), f.unpack(b)
    low = min(p, q)
    total = (x << p - low) + (y << q - low)
    if total == 0:  # the sign of zero
        negative = bool(a & b & f.sign) or (bool((a | b) & f.sign) and mode == DOWN)
        return f.sign if negative else 0
    return f.round(mode, total < 0, abs(total), low)


def _difference(rules: _Rules, f: Format, mode: int, a: int, b: int) -> int:
    nan = rules.nan(f, a, b)
    return _sum(rules, f, mode, a, b ^ f.sign) if nan is None else nan


def _product(rules: _Rules, f: Format, mode: int, a: int, b: int) -> int:
    if (nan := rules.nan(f, a, b)) is not None:
        return nan
    sign = (a ^ b) & f.sign
    if f.is_infinite(a) or f.is_infinite(b):
        return rules.invalid(f) if not a & ~f.sign or not b & ~f.sign else sign | f.infinity
    (x, p), (y, q) = f.unpack(a), f.unpack(b)
    return f.round(mode, bool(sign), abs(x * y), p + q)


def _quotient(rules: _Rules, f: Format, mode: int, a: int, b: int) -> int:
    if (nan := rules.nan(f, a, b)) is not None:
        return nan
    sign = (a ^ b) & f.sign
    if f.is_infinite(a) or f.is_infinite(b):
        return rules.invalid(f) if f.is_infinite(a) and f.is_infinite(b) else sign | (f.infinity if f.is_infinite(a) else 0)
    (x, p), (y, q) = f.unpack(a), f.unpack(b)
    if y == 0:
        return rules.invalid(f) if x == 0 else sign | f.infinity
    whole, rest = divmod(abs(x) << 2 * f.bits, abs(y))
    return f.round(mode, bool(sign), whole, p - q - 2 * f.bits, inexact=bool(rest))


def _root(rules: _Rules, f: Format, mode: int, a: int) -> int:
    if (nan := rules.nan(f, a)) is not None:
        return nan
    if not a & ~f.sign:
        return a
    if a & f.sign:
        return rules.invalid(f)
    if f.is_infinite(a):
        return a
    x, p = f.unpack(a)
    x, p = x << 2 * f.bits + (p & 1), p - 2 * f.bits - (p & 1)
    root = isqrt(x)
    return f.round(mode, False, root, p // 2, inexact=root * root != x)


def _fused(rules: _Rules, f: Format, mode: int, a: int, b: int, c: int) -> int:
    """``a * b + c``, rounded once."""
    if (nan := rules.nan(f, a, b, c)) is not None:
        return nan
    sign = (a ^ b) & f.sign
    if f.is_infinite(a) or f.is_infinite(b):
        if not a & ~f.sign or not b & ~f.sign or c == sign ^ f.sign | f.infinity:
            return rules.invalid(f)
        return sign | f.infinity
    if f.is_infinite(c):
        return c
    (x, p), (y, q), (z, r) = f.unpack(a), f.unpack(b), f.unpack(c)
    low = min(p + q, r)
    total = (x * y << p + q - low) + (z << r - low)
    if total == 0:
        negative = bool(sign & c) or (bool((sign | c) & f.sign) and mode == DOWN)
        return f.sign if negative else 0
    return f.round(mode, total < 0, abs(total), low)


def _reciprocal(rules: _Rules, f: Format, mode: int, a: int) -> int:
    """An estimate of ``1/a``. The manual lets it be off by 1.5 * 2**-12 of the result. This is the result itself, rounded.

    Numbers that are too small to be normal count as zero, before and after.
    """
    return _normal(f, _quotient(rules, f, mode, f.bias << f.fraction, _normal(f, a)))


def _reciprocal_root(rules: _Rules, f: Format, mode: int, a: int) -> int:
    """The same for ``1/sqrt(a)``."""
    return _quotient(rules, f, mode, f.bias << f.fraction, _root(rules, f, mode, _normal(f, a)))


def _normal(f: Format, a: int) -> int:
    """The number, or zero with its sign if it is too small to be normal."""
    return a if a & f.infinity else a & f.sign


def _resized(rules: _Rules, old: Format, new: Format, mode: int, a: int) -> int:
    sign = new.sign if a & old.sign else 0
    if old.is_nan(a):
        fraction = a & (1 << old.fraction) - 1
        shift = new.fraction - old.fraction
        return sign | new.infinity | new.quiet | (fraction << shift if shift > 0 else fraction >> -shift)
    if old.is_infinite(a):
        return sign | new.infinity
    x, p = old.unpack(a)
    return new.round(mode, bool(sign), abs(x), p)


def _from_integer(f: Format, bits: int, mode: int, x: int) -> int:
    value = x - (1 << bits) if x >> bits - 1 else x
    return f.round(mode, value < 0, abs(value), 0)


# -------------------------------------------------------------- the operations

_BINARY: dict[str, Callable] = {"add": _sum, "sub": _difference, "mul": _product, "div": _quotient}


def _define() -> None:
    for rules in (_X86, _ARM):
        for width, f in _FORMATS.items():
            for name, meaning in _BINARY.items():
                operation(f"{rules.name}.{name}{width}", (MODE_BITS, width, width), width, _with(meaning, rules, f))
            operation(f"{rules.name}.sqrt{width}", (MODE_BITS, width), width, _with(_root, rules, f))
            operation(f"{rules.name}.fma{width}", (MODE_BITS, width, width, width), width, _with(_fused, rules, f))
            for bits in (32, 64):
                operation(f"{rules.name}.float{width}-to-int{bits}", (MODE_BITS, width), bits, _with(rules.to_integer, f, bits))
    operation("x86.recip32", (MODE_BITS, 32), 32, _with(_reciprocal, _X86, F32))
    operation("x86.rsqrt32", (MODE_BITS, 32), 32, _with(_reciprocal_root, _X86, F32))
    for width, f in _FORMATS.items():
        for bits in (32, 64):
            operation(f"int{bits}-to-float{width}", (MODE_BITS, bits), width, _with(_from_integer, f, bits))
    operation("float64-to-float32", (MODE_BITS, 64), 32, _with(_resized, _X86, F64, F32))
    operation("float32-to-float64", (32,), 64, _with(_resized, _X86, F32, F64, NEAREST))


def _with(meaning: Callable[..., int], *first: object) -> Callable[..., int]:
    return lambda *rest: meaning(*first, *rest)


_define()

#: The name that an operation has on each instruction set.
FAMILY = {"x86_64": "x86", "aarch64": "arm"}

#: Integers that every float of a width holds exactly need no rounding mode.
_EXACT = bv(NEAREST, MODE_BITS)


def arithmetic(isa: str, name: str, mode: Term, *operands: Term) -> Term:
    """``add``, ``sub``, ``mul``, ``div``, ``sqrt`` or ``fma``, and on x86 the estimates ``recip`` and ``rsqrt``."""
    return apply(f"{FAMILY[isa]}.{name}{operands[0].sort}", mode, *operands)


def from_integer(mode: Term, x: Term, width: int) -> Term:
    """Convert a signed integer."""
    exact = x.sort == 32 and width == 64
    return apply(f"int{x.sort}-to-float{width}", _EXACT if exact else mode, x)


def to_integer(isa: str, mode: Term, x: Term, bits: int) -> Term:
    """Convert to a signed integer. Going through a wider format first changes nothing."""
    if x.op == "apply" and x.param == "float32-to-float64":
        x = x.args[0]
    return apply(f"{FAMILY[isa]}.float{x.sort}-to-int{bits}", mode, x)


def widen(x: Term) -> Term:
    return apply("float32-to-float64", x)


def narrow(mode: Term, x: Term) -> Term:
    """Round to 32 bits. An integer that 64 bits hold exactly is rounded only here."""
    if x.op == "apply" and x.param == "int32-to-float64":
        return from_integer(mode, x.args[1], 32)
    return apply("float64-to-float32", mode, x)


# ------------------------------------------------------------ exact operations


def nans_come_out(terms: Iterable[Term]) -> Iterator[Term]:
    """Which NaN an x86-64 processor gives if one goes in: that one, and the first of two.

    Proofs do without this. It helps a search for inputs, since two sums of the same two NaNs differ only if
    the NaNs do.
    """
    for term in postorder(*terms):
        if term.op == "apply" and _BINARIES.get(term.param) == "x86":  # type: ignore[arg-type]
            _, a, b = term.args
            quiet = bv(_format(a).quiet, a.sort)  # type: ignore[arg-type]
            yield ite(is_nan(a), eq(term, bvor(a, quiet)), or_(not_(is_nan(b)), eq(term, bvor(b, quiet))))


def meets_two_nans(term: Term, values: Mapping[int, object]) -> bool:
    """Whether a term is an operation on two numbers that are both NaNs, for given values of its parts."""
    if term.op != "apply" or term.param not in _BINARIES or id(term) not in values:
        return False
    return all(_format(a).is_nan(values[id(a)]) for a in term.args[1:])  # type: ignore[arg-type]


def makes_an_estimate(term: Term, values: Mapping[int, object]) -> bool:
    """Whether a term is an estimate that the manual leaves to the processor, for given values of its parts.

    It says what comes out for zeros, infinities and NaNs. For any other number, the result here is the best estimate
    that there could be, and no processor has to give that one.
    """
    if term.op != "apply" or term.param not in _ESTIMATES or id(term) not in values:
        return False
    x = values[id(term.args[1])]
    assert isinstance(x, int)
    return bool(x & ~F32.sign) and not F32.is_infinite(x) and not F32.is_nan(x)


def widths(terms: Iterable[Term]) -> set[int]:
    """How wide the numbers are that some operations take."""
    return {_TAKEN[term.param] for term in terms if term.param in _TAKEN}  # type: ignore[index]


def of_similar_size(draw: Random, width: int) -> bytes:
    """A random number from 1/4 up to 8, or below zero, as it lies in memory."""
    f = _FORMATS[width]
    value = draw.getrandbits(1) << f.bits - 1 | f.bias + draw.randrange(-2, 3) << f.fraction | draw.getrandbits(f.fraction)
    return value.to_bytes(width // 8, "little")


def estimates(terms: Iterable[Term]) -> bool:
    """Whether some operations give an estimate, which every processor makes in its own way."""
    return any(term.param in _ESTIMATES for term in terms)


def edges(width: int, estimated: bool = False) -> tuple[int, ...]:
    """The numbers that make most exceptions from familiar laws.

    With either sign: zero, infinity, a NaN of each kind, the smallest number, the smallest one with full precision, one,
    and the largest one. If something estimates a result from them, only the first four stay. For those, the manual says
    what comes out, and emulators agree. One more number makes the count odd, so that any lane of a vector meets each of
    them in turn if they fill one vector after the other.
    """
    f = _FORMATS[width]
    one, quiet = f.bias << f.fraction, f.infinity | f.quiet
    positive = (0, f.infinity, quiet, f.infinity | 1)
    if estimated:
        return (*positive, *(x | f.sign for x in positive), quiet | 1)
    positive += (1, 1 << f.fraction, one, f.infinity - 1)
    return (*positive, *(x | f.sign for x in positive), one + 1)


def _format(x: Term) -> Format:
    return _FORMATS[x.sort]  # type: ignore[index]


def is_nan(x: Term) -> Term:
    f = _format(x)
    return ult(bv(f.infinity, f.bits), bvand(x, bv(f.sign - 1, f.bits)))


def at_most_one_nan(a: Term, b: Term) -> Term:
    return not_(and_(is_nan(a), is_nan(b)))


def commutative(*terms: Term) -> list[Term]:
    """The additions and multiplications that some terms mention. Each has a rounding mode and two operands."""
    return [term for term in postorder(*terms) if term.op == "apply" and term.param in _COMMUTATIVE]


def speaks_of_nans(condition: Term) -> bool:
    """Whether a condition is that some two numbers are not both NaNs."""
    parts = {condition}
    for _ in range(4):
        parts |= {part for term in parts for part in term.args}
    for width, f in _FORMATS.items():
        operands = [part for part in parts if part.sort == width]
        if any(at_most_one_nan(a, b) is condition for a in operands for b in (*operands, bv(f.infinity | f.quiet, width))):
            return True
    return False


def _both_zero(a: Term, b: Term) -> Term:
    f = _format(a)
    return eq(bvand(bvor(a, b), bv(f.sign - 1, f.bits)), bv(0, f.bits))


def unordered(a: Term, b: Term) -> Term:
    return or_(is_nan(a), is_nan(b))


def equal(a: Term, b: Term) -> Term:
    return and_(not_(unordered(a, b)), or_(eq(a, b), _both_zero(a, b)))


def less(a: Term, b: Term) -> Term:
    """``a < b``, which is false if either is a NaN."""
    top = _format(a).bits - 1
    negative_a, negative_b = (eq(extract(top, top, x), bv(1, 1)) for x in (a, b))
    below = ite(negative_a, ite(negative_b, ult(b, a), not_(_both_zero(a, b))), and_(not_(negative_b), ult(a, b)))
    return and_(not_(unordered(a, b)), below)


def less_or_equal(a: Term, b: Term) -> Term:
    return or_(less(a, b), equal(a, b))


def negated(a: Term) -> Term:
    f = _format(a)
    return bvxor(a, bv(f.sign, f.bits))


# ------------------------------------------------------------------------ laws

_COMMUTATIVE = {f"{family}.{name}{width}" for family in FAMILY.values() for name in ("add", "mul") for width in _FORMATS}
_BINARIES = {f"{family}.{name}{width}": family for family in FAMILY.values() for name in _BINARY for width in _FORMATS}
#: Each subtraction, with the addition that does the same to the negated operand.
_SUBTRACTIONS = {f"{family}.sub{width}": f"{family}.add{width}" for family in FAMILY.values() for width in _FORMATS}
#: How wide the numbers are that an operation takes.
_TAKEN = {
    **{f"{family}.{name}{width}": width for family in FAMILY.values() for name in (*_BINARY, "sqrt", "fma") for width in _FORMATS},
    **{f"{family}.float{width}-to-int{bits}": width for family in FAMILY.values() for width in _FORMATS for bits in (32, 64)},
    **{"x86.recip32": 32, "x86.rsqrt32": 32, "float32-to-float64": 32, "float64-to-float32": 64},
}
_ESTIMATES = {"x86.recip32", "x86.rsqrt32"}
_CONVERSIONS = {f"int{bits}-to-float{width}" for bits in (32, 64) for width in _FORMATS}


def laws(terms: Iterable[Term]) -> Iterator[tuple[str, Term]]:
    """What is true of the operations that some terms mention, besides that they are functions."""
    for term in postorder(*terms):
        if term.op != "apply":
            continue
        if term.param in _COMMUTATIVE:
            mode, a, b = term.args
            if a is not b:
                swapped = apply(term.param, mode, b, a)
                yield f"the order of the operands of {term.param} matters only if both are NaNs", or_(not_(at_most_one_nan(a, b)), eq(term, swapped))
        elif term.param in _SUBTRACTIONS:
            mode, a, b = term.args
            other = apply(_SUBTRACTIONS[term.param], mode, a, negated(b))
            yield f"{term.param} adds the negated second operand unless that is a NaN", or_(is_nan(b), eq(term, other))
        elif term.param in _CONVERSIONS:
            yield f"{term.param} never gives a NaN", not_(is_nan(term))
