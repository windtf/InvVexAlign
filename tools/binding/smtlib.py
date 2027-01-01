"""The functions of invexalign.smtlib that a proof needs, by the parser and printer of the Bitwuzla library."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

import bitwuzla

from invexalign.smtlib import SyntaxProblem, comment_lines, sort_text, symbol_text

from . import terms as t
from .terms import Sort, Term


class Assertion:
    """One assumption or goal. The library keeps no comments, so the note does not reach the file."""

    def __init__(self, term: Term, note: str = ""):
        self.term, self.note = term, note


def options() -> bitwuzla.Options:
    chosen = bitwuzla.Options()
    chosen.set(bitwuzla.Option.PRODUCE_MODELS, True)
    return chosen


def solver(assertions: Sequence[Assertion]) -> bitwuzla.Bitwuzla:
    found = bitwuzla.Bitwuzla(t.manager, options())
    for assertion in assertions:
        found.assert_formula(assertion.term.native)
    return found


def script(assertions: Sequence[Assertion], *, comments: Iterable[str] = (), want: Sequence[Term] = ()) -> str:
    return "".join(f"{line}\n" for comment in comments for line in comment_lines(comment)) + solver(assertions).print_formula("smt2", 16)


class Printer:
    def __init__(self, roots: Iterable[Term]):
        self.definitions: list[str] = []

    def text(self, root: Term) -> str:
        return root.native.str(16)


class Reader:
    """Reads terms over a table of known symbols."""

    def __init__(self, symbols: Mapping[str, Term] | None = None, operations: Iterable[str] = ()):
        self.symbols: dict[str, Term] = {}
        self.parser = bitwuzla.Parser(t.manager, bitwuzla.Options())
        self.ours: dict[bitwuzla.Term, bitwuzla.Term] = {}
        self._run("(set-logic QF_AUFBV)")
        self._declare(symbols or {})

    def _run(self, text: str) -> None:
        try:
            self.parser.parse(text, True, False)
        except bitwuzla.BitwuzlaException as problem:
            raise SyntaxProblem(str(problem)) from problem

    def _declare(self, symbols: Mapping[str, Term]) -> None:
        self._run("".join(f"(declare-const {symbol_text(name)} {sort_text(term.sort)})" for name, term in symbols.items()))
        self.symbols |= symbols
        self.ours |= {native: self.symbols[native.symbol()].native for native in self.parser.get_declared_funs() if native.symbol() in symbols}

    def declare(self, name: str, sort: Sort) -> Term:
        self._declare({name: t.var(name, sort)})
        return self.symbols[name]

    def define(self, text: str) -> None:
        self._run(text)

    def read(self, text: str) -> Term:
        try:
            return t.simplified(t.manager.substitute_term(self.parser.parse_term(text), self.ours))
        except bitwuzla.BitwuzlaException as problem:
            raise SyntaxProblem(str(problem)) from problem


def parse(text: str) -> list[str]:
    """The library reads text, not lists of atoms. So a command stays as it is."""
    return [text]


def operations(*roots: Term) -> list:
    return [t.OPERATIONS[name] for name in sorted({term.args[0].param for term in t.postorder(*roots) if term.op == "apply"})]


def _not_needed(*_: object, **__: object) -> None:
    raise NotImplementedError("only the search and the checker of saved files ask for this")


logic_of = read_script = value_of = _not_needed
__all__ = ["Assertion", "Printer", "Reader", "SyntaxProblem", "logic_of", "operations", "parse", "read_script", "script", "solver", "value_of"]
