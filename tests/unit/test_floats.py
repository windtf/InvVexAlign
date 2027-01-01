"""What is true of sums and products of floating-point numbers, and tests with numbers that mean something.

A proof treats these operations as functions about which nothing is known but a few laws, so a wrong law
would be a hole in every proof about them. Here each law meets numbers of every kind, in every rounding
mode and for both instruction sets.
"""

import random
from itertools import product

import pytest
from building import ROOT, X86, case, described, lift, words

from invexalign.model.case import from_mapping
from invexalign.model.traces import EDGES, NUMBERS, PATTERNS, plan_samples
from invexalign.proof.outcome import DIFFERENT, UNDECIDED
from invexalign.run import run
from invexalign.smt import floats
from invexalign.smt.floats import F32, F64
from invexalign.smt.solver import find_bitwuzla
from invexalign.smt.terms import and_, bv, eq, evaluate, mask, not_, var

FORMATS = {32: F32, 64: F64}
ISAS = ("x86_64", "aarch64")
MODE = var("mode", floats.MODE_BITS)


def special(f):
    """The numbers at which something changes, and NaNs of both kinds with different contents."""
    one = f.bias << f.fraction
    quiet = f.infinity | f.quiet
    found = [0, 1, f.quiet, (1 << f.fraction) - 1, 1 << f.fraction, one - 1, one, one + 1, 3 * f.quiet | one, f.infinity - 1, f.infinity]
    return [x | s for x in (*found, quiet, quiet | 5, f.infinity | 1, f.infinity | 6) for s in (0, f.sign)]


def operands(width, amount=300):
    f, draw = FORMATS[width], random.Random(width)
    yield from product(special(f), repeat=2)
    for _ in range(amount):
        a = draw.getrandbits(width)
        yield a, draw.getrandbits(width)
        yield a, a ^ 1 << draw.randrange(width)
        yield tuple(int.from_bytes(floats.of_similar_size(draw, width), "little") for _ in range(2))


def binary(isa, name, width):
    a, b = var("a", width), var("b", width)
    return a, b, floats.arithmetic(isa, name, MODE, a, b)


def values(width):
    return [{"mode": mode, "a": a, "b": b} for a, b in operands(width) for mode in range(4)]


@pytest.mark.parametrize("width", FORMATS)
@pytest.mark.parametrize("name", ["add", "mul", "sub"])
@pytest.mark.parametrize("isa", ISAS)
def test_every_law_about_two_numbers_is_true(isa, name, width):
    ((_, law),) = floats.laws([binary(isa, name, width)[2]])
    wrong = [v for v in values(width) if not evaluate(law, v)]
    assert not wrong[:3]


@pytest.mark.parametrize("width", FORMATS)
@pytest.mark.parametrize("name", ["add", "mul", "sub"])
def test_the_exceptions_in_the_laws_are_needed(name, width):
    """On x86-64 the first of two NaNs comes out, and taking away a NaN keeps its sign."""
    a, b, term = binary("x86_64", name, width)
    if name == "sub":
        other = floats.arithmetic("x86_64", "add", MODE, a, floats.negated(b))
        exception = floats.is_nan(b)
    else:
        other = floats.arithmetic("x86_64", name, MODE, b, a)
        exception = and_(floats.is_nan(a), floats.is_nan(b))
    differ = [v for v in values(width) if not evaluate(eq(term, other), v)]
    assert differ
    assert all(evaluate(exception, v) for v in differ)


@pytest.mark.parametrize("bits", [32, 64])
@pytest.mark.parametrize("width", FORMATS)
def test_an_integer_never_becomes_a_nan(bits, width):
    draw = random.Random(bits + width)
    x = var("x", bits)
    ((_, law),) = floats.laws([floats.from_integer(MODE, x, width)])
    numbers = [0, 1, (1 << bits) - 1, 1 << bits - 1, (1 << bits - 1) - 1, *(draw.getrandbits(bits) for _ in range(500))]
    assert all(evaluate(law, {"mode": mode, "x": number}) for number in numbers for mode in range(4))


@pytest.mark.parametrize("isa", ISAS)
def test_nothing_is_said_about_other_operations(isa):
    """Division is no product with a reciprocal, and sums have no brackets that can move."""
    a, b, quotient = binary(isa, "div", 32)
    root, both = floats.arithmetic(isa, "sqrt", MODE, a), floats.arithmetic(isa, "fma", MODE, a, b, a)
    assert not list(floats.laws([quotient, root, both]))
    nested = floats.arithmetic(isa, "add", MODE, floats.arithmetic(isa, "add", MODE, a, b), a)
    assert all("order of the operands" in text for text, _ in floats.laws([nested]))
    x, y, z = (bv(n, 32) for n in (0x3F800000, 0xBF800000, 0x01000000))
    left = floats.arithmetic(isa, "add", MODE, floats.arithmetic(isa, "add", MODE, x, y), z)
    right = floats.arithmetic(isa, "add", MODE, x, floats.arithmetic(isa, "add", MODE, y, z))
    assert evaluate(not_(eq(left, right)), {"mode": 0})


# ------------------------------------------------------------------ test inputs


@pytest.mark.parametrize("width", FORMATS)
def test_numbers_of_similar_size_change_each_other(width):
    f, draw = FORMATS[width], random.Random(7)
    *_, total = binary("x86_64", "add", width)
    seen = set()
    for _ in range(500):
        x, y = (int.from_bytes(floats.of_similar_size(draw, width), "little") for _ in range(2))
        assert f.bias - 2 <= (x & ~f.sign) >> f.fraction <= f.bias + 2
        seen.add(x & f.sign)
        assert evaluate(total, {"mode": 0, "a": x, "b": y}) not in (x, y)
    assert len(seen) == 2


