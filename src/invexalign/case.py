"""Case files: which two functions to compare, under what contract.

A case is TOML. ``[left]``, ``[right]`` and ``[contract]`` say what is claimed.
``[tests]``, ``[search]``, ``[solver]`` and ``[memory]`` say how hard to try, and
can only ever turn an answer into UNKNOWN. Unknown keys are errors, so a
misspelt assumption is never silently dropped.

Schema 1 knows one buffer, whose base is an argument. Schema 2 adds any number of
``[[contract.regions]]``, also at fixed addresses, and the contract's profile.
"""

from __future__ import annotations

import hashlib
import pathlib
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from itertools import combinations, pairwise
from typing import Any

from . import isa
from .contract import PROFILES, STRICT, Contract, Input, Party, Problem, Region
from .machine import Function
from .outcome import Limits
from .smtlib import Reader, SyntaxProblem
from .solver import Budget
from .terms import BOOL, FALSE, Term, bv, var
from .traces import PATTERNS, StateFile, TestPlan

SCHEMAS = (1, 2)


class CaseError(ValueError):
    """The case file does not describe a valid comparison."""


@dataclass(frozen=True)
class Side:
    """One function: where it is, and how it takes its inputs."""

    binary: pathlib.Path
    sha256: str
    symbol: str
    abi: isa.Abi
    arguments: Mapping[str, str]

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
class MemoryPlan:
    """How symbolic addresses are handled.

    ``symbolic`` keeps every address. ``bounded`` enumerates them, for debugging
    the lifter. It refuses more than ``max_targets`` and never proves anything.
    """

    mode: str = "symbolic"
    max_targets: int = 256


@dataclass(frozen=True)
class SearchPlan:
    limits: Limits = field(default_factory=Limits)
    rounds: int = 4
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
    memory: MemoryPlan
    #: The file's own contents, for the evidence bundle.
    source: Mapping[str, Any]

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
            parts = {"binary": "sha256", "function": "symbol", "calling convention": "abi", "registers of the arguments": "arguments"}
            found += [f"the {what} on the {side}" for what, name in parts.items() if getattr(one, name) != getattr(two, name)]
        ours, theirs = self.contract, other.contract
        return found + [f"{f.name} in the contract" for f in fields(Contract) if getattr(ours, f.name) != getattr(theirs, f.name)]

    def problem(self, left: Function, right: Function) -> Problem:
        parties = [Party(label, f, side.abi, side.arguments) for label, f, side in (("L", left, self.left), ("R", right, self.right))]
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
    contract = _contract(top.table("contract"), schema)
    left, right = (_side(top.table(side), folder, contract) for side in ("left", "right"))
    case = Case(
        name=name,
        title=title,
        left=left,
        right=right,
        contract=contract,
        tests=_tests(top.table("tests"), contract, folder),
        search=_search(top.table("search")),
        solver=_solver(top.table("solver")),
        memory=_memory(top.table("memory")),
        source=data,
    )
    top.done()
    return case


def _side(table: _Table, folder: pathlib.Path, contract: Contract) -> Side:
    try:
        abi = isa.find(table.take("isa", str, required=True), table.take("abi", str, required=True))
    except ValueError as problem:
        raise CaseError(f"{table.where}: {problem}") from problem
    digest = table.take("sha256", str, required=True)
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise CaseError(f"{table.name('sha256')} must be 64 lower-case hex digits")
    arguments = table.take("arguments", dict, required=True)
    wanted = {i.name: i.bits for i in contract.inputs}
    if arguments.keys() != wanted.keys():
        raise CaseError(f"{table.name('arguments')} must name a register for each of {', '.join(wanted)}")
    used = set()
    for name, register in arguments.items():
        try:
            full, width = abi.view(register)
        except (ValueError, TypeError) as problem:
            raise CaseError(f"{table.name('arguments')}.{name}: {problem}") from problem
        if width < wanted[name]:
            raise CaseError(f"{table.name('arguments')}.{name}: {register} holds {width} bits, but {name} has {wanted[name]}")
        if full not in abi.arguments or full in used:
            raise CaseError(f"{table.name('arguments')}.{name}: {register} is not a free argument register of {abi.name}")
        used.add(full)
    side = Side(
        binary=folder / table.take("binary", str, required=True),
        sha256=digest,
        symbol=table.take("symbol", str, required=True),
        abi=abi,
        arguments=arguments,
    )
    table.done()
    return side


