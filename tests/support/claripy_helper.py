import operator
from collections.abc import Callable, Mapping
from typing import Any

from angr import claripy

from invexalign.smt.terms import BOOL, Term


def to_claripy(term: Term, values: Mapping[str, Any]) -> Any:
    args = [to_claripy(a, values) for a in term.args]
    if term.op in _BINARY:
        return _BINARY[term.op](*args)
    match term.op:
        case "const":
            return claripy.BoolV(term.param) if term.sort == BOOL else claripy.BVV(term.param, term.sort)
        case "var":
            return values[str(term.param)]
        case "not":
            return claripy.Not(*args)
        case "and":
            return claripy.And(*args)
        case "or":
            return claripy.Or(*args)
        case "ite":
            return claripy.If(*args)
        case "bvnot":
            return ~args[0]
        case "bvneg":
            return -args[0]
        case "concat":
            return claripy.Concat(*args)
        case "extract":
            return args[0][term.param[0] : term.param[1]]
        case "zero_extend":
            return args[0].zero_extend(term.sort - args[0].length)
        case "sign_extend":
            return args[0].sign_extend(term.sort - args[0].length)
    raise ValueError(f"Unsupported operation {term.op}")


_BINARY: dict[str, Callable[[Any, Any], Any]] = {
    "=": operator.eq,
    "bvadd": operator.add,
    "bvsub": operator.sub,
    "bvmul": operator.mul,
    "bvudiv": operator.floordiv,
    "bvurem": operator.mod,
    "bvsdiv": lambda a, b: a.SDiv(b),
    "bvsrem": lambda a, b: a.SMod(b),
    "bvand": operator.and_,
    "bvor": operator.or_,
    "bvxor": operator.xor,
    "bvshl": operator.lshift,
    "bvlshr": claripy.LShR,
    "bvashr": operator.rshift,
    "bvult": claripy.ULT,
    "bvule": claripy.ULE,
    "bvslt": claripy.SLT,
    "bvsle": claripy.SLE,
}
