"""Typed terms: the one formula language used by every proof query.

There are three kinds of sort: ``Bool``, fixed-width bitvectors, and the byte
heap ``Array(BitVec(64), BitVec(8))``. There is no integer or real sort, so a
query built from these terms cannot leave ``QF_AUFBV``.

Floating-point arithmetic appears as functions that a proof knows nothing about,
except that equal arguments give equal results. Such a function is a
:class:`Operation`. A concrete run computes it, a solver never does.

Terms are interned. Two structurally equal terms are the same object, so
sharing survives all the way to the printed query, and ``is`` means equal.

The constructors fold constants, also inside an if-then-else that only picks
between constants. They drop neutral arguments, take bits straight from where
they come from, and solve an equation with a constant, so that ``x + 1 = 3``
becomes ``x = 2``. That keeps conditions that come from processor flags
readable. They do no other rewriting: whatever happens here is trusted, so there
should be little of it. The tests build random terms and check that no value
changes. Folding and evaluation share one definition of each operator, which the
tests compare with an independent reference and with Bitwuzla itself.
"""

from __future__ import annotations

from collections.abc import Callable, Container, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from operator import is_
from typing import Final

BOOL: Final = "Bool"
HEAP: Final = "Heap"
#: A bitvector sort is just its width.
Sort = int | str

Value = "bool | int | HeapValue"


class SortError(TypeError):
    """An operator was applied to terms of the wrong sort."""


class Term:
    """One node of a formula. Build terms with the functions below."""

    __slots__ = ("args", "op", "param", "sort")

    op: str
    args: tuple[Term, ...]
    param: object
    sort: Sort

    def __repr__(self) -> str:
        return show(self)

    @property
    def is_const(self) -> bool:
        return self.op == "const"

    @property
    def value(self) -> int | bool:
        if self.op != "const":
            raise ValueError(f"not a constant: {self}")
        return self.param  # type: ignore[return-value]


_interned: dict[tuple, Term] = {}


def _make(op: str, sort: Sort, args: tuple[Term, ...] = (), param: object = None) -> Term:
    # bool is an int in Python, so the sort has to be part of the key.
    key = (op, sort, param, *map(id, args))
    term = _interned.get(key)
    if term is None:
        term = Term.__new__(Term)
        term.op, term.sort, term.args, term.param = op, sort, args, param
        _interned[key] = term
    return term


# --------------------------------------------------------------------- values


class HeapValue:
    """A concrete heap that never changes: storing gives a new one.

    Bytes live in a large shared part and a small part that is copied on every
    store, so that keeping one version per step of a long run stays cheap.
    """

    __slots__ = ("_recent", "_shared", "background")

    def __init__(self, contents: Mapping[int, int] | None = None, background: int | Callable[[int], int] = 0):
        self._shared: Mapping[int, int] = dict(contents or {})
        self._recent: Mapping[int, int] = {}
        self.background = background

    def __getitem__(self, address: int) -> int:
        if address in self._recent:
            return self._recent[address]
        if address in self._shared:
            return self._shared[address]
        return self.background(address) if callable(self.background) else self.background

    def stored(self, address: int, *values: int) -> HeapValue:
        """This heap with bytes written from ``address`` on, wrapping at 2**64."""
        result = HeapValue.__new__(HeapValue)
        result.background = self.background
        recent = {**self._recent, **{(address + i) % 2**64: b for i, b in enumerate(values)}}
        if len(recent) > 512:
            result._shared, result._recent = {**self._shared, **recent}, {}
        else:
            result._shared, result._recent = self._shared, recent
        return result

    def updated(self, cells: Mapping[int, int]) -> HeapValue:
        """This heap with other values for some bytes."""
        return HeapValue({**self.contents(), **cells}, self.background)

    def contents(self) -> dict[int, int]:
        """Every byte that was given a value, by address."""
        return {**self._shared, **self._recent}

    def differences(self, other: HeapValue) -> list[int]:
        """The addresses where two heaps with one background disagree, in order."""
        if self.background is not other.background and self.background != other.background:
            raise ValueError("cannot compare heaps that do not share a background")
        touched = self._recent.keys() | other._recent.keys()
        if self._shared is not other._shared:
            touched |= self._shared.keys() | other._shared.keys()
        return sorted(a for a in touched if self[a] != other[a])


