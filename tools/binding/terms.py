"""The functions of invexalign.terms that a proof needs, on the terms of the Bitwuzla library.

compare.py puts this module in the place of the original and builds the same obligations with
it. The library checks sorts, shares equal terms and substitutes. It never folds a term while it
is built, so every new term goes through its simplifier. What stays here is a table of names,
and what little-endian memory, rotations and guards mean.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence

import bitwuzla

from invexalign.terms import HeapValue, Operation, SortError, mask, signed

K = bitwuzla.Kind
BOOL, HEAP = "Bool", "Heap"
Sort = str | int

#: This copy of the package has operations of its own.
OPERATIONS: dict[str, Operation] = {}


def operation(name: str, arguments: tuple[int, ...], result: int, meaning: Callable[..., int]) -> Operation:
    OPERATIONS[name] = Operation(name, arguments, result, meaning)
    return OPERATIONS[name]


manager = bitwuzla.TermManager()
_simplifier = bitwuzla.Bitwuzla(manager, bitwuzla.Options())

#: Our names for the operators of the library.
NAMES = {
    K.CONSTANT: "var", K.VALUE: "const", K.NOT: "not", K.AND: "and", K.OR: "or", K.EQUAL: "=", K.ITE: "ite",
    K.BV_ADD: "bvadd", K.BV_SUB: "bvsub", K.BV_MUL: "bvmul", K.BV_UDIV: "bvudiv", K.BV_UREM: "bvurem", K.BV_SDIV: "bvsdiv", K.BV_SREM: "bvsrem",
    K.BV_AND: "bvand", K.BV_OR: "bvor", K.BV_XOR: "bvxor", K.BV_NOT: "bvnot", K.BV_NEG: "bvneg",
    K.BV_SHL: "bvshl", K.BV_SHR: "bvlshr", K.BV_ASHR: "bvashr", K.BV_ULT: "bvult", K.BV_ULE: "bvule", K.BV_SLT: "bvslt", K.BV_SLE: "bvsle",
    K.BV_CONCAT: "concat", K.BV_EXTRACT: "extract", K.BV_ZERO_EXTEND: "zero_extend", K.BV_SIGN_EXTEND: "sign_extend",
    K.ARRAY_SELECT: "select", K.ARRAY_STORE: "store", K.APPLY: "apply",
}  # fmt: skip
KINDS = {name: kind for kind, name in NAMES.items()}


class Term:
    """A term of the library, with the few properties that the proof rules look at."""

    __slots__ = ("native", "sort")
    native: bitwuzla.Term
    sort: Sort

    @property
    def op(self) -> str:
        return NAMES.get(self.native.kind(), str(self.native.kind()))

    @property
    def args(self) -> tuple[Term, ...]:
        return tuple(map(wrap, self.native.children()))

    @property
    def is_const(self) -> bool:
        return self.native.is_value()

    @property
    def value(self) -> int | bool:
        if not self.is_const:
            raise ValueError(f"not a constant: {self}")
        return self.native.is_true() if self.sort == BOOL else int(self.native.value(2), 2)

    @property
    def param(self) -> object:
        if self.is_const:
            return self.value
        return self.native.symbol() if self.op == "var" else tuple(self.native.indices())

    def __repr__(self) -> str:
        return self.native.str(16)


_wrapped: dict[int, Term] = {}


def wrap(native: bitwuzla.Term) -> Term:
    found = _wrapped.get(native.id())
    if found is None:
        found = Term.__new__(Term)
        sort = native.sort()
        found.native, found.sort = native, BOOL if sort.is_bool() else HEAP if sort.is_array() else sort.bv_size()
        _wrapped[native.id()] = found
    return found


def simplified(native: bitwuzla.Term) -> Term:
    return wrap(_simplifier.simplify_term(native))


def native_sort(sort: Sort) -> bitwuzla.Sort:
    if sort == BOOL:
        return manager.mk_bool_sort()
    if sort == HEAP:
        return manager.mk_array_sort(manager.mk_bv_sort(64), manager.mk_bv_sort(8))
    return manager.mk_bv_sort(sort)


def make(op: str, *args: Term, indices: Sequence[int] = ()) -> Term:
    try:
        return simplified(manager.mk_term(KINDS[op], [a.native for a in args], list(indices)))
    except bitwuzla.BitwuzlaException as problem:
        raise SortError(str(problem)) from problem


# --------------------------------------------------------------------- leaves


def boolean(value: bool) -> Term:
    return wrap(manager.mk_true() if value else manager.mk_false())


TRUE, FALSE = boolean(True), boolean(False)


def bv(value: int, width: int) -> Term:
    if width < 1:
        raise SortError(f"bitvector width must be positive, got {width}")
    return wrap(manager.mk_bv_value(manager.mk_bv_sort(width), value & mask(width)))


_variables: dict[tuple[str, Sort], Term] = {}


def var(name: str, sort: Sort) -> Term:
    if (name, sort) not in _variables:  # the library makes a new constant each time
        _variables[name, sort] = wrap(manager.mk_const(native_sort(sort), name))
    return _variables[name, sort]


# ----------------------------------------------------------------- operators


def not_(a: Term) -> Term:
    return make("not", a)


def and_(*terms: Term) -> Term:
    return TRUE if not terms else terms[0] if len(terms) == 1 else make("and", *terms)


def or_(*terms: Term) -> Term:
    return FALSE if not terms else terms[0] if len(terms) == 1 else make("or", *terms)


def implies(a: Term, b: Term) -> Term:
    return or_(not_(a), b)


def eq(a: Term, b: Term) -> Term:
    return make("=", a, b)


def ne(a: Term, b: Term) -> Term:
    return not_(eq(a, b))


def _binary(op: str):
    return lambda a, b: make(op, a, b)


add, sub, mul, udiv, urem, sdiv, srem = map(_binary, ("bvadd", "bvsub", "bvmul", "bvudiv", "bvurem", "bvsdiv", "bvsrem"))
bvand, bvor, bvxor, shl, lshr, ashr = map(_binary, ("bvand", "bvor", "bvxor", "bvshl", "bvlshr", "bvashr"))
ult, ule, slt, sle, select = map(_binary, ("bvult", "bvule", "bvslt", "bvsle", "select"))


def ite(condition: Term, then: Term, otherwise: Term) -> Term:
    return make("ite", condition, then, otherwise)


def bvnot(a: Term) -> Term:
    return make("bvnot", a)


def neg(a: Term) -> Term:
    return make("bvneg", a)


def concat(*parts: Term) -> Term:
    return parts[0] if len(parts) == 1 else make("concat", *parts)


def extract(high: int, low_: int, a: Term) -> Term:
    return make("extract", a, indices=(high, low_))


def low(a: Term, width: int) -> Term:
    return extract(width - 1, 0, a)


def zext(a: Term, width: int) -> Term:
    return make("zero_extend", a, indices=(_more(a, width),))


def sext(a: Term, width: int) -> Term:
    return make("sign_extend", a, indices=(_more(a, width),))


def _more(a: Term, width: int) -> int:
    if not isinstance(a.sort, int) or a.sort > width:
        raise SortError(f"cannot extend {a.sort} to {width} bits")
    return width - a.sort


def scaled(a: Term, factor: int) -> Term:
    return mul(a, bv(factor, a.sort))  # type: ignore[arg-type]


def _rotate(kind: bitwuzla.Kind, a: Term, amount: Term) -> Term:
    return simplified(manager.mk_term(kind, [a.native, amount.native]))


def rotate_left(a: Term, amount: Term) -> Term:
    return _rotate(K.BV_ROL, a, amount)


def rotate_right(a: Term, amount: Term) -> Term:
    return _rotate(K.BV_ROR, a, amount)


def store(heap: Term, address: Term, byte: Term) -> Term:
    return make("store", heap, address, byte)


def read(heap: Term, address: Term, size: int) -> Term:
    return concat(*reversed([select(heap, add(address, bv(i, 64))) for i in range(size)]))


def write(heap: Term, address: Term, value: Term, guard: Term = TRUE) -> Term:
    if value.sort % 8:  # type: ignore[operator]
        raise SortError(f"cannot store {value.sort} bits")
    before = heap
    for i in range(value.sort // 8):  # type: ignore[operator]
        cell = add(address, bv(i, 64))
        byte = extract(8 * i + 7, 8 * i, value)
        heap = store(heap, cell, byte if guard is TRUE else ite(guard, byte, select(before, cell)))
    return heap


def apply(name: str, *args: Term) -> Term:
    known = OPERATIONS.get(name)
    if known is None or known.arguments != tuple(a.sort for a in args):
        raise SortError(f"no operation {name} on {[a.sort for a in args]}")
    if name not in _functions:
        sort = manager.mk_fun_sort([native_sort(s) for s in known.arguments], native_sort(known.result))
        _functions[name] = manager.mk_const(sort, name)
    return simplified(manager.mk_term(K.APPLY, [_functions[name], *(a.native for a in args)]))


_functions: dict[str, bitwuzla.Term] = {}


# ----------------------------------------------------------- walking and value


def postorder(*roots: Term) -> Iterator[Term]:
    seen: set[int] = set()
    stack = [(root, False) for root in reversed(roots)]
    while stack:
        term, ready = stack.pop()
        if ready:
            yield term
        elif term.native.id() not in seen:
            seen.add(term.native.id())
            stack.append((term, True))
            stack.extend((arg, False) for arg in reversed(term.args) if arg.native.id() not in seen)


def variables(*roots: Term) -> dict[str, Term]:
    return {t.param: t for t in postorder(*roots) if t.op == "var"}  # type: ignore[misc]


def substitute(term: Term, replacements: Mapping[str, Term]) -> Term:
    mapping = {here.native: replacements[name].native for name, here in variables(term).items() if name in replacements}
    return simplified(manager.substitute_term(term.native, mapping)) if mapping else term


def evaluate(term: Term, environment: Mapping[str, object], known: object = None) -> object:
    """By way of substitution. A heap would have to become a chain of stores first."""
    values = {}
    for name, here in variables(term).items():
        value = environment[name]
        values[name] = boolean(value) if isinstance(value, bool) else bv(value, here.sort)  # type: ignore[arg-type]
    return substitute(term, values).value


def rebuild(term: Term, args: Sequence[Term]) -> Term:
    return simplified(manager.mk_term(term.native.kind(), [a.native for a in args], term.native.indices()))


def in_pieces(roots: Sequence[Term]) -> list[Term]:
    return list(roots)


def demanded(wanted: Iterable[tuple[Term, int]]) -> dict[str, int]:
    raise NotImplementedError("only the search asks for this")


def show(term: Term, limit: int = 400) -> str:
    return term.native.str(16)[:limit]


__all__ = [name for name in dir() if not name.startswith("_")]
_ = (HeapValue, signed)
