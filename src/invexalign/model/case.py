"""Case files: which two functions to compare, under what contract.

A case is TOML. ``[left]``, ``[right]`` and ``[contract]`` say what is claimed.
``[tests]``, ``[search]`` and ``[solver]`` say how hard to try, and
can only ever turn an answer into UNKNOWN. Unknown keys are errors, so a
misspelt assumption is never silently dropped.

Schema 1 knows one buffer, whose base is an argument, and one return value. Schema 2 adds
any number of ``[[contract.regions]]``, also at fixed addresses, and the contract's
profile. Its functions may have a calling convention of their own, with inputs and named
results in any register, part of a register or condition flag.
"""

from __future__ import annotations

import functools
import hashlib
import operator
import pathlib
import re
import tomllib
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, fields
from itertools import combinations, pairwise
from typing import Any

from ..smt.smtlib import Reader, SyntaxProblem
from ..smt.solver import Budget
from ..smt.terms import BOOL, FALSE, HEAP, Term, bv, var
from . import isa
from .contract import HISTORICAL, MEMORY, PROFILES, STRICT, Contract, Input, Party, Problem, Region, Result, names_of_state
from .machine import STACK, Function
from .traces import EVERY, PATTERNS, StateFile, TestPlan

SCHEMAS = (1, 2)
#: How many bits an input or a result can have. Those that fit no general register came with schema 2.
WIDTHS = {1: (8, 16, 32, 64), 2: (1, 8, 16, 32, 64, 128, 256)}


class CaseError(ValueError):
    """The case file does not describe a valid comparison."""


@dataclass(frozen=True)
class Side:
    """One function: where it is, and how it takes its inputs."""

    binary: pathlib.Path
    sha256: str
    symbol: str
    #: The calling convention, as this function keeps to it.
    abi: isa.Abi
    arguments: Mapping[str, str]
    results: Mapping[str, str] = field(default_factory=dict)

    def check_binary(self) -> None:
        """The proof is about these exact bytes, so refuse any others."""
        try:
            found = hashlib.sha256(self.binary.read_bytes()).hexdigest()
        except OSError as problem:
            raise CaseError(f"cannot read {self.binary}: {problem.strerror}") from problem
        if found != self.sha256:
            raise CaseError(f"{self.binary} has SHA-256 {found}, but the case is about {self.sha256}")


@dataclass(frozen=True)
class SolverPlan:
    timeout_ms: int = 60_000
    memory_mb: int = 4096
    #: For questions asked while searching, where giving up is cheap.
    search_timeout_ms: int = 20_000

    @property
    def budget(self) -> Budget:
        return Budget(self.timeout_ms, self.memory_mb)

    @property
    def quick(self) -> Budget:
        return Budget(self.search_timeout_ms, self.memory_mb)


@dataclass(frozen=True)
class Limits:
    """Bounds on one step of the search. They can lose a candidate, never a behaviour."""

    #: Different graphs to attempt a proof for, and predicates to turn into graphs, with and without a claim about memory.
    candidates: int = 8
    predicates: int = 200
    #: How many of the best predicates each loop can choose from, if every loop gets one of its own.
    choices: int = 6
    #: The size of a graph, and the number of blocks on a path of one edge.
    edges: int = 60
    path: int = 400
    #: How often the search starts again after an input that the solver found has shown it something new.
    rounds: int = 4

    def grown(self, times: int) -> Limits:
        return Limits(**{limit.name: getattr(self, limit.name) * times for limit in fields(self)})


@dataclass(frozen=True)
class Given:
    """A condition on a state of each function, from somebody who knows which moments of the two belong together."""

    text: str
    term: Term
    #: Whether public memory has to be equal, too.
    heap: bool = False


@dataclass(frozen=True)
class SearchPlan:
    limits: Limits = field(default_factory=Limits)
    #: How many steps with growing limits there may be, and after how many seconds no new proof attempt begins.
    steps: int = 2
    seconds: int | None = None
    given: Given | None = None
    learn_from_failures: bool = True


