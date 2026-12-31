"""SMT-LIB 2: printing terms and queries, and reading them back.

A query is one self-contained script with one ``check-sat``. Its logic is
``QF_BV``, with an ``A`` if it mentions a heap and ``UF`` if it mentions an
operation that is left open. The reader is as strict as the printer: it rebuilds
every term with the typed constructors, so a saved file that uses integers,
reals, quantifiers, unknown operators or mismatched widths does not read at all.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from . import terms as t
from .terms import BOOL, HEAP, Sort, SortError, Term, in_pieces, postorder

HEAP_SORT = "(Array (_ BitVec 64) (_ BitVec 8))"


class SyntaxProblem(ValueError):
    """The text is not something this project would write."""


@dataclass(frozen=True)
class Assertion:
    """One assumption or goal, with a line that says what it means."""

    term: Term
    note: str = ""


# ------------------------------------------------------------------- printing


def sort_text(sort: Sort) -> str:
    if sort == BOOL:
        return "Bool"
    if sort == HEAP:
        return HEAP_SORT
    return f"(_ BitVec {sort})"


def constant_text(value: int | bool, sort: Sort) -> str:
    if sort == BOOL:
        return "true" if value else "false"
    assert isinstance(sort, int)
    if sort % 4 == 0:
        return f"#x{value:0{sort // 4}x}"
    return f"#b{value:0{sort}b}"


_SIMPLE = re.compile(r"[A-Za-z~!@$%^&*_+=<>.?/-][A-Za-z0-9~!@$%^&*_+=<>.?/-]*")


def symbol_text(name: str) -> str:
    if _SIMPLE.fullmatch(name):
        return name
    if "|" in name or "\\" in name:
        raise SyntaxProblem(f"cannot quote the symbol {name!r}")
    return f"|{name}|"


def _head(term: Term) -> str:
    match term.op:
        case "extract":
            high, low = term.param  # type: ignore[misc]
            return f"(_ extract {high} {low})"
        case "zero_extend" | "sign_extend":
            return f"(_ {term.op} {term.param})"
        case "apply":
            return symbol_text(term.param)  # type: ignore[arg-type]
    return term.op


def operations(*roots: Term) -> list[t.Operation]:
    """The operations that some terms mention, by name."""
    return _operations(postorder(*roots))


def _operations(terms: Iterable[Term]) -> list[t.Operation]:
    return [t.OPERATIONS[name] for name in sorted({term.param for term in terms if term.op == "apply"})]  # type: ignore[type-var, index]


def _signature(operation: t.Operation) -> str:
    arguments = " ".join(map(sort_text, operation.arguments))
    return f"(declare-fun {symbol_text(operation.name)} ({arguments}) {sort_text(operation.result)})"


class Printer:
    """Prints terms, naming every subterm that is used more than once.

    The text stays proportional to the formula's graph and not to its tree.
    ``definitions`` collects the ``define-fun`` lines, in dependency order.
    """

    def __init__(self, roots: Iterable[Term], subterms: Iterable[Term] | None = None):
        """``subterms`` are all those of the roots, if they are at hand."""
        self.definitions: list[str] = []
        self._text: dict[Term, str] = {}
        self._uses = Counter(arg for term in (postorder(*roots) if subterms is None else subterms) for arg in term.args)

    def text(self, root: Term) -> str:
        for term in postorder(root, known=self._text):
            if term.op == "const":
                body = constant_text(term.param, term.sort)  # type: ignore[arg-type]
            elif term.op == "var":
                body = symbol_text(term.param)  # type: ignore[arg-type]
            else:
                body = f"({_head(term)} {' '.join([self._text[a] for a in term.args])})"
                if self._uses[term] > 1:
                    name = f"${len(self.definitions)}"
                    self.definitions.append(f"(define-fun {name} () {sort_text(term.sort)} {body})")
                    body = name
            self._text[term] = body
        return self._text[root]


def comment_lines(text: str) -> list[str]:
    """A remark, which no line break in it can turn into a command. A name in a case file or in saved evidence can hold any character."""
    return [f"; {line}" for line in text.splitlines() or [""]]


LOGICS = ("QF_BV", "QF_ABV", "QF_UFBV", "QF_AUFBV")


def logic_of(*roots: Term) -> str:
    return _logic(list(postorder(*roots)))


def _logic(terms: Iterable[Term]) -> str:
    uses_heap = any(term.sort == HEAP or term.op == "select" for term in terms)
    return f"QF_{'A' if uses_heap else ''}{'UF' if any(term.op == 'apply' for term in terms) else ''}BV"


def script(assertions: Sequence[Assertion], *, comments: Iterable[str] = (), want: Sequence[Term] = ()) -> str:
    """Print a query. ``want`` asks for the values of some terms if it is sat."""
    roots = in_pieces([a.term for a in assertions] + list(want))
    terms = list(postorder(*roots))
    lines = [line.rstrip() for comment in comments for line in comment_lines(comment)]
    if want:
        lines.append("(set-option :produce-models true)")
    lines.append(f"(set-logic {_logic(terms)})")
    lines += map(_signature, _operations(terms))
    lines += [f"(declare-const {symbol_text(term.param)} {sort_text(term.sort)})" for term in terms if term.op == "var"]  # type: ignore[arg-type]
    printer = Printer(roots, terms)
    shown = 0
    for assertion, root in zip(assertions, roots, strict=False):
        body = printer.text(root)
        lines += printer.definitions[shown:]
        shown = len(printer.definitions)
        if assertion.note:
            lines += comment_lines(assertion.note)
        lines.append(f"(assert {body})")
    wanted = [printer.text(term) for term in roots[len(assertions) :]]
    lines += printer.definitions[shown:]
    lines.append("(check-sat)")
    if wanted:
        lines.append(f"(get-value ({' '.join(wanted)}))")
    return "\n".join(lines) + "\n"


# -------------------------------------------------------------------- reading

_TOKEN = re.compile(r'\s+|;[^\n]*|(?P<token>[()]|\|[^|\\]*\||"(?:[^"]|"")*"|[^\s()|";]+)')


def parse(text: str) -> list:
    """Read S-expressions into nested lists of atoms."""
    stack: list[list] = [[]]
    position = 0
    while position < len(text):
        match = _TOKEN.match(text, position)
        if match is None:
            raise SyntaxProblem(f"unexpected text at offset {position}: {text[position : position + 20]!r}")
        position = match.end()
        token = match["token"]
        if token is None:
            continue
        if token == "(":
            stack.append([])
        elif token == ")":
            if len(stack) == 1:
                raise SyntaxProblem("unbalanced ')'")
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(token[1:-1] if token[0] == "|" else token)
    if len(stack) != 1:
        raise SyntaxProblem("unbalanced '('")
    return stack[0]


def _constant(expression: object) -> Term | None:
    """Read a literal, or return None if this is not one."""
    if isinstance(expression, str):
        if expression in ("true", "false"):
            return t.boolean(expression == "true")
        if re.fullmatch(r"#b[01]+", expression):
            return t.bv(int(expression[2:], 2), len(expression) - 2)
        if re.fullmatch(r"#x[0-9a-fA-F]+", expression):
            return t.bv(int(expression[2:], 16), 4 * (len(expression) - 2))
    elif isinstance(expression, list) and len(expression) == 3 and expression[0] == "_":
        _, name, width = expression
        if isinstance(name, str) and isinstance(width, str) and re.fullmatch(r"bv\d+", name) and width.isdigit():
            return t.bv(int(name[2:]), int(width))
    return None


def value_of(expression: object) -> int | bool:
    """Read a Bool or bitvector value as printed in a model."""
    literal = _constant(expression)
    if literal is None:
        raise SyntaxProblem(f"not a value: {expression}")
    return literal.value


_OPERATORS: dict[str, Callable[..., Term]] = {
    "not": t.not_, "and": t.and_, "or": t.or_, "=>": t.implies, "=": t.eq, "distinct": t.ne, "ite": t.ite,
    "bvadd": t.add, "bvsub": t.sub, "bvmul": t.mul, "bvneg": t.neg,
    "bvudiv": t.udiv, "bvurem": t.urem, "bvsdiv": t.sdiv, "bvsrem": t.srem,
    "bvand": t.bvand, "bvor": t.bvor, "bvxor": t.bvxor, "bvnot": t.bvnot,
    "bvshl": t.shl, "bvlshr": t.lshr, "bvashr": t.ashr, "concat": t.concat,
    "bvult": t.ult, "bvule": t.ule, "bvugt": t.ugt, "bvuge": t.uge,
    "bvslt": t.slt, "bvsle": t.sle, "bvsgt": t.sgt, "bvsge": t.sge,
    "select": t.select, "store": t.store,
}  # fmt: skip


def read_sort(expression: object) -> Sort:
    if expression == "Bool":
        return BOOL
    if expression == ["Array", ["_", "BitVec", "64"], ["_", "BitVec", "8"]]:
        return HEAP
    match expression:
        case ["_", "BitVec", str(width)] if width.isdigit() and int(width) > 0:
            return int(width)
    raise SyntaxProblem(f"sort outside the query language: {expression}")


class Reader:
    """Reads terms over a table of known symbols."""

    def __init__(self, symbols: Mapping[str, Term] | None = None, operations: Iterable[str] = ()):
        self.symbols = dict(symbols or {})
        self.operations = set(operations)

    def declare(self, name: str, sort: Sort) -> Term:
        return self._add(name, t.var(name, sort))

    def operation(self, line: list) -> None:
        """Read ``(declare-fun name (sorts) sort)``, which has to be an operation that this tool knows."""
        known = t.OPERATIONS.get(line[1]) if len(line) == 4 and isinstance(line[1], str) else None
        if known is None or parse(_signature(known))[0] != line or known.name in self.operations:
            raise SyntaxProblem(f"not an operation of this tool, or declared again: {line}")
        self.operations.add(known.name)

    def _add(self, name: object, term: Term) -> Term:
        if not isinstance(name, str) or name in self.symbols:
            raise SyntaxProblem(f"cannot declare {name!r} (again)")
        self.symbols[name] = term
        return term

    def define(self, line: object) -> None:
        """Read ``(define-fun name () sort body)``."""
        if not isinstance(line, list) or len(line) != 5 or line[0] != "define-fun" or line[2] != []:
            raise SyntaxProblem(f"not a definition without parameters: {line}")
        body = self.term(line[4])
        if body.sort != read_sort(line[3]):
            raise SyntaxProblem(f"{line[1]} is declared as {line[3]} but its body has sort {body.sort}")
        self._add(line[1], body)

    def read(self, text: str) -> Term:
        """Read one term from text."""
        expressions = parse(text)
        if len(expressions) != 1:
            raise SyntaxProblem(f"expected one term, found {len(expressions)}: {text!r}")
        return self.term(expressions[0])

    def term(self, expression: object) -> Term:
        # An explicit stack: a chain of stores can nest deeper than Python's own.
        results: list[Term] = []
        work: list[tuple[object, bool]] = [(expression, False)]
        while work:
            item, ready = work.pop()
            literal = None if ready else _constant(item)
            if literal is not None:
                results.append(literal)
            elif isinstance(item, str):
                if item not in self.symbols:
                    raise SyntaxProblem(f"undeclared symbol {item!r}")
                results.append(self.symbols[item])
            elif not isinstance(item, list) or len(item) < 2:
                raise SyntaxProblem(f"malformed term {item}")
            elif not ready:
                work.append((item, True))
                work.extend((argument, False) for argument in reversed(item[1:]))
            else:
                count = len(item) - 1
                arguments, results[-count:] = results[-count:], []
                results.append(self._apply(item[0], arguments))
        return results[0]

    def _apply(self, head: object, arguments: list[Term]) -> Term:
        try:
            if isinstance(head, list):
                match head:
                    case ["_", "extract", str(high), str(low)] if high.isdigit() and low.isdigit():
                        return t.extract(int(high), int(low), *arguments)
                    case ["_", "zero_extend" | "sign_extend" as name, str(extra)] if extra.isdigit():
                        extend = t.zext if name == "zero_extend" else t.sext
                        width = arguments[0].sort
                        if not isinstance(width, int):
                            raise SortError(f"cannot extend a {width}")
                        return extend(arguments[0], width + int(extra))
            elif isinstance(head, str) and head in _OPERATORS:
                return _OPERATORS[head](*arguments)
            elif isinstance(head, str) and head in self.operations:
                return t.apply(head, *arguments)
        except SortError as problem:
            raise SyntaxProblem(f"ill-typed term: {problem}") from problem
        except TypeError as problem:
            raise SyntaxProblem(f"wrong number of arguments for {head}") from problem
        raise SyntaxProblem(f"operator outside the query language: {head}")


@dataclass
class Script:
    """A query read back from its text."""

    logic: str
    assertions: list[Term] = field(default_factory=list)
    want: list[Term] = field(default_factory=list)


def read_script(text: str) -> Script:
    """Read a saved query, or raise :class:`SyntaxProblem`."""
    reader = Reader()
    result: Script | None = None
    checked = False
    for command in parse(text):
        if not isinstance(command, list) or not command:
            raise SyntaxProblem(f"stray text {command!r}")
        name, *rest = command
        if name == "set-option" and rest == [":produce-models", "true"] and result is None:
            continue
        if name == "set-logic" and result is None and len(rest) == 1 and rest[0] in LOGICS:
            result = Script(rest[0])
            continue
        if result is None:
            raise SyntaxProblem(f"expected (set-logic ...) with one of {', '.join(LOGICS)}, found {command}")
        if checked:
            if name == "get-value" and len(rest) == 1 and isinstance(rest[0], list) and not result.want:
                result.want = [reader.term(item) for item in rest[0]]
                continue
            raise SyntaxProblem(f"unexpected {name} after check-sat")
        if name == "declare-const" and len(rest) == 2:
            reader.declare(rest[0], read_sort(rest[1]))
        elif name == "declare-fun":
            reader.operation(command)
        elif name == "define-fun":
            reader.define(command)
        elif name == "assert" and len(rest) == 1:
            term = reader.term(rest[0])
            if term.sort != BOOL:
                raise SyntaxProblem(f"asserted term has sort {term.sort}")
            result.assertions.append(term)
        elif name == "check-sat" and not rest:
            checked = True
        else:
            raise SyntaxProblem(f"command outside the query language: {command}")
    if result is None or not checked:
        raise SyntaxProblem("a query needs one set-logic and one check-sat")
    if "A" not in result.logic and any(term.sort == HEAP for term in reader.symbols.values()):
        raise SyntaxProblem(f"the query uses a heap but declares {result.logic}")
    if "UF" not in result.logic and reader.operations:
        raise SyntaxProblem(f"the query uses open operations but declares {result.logic}")
    return result
