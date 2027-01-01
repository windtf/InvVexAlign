"""What VEX's integer operations on vectors compute, written down a second time, for comparison only.

The lifter takes these operations from angr. ``tests/lifting/test_operations.py`` proves that angr's
expressions and these definitions are equal, for every operation that the lifter lets through.
"""

import re
from functools import partial

from invexalign.lifting.operations import join, split
from invexalign.smt.terms import add, ashr, bv, bvand, bvnot, bvor, bvxor, concat, eq, extract, ite, low, lshr, mul, ne, neg, sext, shl, slt, sub, ult, zext

LANE, COUNT = r"(8|16|32|64)", r"x(?:1|2|4|8|16|32)"
BITWISE = {"And": bvand, "Or": bvor, "Xor": bvxor}
SHIFTS = {"Shl": shl, "Shr": lshr, "Sar": ashr}


def each(width, function, *vectors):
    return join([function(*lanes) for lanes in zip(*(split(v, width) for v in vectors), strict=True)])


def ones(condition, width):
    return ite(condition, bv(-1, width), bv(0, width))


def longer(signed, value, width):
    return (sext if signed else zext)(value, width)


def less(signed, a, b):
    return (slt if signed else ult)(a, b)


def clamped(value, was_signed, width, signed):
    """The nearest number that fits into ``width`` bits."""
    lowest, highest = (-(1 << width - 1), (1 << width - 1) - 1) if signed else (0, (1 << width) - 1)
    lowest, highest = bv(lowest, value.sort), bv(highest, value.sort)
    if was_signed:
        value = ite(slt(value, lowest), lowest, value)
    return low(ite(less(was_signed, highest, value), highest, value), width)


def saturating(operator, signed, a, b):
    width = a.sort
    return clamped(operator(longer(signed, a, width + 2), longer(signed, b, width + 2)), True, width, signed)


def product(signed, a, b):
    return mul(longer(signed, a, 2 * a.sort), longer(signed, b, 2 * a.sort))


def leading_zeros(value):
    width, count = value.sort, bv(value.sort, value.sort)
    for n in range(width):
        count = ite(eq(extract(n, n, value), bv(1, 1)), bv(width - 1 - n, width), count)
    return count


def ones_in(value):
    total = bv(0, value.sort)
    for n in range(value.sort):
        total = add(total, zext(extract(n, n, value), value.sort))
    return total


def pick(table, index):
    chosen = table[0]
    for n, lane in enumerate(table):
        chosen = ite(eq(index, bv(n, index.sort)), lane, chosen)
    return chosen


def shuffled(width, data, control, zero=False):
    table, found = split(data, width), []
    for index in split(control, width):
        lane = pick(table, low(index, len(table).bit_length() - 1))
        found.append(ite(eq(extract(width - 1, width - 1, index), bv(1, 1)), bv(0, width), lane) if zero else lane)
    return join(found)


def interleaved(width, a, b, high):
    x, y = split(a, width), split(b, width)
    half = len(x) // 2
    return join([lane for n in range(half) for lane in (y[n + half * high], x[n + half * high])])


def shifted(function, width, value, amount):
    """Every lane by one amount, which may be too large for a lane."""
    fits = ult(amount, bv(width, amount.sort)) if amount.sort > 8 or width < 256 else None
    by = zext(low(amount, min(amount.sort, width)), width)
    return each(width, lambda lane: function(lane, ite(fits, by, bv(width, width))), value)


def one(name, a):
    match name:
        case "Abs":
            return ite(slt(a, bv(0, a.sort)), neg(a), a)
        case "CmpNEZ":
            return ones(ne(a, bv(0, a.sort)), a.sort)
        case "Clz":
            return leading_zeros(a)
        case "PopCount":
            return ones_in(a)


def two(name, a, b):
    match name:
        case "CmpEQ":
            return ones(eq(a, b), a.sort)
        case "Add" | "Sub" | "Mul":
            return {"Add": add, "Sub": sub, "Mul": mul}[name](a, b)
    return SHIFTS[name](a, b)