@dataclass(frozen=True)
class Case:
    name: str
    title: str
    left: Side
    right: Side
    contract: Contract
    tests: TestPlan
    search: SearchPlan
    solver: SolverPlan
    #: The file's own contents, for the evidence bundle.
    source: Mapping[str, Any]

    @property
    def assistance(self) -> str:
        """What the case gives away about the proof."""
        return "none" if self.search.given is None else f"the alignment predicate {self.search.given.text}"

    def check_files(self) -> None:
        """Whether all the files that the case names are there, with the contents that it expects."""
        for side in (self.left, self.right):
            side.check_binary()
        try:
            states = self.tests.states.read() if self.tests.states else []
        except (ValueError, KeyError, TypeError) as problem:
            raise CaseError(f"tests.states: {problem}") from problem
        for state in states:
            if missing := {i.name for i in self.contract.inputs} - state.inputs.keys():
                raise CaseError(f"tests.states: {state.name} gives no value for {', '.join(sorted(missing))}")

    def differs(self, other: Case) -> list[str]:
        """Where two cases do not ask the same question. How hard to try for an answer is not part of it."""
        found = []
        for side in ("left", "right"):
            one, two = getattr(self, side), getattr(other, side)
            registers = {"registers of the arguments": "arguments", "registers of the results": "results"}
            parts = {"binary": "sha256", "function": "symbol", "calling convention": "abi", **registers}
            found += [f"the {what} on the {side}" for what, name in parts.items() if getattr(one, name) != getattr(two, name)]
        ours, theirs = self.contract, other.contract
        return found + [f"{f.name} in the contract" for f in fields(Contract) if getattr(ours, f.name) != getattr(theirs, f.name)]

    def problem(self, left: Function, right: Function) -> Problem:
        sides = ("L", left, self.left), ("R", right, self.right)
        parties = [Party(label, f, side.abi, side.arguments, side.results) for label, f, side in sides]
        return Problem(self.contract, *parties)


def load(path: pathlib.Path) -> Case:
    """Read a case file. Relative binary paths start from the file's folder."""
    try:
        data = tomllib.loads(path.read_text())
    except OSError as problem:
        raise CaseError(f"cannot read {path}: {problem.strerror}") from problem
    except tomllib.TOMLDecodeError as problem:
        raise CaseError(f"{path} is not valid TOML: {problem}") from problem
    try:
        return from_mapping(data, path.parent)
    except CaseError as problem:
        raise CaseError(f"{path}: {problem}") from problem


# ------------------------------------------------------------------- parsing


class _Table:
    """A TOML table that must be used up completely."""

    def __init__(self, data: object, where: str):
        if not isinstance(data, Mapping):
            raise CaseError(f"{where or 'the case'} must be a table")
        self.data = dict(data)
        self.where = where

    def name(self, key: str) -> str:
        return f"{self.where}.{key}" if self.where else key

    def take(self, key: str, kind: type, default: Any = None, *, required: bool = False) -> Any:
        if key not in self.data:
            if required:
                raise CaseError(f"{self.name(key)} is missing")
            return default
        value = self.data.pop(key)
        if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
            raise CaseError(f"{self.name(key)} must be {_NAMES[kind]}, not {value!r}")
        return value

    def table(self, key: str) -> _Table:
        return _Table(self.data.pop(key, {}), self.name(key))

    def list_of(self, key: str, kind: type, default: tuple) -> tuple:
        values = self.take(key, list, None)
        if values is None:
            return default
        for value in values:
            if not isinstance(value, kind) or isinstance(value, bool):
                raise CaseError(f"{self.name(key)} must hold only {_NAMES[kind]}s, not {value!r}")
        return tuple(values)

    def done(self) -> None:
        if self.data:
            unknown = ", ".join(self.name(k) for k in sorted(self.data))
            raise CaseError(f"unknown setting: {unknown}")


_NAMES = {int: "an integer", str: "a string", bool: "true or false", list: "a list", dict: "a table"}


def from_mapping(data: Mapping[str, Any], folder: pathlib.Path) -> Case:
    top = _Table(data, "")
    schema = top.take("schema", int, required=True)
    if schema not in SCHEMAS:
        raise CaseError(f"schema {schema} is not supported, this version reads {' and '.join(map(str, SCHEMAS))}")
    name = top.take("name", str, required=True)
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
        raise CaseError(f"name must be lower-case words joined by dashes or underscores, not {name!r}")
    title = top.take("title", str, name)
    abis = [_abi(data.get(side)) for side in ("left", "right")]
    contract = _contract(top.table("contract"), schema, abis)
    left, right = (_side(top.table(side), folder, contract, schema, label) for side, label in (("left", "L"), ("right", "R")))
    case = Case(
        name=name,
        title=title,
        left=left,
        right=right,
        contract=contract,
        tests=_tests(top.table("tests"), contract, folder),
        search=_search(top.table("search"), {i.name: var(i.name, i.bits) for i in contract.inputs} | _state([left.abi, right.abi])),
        solver=_solver(top.table("solver")),
        source=data,
    )
    top.done()
    return case