def mask(width: int) -> int:
    return (1 << width) - 1


def signed(value: int, width: int) -> int:
    """Read an unsigned bitvector value as two's complement."""
    return value - (1 << width) if value >> (width - 1) else value


def _shift(value: int, amount: int, width: int, left: bool) -> int:
    if amount >= width:
        return 0
    return (value << amount) & mask(width) if left else value >> amount


def _ashr(value: int, amount: int, width: int) -> int:
    return (signed(value, width) >> min(amount, width - 1)) & mask(width)


def _sdiv(a: int, b: int, w: int) -> int:
    x, y = signed(a, w), signed(b, w)
    if y == 0:
        return 1 if x < 0 else mask(w)
    q = abs(x) // abs(y)
    return (-q if (x < 0) != (y < 0) else q) & mask(w)


def _srem(a: int, b: int, w: int) -> int:
    x, y = signed(a, w), signed(b, w)
    if y == 0:
        return a
    r = abs(x) % abs(y)
    return (-r if x < 0 else r) & mask(w)


#: Operators on two bitvectors of width w that return a bitvector of width w.
_ARITHMETIC: dict[str, Callable[[int, int, int], int]] = {
    "bvadd": lambda a, b, w: (a + b) & mask(w),
    "bvsub": lambda a, b, w: (a - b) & mask(w),
    "bvmul": lambda a, b, w: (a * b) & mask(w),
    "bvudiv": lambda a, b, w: a // b if b else mask(w),
    "bvurem": lambda a, b, w: a % b if b else a,
    "bvsdiv": _sdiv,
    "bvsrem": _srem,
    "bvand": lambda a, b, w: a & b,
    "bvor": lambda a, b, w: a | b,
    "bvxor": lambda a, b, w: a ^ b,
    "bvshl": lambda a, b, w: _shift(a, b, w, left=True),
    "bvlshr": lambda a, b, w: _shift(a, b, w, left=False),
    "bvashr": _ashr,
}

#: Comparisons of two bitvectors of width w.
_COMPARISON: dict[str, Callable[[int, int, int], bool]] = {
    "bvult": lambda a, b, w: a < b,
    "bvule": lambda a, b, w: a <= b,
    "bvslt": lambda a, b, w: signed(a, w) < signed(b, w),
    "bvsle": lambda a, b, w: signed(a, w) <= signed(b, w),
}


@dataclass(frozen=True)
class Operation:
    """A function on bitvectors that proofs treat as unknown but fixed."""

    name: str
    arguments: tuple[int, ...]
    result: int
    #: What it computes, for concrete runs only.
    meaning: Callable[..., int]


#: Every operation that a formula may mention, by name.
OPERATIONS: dict[str, Operation] = {}


def operation(name: str, arguments: tuple[int, ...], result: int, meaning: Callable[..., int]) -> Operation:
    """Make an operation known, so that formulas can mention it and be read back."""
    if name in OPERATIONS:
        raise ValueError(f"there is already an operation {name}")
    OPERATIONS[name] = Operation(name, arguments, result, meaning)
    return OPERATIONS[name]


