"""The meaning of VEX's vector and floating-point operations: which come from angr, and which cannot."""

import itertools
import logging
import re
import struct

import lanes
import pytest
import pyvex
from angr import claripy
from angr.engines.vex.claripy import ccall, irop
from pyvex.const import get_type_size
from pyvex.expr import op_arg_types

from invexalign import operations
from invexalign.semantics import FROM_ANGR, Translator
from invexalign.smtlib import Assertion, script
from invexalign.solver import UNSAT, Budget, in_parallel
from invexalign.terms import bv, evaluate, ne, signed, var

logging.getLogger("angr").setLevel(logging.ERROR)

ALL = [name for name in pyvex.enums.irop_enums_to_ints if name.startswith("Iop_")]
VECTOR = re.compile(r"\d[SU]?x\d|V128|V256")
#: Operations on the lanes of a vector that the lifter leaves to angr.
SHARED = [name for name in ALL if FROM_ANGR.fullmatch(name) and VECTOR.search(name)]


def both(op, index=None):
    """An operation on variables: angr's expression as one of our terms, and our own definition."""
    _, types = op_arg_types(op)
    widths = {f"a{n}": get_type_size(kind) for n, kind in enumerate(types)}
    ours = [var(name, bits) for name, bits in widths.items()]
    theirs = [claripy.BVS(name, bits, explicit_name=True) for name, bits in widths.items()]
    if index is not None:
        place = 2 if "Slice" in op else 1
        ours[place], theirs[place] = bv(index, ours[place].sort), claripy.BVV(index, ours[place].sort)
    return Translator(widths)(irop.operations[op].calculate(*theirs)), lanes.meaning(op.removeprefix("Iop_"), *ours)


def test_angr_and_our_definitions_agree_on_every_vector_operation(bitwuzla):
    """Most come out as the very same term. The solver decides about the others."""
    assert len(SHARED) == 341
    pairs = {}
    for op in SHARED:
        if re.search("Elem|Slice", op):
            count = 16 if "Slice" in op else int(op.split("x")[1])
            pairs |= {f"{op}, {n}": both(op, n) for n in range(count)}
        else:
            pairs[op] = both(op)
    apart = {name: script([Assertion(ne(one, other))]) for name, (one, other) in pairs.items() if one is not other}
    assert len(apart) < len(pairs) / 2
    answers = in_parallel(4, lambda text: bitwuzla.run_text(text, Budget(timeout_ms=60_000)), list(apart.values()))
    assert {name: a.status for name, a in zip(apart, answers, strict=True) if a.status != UNSAT} == {}


@pytest.mark.parametrize(("with_sign", "least", "most"), [(False, 0, 7), (True, -4, 3)])
def test_a_quotient_fits_or_not(with_sign, least, most):
    """All numbers of six bits divided by all numbers of three."""
    for n, d in itertools.product(range(64), range(8)):
        dividend, divisor = (signed(n, 6), signed(d, 3)) if with_sign else (n, d)
        fits = divisor != 0 and least <= int(dividend / divisor) <= most
        assert evaluate(operations.quotient_fits(with_sign, 3, bv(n, 6), bv(d, 3)), {}) == fits, (dividend, divisor)


def test_angr_knows_the_helper_that_multiplies_and_adds():
    a, b = (claripy.BVS(name, 64, explicit_name=True) for name in "ab")
    found = Translator({"a": 64, "b": 64})(ccall.amd64g_calculate_mmx_pmaddwd(None, a, b))
    x, y = (lanes.split(var(name, 64), 16) for name in "ab")
    products = [lanes.product(True, one, other) for one, other in zip(x, y, strict=True)]
    assert found is lanes.join([lanes.add(products[1], products[0]), lanes.add(products[3], products[2])])


# ------------------------------------------------- why some operations are ours


def angr(op, *values):
    result = irop.operations[f"Iop_{op}"].calculate(*values)
    bits = result.raw_to_bv() if isinstance(result, claripy.ast.FP) else result
    return claripy.Solver().eval(bits, 1)[0]


def ours(op, *values, mode=0):
    found = operations.find(f"Iop_{op}")(operations.Machine("x86_64", bv(mode, 64)), values)
    return evaluate(found, {})


def single(value):
    return int.from_bytes(struct.pack(">f", value))


NAN = 0x7FC00000


def test_each_of_our_operations_is_missing_in_angr_or_wrong_there():
    """What angr does not know, and what is about floating-point numbers. Nothing else is left to us."""
    left = [name for name in ALL if not FROM_ANGR.fullmatch(name) and operations.find(name)]
    known = [name for name in left if name in irop.operations]
    exceptions = {"Iop_Reverse32sIn64_x2"}  # one of a family of fourteen
    assert {name for name in known if not re.search(r"F32|F64|\dF|Fx", name)} == exceptions
    assert len(left) - len(known) == 132


@pytest.mark.parametrize(
    ("what", "theirs", "right"),
    [
        ("a NaN keeps its sign in a subtraction", lambda: angr("SubF32", claripy.BVV(0, 32), *numbers(1.0, NAN)), NAN),
        ("too large for an integer", lambda: angr("F32toI32S", claripy.BVV(0, 32), *numbers(1e30)), 0x80000000),
        ("no number at all", lambda: angr("F32toI32S", claripy.BVV(0, 32), *numbers(NAN)), 0x80000000),
        ("round down when the processor is told to", lambda: angr("Add32F0x4", *vectors(1.0, 2.0**-30)) & 0xFFFFFFFF, single(1.0)),
    ],
)
def test_where_angr_is_wrong_about_floating_point(what, theirs, right):
    """The values on the right are those of a processor. In the last case it rounds up, as its control register may ask."""
    one = [bv(0, 32), bv(single(1.0), 32), bv(NAN, 32)]
    assert ours("SubF32", *one) == NAN
    assert ours("F32toI32S", bv(0, 32), bv(single(1e30), 32)) == ours("F32toI32S", bv(0, 32), bv(NAN, 32)) == 0x80000000
    found = theirs()
    if "round" in what:
        up = ours("Add32F0x4", bv(single(1.0), 128), bv(single(2.0**-30), 128), mode=2) & 0xFFFFFFFF
        assert found == right and up == right + 1
    else:
        assert found != right


def numbers(*values):
    return [claripy.BVV(v if isinstance(v, int) else single(v), 32).raw_to_fp() for v in values]


def vectors(*values):
    return [claripy.BVV(single(v), 128) for v in values]