def _abi(side: object) -> isa.Abi | None:
    """The calling convention that a side names, if it names one. What is wrong with it comes up later."""
    try:
        return isa.find(side["isa"], side["abi"])  # type: ignore[index]
    except (KeyError, TypeError, ValueError):
        return None


def _side(table: _Table, folder: pathlib.Path, contract: Contract, schema: int, label: str) -> Side:
    try:
        abi = isa.find(table.take("isa", str, required=True), table.take("abi", str, required=True))
    except ValueError as problem:
        raise CaseError(f"{table.where}: {problem}") from problem
    digest = table.take("sha256", str, required=True)
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise CaseError(f"{table.name('sha256')} must be 64 lower-case hex digits")
    arguments = table.take("arguments", dict, required=True)
    #: Nobody needs the stack pointer any more if the function does not return.
    preserved = (*abi.callee_saved, *((abi.stack_pointer,) if contract.before_return else ()))
    given = _places(table.name("arguments"), arguments, {i.name: i.bits for i in contract.passed}, abi, preserved)
    used: set[tuple[str, int]] = set()
    for name, place in given.items():
        bits = {(place.register, place.low + n) for n in range(place.width)}
        if used & bits or (schema == 1 and place.register not in abi.arguments):
            raise CaseError(f"{table.name('arguments')}.{name}: {arguments[name]} is not a free argument register of {abi.name}")
        used |= bits
    results: dict[str, str] = {}
    left: dict[str, isa.Place] = {}
    clobbers: tuple[str, ...] = ()
    wanted = {r.name: r.bits for r in contract.results}
    if schema >= 2:
        results = table.take("results", dict, {})
        left = _places(table.name("results"), results, wanted, abi, preserved)
        clobbers = table.list_of("clobbers", str, ())
        if unknown := [name for name in clobbers if name not in preserved]:
            raise CaseError(f"{table.name('clobbers')}: {abi.name} does not ask a function to preserve {unknown[0]}")
    # A result takes its own bits from what the function has to preserve, and no others. For more, the case has to say so.
    leaves = [isa.Place(place.register, place.low, min(place.width, wanted[name])) for name, place in left.items()]
    for name in (name for name in preserved if name not in clobbers):
        place = abi.find(name)
        taken = functools.reduce(operator.or_, (other.bits for other in leaves if other.register == place.register), 0)
        if place.bits & ~taken == 0 or (taken and name == abi.stack_pointer):
            raise CaseError(f"{table.name('clobbers')} must name {name}, which carries a result and which {abi.name} asks the function to preserve")
    flags_in = {arguments[name] for name, place in given.items() if place.register == isa.FLAG_WORD}
    flags_in |= abi.flags_among(contract.asked(label, contract.on_entry).get(isa.FLAGS_AT_ENTRY, 0))
    flags_out = {results[name] for name, place in left.items() if place.register == isa.FLAG_WORD}
    flags_out |= abi.flags_among(contract.asked(label).get(isa.FLAG_WORD, 0))
    side = Side(
        binary=folder / table.take("binary", str, required=True),
        sha256=digest,
        symbol=table.take("symbol", str, required=True),
        abi=abi.changed(clobbers, flags_in, flags_out, leaves),
        arguments=arguments,
        results=results,
    )
    table.done()
    return side


def _places(where: str, named: Mapping[str, Any], wanted: Mapping[str, int], abi: isa.Abi, preserved: Collection[str]) -> dict[str, isa.Place]:
    """Where each input or result is, for registers that a caller can put something into and look at."""
    if named.keys() != wanted.keys():
        raise CaseError(f"{where} must name a register for each of {', '.join(wanted) or 'nothing'}")
    reserved = {abi.stack_pointer, abi.link_register, *abi.fixed, *abi.shared, *isa.FLAGS} - {*preserved}
    found = {}
    for name, register in named.items():
        try:
            place = found[name] = abi.find(register)
        except (ValueError, TypeError) as problem:
            raise CaseError(f"{where}.{name}: {problem}") from problem
        if place.width < wanted[name]:
            raise CaseError(f"{where}.{name}: {register} holds {place.width} bits, but {name} has {wanted[name]}")
        if place.register in reserved:
            raise CaseError(f"{where}.{name}: {register} has a use of its own in {abi.name}")
    return found


