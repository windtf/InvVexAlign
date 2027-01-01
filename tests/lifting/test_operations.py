"""The meaning of VEX's vector and floating-point operations: which come from angr, and which cannot."""

import itertools
import logging
import re

import archinfo
import lanes
import pytest
import pyvex
import samples
from angr import claripy
from angr.engines.vex.claripy import ccall, irop
from building import ARM, BUILD, X86
from pyvex.const import get_type_size
from pyvex.expr import op_arg_types

from invexalign.execution import image
from invexalign.lifting import instructions, operations, undecoded
from invexalign.lifting.lift import IMAGE_BASES
from invexalign.lifting.semantics import FROM_ANGR, Translator
from invexalign.smt.smtlib import Assertion, script
from invexalign.smt.solver import UNSAT, Budget, in_parallel
from invexalign.smt.terms import bv, evaluate, ne, signed, var

logging.getLogger("angr").setLevel(logging.ERROR)

ALL = [name for name in pyvex.enums.irop_enums_to_ints if name.startswith("Iop_")]
VECTOR = re.compile(r"\d[SU]?_?x\d|V128|V256")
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
    assert len(SHARED) == 342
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


@pytest.fixture(scope="module")
def sample_expressions():
    undecoded.install()
    result = []
    for isa, arch in ((X86, archinfo.ArchAMD64()), (ARM, archinfo.ArchAArch64())):
        library = image.load((BUILD / isa / "samples.so").read_bytes())
        seen = set()
        for sample in samples.SAMPLES[isa]:
            if sample.refused:
                continue
            symbol = library.symbol(sample.name)
            for line in arch.capstone.disasm(library.code(symbol), IMAGE_BASES[0] + symbol.address):
                form = line.mnemonic, instructions.form(isa, line)
                if form in seen:
                    continue
                seen.add(form)
                block = pyvex.lift(bytes(line.bytes), line.address, arch, max_inst=1, opt_level=0)
                result.extend(expression for statement in block.statements for expression in statement.expressions)
    return result


def test_our_operations_are_those_that_accepted_instructions_need(sample_expressions):
    """On integers angr knows none of them. On floats its answers are of another kind, and some are wrong (docs/exceptions.md, X43 to X46)."""
    left = {name for name in ALL if not FROM_ANGR.fullmatch(name) and operations.find(name)}
    used = {e.op for e in sample_expressions if hasattr(e, "op") and not FROM_ANGR.fullmatch(e.op)}
    assert left == used | {"Iop_I64StoF32"}
    floats, unknown = {name for name in left if "F" in name}, left - irop.operations.keys()
    assert left - floats <= unknown
    assert (len(left - floats), len(floats), len(floats & unknown)) == (39, 82, 11)


def test_our_helper_is_the_one_that_accepted_instructions_need_and_angr_lacks(sample_expressions):
    called = {e.cee.name for e in sample_expressions if e.tag == "Iex_CCall"}
    assert "amd64g_calculate_mmx_pmaddwd" in called
    assert {name for name in called if not hasattr(ccall, name)} == operations.HELPERS.keys()
