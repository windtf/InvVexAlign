"""T12: every operator against two references that share none of its code."""

import ctypes
import random

import pytest

from invexalign import terms as t
from invexalign.smtlib import Assertion, script
from invexalign.solver import UNSAT, Budget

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
    }
    for term, meaning in claims.items():
        for a in range(8):
            for b in range(8):
                assert t.evaluate(term, {"x": a, "y": b}) == meaning(a, b), (term, a, b)
    assert t.show(t.ne(t.bvxor(flag, t.bv(1, 3)), t.bv(0, 3))) == "not((x < y))"