def _apply(op: str, param: object, sort: Sort, argument_sorts: tuple[Sort, ...], values: tuple) -> object:
    """The meaning of every operator, on concrete values."""
    if op in _ARITHMETIC:
        return _ARITHMETIC[op](values[0], values[1], sort)  # type: ignore[arg-type]
    if op in _COMPARISON:
        return _COMPARISON[op](values[0], values[1], argument_sorts[0])  # type: ignore[arg-type]
    match op:
        case "not":
            return not values[0]
        case "and":
            return all(values)
        case "or":
            return any(values)
        case "=":
            if isinstance(values[0], HeapValue):
                return not values[0].differences(values[1])
            return values[0] == values[1]
        case "ite":
            return values[1] if values[0] else values[2]
        case "bvnot":
            return ~values[0] & mask(sort)  # type: ignore[arg-type]
        case "bvneg":
            return -values[0] & mask(sort)  # type: ignore[arg-type]
        case "concat":
            return (values[0] << argument_sorts[1]) | values[1]  # type: ignore[operator]
        case "extract":
            high, low_ = param  # type: ignore[misc]
            return (values[0] >> low_) & mask(high - low_ + 1)
        case "zero_extend":
            return values[0]
        case "sign_extend":
            return signed(values[0], argument_sorts[0]) & mask(sort)  # type: ignore[arg-type]
        case "select":
            return values[0][values[1]]
        case "store":
            return values[0].stored(values[1], values[2])
        case "apply":
            return OPERATIONS[param].meaning(*values)  # type: ignore[index]
    raise ValueError(f"unknown operator {op}")


def _node(op: str, sort: Sort, args: tuple[Term, ...], param: object = None) -> Term:
    open_ = [i for i, a in enumerate(args) if a.op != "const"]
    if not open_:
        result = _apply(op, param, sort, tuple(a.sort for a in args), tuple(a.param for a in args))
        return boolean(result) if sort == BOOL else bv(result, sort)  # type: ignore[arg-type]
    if len(open_) == 1 and _picks_constant(choice := args[open_[0]]):
        condition, *branches = choice.args
        return ite(condition, *(_node(op, sort, (*args[: open_[0]], b, *args[open_[0] + 1 :]), param) for b in branches))
    return _make(op, sort, args, param)


def _picks_constant(term: Term) -> bool:
    return term.op == "ite" and term.args[1].op == term.args[2].op == "const"


# --------------------------------------------------------------------- leaves


def boolean(value: bool) -> Term:
    return _make("const", BOOL, param=bool(value))


TRUE: Final = boolean(True)
FALSE: Final = boolean(False)


def bv(value: int, width: int) -> Term:
    """A bitvector constant. The value is reduced modulo 2**width."""
    if width < 1:
        raise SortError(f"bitvector width must be positive, got {width}")
    return _make("const", width, param=int(value) & mask(width))


def var(name: str, sort: Sort) -> Term:
    return _make("var", sort, param=name)


# ------------------------------------------------------------------- booleans


def _expect(term: Term, sort: Sort) -> Term:
    if term.sort != sort:
        raise SortError(f"expected {sort}, got {term.sort} in {show(term, 60)}")
    return term


def _width(*terms: Term) -> int:
    widths = {t.sort for t in terms}
    if len(widths) != 1 or not isinstance(terms[0].sort, int):
        raise SortError(f"expected bitvectors of one width, got {[t.sort for t in terms]}")
    return terms[0].sort


def not_(a: Term) -> Term:
    _expect(a, BOOL)
    return a.args[0] if a.op == "not" else _node("not", BOOL, (a,))


def _junction(op: str, terms: Iterable[Term], neutral: Term, absorbing: Term) -> Term:
    kept: dict[int, Term] = {}
    for term in terms:
        _expect(term, BOOL)
        for part in term.args if term.op == op else (term,):
            if part is absorbing:
                return absorbing
            if part is not neutral:
                kept[id(part)] = part
    if not kept:
        return neutral
    if len(kept) == 1:
        return next(iter(kept.values()))
    return _make(op, BOOL, tuple(kept.values()))


def and_(*terms: Term) -> Term:
    return _junction("and", terms, TRUE, FALSE)


def or_(*terms: Term) -> Term:
    return _junction("or", terms, FALSE, TRUE)


def implies(a: Term, b: Term) -> Term:
    return or_(not_(a), b)