def _contract(table: _Table, schema: int) -> Contract:
    widths = table.take("inputs", dict, required=True)
    inputs = []
    for name, bits in widths.items():
        if not re.fullmatch(r"[A-Z][A-Za-z0-9_]*", name):
            raise CaseError(f"{table.name('inputs')}: {name!r} must start with a capital letter and hold only letters, digits and _")
        if name in ("L", "R") or bits not in (8, 16, 32, 64):
            raise CaseError(f"{table.name('inputs')}.{name}: an input is 8, 16, 32 or 64 bits wide and not called L or R")
        inputs.append(Input(name, bits))
    symbols = {i.name: var(i.name, i.bits) for i in inputs}
    regions, apart, profile = [], (), STRICT
    if "buffer" in table.data:
        regions.append(_region(table.table("buffer"), symbols, "buffer"))
    if schema >= 2:
        regions += _regions(table, symbols)
        apart = _apart(table, [r.name for r in regions])
        profile = table.take("profile", str, STRICT)
        if profile not in PROFILES:
            raise CaseError(f"{table.name('profile')} must be {' or '.join(PROFILES)}")
    returns = table.take("returns", int)
    if returns is not None and returns not in (8, 16, 32, 64):
        raise CaseError(f"{table.name('returns')} must be 8, 16, 32 or 64 bits")
    stack = table.take("stack", int, 4096)
    if stack < 0 or stack % 16 or stack > 1 << 30:
        raise CaseError(f"{table.name('stack')} must be a multiple of 16 bytes, up to 1 GiB")
    contract = Contract(
        inputs=tuple(inputs),
        regions=tuple(regions),
        returns=returns,
        assume=_conditions(table, "assume", symbols),
        must_admit=_conditions(table, "must_admit", symbols),
        stack=stack,
        apart=apart,
        profile=profile,
    )
    if contract.compared is FALSE:
        raise CaseError("the contract has no output: give it a return value, or memory that the functions may write and the caller sees")
    table.done()
    return contract


def _conditions(table: _Table, key: str, symbols: Mapping[str, Term]) -> tuple[tuple[str, Term], ...]:
    """Conditions on the inputs, written as SMT-LIB terms with a plain-word name."""
    found = []
    for text, source in table.take(key, dict, {}).items():
        try:
            term = Reader(symbols).read(source)
        except (SyntaxProblem, TypeError) as problem:
            raise CaseError(f"{table.name(key)}: {text!r}: {problem}") from problem
        if term.sort != BOOL:
            raise CaseError(f"{table.name(key)}: {text!r} is not a condition")
        found.append((text, term))
    return tuple(found)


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
    if unknown := set(plan.patterns) - set(PATTERNS):
        raise CaseError(f"{table.name('patterns')}: unknown pattern {min(unknown)!r}, choose from {', '.join(PATTERNS)}")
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


def _search(table: _Table) -> SearchPlan:
    default = SearchPlan()
    limits = {f.name: table.take(f.name, int, f.default) for f in fields(Limits)}
    plan = SearchPlan(
        limits=Limits(**limits),
        rounds=table.take("rounds", int, default.rounds),
        learn_from_failures=table.take("learn_from_failures", bool, default.learn_from_failures),
    )
    if min(*limits.values(), plan.rounds) < 1:
        raise CaseError(f"{table.where}: every limit must be at least 1")
    table.done()
    return plan


def _solver(table: _Table) -> SolverPlan:
    plan = SolverPlan(**{f.name: table.take(f.name, int, f.default) for f in fields(SolverPlan)})
    if min(plan.timeout_ms, plan.memory_mb, plan.search_timeout_ms) < 1:
        raise CaseError(f"{table.where}: every budget must be at least 1")
    table.done()
    return plan


def _memory(table: _Table) -> MemoryPlan:
    plan = MemoryPlan(table.take("mode", str, "symbolic"), table.take("max_targets", int, 256))
    if plan.mode not in ("symbolic", "bounded"):
        raise CaseError(f"{table.name('mode')} must be symbolic or bounded")
    if plan.max_targets < 1:
        raise CaseError(f"{table.name('max_targets')} must be at least 1")
    table.done()
    return plan
