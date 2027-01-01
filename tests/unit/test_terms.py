"""T12: every operator against two references that share none of its code."""

import ctypes
import itertools
import random

import pytest

from invexalign.smt import terms as t
from invexalign.smt.smtlib import Assertion, script
from invexalign.smt.solver import UNSAT, Budget

WIDTHS = (8, 16, 32, 64)
UNSIGNED = {8: ctypes.c_uint8, 16: ctypes.c_uint16, 32: ctypes.c_uint32, 64: ctypes.c_uint64}
SIGNED = {8: ctypes.c_int8, 16: ctypes.c_int16, 32: ctypes.c_int32, 64: ctypes.c_int64}


def operands(width):
    """Byte and word boundaries, then random values."""
    draw = random.Random(width)
    edges = {0, 1, 2, 3, 0x7F, 0x80, 0xFF, 0x7FFF, 0x8000, 0xFFFF, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, 1 << (width - 1), (1 << width) - 1, width, width - 1}
    edges = sorted(e for e in edges if e < 1 << width)
    pairs = [(a, b) for a in edges for b in edges]
    return pairs + [(draw.getrandbits(width), draw.getrandbits(width)) for _ in range(60)]


def bits(value, width):
    return [value >> i & 1 for i in range(width)]


def number(some_bits):
    return sum(b << i for i, b in enumerate(some_bits))


# Written on C integer types and lists of bits, lowest first.
def c_divide(a, b, w, *, remainder):
    x, y = SIGNED[w](a).value, SIGNED[w](b).value
    if y == 0:
        return a if remainder else UNSIGNED[w](1 if x < 0 else -1).value
    quotient = abs(x) // abs(y) * (1 if (x < 0) == (y < 0) else -1)
    return UNSIGNED[w](x - quotient * y if remainder else quotient).value