def eq(a: Term, b: Term) -> Term:
    if a.sort != b.sort:
        raise SortError(f"cannot compare {a.sort} with {b.sort}")
    if a.is_const:
        a, b = b, a
    if b.is_const and isinstance(b.sort, int):
        first, *rest = a.args or (a,)
        if a.op == "bvsub" and _is_zero(b):
            return eq(*a.args)
        if a.op in ("bvadd", "bvsub") and rest[0].is_const:
            return eq(first, (sub if a.op == "bvadd" else add)(b, rest[0]))
        if a.op == "zero_extend":
            return eq(first, bv(b.value, first.sort)) if b.value < 1 << first.sort else FALSE  # type: ignore[operator, arg-type]
    return TRUE if a is b else _node("=", BOOL, (a, b))


def ne(a: Term, b: Term) -> Term:
    return not_(eq(a, b))


def ite(condition: Term, then: Term, otherwise: Term) -> Term:
    _expect(condition, BOOL)
    if then.sort != otherwise.sort:
        raise SortError(f"branches have sorts {then.sort} and {otherwise.sort}")
    if condition.is_const:
        return then if condition.param else otherwise
    if then is TRUE and otherwise is FALSE:
        return condition
    if then is FALSE and otherwise is TRUE:
        return not_(condition)
    return then if then is otherwise else _make("ite", then.sort, (condition, then, otherwise))


# ----------------------------------------------------------------- bitvectors


def _arithmetic(op: str, a: Term, b: Term) -> Term:
    return _node(op, _width(a, b), (a, b))


def _comparison(op: str, a: Term, b: Term) -> Term:
    _width(a, b)
    return _node(op, BOOL, (a, b))


def _is_zero(term: Term) -> bool:
    return term.op == "const" and term.param == 0


def add(a: Term, b: Term) -> Term:
    width = _width(a, b)
    if a.is_const:
        a, b = b, a
    if b.is_const and a.op == "bvadd" and a.args[1].is_const:
        a, b = a.args[0], bv(a.args[1].value + b.value, width)  # type: ignore[operator]
    return a if _is_zero(b) else _arithmetic("bvadd", a, b)


def sub(a: Term, b: Term) -> Term:
    if _is_zero(b):
        _width(a, b)
        return a
    return _arithmetic("bvsub", a, b)


def mul(a: Term, b: Term) -> Term:
    return _arithmetic("bvmul", a, b)


def udiv(a: Term, b: Term) -> Term:
    return _arithmetic("bvudiv", a, b)


def urem(a: Term, b: Term) -> Term:
    return _arithmetic("bvurem", a, b)


def sdiv(a: Term, b: Term) -> Term:
    return _arithmetic("bvsdiv", a, b)


def srem(a: Term, b: Term) -> Term:
    return _arithmetic("bvsrem", a, b)


def bvand(a: Term, b: Term) -> Term:
    if a.op in _DIVISIONS and b.is_const and b.value and b.value & (b.value + 1) == 0:  # type: ignore[operator]
        return zext(low(a, b.value.bit_length()), _width(a, b))  # type: ignore[union-attr]
    return _arithmetic("bvand", a, b)


def bvor(a: Term, b: Term) -> Term:
    return _arithmetic("bvor", a, b)


def bvxor(a: Term, b: Term) -> Term:
    return _arithmetic("bvxor", a, b)


def shl(a: Term, b: Term) -> Term:
    return _arithmetic("bvshl", a, b)


def scaled(a: Term, factor: int) -> Term:
    """``a * factor``, as a shift when that is possible."""
    assert isinstance(a.sort, int) and factor > 0
    if factor == 1:
        return a
    if factor & (factor - 1):
        return mul(a, bv(factor, a.sort))
    return shl(a, bv(factor.bit_length() - 1, a.sort))


def lshr(a: Term, b: Term) -> Term:
    return _arithmetic("bvlshr", a, b)


def ashr(a: Term, b: Term) -> Term:
    return _arithmetic("bvashr", a, b)


def bvnot(a: Term) -> Term:
    return _node("bvnot", _width(a), (a,))


def neg(a: Term) -> Term:
    return _node("bvneg", _width(a), (a,))


def ult(a: Term, b: Term) -> Term:
    return _comparison("bvult", a, b)


def ule(a: Term, b: Term) -> Term:
    return _comparison("bvule", a, b)