def planned(file, *symbols):
    """The tests for two functions over an array of words, without a proof."""
    inputs = {"P": 64, "I": 64, "N": 32}
    some = case(*((X86, file, symbol) for symbol in symbols), inputs, [words("p", "P", "N")])
    functions = (lift(s.binary, s.symbol, s.abi, contract=some.contract) for s in (some.left, some.right))
    return plan_samples(some.problem(*functions), some.tests)


def exponents(contents):
    return [(int.from_bytes(contents[i : i + 4], "little") & ~F32.sign) >> F32.fraction for i in range(0, len(contents), 4)]


def test_only_functions_that_compute_with_such_numbers_get_them():
    assert not {NUMBERS, EDGES} & {*PATTERNS}
    floating = planned("promises.so", "add_floats", "add_floats_at_once")
    chosen = [s.contents["p"] for s in floating if s.id.endswith(NUMBERS)]
    assert sum(map(len, chosen)) > 1000
    assert all(abs(e - F32.bias) <= 2 for c in chosen for e in exponents(c))
    integers = planned("promises.so", "sum_by_pointer", "sum_by_index")
    assert not any(s.id.endswith((NUMBERS, EDGES)) for s in integers)
    kept = [s for s in floating if not s.id.endswith((NUMBERS, EDGES))]
    assert len(kept) == len(integers)


@pytest.mark.parametrize("width", FORMATS)
def test_the_edges_are_all_there(width):
    f, found = FORMATS[width], floats.edges(width)
    assert len({*found}) == 17
    for kind in (f.is_nan, f.is_signalling, f.is_infinite, lambda x: not x & ~f.sign, lambda x: 0 < x & ~f.sign < 1 << f.fraction):
        assert {bool(x & f.sign) for x in found if kind(x)} == {False, True}


def test_where_a_result_is_an_estimate_the_edges_have_an_exact_one():
    """The manual says what comes out for zeros, infinities and NaNs. This processor agrees with the tool about those."""
    x = var("x", 32)
    for name, others in (("recip", {F32.bias << 23 | F32.sign}), ("rsqrt", set())):
        estimate = floats.arithmetic("x86_64", name, MODE, x)
        assert floats.estimates([estimate]) and not floats.estimates([floats.arithmetic("x86_64", "sqrt", MODE, x)])
        exact = floats.edges(32, estimated=True)
        assert len({*exact}) == 9 and not others & {*exact}
        for value in exact:
            result = evaluate(estimate, {"mode": 0, "x": value})
            invalid = F32.is_nan(value) or (name == "rsqrt" and value == F32.infinity | F32.sign)
            assert F32.is_nan(result) if invalid else not result & (1 << 23) - 1


def test_every_place_of_an_array_meets_every_edge():
    floating = planned("promises.so", "add_floats", "add_floats_at_once")
    chosen = [s.contents["p"] for s in floating if s.id.endswith(EDGES)]
    for place in range(4):
        met = {c[4 * place : 4 * place + 4] for c in chosen if len(c) >= 32}
        assert len(met) > 8
    assert len({c[i : i + 4] for c in chosen for i in range(0, len(c), 4)}) == 17


def about_a_number(left, right):
    """What this tool says about two functions of a number in a vector register."""
    data = described(*((X86, "places.so", symbol) for symbol in (left, right)), {}, [], returns=64)
    data["contract"]["inputs"] = {"X": 128}
    for side in ("left", "right"):
        data[side]["arguments"] = {"X": "xmm0"}
    return run(from_mapping(data, ROOT), find_bitwuzla(), jobs=2)


@pytest.mark.parametrize("name", ["number_plus_zero", "number_minus_zero", "number_times_one"])
def test_a_difference_for_very_few_numbers_is_found(name):
    """One for all NaNs that signal, one for a negative zero, and one for a positive zero if results are rounded down."""
    outcome = about_a_number("number", name)
    assert outcome.verdict == DIFFERENT, outcome.reason
    x = outcome.counterexample.pair.sample.inputs["X"] & mask(64)
    assert F64.is_signalling(x) or not x & ~F64.sign


def test_no_difference_is_found_where_there_is_none():
    """Twice a number is the number plus itself, but nothing that a proof takes for granted says so."""
    outcome = about_a_number("number_plus_number", "number_times_two")
    assert outcome.verdict == UNDECIDED, outcome.reason


def test_every_operation_that_takes_a_number_says_how_wide_it_is():
    x, y = var("x", 64), var("y", 32)
    assert floats.widths([]) == set()
    for isa in ISAS:
        for name, count in (("add", 2), ("sub", 2), ("mul", 2), ("div", 2), ("sqrt", 1), ("fma", 3)):
            assert floats.widths([floats.arithmetic(isa, name, MODE, *[x] * count)]) == {64}
            assert floats.widths([floats.arithmetic(isa, name, MODE, *[y] * count)]) == {32}
        assert floats.widths([floats.to_integer(isa, MODE, x, 32), floats.to_integer(isa, MODE, y, 64)]) == {32, 64}
    assert floats.widths([floats.arithmetic("x86_64", name, MODE, y) for name in ("recip", "rsqrt")]) == {32}
    assert floats.widths([floats.widen(y)]) == {32} and floats.widths([floats.narrow(MODE, x)]) == {64}
    assert floats.widths([floats.from_integer(MODE, x, 32)]) == set()