REFERENCE = {
    t.add: lambda a, b, w: UNSIGNED[w](a + b).value,
    t.sub: lambda a, b, w: UNSIGNED[w](a - b).value,
    t.mul: lambda a, b, w: UNSIGNED[w](a * b).value,
    t.udiv: lambda a, b, w: a // b if b else UNSIGNED[w](-1).value,
    t.urem: lambda a, b, w: a - b * (a // b) if b else a,
    t.sdiv: lambda a, b, w: c_divide(a, b, w, remainder=False),
    t.srem: lambda a, b, w: c_divide(a, b, w, remainder=True),
    t.bvand: lambda a, b, w: number([x & y for x, y in zip(bits(a, w), bits(b, w), strict=True)]),
    t.bvor: lambda a, b, w: number([x | y for x, y in zip(bits(a, w), bits(b, w), strict=True)]),
    t.bvxor: lambda a, b, w: number([x != y for x, y in zip(bits(a, w), bits(b, w), strict=True)]),
    t.shl: lambda a, b, w: number(([0] * min(b, w) + bits(a, w))[:w]),
    t.lshr: lambda a, b, w: number(bits(a, w)[min(b, w) :]),
    t.ashr: lambda a, b, w: number((bits(a, w)[min(b, w) :] + [bits(a, w)[-1]] * w)[:w]),
    t.rotate_left: lambda a, b, w: number(bits(a, w)[-(b % w) or w :] + bits(a, w)[: -(b % w) or w]) if b % w else a,
    t.rotate_right: lambda a, b, w: number(bits(a, w)[b % w :] + bits(a, w)[: b % w]),
    t.ult: lambda a, b, w: UNSIGNED[w](a).value < UNSIGNED[w](b).value,
    t.ule: lambda a, b, w: UNSIGNED[w](a).value <= UNSIGNED[w](b).value,
    t.ugt: lambda a, b, w: UNSIGNED[w](a).value > UNSIGNED[w](b).value,
    t.uge: lambda a, b, w: UNSIGNED[w](a).value >= UNSIGNED[w](b).value,
    t.slt: lambda a, b, w: SIGNED[w](a).value < SIGNED[w](b).value,
    t.sle: lambda a, b, w: SIGNED[w](a).value <= SIGNED[w](b).value,
    t.sgt: lambda a, b, w: SIGNED[w](a).value > SIGNED[w](b).value,
    t.sge: lambda a, b, w: SIGNED[w](a).value >= SIGNED[w](b).value,
    t.eq: lambda a, b, w: a == b,
    t.ne: lambda a, b, w: a != b,
}


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("operator", REFERENCE, ids=lambda f: f.__name__)
def test_two_operands(operator, width):
    for a, b in operands(width):
        found = operator(t.bv(a, width), t.bv(b, width))
        assert found.is_const and found.value == REFERENCE[operator](a, b, width), (hex(a), hex(b))


@pytest.mark.parametrize("width", WIDTHS)
def test_one_operand_and_width_changes(width):
    for a, _ in operands(width):
        value = t.bv(a, width)
        assert t.bvnot(value).value == UNSIGNED[width](~a).value
        assert t.neg(value).value == UNSIGNED[width](-a).value
        for high, low in ((width - 1, 0), (7, 0), (width - 1, width - 8), (3, 3), (6, 2)):
            assert t.extract(high, low, value).value == number(bits(a, width)[low : high + 1])
        for total in (width, width + 1, 65, 128):
            if total >= width:
                assert t.zext(value, total).value == a
                assert t.sext(value, total).value == number((bits(a, width) + [bits(a, width)[-1]] * total)[:total])
        assert t.concat(value, t.bv(0xA5, 8)).value == number(bits(0xA5, 8) + bits(a, width))


@pytest.mark.parametrize("width", WIDTHS)
def test_bitwuzla_agrees_with_every_operator(bitwuzla, width):
    """One query per width: could any operator have another value than ours?"""
    draw = random.Random(f"solver/{width}")
    pairs = draw.sample(operands(width), 40)
    fixed, claims = [], []
    for number_, (a, b) in enumerate(pairs):
        x, y = t.var(f"x{number_}", width), t.var(f"y{number_}", width)
        fixed += [Assertion(t.eq(x, t.bv(a, width))), Assertion(t.eq(y, t.bv(b, width)))]
        for operator, reference in REFERENCE.items():
            result = operator(x, y)
            value = reference(a, b, width)
            claims.append(t.eq(result, t.boolean(value) if result.sort == t.BOOL else t.bv(value, width)))
        claims.append(t.eq(t.sext(x, 128), t.bv(SIGNED[width](a).value, 128)))
        claims.append(t.eq(t.zext(x, 128), t.bv(a, 128)))
    text = script([*fixed, Assertion(t.not_(t.and_(*claims)))])
    assert bitwuzla.run_text(text, Budget()).status == UNSAT


def test_loads_and_stores_are_little_endian():
    heap = t.var("H", t.HEAP)
    memory = t.HeapValue({100: 0x11, 101: 0x22, 102: 0x33, 103: 0x44})
    assert t.evaluate(t.read(heap, t.bv(100, 64), 4), {"H": memory}) == int.from_bytes(b"\x11\x22\x33\x44", "little")
    after = t.write(heap, t.bv(101, 64), t.bv(0xBEEF, 16))
    assert t.evaluate(t.read(after, t.bv(100, 64), 4), {"H": memory}) == int.from_bytes(b"\x11\xef\xbe\x44", "little")


def test_a_skipped_store_leaves_the_heap_alone():
    heap, guard = t.var("H", t.HEAP), t.var("g", t.BOOL)
    after = t.write(heap, t.bv(5, 64), t.bv(0xFFFF, 16), guard)
    before = t.HeapValue({5: 1, 6: 2})
    assert not t.evaluate(after, {"H": before, "g": False}).differences(before)
    assert t.evaluate(after, {"H": before, "g": True}).differences(before) == [5, 6]


def test_addresses_wrap_around():
    heap = t.var("H", t.HEAP)
    memory = t.HeapValue({2**64 - 1: 0xAA, 0: 0xBB})
    assert t.evaluate(t.read(heap, t.bv(2**64 - 1, 64), 2), {"H": memory}) == 0xBBAA
    assert memory.stored(2**64 - 1, 1, 2).contents() == {2**64 - 1: 1, 0: 2}


def test_equal_terms_are_one_object_and_sorts_are_checked():
    x, y = t.var("x", 32), t.var("y", 32)
    assert t.add(x, y) is t.add(x, y)
    assert t.bv(1, 1) is not t.TRUE and t.var("x", 32) is not t.var("x", 64)
    for wrong in (lambda: t.add(x, t.bv(1, 64)), lambda: t.not_(x), lambda: t.extract(32, 0, x), lambda: t.zext(x, 8), lambda: t.select(x, y)):
        with pytest.raises(t.SortError):
            wrong()


def test_substitution_folds_constants():
    x, y = t.var("x", 64), t.var("y", 64)
    assert t.substitute(t.add(t.mul(x, t.bv(4, 64)), y), {"x": t.bv(3, 64), "y": t.bv(5, 64)}) is t.bv(17, 64)


def test_rewriting_keeps_the_meaning():
    """Every rule of the constructors, on all values of a few 3-bit variables."""
    x, y = t.var("x", 3), t.var("y", 3)
    flag = t.ite(t.ult(x, y), t.bv(1, 3), t.bv(0, 3))
    claims = {
        t.eq(t.sub(x, y), t.bv(0, 3)): lambda a, b: a == b,
        t.eq(t.bvxor(flag, t.bv(1, 3)), t.bv(0, 3)): lambda a, b: a < b,
        t.ne(flag, t.bv(0, 3)): lambda a, b: a < b,
        t.eq(flag, t.bv(5, 3)): lambda a, b: False,
        t.ult(t.bv(0, 3), t.shl(flag, t.bv(2, 3))): lambda a, b: a < b,
        t.eq(t.extract(1, 1, t.sub(t.bv(2, 3), flag)), t.bv(1, 1)): lambda a, b: a >= b,
        t.ite(t.ult(x, y), t.TRUE, t.FALSE): lambda a, b: a < b,
        t.ite(t.ult(x, y), t.FALSE, t.TRUE): lambda a, b: a >= b,
        t.eq(t.zext(flag, 5), t.sext(t.neg(flag), 5)): lambda a, b: a >= b,
        t.eq(t.add(t.add(x, t.bv(3, 3)), t.bv(6, 3)), y): lambda a, b: (a + 1) % 8 == b,
        t.eq(t.add(t.bv(2, 3), t.add(x, t.bv(6, 3))), y): lambda a, b: a == b,
        t.eq(t.add(t.bv(5, 3), t.bv(6, 3)), x): lambda a, b: a == 3,
        t.eq(t.add(x, t.bv(3, 3)), t.bv(1, 3)): lambda a, b: a == 6,
        t.eq(t.bv(6, 3), t.sub(x, t.bv(3, 3))): lambda a, b: a == 1,
        t.eq(t.sub(t.bv(1, 3), x), t.bv(3, 3)): lambda a, b: a == 6,
        t.eq(t.zext(x, 5), t.bv(6, 5)): lambda a, b: a == 6,
        t.eq(t.zext(x, 5), t.bv(9, 5)): lambda a, b: False,
        t.eq(t.zext(t.zext(x, 4), 6), t.zext(y, 6)): lambda a, b: a == b,
        t.eq(t.extract(1, 0, t.zext(x, 5)), t.bv(2, 2)): lambda a, b: a % 4 == 2,
        t.eq(t.extract(4, 3, t.zext(x, 5)), t.bv(0, 2)): lambda a, b: True,
        t.eq(t.extract(3, 2, t.zext(x, 5)), t.bv(1, 2)): lambda a, b: a >= 4,
        t.eq(t.extract(1, 1, t.extract(2, 1, x)), t.bv(1, 1)): lambda a, b: a >= 4,
    }
    for term, meaning in claims.items():
        for a in range(8):
            for b in range(8):
                assert t.evaluate(term, {"x": a, "y": b}) == meaning(a, b), (term, a, b)


EXTENDED = {
    "with zeros": lambda x: t.zext(x, 6),
    "with its sign": lambda x: t.sext(x, 6),
    "after a register of zeros": lambda x: t.concat(t.bv(0, 3), x),
    "after a register of signs": lambda x: t.concat(t.ashr(x, t.bv(2, 3)), x),
    "after another number": lambda x: t.concat(t.bvnot(x), x),
}


@pytest.mark.parametrize("operator", [t.udiv, t.urem, t.sdiv, t.srem], ids=lambda f: f.__name__)
def test_a_division_of_short_numbers_is_short(operator):
    """All numbers of 3 bits, extended to 6 in each way, also divided by zero. The result has to be right in every bit that is looked at."""
    x, y = t.var("x", 3), t.var("y", 3)
    dividends = [extend(x) for extend in EXTENDED.values()]
    divisors = [*(extend(y) for extend in EXTENDED.values()), t.bv(5, 6), t.bv(62, 6)]
    shorter = 0
    for whole in (operator(n, d) for n, d in itertools.product(dividends, divisors)):
        for high, low in ((2, 0), (1, 1), (3, 0), (4, 2), (5, 1)):
            part = t.extract(high, low, whole)
            masked = t.bvand(whole, t.bv(2 ** (high + 1) - 1, 6))
            shorter += whole not in t.postorder(part)
            for a, b in itertools.product(range(8), repeat=2):
                result = t.evaluate(whole, {"x": a, "y": b})
                assert t.evaluate(part, {"x": a, "y": b}) == result % 2 ** (high + 1) >> low, (whole, high, low, a, b)
                assert t.evaluate(masked, {"x": a, "y": b}) == result % 2 ** (high + 1), (whole, high, a, b)
    assert shorter >= 2 * 3 * 4, "the rule was not used"


def grow(draw, depth):
    """A random term and, next to it, what it means, written without the term."""

    def fit(pair, width):
        term, meaning = pair
        if term.sort > width:
            return t.extract(width - 1, 0, term), lambda e: meaning(e) % 2**width
        return t.zext(term, width), meaning

    if depth == 0 or draw.random() < 0.1:
        name, constant = draw.choice("xy"), draw.randrange(8)
        return (t.var(name, 3), lambda e: e[name]) if draw.random() < 0.6 else (t.bv(constant, 3), lambda e: constant)
    (a, f), (b, g), (c, h) = (grow(draw, depth - 1) for _ in range(3))
    w = draw.randint(1, 5)
    if draw.random() < 0.4:  # most rewriting rules are about constants
        constant = draw.randrange(8)
        b, g = t.bv(constant, 3), lambda e: constant
    (a, f), (b, g) = fit((a, f), w), fit((b, g), w)
    low = draw.randrange(w)
    high = draw.randrange(low, w)
    top = 2 ** (w - 1)
    width, term, meaning = draw.choice(
        [
            lambda: (w, t.add(a, b), lambda e: (f(e) + g(e)) % 2**w),
            lambda: (w, t.sub(a, b), lambda e: (f(e) - g(e)) % 2**w),
            lambda: (w, t.bvxor(a, b), lambda e: f(e) ^ g(e)),
            lambda: (w, t.shl(a, b), lambda e: (f(e) << g(e)) % 2**w),
            lambda: (2 * w, t.concat(a, b), lambda e: f(e) * 2**w + g(e)),
            lambda: (high - low + 1, t.extract(high, low, a), lambda e: f(e) // 2**low % 2 ** (high - low + 1)),
            lambda: (w + 2, t.zext(a, w + 2), f),
            lambda: (w + 2, t.sext(a, w + 2), lambda e: (f(e) - 2 * top * (f(e) >= top)) % 2 ** (w + 2)),
            lambda: (c.sort, t.ite(t.eq(a, b), c, t.zext(t.low(c, 1), c.sort)), lambda e: h(e) if f(e) == g(e) else h(e) % 2),
            lambda: (2, t.ite(t.and_(t.ne(a, b), t.ult(a, b)), t.bv(1, 2), t.bv(2, 2)), lambda e: 1 if f(e) < g(e) else 2),
        ]
    )()
    assert term.sort == width
    return term, meaning


def test_random_terms_mean_what_they_were_built_from():
    draw = random.Random(3)
    for _ in range(3000):
        term, meaning = grow(draw, 4)
        again = t.substitute(term, {"x": t.zext(t.var("z", 2), 3)})
        for a, b in [(draw.randrange(8), draw.randrange(8)) for _ in range(6)]:
            assert t.evaluate(term, {"x": a, "y": b}) == meaning({"x": a, "y": b}), (term, a, b)
            assert t.evaluate(again, {"z": a % 4, "y": b}) == meaning({"x": a % 4, "y": b}), (again, a, b)


def test_terms_read_well():
    x, y = t.var("x", 32), t.var("y", 32)
    for term, text in {
        t.add(t.add(x, t.bv(1, 32)), t.bv(1, 32)): "x + 2",
        t.add(x, t.bv(-4, 32)): "x - 4",
        t.ne(t.low(x, 8), t.bv(2, 8)): "x[7:0] != 2",
        t.not_(t.ult(x, y)): "x >= y",
        t.eq(x, t.add(y, t.bv(2, 32))): "x = y + 2",
        t.ult(t.bvand(x, y), t.sub(x, y)): "(x & y) < x - y",
        t.add(x, t.scaled(t.add(y, t.bv(1, 32)), 4)): "x + 4*(y + 1)",
        t.or_(t.eq(x, y), t.not_(t.and_(t.ule(x, y), t.ult(y, t.bv(9, 32))))): "(x = y) or not((x <= y) and (y < 9))",
    }.items():
        assert t.show(term) == text