def ugt(a: Term, b: Term) -> Term:
    return ult(b, a)


def uge(a: Term, b: Term) -> Term:
    return ule(b, a)


def slt(a: Term, b: Term) -> Term:
    return _comparison("bvslt", a, b)


def sle(a: Term, b: Term) -> Term:
    return _comparison("bvsle", a, b)


def sgt(a: Term, b: Term) -> Term:
    return slt(b, a)


def sge(a: Term, b: Term) -> Term:
    return sle(b, a)


def concat(*parts: Term) -> Term:
    """Join bitvectors, most significant part first."""
    result = parts[0]
    _width(result)
    for part in parts[1:]:
        # Two neighbouring pieces of one value are one piece.
        if (whole := _rejoined(result, part)) is not None:
            result = whole
        elif result.op == "concat" and (whole := _rejoined(result.args[1], part)) is not None:
            result = concat(result.args[0], whole)
        else:
            result = _node("concat", _width(result) + _width(part), (result, part))
    return result


def _rejoined(upper: Term, lower: Term) -> Term | None:
    """What two pieces were taken from, if they were next to each other there."""
    if upper.op != "extract" or lower.op != "extract" or upper.args[0] is not lower.args[0]:
        return None
    (high, middle), (end, start) = upper.param, lower.param  # type: ignore[misc]
    return extract(high, start, upper.args[0]) if end + 1 == middle else None


def extract(high: int, low_: int, a: Term) -> Term:
    """Bits ``high`` down to ``low_``, both included."""
    width = _width(a)
    if not 0 <= low_ <= high < width:
        raise SortError(f"cannot take bits {high}:{low_} of a {width}-bit value")
    if low_ == 0 and high == width - 1:
        return a
    if a.op == "extract":
        start = a.param[1]  # type: ignore[index]
        return extract(start + high, start + low_, a.args[0])
    if a.op in ("zero_extend", "sign_extend"):
        inner = a.args[0]
        if high < inner.sort:  # type: ignore[operator]
            return extract(high, low_, inner)
        if low_ >= inner.sort and a.op == "zero_extend":  # type: ignore[operator]
            return bv(0, high - low_ + 1)
    if a.op == "concat":
        upper, lower = a.args
        split = _width(lower)
        if low_ >= split:
            return extract(high - split, low_ - split, upper)
        if high < split:
            return extract(high, low_, lower)
        return concat(extract(high - split, 0, upper), extract(split - 1, low_, lower))
    if a.op in _DIVISIONS:
        # The lowest bits are the same if the numbers are divided as the shorter numbers that they are, even by zero.
        enough = max(high + 1, *(_needed(part, with_sign=a.op in ("bvsdiv", "bvsrem")) for part in a.args))
        if enough < width:
            return extract(high, low_, _arithmetic(a.op, *(_shortened(part, enough) for part in a.args)))
    return _node("extract", high - low_ + 1, (a,), (high, low_))


_DIVISIONS = ("bvudiv", "bvurem", "bvsdiv", "bvsrem")


def _shortened(a: Term, width: int) -> Term:
    if a.op in ("zero_extend", "sign_extend") and a.args[0].sort <= width:  # type: ignore[operator]
        return (zext if a.op == "zero_extend" else sext)(a.args[0], width)
    return low(a, width)


def _needed(a: Term, *, with_sign: bool) -> int:
    """How many of the lowest bits say it all, because the others are zero, or copies of the sign."""
    width = _width(a)
    if a.is_const:
        value = a.value if not with_sign else signed(a.value, width)  # type: ignore[arg-type]
        return max(1, (value if value >= 0 else ~value).bit_length() + with_sign)  # type: ignore[operator]
    if a.op == "zero_extend":
        return _needed(a.args[0], with_sign=False) + with_sign
    if a.op == "sign_extend" and with_sign:
        return _needed(a.args[0], with_sign=True)
    if a.op == "concat":
        upper, lower = a.args
        if _is_zero(upper):
            return _needed(lower, with_sign=False) + with_sign
        # The sign of a number in front of the number itself, as `cqo` puts it there.
        if with_sign and upper.op == "bvashr" and upper.args[0] is lower and upper.args[1].is_const and upper.args[1].value == upper.sort - 1:  # type: ignore[operator]
            return _needed(lower, with_sign=True)
    return width