def _contract(table: _Table, schema: int, abis: Sequence[isa.Abi | None]) -> Contract:
    inputs = [Input(*item) for item in _named(table, "inputs", "an input", schema).items()]
    symbols = {i.name: var(i.name, i.bits) for i in inputs}
    regions, apart, profile = [], (), STRICT
    results: tuple[Result, ...] = ()
    compares_memory, shared_stack, before_return = True, False, False
    indices, rounds, two_nans = None, None, True
    unseen: frozenset[str] = frozenset()
    if "buffer" in table.data:
        regions.append(_region(table.table("buffer"), symbols, "buffer"))
    if schema >= 2:
        regions += _regions(table, symbols)
        apart = _apart(table, [r.name for r in regions])
        profile = table.take("profile", str, STRICT)
        if profile not in PROFILES:
            raise CaseError(f"{table.name('profile')} must be {' or '.join(PROFILES)}")
        results = tuple(Result(*item) for item in _named(table, "results", "a result", schema).items())
        unseen = frozenset(table.list_of("unseen", str, ()))
        if unknown := unseen - symbols.keys():
            raise CaseError(f"{table.name('unseen')}: there is no input {min(unknown)}")
        compares_memory = _choice(table, "memory", "compared", "ignored")
        shared_stack = not _choice(table, "frames", "private", "shared")
        before_return = not _choice(table, "ends", "after the return", "before the return")
        if (bounds := table.list_of("indices", int, ())) and (len(bounds) != 2 or not 0 <= bounds[0] <= bounds[1] < 1 << 64):
            raise CaseError(f"{table.name('indices')} must be the lowest and the highest value that an index register may have")
        indices = range(bounds[0], bounds[1] + 1) if bounds else None
        rounds = table.take("rounds", int, None)
        if rounds is not None and rounds < 1:
            raise CaseError(f"{table.name('rounds')} must be at least 1")
        two_nans = _choice(table, "nans", "any", "at most one")
        changed = shared_stack, before_return, not compares_memory, indices is not None, rounds is not None, not two_nans
        if profile != HISTORICAL and any(changed):
            what = "have a shared stack, ignore memory, end before the return, or leave out some runs"
            raise CaseError(f"{table.where}: only a {HISTORICAL} contract can {what}")
    returns = table.take("returns", int)
    if returns is not None and returns not in (8, 16, 32, 64):
        raise CaseError(f"{table.name('returns')} must be 8, 16, 32 or 64 bits")
    stack, above = table.take("stack", int, 4096), table.take("stack_above", int, 0) if before_return else 0
    for key, size in (("stack", stack), ("stack_above", above)):
        if size < 0 or size % 16 or size > 1 << 30:
            raise CaseError(f"{table.name(key)} must be a multiple of 16 bytes, up to 1 GiB")
    # A historical contract can also speak about what only one of the functions starts with.
    entry = _state(abis, isa.FLAGS_AT_ENTRY) if profile == HISTORICAL else {}
    at_end = _at_end(abis, shared_stack)
    at_start = symbols if schema == 1 else {**symbols, MEMORY: var(MEMORY, HEAP), **entry}
    contract = Contract(
        inputs=tuple(inputs),
        regions=tuple(regions),
        returns=returns,
        assume=_conditions(table, "assume", at_start),
        ensure=_conditions(table, "ensure", {**symbols, **at_end}) if schema >= 2 else (),
        must_admit=_conditions(table, "must_admit", at_start),
        stack=stack,
        apart=apart,
        profile=profile,
        results=results,
        compares_memory=compares_memory,
        shared_stack=shared_stack,
        indices=indices,
        rounds=rounds,
        two_nans=two_nans,
        before_return=before_return,
        stack_above=above,
        unseen=unseen,
    )
    if contract.compared is FALSE:
        always = ". Its conditions at the end hold whatever the functions do" if contract.ensure else ""
        raise CaseError(f"the contract has no output: give it a return value, or memory that the functions may write and the caller sees{always}")
    table.done()
    return contract


def _named(table: _Table, key: str, one: str, schema: int) -> dict[str, int]:
    """Inputs or results, each with its number of bits."""
    found = table.take(key, dict, {}, required=key == "inputs")
    *some, last = WIDTHS[schema]
    for name, bits in found.items():
        if not re.fullmatch(r"[A-Z][A-Za-z0-9_]*", name):
            raise CaseError(f"{table.name(key)}: {name!r} must start with a capital letter and hold only letters, digits and _")
        if name in ("L", "R") or type(bits) is not int or bits not in WIDTHS[schema]:
            raise CaseError(f"{table.name(key)}.{name}: {one} is {', '.join(map(str, some))} or {last} bits wide and not called L or R")
    return found