def signed_two(name, signed, a, b):
    match name:
        case "CmpGT":
            return ones(less(signed, b, a), a.sort)
        case "Max":
            return ite(less(signed, a, b), b, a)
        case "Min":
            return ite(less(signed, a, b), a, b)
        case "MulHi":
            return extract(2 * a.sort - 1, a.sort, product(signed, a, b))
        case "Mull":
            return product(signed, a, b)
    return saturating({"QAdd": add, "QSub": sub}[name], signed, a, b)


def meaning(op, *args):
    """The value of an operation, by the name that VEX gives it without ``Iop_``. A lane number has to be a constant."""

    def fits(pattern):
        found = re.fullmatch(pattern, op)
        return found and (found.groups() or True)

    if m := fits(f"(Abs|CmpNEZ|Clz|PopCount){LANE}{COUNT}"):
        return each(int(m[1]), partial(one, m[0]), *args)
    if m := fits(f"(Add|Sub|Mul|Shl|Shr|Sar|CmpEQ){LANE}{COUNT}"):
        return each(int(m[1]), partial(two, m[0]), *args)
    if m := fits(f"(CmpGT|Max|Min|MulHi|Mull|QAdd|QSub){LANE}([SU]){COUNT}"):
        return each(int(m[1]), partial(signed_two, m[0], m[2] == "S"), *args)
    if m := fits(f"(Shl|Shr|Sar)N{LANE}{COUNT}"):
        return shifted(SHIFTS[m[0]], int(m[1]), *args)
    if m := fits(r"(And|Or|Xor)V\d+"):
        return BITWISE[m[0]](*args)
    if fits(r"NotV\d+"):
        return bvnot(*args)
    if m := fits("(Shl|Shr)V128"):
        return SHIFTS[m[0]](args[0], zext(args[1], 128))
    if m := fits(f"Interleave(HI|LO){LANE}{COUNT}"):
        return interleaved(int(m[1]), *args, m[0] == "HI")
    if m := fits(f"Cat(Odd|Even)Lanes{LANE}{COUNT}"):
        return join([lane for v in reversed(args) for lane in split(v, int(m[1]))[m[0] == "Odd" :: 2]])
    if m := fits(r"Reverse(\d+)sIn(\d+)_x\d+"):
        return each(int(m[1]), lambda lane: join(split(lane, int(m[0]))[::-1]), *args)
    if m := fits(f"QNarrowBin{LANE}([SU])to{LANE}([SU]){COUNT}"):
        lanes = [lane for v in reversed(args) for lane in split(v, int(m[0]))]
        return join([clamped(lane, m[1] == "S", int(m[2]), m[3] == "S") for lane in lanes])
    if m := fits(f"Perm(OrZero)?{LANE}{COUNT}"):
        return shuffled(int(m[1]), *args, m[0] is not None)
    if m := fits(f"GetMSBs{LANE}{COUNT}"):
        return join([extract(lane.sort - 1, lane.sort - 1, lane) for lane in split(args[0], int(m[0]))])
    if m := fits(r"Dup\d+x(\d+)"):
        return join([args[0]] * int(m[0]))
    if m := fits(f"GetElem{LANE}{COUNT}"):
        return split(args[0], int(m[0]))[args[1].value]
    if m := fits(f"SetElem{LANE}{COUNT}"):
        lanes = split(args[0], int(m[0]))
        lanes[args[1].value] = args[2]
        return join(lanes)
    if fits("SliceV128"):
        return low(lshr(concat(args[0], args[1]), bv(8 * args[2].value, 256)), 128)
    if m := fits("SetV128lo(32|64)"):
        return concat(extract(127, int(m[0]), args[0]), args[1])
    if fits("(32|64)UtoV128"):
        return zext(args[0], 128)
    if fits("64HLtoV128|V128HLtoV256|64x4toV256"):
        return concat(*args)
    if m := fits("V128to(32|64)"):
        return low(args[0], int(m[0]))
    if fits("V128HIto64"):
        return extract(127, 64, args[0])
    if m := fits(r"V256to(V128|64)_(\d)"):
        return split(args[0], 128 if m[0] == "V128" else 64)[int(m[1])]
    raise ValueError(f"no definition for {op}")