def low(a: Term, width: int) -> Term:
    """The ``width`` least significant bits."""
    return extract(width - 1, 0, a)


def zext(a: Term, width: int) -> Term:
    """Zero-extend to a total of ``width`` bits."""
    extra = width - _width(a)
    if extra < 0:
        raise SortError(f"cannot extend {a.sort} bits to {width}")
    if a.op == "zero_extend":
        return zext(a.args[0], width)
    return a if extra == 0 else _node("zero_extend", width, (a,), extra)


def sext(a: Term, width: int) -> Term:
    """Sign-extend to a total of ``width`` bits."""
    extra = width - _width(a)
    if extra < 0:
        raise SortError(f"cannot extend {a.sort} bits to {width}")
    return a if extra == 0 else _node("sign_extend", width, (a,), extra)


def rotate_left(a: Term, amount: Term) -> Term:
    """Rotate by a variable amount, which is taken modulo the width."""
    width = _width(a, amount)
    size = bv(width, width)
    turn = urem(amount, size) if width & (width - 1) else bvand(amount, bv(width - 1, width))
    return bvor(shl(a, turn), lshr(a, sub(size, turn)))


def rotate_right(a: Term, amount: Term) -> Term:
    width = _width(a, amount)
    size = bv(width, width)
    turn = urem(amount, size) if width & (width - 1) else bvand(amount, bv(width - 1, width))
    return bvor(lshr(a, turn), shl(a, sub(size, turn)))


# ----------------------------------------------------------------- operations


def apply(name: str, *args: Term) -> Term:
    """An operation's result. It stays as it is even if every argument is a constant."""
    known = OPERATIONS.get(name)
    if known is None or known.arguments != tuple(a.sort for a in args):
        raise SortError(f"no operation {name} on {[a.sort for a in args]}")
    return _make("apply", known.result, args, name)


# ----------------------------------------------------------------------- heap


def select(heap: Term, address: Term) -> Term:
    _expect(heap, HEAP)
    _expect(address, 64)
    return _make("select", 8, (heap, address))


def store(heap: Term, address: Term, byte: Term) -> Term:
    _expect(heap, HEAP)
    _expect(address, 64)
    _expect(byte, 8)
    return _make("store", HEAP, (heap, address, byte))


def read(heap: Term, address: Term, size: int) -> Term:
    """Load ``size`` bytes, little-endian: the byte at ``address`` is the lowest."""
    cells = [select(heap, add(address, bv(i, 64))) for i in range(size)]
    return concat(*reversed(cells))