def _choice(table: _Table, key: str, usual: str, other: str) -> bool:
    """Whether a setting with two values has the usual one."""
    if (value := table.take(key, str, usual)) not in (usual, other):
        raise CaseError(f"{table.name(key)} must be {usual} or {other}, not {value!r}")
    return value == usual


def _conditions(table: _Table, key: str, symbols: Mapping[str, Term]) -> tuple[tuple[str, Term], ...]:
    """Conditions on the inputs, written as SMT-LIB terms with a plain-word name."""
    found = []
    for text, source in table.take(key, dict, {}).items():
        found.append((text, _condition(table.name(key), text, source, symbols)))
    return tuple(found)


def _condition(where: str, text: str, source: str, symbols: Mapping[str, Term]) -> Term:
    try:
        term = Reader(symbols).read(source)
    except (SyntaxProblem, TypeError) as problem:
        raise CaseError(f"{where}: {text!r}: {problem}") from problem
    if term.sort != BOOL:
        raise CaseError(f"{where}: {text!r} is not a condition")
    return term


def _regions(table: _Table, symbols: Mapping[str, Term]) -> list[Region]:
    found: list[Region] = []
    for number, entry in enumerate(table.take("regions", list, [])):
        where = _Table(entry, f"{table.name('regions')}[{number}]")
        name = where.take("name", str, required=True)
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or name in ("stack", *(r.name for r in found)):
            raise CaseError(f"{where.name('name')} must be a new name in lower-case letters, digits and _, not {name!r}")
        found.append(_region(where, symbols, name))
    places = sorted((place.start, place.stop, r.name) for r in found if (place := r.place) is not None)
    for (_, end, one), (start, _, other) in pairwise(places):
        if start < end:
            raise CaseError(f"{table.name('regions')}: {one} and {other} overlap")
    return found


def _apart(table: _Table, names: list[str]) -> tuple[tuple[str, str], ...]:
    """``separate = true``, or a list of pairs of regions that do not overlap."""
    value = table.data.pop("separate", False)
    if isinstance(value, bool):
        return tuple(combinations(names, 2)) if value else ()
    if not isinstance(value, list) or any(not isinstance(pair, list) or len(pair) != 2 or not {*pair} <= {*names} for pair in value):
        raise CaseError(f"{table.name('separate')} must be true, false or a list of pairs of regions")
    return tuple((one, other) for one, other in value)


def _region(table: _Table, symbols: Mapping[str, Term], name: str) -> Region:
    address = table.take("address", int) if name != "buffer" else None
    base = table.take("base", str, required=address is None)
    if address is not None:
        if base is not None or not 0 < address < 1 << 64:
            raise CaseError(f"{table.name('address')} must be a positive 64-bit number, and there is no base then")
    elif base not in symbols or symbols[base].sort != 64:
        raise CaseError(f"{table.name('base')} must name a 64-bit input")
    count = table.data.pop("count", None)
    if isinstance(count, str) and count in symbols and count != base:
        size = symbols[count]
    elif isinstance(count, int) and not isinstance(count, bool) and 0 < count < 1 << 32:
        size = bv(count, 32)
    else:
        raise CaseError(f"{table.name('count')} must name an input or be a positive integer")
    stride, align = table.take("stride", int, required=True), table.take("align", int, 1)
    if not 0 < stride <= 4096:
        raise CaseError(f"{table.name('stride')} must be between 1 and 4096 bytes")
    if align < 1 or align & (align - 1) or align > 4096:
        raise CaseError(f"{table.name('align')} must be a power of two, up to 4096")
    access = table.take("access", str, "read-write")
    if access not in ("read-write", "read-only"):
        raise CaseError(f"{table.name('access')} must be read-write or read-only")
    if address is not None and address % align:
        raise CaseError(f"{table.name('address')} is not a multiple of {align}")
    region = Region(
        name=name,
        base=symbols[base] if address is None else bv(address, 64),
        count=size,
        stride=stride,
        align=align,
        writable=access == "read-write",
        observable=table.take("observable", bool, True),
    )
    table.done()
    return region