def write(heap: Term, address: Term, value: Term, guard: Term = TRUE) -> Term:
    """Store a whole number of bytes, little-endian, if ``guard`` holds.

    A guarded store writes the old byte back when the guard is false, which
    leaves the heap unchanged and avoids an if-then-else over arrays.
    """
    width = _width(value)
    if width % 8:
        raise SortError(f"cannot store {width} bits")
    before = heap
    for i in range(width // 8):
        cell = add(address, bv(i, 64))
        byte = extract(8 * i + 7, 8 * i, value)
        heap = store(heap, cell, byte if guard is TRUE else ite(guard, byte, select(before, cell)))
    return heap


# ----------------------------------------------------------- walking and value


def postorder(*roots: Term, known: Container[Term] = ()) -> Iterator[Term]:
    """Every distinct subterm once, arguments before the terms that use them.

    It passes by what is ``known``, and so never comes to what only that uses. Whoever goes
    through several terms with much in common can add each subterm there after its turn.
    """
    seen: set[Term] = set()
    stack: list[Term | None] = [*reversed(roots)]
    while stack:
        term = stack.pop()
        if term is None:  # the next one is a term whose arguments have had their turn
            yield stack.pop()  # type: ignore[misc]
        elif term not in seen and term not in known:
            seen.add(term)
            if term.args:
                stack += (term, None, *reversed(term.args))
            else:
                yield term


def variables(*roots: Term) -> dict[str, Term]:
    """Free variables by name, in order of first use."""
    return {t.param: t for t in postorder(*roots) if t.op == "var"}  # type: ignore[misc]


def demanded(wanted: Iterable[tuple[Term, int]]) -> dict[str, int]:
    """Which bits of each variable can matter for the given bits of some terms, as a mask."""
    masks: dict[int, int] = {}
    roots = []
    for term, bits in wanted:
        masks[id(term)] = masks.get(id(term), 0) | bits
        roots.append(term)
    found: dict[str, int] = {}
    for term in reversed(list(postorder(*roots))):
        if not (here := masks.get(id(term), 0)):
            continue
        if term.op == "var":
            found[term.param] = here  # type: ignore[index]
        for argument, bits in zip(term.args, _asked_of_arguments(term, here), strict=True):
            masks[id(argument)] = masks.get(id(argument), 0) | bits
    return found


def _asked_of_arguments(term: Term, here: int) -> list[int]:
    """The bits of each argument that some bits of a term depend on."""
    everything = [mask(a.sort) if isinstance(a.sort, int) else 1 for a in term.args]
    match term.op:
        case "extract":
            return [here << term.param[1]]  # type: ignore[index]
        case "concat":
            split = term.args[1].sort
            return [here >> split, here & mask(split)]  # type: ignore[operator, arg-type]
        case "zero_extend":
            return [here & everything[0]]
        case "bvand" | "bvor" | "bvxor" | "bvnot":
            return [here for _ in term.args]
        case "ite" if isinstance(term.sort, int):
            return [1, here, here]
        case "bvadd" | "bvsub" | "bvmul" | "bvneg":  # carries only go up
            return [mask(here.bit_length()) for _ in term.args]
    return everything


def evaluate(term: Term, environment: Mapping[str, object], known: dict[int, object] | None = None) -> object:
    """The value of a term. Raises ``KeyError`` for an unassigned variable.

    ``known`` keeps the values of subterms. Pass one dictionary to several calls
    to share work between terms, as long as no variable changes its value.
    """
    values = {} if known is None else known
    stack = [term]
    while stack:
        t = stack[-1]
        if id(t) in values:
            stack.pop()
        elif t.op == "const":
            values[id(t)] = t.param
        elif t.op == "var":
            values[id(t)] = environment[t.param]  # type: ignore[index]
        elif waiting := [a for a in t.args if id(a) not in values]:
            stack += waiting
        else:
            arguments = tuple(values[id(a)] for a in t.args)
            values[id(t)] = _apply(t.op, t.param, t.sort, tuple(a.sort for a in t.args), arguments)
    return values[id(term)]


def substitute(term: Term, replacements: Mapping[str, Term]) -> Term:
    """Replace variables by name."""
    return substitute_all((term,), replacements)[0]


def substitute_all(terms: Sequence[Term], replacements: Mapping[str, Term]) -> list[Term]:
    """Replace variables by name in several terms. What they have in common is only looked at once."""
    done: dict[Term, Term] = {}
    for t in postorder(*terms):
        if t.op == "var":
            done[t] = replacements.get(t.param, t)  # type: ignore[arg-type]
        elif t.args:
            args = tuple([done[a] for a in t.args])
            done[t] = t if all(map(is_, args, t.args)) else rebuild(t, args)
        else:
            done[t] = t
    return [done[t] for t in terms]


def in_pieces(roots: Sequence[Term]) -> list[Term]:
    """The same formulas, with each variable of more than 64 bits as the row of pieces that they take it apart into.

    To a formula about 32-bit lanes, a vector register is eight numbers that have nothing to do with each
    other. A solver that knows them by name can put one equal thing in place of another, and settle in no
    time what it would otherwise have to work out bit by bit.
    """
    cuts: dict[Term, set[int]] = {}
    for term in postorder(*roots):
        if term.op == "var" and isinstance(term.sort, int) and term.sort > 64:
            cuts[term] = {0, term.sort}
        elif term.op == "extract" and term.args[0] in cuts:
            high, low_ = term.param  # type: ignore[misc]
            cuts[term.args[0]] |= {low_, high + 1}
    pieces = {}
    for wide, places in cuts.items():
        if len(places) > 2:
            ends = sorted(places, reverse=True)
            pieces[str(wide.param)] = concat(*(var(f"{wide.param}[{end - 1}:{start}]", end - start) for end, start in pairwise(ends)))
    return substitute_all(roots, pieces) if pieces else list(roots)


def rebuild(term: Term, args: tuple[Term, ...]) -> Term:
    """The same operator applied to other arguments, through the constructors."""
    match term.op:
        case "not":
            return not_(*args)
        case "and":
            return and_(*args)
        case "or":
            return or_(*args)
        case "=":
            return eq(*args)
        case "ite":
            return ite(*args)
        case "bvadd":
            return add(*args)
        case "bvsub":
            return sub(*args)
        case "select":
            return select(*args)
        case "store":
            return store(*args)
        case "extract":
            return extract(*term.param, *args)  # type: ignore[misc]
        case "concat":
            return concat(*args)
        case "zero_extend":
            return zext(*args, term.sort)  # type: ignore[arg-type]
        case "apply":
            return apply(term.param, *args)  # type: ignore[arg-type]
    return _node(term.op, term.sort, args, term.param)


_INFIX = {
    "bvadd": "+",
    "bvsub": "-",
    "bvmul": "*",
    "bvand": "&",
    "bvor": "|",
    "bvxor": "^",
    "bvshl": "<<",
    "bvlshr": ">>",
    "bvult": "<",
    "bvule": "<=",
    "=": "=",
    "concat": "..",
    "bvudiv": "/",
    "bvurem": "%",
    "and": "and",
    "or": "or",
}


#: What to write for the opposite of a comparison.
_OPPOSITE = {"=": "!=", "bvult": ">=", "bvule": ">"}


def show(term: Term, limit: int = 400) -> str:
    """A short infix rendering for messages and reports. Comparisons are unsigned."""

    def number(value: int) -> str:
        return str(value) if value < 1024 else hex(value)

    def walk(t: Term, depth: int, alone: bool) -> str:
        """The text for ``t``, which stands alone or next to an operator."""
        if t.op == "const":
            return str(t.param).lower() if isinstance(t.param, bool) else number(t.param)  # type: ignore[arg-type]
        if t.op == "var":
            return str(t.param)
        if depth > 12:
            return "…"
        if t.op == "bvshl" and t.args[1].is_const and t.args[1].value < 8:
            return f"{1 << t.args[1].value}*{walk(t.args[0], depth + 1, False)}"
        if t.op == "extract":
            high, low_ = t.param  # type: ignore[misc]
            return f"{walk(t.args[0], depth + 1, False)}[{high}:{low_}]"
        sign = _INFIX.get(t.op)
        if t.op == "not" and t.args[0].op in _OPPOSITE:
            t = t.args[0]
            sign = _OPPOSITE[t.op]
        compares = sign in ("=", "!=", "<", "<=", ">", ">=")
        parts = [walk(a, depth + 1, sign is None or (compares and a.op in ("bvadd", "bvsub", "bvmul"))) for a in t.args]
        if t.op == "bvadd" and t.args[1].is_const and -1024 < (less := signed(t.args[1].value, t.sort)) < 0:  # type: ignore[arg-type]
            sign, parts[1] = "-", number(-less)
        if sign:
            text = f" {sign} ".join(parts)
            return text if alone else f"({text})"
        return f"{parts[0]}[{parts[1]}]" if t.op == "select" else f"{t.param if t.op == 'apply' else t.op}({', '.join(parts)})"

    text = walk(term, 0, True)
    return text if len(text) <= limit else text[: limit - 1] + "…"