def _tests(table: _Table, contract: Contract, folder: pathlib.Path) -> TestPlan:
    default = TestPlan()
    plan = TestPlan(
        seed=table.take("seed", int, default.seed),
        training=table.list_of("training", int, default.training),
        held_out=table.list_of("held_out", int, default.held_out),
        blind=table.list_of("blind", int, default.blind),
        residues=table.list_of("residues", int, default.residues),
        patterns=table.list_of("patterns", str, default.patterns),
        samples=table.take("samples", int, default.samples),
        values=_pools(table, contract),
        states=_states(table, folder),
        limit=table.take("limit", int, default.limit),
    )
    if unknown := set(plan.patterns) - {*PATTERNS, EVERY}:
        raise CaseError(f"{table.name('patterns')}: unknown pattern {min(unknown)!r}, choose from {', '.join((*PATTERNS, EVERY))}")
    if any(not 0 <= r < 8 for r in plan.residues):
        raise CaseError(f"{table.name('residues')} are addresses modulo 8")
    for region in contract.regions:
        if not region.base.is_const and any(r % min(region.align, 8) for r in plan.residues):
            raise CaseError(f"{table.name('residues')} must respect the {region.align}-byte alignment in the contract")
    if any(c < 0 for c in (*plan.training, *plan.held_out, *plan.blind)) or plan.samples < 1 or plan.limit < 1:
        raise CaseError(f"{table.where}: sizes and limits must be positive")
    table.done()
    return plan


def _states(table: _Table, folder: pathlib.Path) -> StateFile | None:
    """``states = { file = "...", sha256 = "..." }``: entry states to use besides the generated ones."""
    if "states" not in table.data:
        return None
    named = table.table("states")
    found = StateFile(folder / named.take("file", str, required=True), named.take("sha256", str, required=True))
    named.done()
    return found


def _pools(table: _Table, contract: Contract) -> dict[str, tuple[int, ...]]:
    """``values = { I = [0, 4] }``: what to try for an input that is not the buffer."""
    widths = {i.name: i.bits for i in contract.inputs}
    for region in contract.regions:
        for term in (region.base, region.count):
            if not term.is_const:
                widths.pop(str(term.param), None)
    pools = table.table("values")
    for name, values in pools.data.items():
        if name not in widths:
            raise CaseError(f"{pools.name(name)}: choose from {', '.join(widths) or 'nothing'}")
        if not isinstance(values, list) or not values or any(type(v) is not int or not 0 <= v < 1 << widths[name] for v in values):
            raise CaseError(f"{pools.name(name)} must list integers of {widths[name]} bits")
    return {name: tuple(values) for name, values in pools.data.items()}


def _state(abis: Sequence[isa.Abi | None], flag_word: str = "") -> dict[str, Term]:
    """What a condition on both states can be about: the registers and the memory of each side."""
    return {name: term for label, abi in zip("LR", abis, strict=True) if abi for name, term in names_of_state(label, abi, flag_word).items()}


def _at_end(abis: Sequence[isa.Abi | None], shared_stack: bool) -> dict[str, Term]:
    """The same when both functions are done. Then nobody can see how the lifter keeps the flags, nor modes of the processor."""
    hidden = {f"{label}.{name}" for label, abi in zip("LR", abis, strict=True) if abi for name in (*isa.FLAGS, *abi.fixed, *abi.shared)}
    hidden |= {f"L.{STACK}", f"R.{STACK}"} if shared_stack else set()
    return {name: term for name, term in _state(abis, isa.FLAG_WORD).items() if name not in hidden}


def _search(table: _Table, names: Mapping[str, Term]) -> SearchPlan:
    default = SearchPlan()
    limits = {f.name: table.take(f.name, int, f.default) for f in fields(Limits)}
    text, heap = table.take("predicate", str, ""), table.take("predicate_with_memory", bool, False)
    given = Given(text, _condition(table.name("predicate"), text, text, names), heap) if text else None
    if heap and not text:
        raise CaseError(f"{table.name('predicate_with_memory')} needs a predicate")
    plan = SearchPlan(
        limits=Limits(**limits),
        steps=table.take("steps", int, default.steps),
        seconds=table.take("seconds", int, default.seconds),
        given=given,
        learn_from_failures=table.take("learn_from_failures", bool, default.learn_from_failures),
    )
    if min(*limits.values(), plan.steps, plan.seconds or 1) < 1 or plan.seconds == 0:
        raise CaseError(f"{table.where}: every limit must be at least 1")
    table.done()
    return plan


def _solver(table: _Table) -> SolverPlan:
    plan = SolverPlan(**{f.name: table.take(f.name, int, f.default) for f in fields(SolverPlan)})
    if min(plan.timeout_ms, plan.memory_mb, plan.search_timeout_ms) < 1:
        raise CaseError(f"{table.where}: every budget must be at least 1")
    table.done()
    return plan
