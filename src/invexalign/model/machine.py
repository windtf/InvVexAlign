"""A lifted function, and how to run it on symbols or on numbers.

This is the border between the lifter and everything else. A :class:`Block`
says what one basic block does as a function of the registers at its start:
an ordered list of loads and stores, and one :class:`Exit` for each way out.
Nothing in it mentions the framework that produced it, so the proof rules, the
learner and the recheck run without angr.

Locations are function-relative (``+0x1c``). Two are special: ``entry`` comes
before the first instruction, and ``exit`` after the return. A location that
starts with ``!`` stands for behaviour outside the supported language, such as
a system call. Nothing leads out of it, so a proof has to show that nothing
leads into it.

Within a block, a register's name is its value at the start of the block, and
``load0``, ``load1``, ... are the loaded values. ``open0``, ``open1``, ... are values that
the processor's manual leaves open.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from signal import SIGFPE, SIGSEGV, Signals
from typing import NamedTuple, Protocol, cast

from ..smt.floats import estimates, makes_an_estimate, meets_two_nans
from ..smt.smtlib import Printer, Reader, parse
from ..smt.terms import BOOL, FALSE, HEAP, OPERATIONS, TRUE, HeapValue, Term, and_, evaluate, ite, not_, or_, postorder, read, substitute, var, variables, write

ENTRY, EXIT = "entry", "exit"
PUBLIC, STACK = "public", "stack"
#: The tables that a function has in its own image. Nothing writes there, and each side has its own.
CONSTANTS = "constants"

#: Where a saved function lists the constants that it reads.
CONSTANTS_KEY = "read from the image"

#: Two of the ``!`` locations stand for a condition that has to be ruled out.
#: The others name something that the lifter does not support.
MISALIGNED_STACK, UNEXPECTED_FLAGS = CONDITIONS = "!misaligned-stack", "!unexpected-flags"


def in_words(location: str) -> str:
    """``!syscall@+0x19`` as ``syscall at +0x19``."""
    return location.removeprefix("!").replace("@", " at ")


class Unsupported(Exception):
    """The code does something this tool does not model."""


# --------------------------------------------------------------------- blocks


@dataclass(frozen=True)
class Load:
    at: str
    address: Term
    size: int
    #: The variable that stands for the loaded value in the rest of the block.
    result: Term
    region: str = PUBLIC
    #: If the guard is false, nothing is read and the result is ``otherwise``.
    guard: Term = TRUE
    otherwise: Term | None = None
    #: The condition for getting this far: earlier side exits were not taken.
    reached: Term = TRUE

    def __post_init__(self) -> None:
        if self.guard is not TRUE and self.otherwise is None:
            raise ValueError(f"the guarded load at {self.at} has no value for when it is skipped")

    @property
    def terms(self) -> tuple[Term, ...]:
        """Everything that the event is computed from."""
        return self.address, self.guard, self.reached, *(() if self.otherwise is None else (self.otherwise,))


@dataclass(frozen=True)
class Store:
    at: str
    address: Term
    value: Term
    region: str = PUBLIC
    guard: Term = TRUE
    reached: Term = TRUE

    @property
    def size(self) -> int:
        assert isinstance(self.value.sort, int)
        return self.value.sort // 8

    @property
    def terms(self) -> tuple[Term, ...]:
        """Everything that the event is computed from."""
        return self.address, self.guard, self.reached, self.value


@dataclass(frozen=True)
class Check:
    """A condition without which the processor faults instead of going on.

    If the condition is ``granted``, the contract promises it. It then says nothing about a run in which it fails.
    """

    at: str
    condition: Term
    #: What is wrong otherwise, such as "a misaligned address".
    fault: str
    reached: Term = TRUE
    granted: bool = False
    #: What the process gets if it fails.
    signal: Signals = SIGSEGV

    @property
    def terms(self) -> tuple[Term, ...]:
        """Everything that the event is computed from."""
        return self.condition, self.reached


@dataclass(frozen=True)
class Open:
    """A value that the processor's manual leaves open. A proof takes it for anything at all, each time anew."""

    at: str
    #: The variable that stands for it in the rest of the block.
    result: Term
    #: What the lifter has instead. Runs on numbers go on with it.
    usual: Term
    reached: Term = TRUE

    @property
    def size(self) -> int:
        assert isinstance(self.result.sort, int)
        return self.result.sort // 8

    @property
    def terms(self) -> tuple[Term, ...]:
        """Everything that the event is computed from."""
        return self.usual, self.reached


@dataclass(frozen=True)
class Call:
    """A direct call. ``frame`` lists argument registers that may directly hold values
    derived from the caller's stack pointer. These include ``r10`` and ``ymm0`` through ``ymm7``.
    If ``STACK in call.forgets``, this list may miss ways the callee can reach the stack.
    """

    at: str
    callee: str
    frame: tuple[str, ...]
    results: Mapping[str, Term]
    forgets: tuple[str, ...]
    reached: Term = TRUE

    @property
    def terms(self) -> tuple[Term, ...]:
        return self.reached, *(var(name, 256 if name.startswith("ymm") else 64) for name in self.frame)


@dataclass(frozen=True)
class CallResult:
    registers: Mapping[str, int]
    writes: tuple[tuple[str, int, bytes], ...] = ()


class Calls(Protocol):
    def symbolic(self, runner: Runner, path: Path, call: Call, state: State) -> Mapping[str, Term]: ...
    def concrete(self, call: Call, number: int, registers: Mapping[str, int], memory: Mapping[str, HeapValue], layout: Layout) -> CallResult: ...


Event = Load | Store | Check | Open | Call


@dataclass(frozen=True)
class Exit:
    guard: Term
    target: str
    #: The registers whose value changes on the way out. The rest keep theirs.
    registers: Mapping[str, Term]
    #: How many of the block's events happen before leaving this way.
    after: int


@dataclass(frozen=True)
class Block:
    location: str
    instructions: tuple[tuple[str, str], ...] = ()
    events: tuple[Event, ...] = ()
    exits: tuple[Exit, ...] = ()

    def __post_init__(self) -> None:
        targets = [leave.target for leave in self.exits]
        if len(set(targets)) != len(targets):
            raise ValueError(f"{self.location} has two exits to one place: {targets}")

    @property
    def terms(self) -> list[Term]:
        """Every formula in it."""
        return [term for e in self.events for term in e.terms] + [term for e in self.exits for term in (e.guard, *e.registers.values())]

    @cached_property
    def arithmetic(self) -> tuple[Term, ...]:
        """The operations that it leaves open, such as sums of floating-point numbers."""
        return tuple(term for term in postorder(*self.terms) if term.op == "apply")

    @cached_property
    def guesses(self) -> bool:
        """Whether a run may have to make up a value here, because the manual leaves it to the processor."""
        return any(isinstance(event, Open | Call) for event in self.events) or estimates(self.arithmetic)


def merge_exits(exits: Iterable[Exit]) -> tuple[Exit, ...]:
    """Combine exits that lead to the same place."""
    merged: dict[str, Exit] = {}
    for leave in exits:
        first = merged.get(leave.target)
        if first is None:
            merged[leave.target] = leave
            continue
        if first.after != leave.after:
            raise Unsupported(f"two exits to {leave.target} with different memory accesses")
        registers = {}
        for name, value in {**first.registers, **leave.registers}.items():
            unchanged = var(name, value.sort)
            here = first.registers.get(name, unchanged), leave.registers.get(name, unchanged)
            registers[name] = ite(first.guard, *here)
        merged[leave.target] = Exit(or_(first.guard, leave.guard), leave.target, registers, leave.after)
    return tuple(merged.values())


@dataclass(frozen=True)
class Refusal:
    """An instruction that the lifter could not take in, and why."""

    at: str
    #: Where the loader put it.
    address: int
    encoding: bytes
    text: str
    reason: str
    #: More about it, such as the statement of the lifter's own code that stopped it.
    detail: str = ""
    #: What the instruction is in the lifter's own code, line by line. Nothing if it cannot decode it.
    lifted: tuple[str, ...] = ()

    def to_json(self) -> dict:
        found = {"at": self.at, "address": hex(self.address), "bytes": self.encoding.hex(), "text": self.text, "reason": self.reason}
        return {**found, **({"detail": self.detail} if self.detail else {}), "lifted": list(self.lifted)}

    @staticmethod
    def from_json(data: Mapping) -> Refusal:
        code = bytes.fromhex(data["bytes"])
        about = data["at"], int(data["address"], 16), code, data["text"], data["reason"]
        return Refusal(*about, data.get("detail", ""), tuple(data["lifted"]))


CONSTANT_NOTE = re.compile(r"reads \d+ constant bytes of its own image at 0x[0-9a-f]+")


def note_on_constant(address: int, data: bytes) -> str:
    """What the notes of a function say about each constant that it reads."""
    return f"reads {len(data)} constant bytes of its own image at {address:#x}"


@dataclass(frozen=True)
class Function:
    isa: str
    symbol: str
    blocks: Mapping[str, Block]
    #: Where the loader put the whole image: first address, and one past the last.
    image: tuple[int, int] = (0, 0)
    address: int = 0
    notes: tuple[str, ...] = ()
    #: The parts of the image that nothing may write: code and constants. They are
    #: only listed if the contract names memory at fixed addresses.
    fixed: tuple[tuple[int, int], ...] = ()
    #: Reads that got their value from the image, because nothing may write there: each address with its bytes.
    constants: tuple[tuple[int, bytes], ...] = ()
    #: Parts of the image that nothing may write and that the function looks things up in: each address with its bytes.
    tables: tuple[tuple[int, bytes], ...] = ()
    #: The machine code, as it lies in memory.
    code: bytes = b""
    refusals: tuple[Refusal, ...] = ()
    #: What the processor must have beyond the baseline of its instruction set, such as ``AVX2``.
    features: tuple[str, ...] = ()

    def beginnings(self) -> list[int]:
        """Where its blocks begin, counted from its first byte."""
        return sorted(int(name, 16) for name in self.blocks if name != ENTRY)

    @cached_property
    def granted(self) -> tuple[tuple[str, range], ...]:
        """What the blocks take from the file as if nobody could change it: the machine code, and the constants."""
        places = (("code", self.address, self.code), *(("constants", at, data) for at, data in (*self.constants, *self.tables)))
        return tuple((kind, range(at, at + len(data))) for kind, at, data in places if data)

    def covered_by_image(self, place: range) -> bool:
        first, end = self.image
        return first <= place.start and place.stop <= end

    @property
    def unexplained_constants(self) -> set[str]:
        """Notes about constants that are not on the list, and the other way round. A constant that somebody takes off the list still has its note."""
        return {note for note in self.notes if CONSTANT_NOTE.fullmatch(note)} ^ {note_on_constant(at, data) for at, data in self.constants}

    def overwritten(self, address: int, size: int) -> str:
        """Which of these a store of that many bytes would change, or nothing."""
        return next((kind for kind, place in self.granted if address < place.stop and place.start < address + size), "")

    def successors(self, location: str) -> tuple[str, ...]:
        block = self.blocks.get(location)
        return tuple(leave.target for leave in block.exits) if block else ()

    @property
    def unsupported(self) -> tuple[str, ...]:
        """What the lifter could not take in, such as ``syscall at +0x19``."""
        targets = dict.fromkeys(leave.target for block in self.blocks.values() for leave in block.exits)
        return tuple(in_words(t) for t in targets if t.startswith("!") and not t.startswith(CONDITIONS))

    def refused(self) -> list[dict]:
        """What is known about each refused instruction, with the last decisions on the way there."""
        found = []
        for refusal in self.refusals:
            ways, places = [], [refusal.at]
            for place in places:  # grows on the way back through blocks that have nothing to decide
                for name, block in self.blocks.items():
                    for guard in (leave.guard for leave in block.exits if leave.target == place):
                        if guard is TRUE and name != ENTRY:
                            places += [name] if name not in places else []
                            continue
                        printer = Printer([guard])
                        when = printer.text(guard)
                        ways.append({"block": name, **({"define": printer.definitions} if printer.definitions else {}), "when": when})
            found.append({**refusal.to_json(), "reached from": ways})
        return found

    @property
    def memories(self) -> tuple[str, ...]:
        """The names of the memories that its accesses are modelled in."""
        return (PUBLIC, STACK, CONSTANTS) if self.tables else (PUBLIC, STACK)

    @cached_property
    def terms(self) -> tuple[Term, ...]:
        """Every term in every block."""
        blocks = self.blocks.values()
        events = (term for block in blocks for event in block.events for term in event.terms)
        return *events, *(term for block in blocks for leave in block.exits for term in (leave.guard, *leave.registers.values()))

    @cached_property
    def used(self) -> frozenset[str]:
        """Registers that some block reads or changes."""
        changed = {name for block in self.blocks.values() for leave in block.exits for name in leave.registers}
        return frozenset(changed | variables(*self.terms).keys())

    def written(self) -> set[str]:
        """Registers that some block changes, plus the regions stored to."""
        registers = {name for b in self.blocks.values() for leave in b.exits for name in leave.registers}
        regions = {e.region for b in self.blocks.values() for e in b.events if isinstance(e, Store)}
        regions.update(region for b in self.blocks.values() for e in b.events if isinstance(e, Call) for region in e.forgets)
        return registers | regions

    # ............................................................ saved form

    def to_json(self) -> dict:
        return {
            "isa": self.isa,
            "symbol": self.symbol,
            "address": self.address,
            "image": list(self.image),
            **({"code": self.code.hex()} if self.code else {}),
            **({"processor features": list(self.features)} if self.features else {}),
            "notes": list(self.notes),
            **({"never written": [list(place) for place in self.fixed]} if self.fixed else {}),
            CONSTANTS_KEY: [[first, data.hex()] for first, data in self.constants],
            **({"tables": [[first, data.hex()] for first, data in self.tables]} if self.tables else {}),
            **({"refused": self.refused()} if self.refusals else {}),
            "blocks": {name: _block_to_json(b) for name, b in self.blocks.items()},
        }

    @staticmethod
    def from_json(data: Mapping, registers: Mapping[str, int]) -> Function:
        return Function(
            isa=data["isa"],
            symbol=data["symbol"],
            blocks={name: _block_from_json(name, b, registers) for name, b in data["blocks"].items()},
            image=(data["image"][0], data["image"][1]),
            address=data["address"],
            notes=tuple(data["notes"]),
            fixed=tuple((first, end) for first, end in data.get("never written", ())),
            constants=tuple((first, bytes.fromhex(contents)) for first, contents in data.get(CONSTANTS_KEY, ())),
            tables=tuple((first, bytes.fromhex(contents)) for first, contents in data.get("tables", ())),
            code=bytes.fromhex(data.get("code", "")),
            refusals=tuple(map(Refusal.from_json, data.get("refused", ()))),
            features=tuple(data.get("processor features", ())),
        )


def _block_to_json(block: Block) -> dict:
    roots = [term for event in block.events for term in event.terms]
    for leave in block.exits:
        roots += [leave.guard, *leave.registers.values()]
    printer = Printer(roots)
    events = []
    for event in block.events:
        line: dict[str, object]
        if isinstance(event, Call):
            raise Unsupported(f"cannot save a call to {event.callee} at {event.at}")
        if isinstance(event, Check):
            line = {"kind": "check", "at": event.at, "fault": event.fault, "condition": printer.text(event.condition)}
            line |= {"granted": True} if event.granted else {"signal": event.signal.name}
        elif isinstance(event, Open):
            line = {"kind": "open", "at": event.at, "size": event.size, "result": event.result.param, "usual": printer.text(event.usual)}
        else:
            line = {"at": event.at, "region": event.region, "address": printer.text(event.address), "size": event.size}
            if isinstance(event, Store):
                line = {"kind": "store", **line, "value": printer.text(event.value)}
            else:
                line = {"kind": "load", **line, "result": event.result.param}
                if event.otherwise is not None:
                    line["otherwise"] = printer.text(event.otherwise)
            if event.guard is not TRUE:
                line["guard"] = printer.text(event.guard)
        if event.reached is not TRUE:
            line["reached"] = printer.text(event.reached)
        events.append(line)
    exits = [
        {
            "target": leave.target,
            "guard": printer.text(leave.guard),
            "after": leave.after,
            "registers": {name: printer.text(value) for name, value in leave.registers.items()},
        }
        for leave in block.exits
    ]
    return {
        "instructions": [list(line) for line in block.instructions],
        "define": printer.definitions,
        "events": events,
        "exits": exits,
    }


def _block_from_json(location: str, data: Mapping, registers: Mapping[str, int]) -> Block:
    symbols = {name: var(name, bits) for name, bits in registers.items()}
    symbols |= {e["result"]: var(e["result"], 8 * e["size"]) for e in data["events"] if e["kind"] in ("load", "open")}
    reader = Reader(symbols, OPERATIONS)
    for line in data["define"]:
        reader.define(parse(line)[0])
    events: list[Event] = []
    for e in data["events"]:
        reached = reader.read(e.get("reached", "true"))
        if e["kind"] == "check":
            # Older files do not name the signal.
            signal = Signals[e["signal"]] if "signal" in e else SIGFPE if "division" in e["fault"] else SIGSEGV
            events.append(Check(e["at"], reader.read(e["condition"]), e["fault"], reached, e.get("granted", False), signal))
            continue
        if e["kind"] == "open":
            events.append(Open(e["at"], symbols[e["result"]], reader.read(e["usual"]), reached))
            continue
        if e["kind"] not in ("store", "load"):
            raise ValueError(f"unknown event kind {e['kind']!r} at {location}")
        common = {
            "at": e["at"],
            "address": reader.read(e["address"]),
            "region": e["region"],
            "guard": reader.read(e.get("guard", "true")),
            "reached": reached,
        }
        if e["kind"] == "store":
            events.append(Store(value=reader.read(e["value"]), **common))
        else:
            otherwise = reader.read(e["otherwise"]) if "otherwise" in e else None
            events.append(Load(size=e["size"], result=symbols[e["result"]], otherwise=otherwise, **common))
    exits = tuple(
        Exit(
            guard=reader.read(e["guard"]),
            target=e["target"],
            registers={name: reader.read(value) for name, value in e["registers"].items()},
            after=e["after"],
        )
        for e in data["exits"]
    )
    return Block(location, tuple((a, b) for a, b in data["instructions"]), tuple(events), exits)


def entry_block(first: str) -> Block:
    """The empty step from ``entry`` to the first instruction."""
    return Block(ENTRY, exits=(Exit(TRUE, first, {}, 0),))


# -------------------------------------------------------- running on symbols


@dataclass(frozen=True)
class State:
    registers: Mapping[str, Term]
    memory: Mapping[str, Term]


@dataclass(frozen=True)
class Access:
    """A load or store on some path, in terms of the state the path began in."""

    #: Its position among the events of the block. One instruction can have several.
    event: int
    at: str
    kind: str
    region: str
    address: Term
    size: int
    #: When this access happens, given that its block is reached.
    condition: Term


@dataclass(frozen=True)
class Hazard:
    """A place on some path where the processor may fault, in terms of the state the path began in."""

    event: int
    at: str
    fault: str
    #: When it does, given that its block is reached.
    condition: Term
    signal: Signals = SIGSEGV


@dataclass(frozen=True)
class Visit:
    """One execution of a block, with every way out of it."""

    accesses: tuple[Access, ...]
    hazards: tuple[Hazard, ...]
    exits: Mapping[str, tuple[Term, State]]


def visit(block: Block, state: State, fresh: Callable[[int, Open], Term], runner: Runner | None = None, path: Path = ()) -> Visit:
    """Execute a block symbolically from ``state``.

    ``fresh`` makes a variable for an open value, given the number of the event. Nothing else may have that variable.
    """
    environment = dict(state.registers)
    memory = dict(state.memory)
    versions = [dict(memory)]
    accesses = []
    hazards = []
    granted = []
    for number, event in enumerate(block.events):
        reached = substitute(event.reached, environment)
        if isinstance(event, Check):
            fails = and_(reached, not_(substitute(event.condition, environment)))
            if event.granted:
                granted.append(not_(fails))
            else:
                hazards.append(Hazard(number, event.at, event.fault, fails, event.signal))
            versions.append(versions[-1])
            continue
        if isinstance(event, Open):
            environment[event.result.param] = fresh(number, event)  # type: ignore[index]
            versions.append(versions[-1])
            continue
        if isinstance(event, Call):
            if runner is None or runner.calls is None:
                raise Unsupported(f"call to {event.callee} at {event.at}")
            before = State({name: environment[name] for name in state.registers}, dict(memory))
            values = runner.calls.symbolic(runner, path, event, before)
            environment.update({str(result.param): values[name] for name, result in event.results.items()})
            memory.update({region: values[region] for region in event.forgets})
            versions.append(dict(memory))
            continue
        address, guard = (substitute(x, environment) for x in (event.address, event.guard))
        if isinstance(event, Load):
            value = read(memory[event.region], address, event.size)
            if event.otherwise is not None:
                value = ite(guard, value, substitute(event.otherwise, environment))
            environment[event.result.param] = value  # type: ignore[index]
        else:
            value = substitute(event.value, environment)
            memory[event.region] = write(memory[event.region], address, value, guard)
        versions.append(dict(memory))
        kind = "load" if isinstance(event, Load) else "store"
        accesses.append(Access(number, event.at, kind, event.region, address, event.size, and_(reached, guard)))
    exits = {}
    for leave in block.exits:
        changed = {name: substitute(value, environment) for name, value in leave.registers.items()}
        after = State({**state.registers, **changed}, versions[leave.after])
        exits[leave.target] = and_(substitute(leave.guard, environment), *granted), after
    return Visit(tuple(accesses), tuple(hazards), exits)


Path = tuple[str, ...]
_OPEN = "open"


def was_open(variable: Term) -> bool:
    """Whether a variable of a :class:`Runner` stands for a value that the manual leaves open."""
    return f".{_OPEN}" in str(variable.param)


class Runner:
    """One side of the comparison, run from an arbitrary state.

    The starting state is made of plain variables (``L.rax``, ``L.public``, ...)
    and is the same at every location. What is known there is an invariant's
    business. Results are cached by path, so shared prefixes cost nothing.
    """

    def __init__(self, function: Function, label: str, registers: Mapping[str, int], calls: Calls | None = None):
        self.calls = calls
        self.function = function
        self.label = label
        start = State(
            {name: self.symbol(name, bits) for name, bits in registers.items()},
            {name: self.symbol(name, HEAP) for name in function.memories},
        )
        self._after: dict[Path, tuple[tuple[Term, ...], State]] = {}
        self._visits: dict[Path, Visit] = {}
        self._start = start

    def symbol(self, name: str, sort: int | str = 64) -> Term:
        return var(f"{self.label}.{name}", sort)

    def rename(self, term: Term) -> Term:
        """A block's term, with this side's name on every register."""
        return substitute(term, self._start.registers)

    def visit(self, path: Path) -> Visit:
        """Execute the block at the end of ``path``."""
        if path not in self._visits:
            # An open value is a new one each time that the code gets there, so its name says how far along the path it is.
            def fresh(number: int, event: Open) -> Term:
                return self.symbol(f"{_OPEN}{number}@{len(path)}{event.at}", event.result.sort)

            self._visits[path] = visit(self.function.blocks[path[-1]], self.after(path)[1], fresh, self, path)
        return self._visits[path]

    def after(self, path: Path) -> tuple[tuple[Term, ...], State]:
        """The branch conditions along ``path``, and the state at its end."""
        if len(path) == 1:
            return (), self._start
        if path not in self._after:
            guards, _ = self.after(path[:-1])
            guard, state = self.visit(path[:-1]).exits[path[-1]]
            self._after[path] = (*guards, guard), state
        return self._after[path]

    def environment(self, state: State) -> dict[str, Term]:
        """What each variable of the starting state has become in ``state``."""
        changed = {**state.registers, **state.memory}
        return {f"{self.label}.{name}": value for name, value in changed.items()}


# -------------------------------------------------------- running on numbers

#: How a run can end. An astray one does return, but not to its caller. The processor stops a faulting one.
RETURNED, ASTRAY, UNSUPPORTED, UNSAFE, FAULTED, UNFINISHED = "returned", "astray", "unsupported", "unsafe", "faulted", "unfinished"
#: The run is one that the contract says nothing about.
LEFT_OUT = "left out"


@dataclass(frozen=True)
class Snapshot:
    location: str
    registers: Mapping[str, int]
    memory: Mapping[str, HeapValue]


class Touch(NamedTuple):
    """One load or store of a run."""

    at: str
    region: str
    writes: bool
    address: int
    size: int


@dataclass(frozen=True)
class Fault:
    """Where the processor stops a function, and the signal that its process gets."""

    signal: Signals
    at: str

    def __str__(self) -> str:
        return f"{self.signal.name} at {self.at}"


@dataclass
class _GuessedBytes:
    all_unknown: bool = False
    exceptions: set[int] = field(default_factory=set)

    def __bool__(self) -> bool:
        return self.all_unknown or bool(self.exceptions)

    def __len__(self) -> int:
        if self.all_unknown:
            raise OverflowError("cannot count all 64-bit addresses")
        return len(self.exceptions)

    def __contains__(self, address: int) -> bool:
        return self.all_unknown != (address in self.exceptions)

    def store(self, places: set[int], unsure: bool) -> None:
        if unsure == self.all_unknown:
            self.exceptions -= places
        else:
            self.exceptions |= places


class Guesses:
    """What comes of the values that a run had to make up, because the manual leaves them to the processor.

    They are estimates, and results that the manual does not define. An emulator has to make them up, too, and it may well
    take the same ones. So if it agrees about something that comes of one, this says nothing about any processor.
    """

    def __init__(self) -> None:
        #: The registers that hold such a value now, and the bytes in each region.
        self.registers: set[str] = set()
        self.memory: dict[str, _GuessedBytes] = defaultdict(_GuessedBytes)
        #: Whether the way that the run took depends on one, or an address does.
        self.way = False

    def __bool__(self) -> bool:
        return self.way or bool(self.registers) or any(self.memory.values())

    def follow(self, block: Block, done: int, known: Mapping[int, object], taken: Exit | None = None) -> None:
        """Go through the first events of a block, and through the exit that the run took after them. ``known`` has the values of all terms."""
        unsure = set(self.registers)

        def comes(*terms: Term) -> bool:
            return any(_comes_of(term, unsure, known) for term in terms)

        for event in block.events[:done]:
            if isinstance(event, Open):
                unsure.add(event.result.param)  # type: ignore[arg-type]
            elif isinstance(event, Call):
                unsure.update(str(result.param) for result in event.results.values())
                for region in event.forgets:
                    self.memory[region] = _GuessedBytes(all_unknown=True)
            elif isinstance(event, Check):
                self.way |= comes(event.condition)
            else:
                first, active, memory = known[id(event.address)], known[id(event.guard)], self.memory[event.region]
                places = {(first + i) % 2**64 for i in range(event.size)}  # type: ignore[operator]
                self.way |= comes(event.address, event.guard)
                if isinstance(event, Store):
                    if active:
                        memory.store(places, comes(event.value))
                elif any(place in memory for place in places) if active else comes(event.otherwise):  # type: ignore[arg-type]
                    unsure.add(event.result.param)  # type: ignore[arg-type]
            self.way |= comes(event.reached)
        if taken is not None:
            self.way |= comes(*(leave.guard for leave in block.exits if leave.after <= done))
            self.registers = {name for name in self.registers if name not in taken.registers}
            self.registers |= {name for name, value in taken.registers.items() if comes(value)}


def _comes_of(term: Term, unsure: Collection[str], known: Mapping[int, object]) -> bool:
    """Whether the value of a term comes of a made-up one. Of two terms that a condition picks from, only the chosen one counts."""
    stack, seen = [term], set()
    while stack:
        t = stack.pop()
        if id(t) in seen:
            continue
        seen.add(id(t))
        if (t.op == "var" and t.param in unsure) or makes_an_estimate(t, known):
            return True
        stack += (t.args[0], t.args[1 if known[id(t.args[0])] else 2]) if t.op == "ite" else t.args
    return False


@dataclass
class Trace:
    """One concrete run: a snapshot at every location visited, and how it ended."""

    snapshots: list[Snapshot]
    status: str
    detail: str = ""
    #: Every access that it made, in order. One instruction can make several.
    touches: list[Touch] = field(default_factory=list)
    #: The region that it tried to leave, if that ended it.
    strayed: str = ""
    #: The fault, if that ended it.
    fault: Fault | None = None
    #: Whether it added, subtracted, multiplied or divided two NaNs.
    two_nans: bool = False
    #: What comes of the values that it had to make up, as far as the run went.
    guesses: Guesses = field(default_factory=Guesses)

    @property
    def last(self) -> Snapshot:
        return self.snapshots[-1]

    @cached_property
    def pages(self) -> dict[int, bool]:
        """The pages of public memory that it read from or wrote to, by number, and whether it wrote there."""
        found: dict[int, bool] = {}
        for touch in self.touches:
            if touch.region == PUBLIC:
                for page in {touch.address >> 12, (touch.address + touch.size - 1) % 2**64 >> 12}:
                    found[page] = found.get(page, False) or touch.writes
        return found


#: For each region, the ranges ``(first, end, writable)`` that may be accessed.
Layout = Mapping[str, tuple[tuple[int, int, bool], ...]]


def run(
    function: Function,
    registers: Mapping[str, int],
    memory: Mapping[str, HeapValue],
    layout: Layout,
    limit: int,
    caller: int | None = None,
    calls: Calls | None = None,
) -> Trace:
    """Run a function on concrete inputs, using its lifted semantics.

    ``caller`` is the address that the function has to return to.
    """
    here = Snapshot(ENTRY, dict(registers), dict(memory))
    trace = Trace([here], UNFINISHED, f"no return within {limit} blocks")
    call_number = 0
    for _ in range(limit):
        block = function.blocks[here.location]
        environment: dict[str, object] = dict(here.registers)
        heaps = dict(here.memory)
        versions = [dict(heaps)]
        known: dict[int, object] = {}
        for event in block.events:
            if not evaluate(event.reached, environment, known):
                break
            if isinstance(event, Check):
                if not evaluate(event.condition, environment, known):
                    if event.granted:
                        trace.status, trace.detail = LEFT_OUT, f"{event.fault} at {event.at}"
                    else:
                        trace.status, trace.detail = FAULTED, f"the processor faults at {event.at}: {event.fault}"
                        trace.fault = Fault(event.signal, event.at)
                    if block.guesses or trace.guesses:
                        trace.guesses.follow(block, len(versions), known)
                    return trace
                versions.append(versions[-1])
                continue
            if isinstance(event, Open):
                environment[event.result.param] = evaluate(event.usual, environment, known)  # type: ignore[index]
                versions.append(versions[-1])
                continue
            if isinstance(event, Call):
                if calls is None:
                    raise Unsupported(f"call to {event.callee} at {event.at}")
                inputs = {name: cast(int, environment[name]) for name in here.registers}
                outcome = calls.concrete(event, call_number, inputs, dict(heaps), layout)
                call_number += 1
                for name, result in event.results.items():
                    value = outcome.registers[name]
                    width = cast(int, result.sort)
                    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value < (1 << width):
                        raise ValueError(f"call to {event.callee} at {event.at} must return {name} as an unsigned {width}-bit integer")
                    environment[str(result.param)] = value
                for region, address, data in outcome.writes:
                    if region not in event.forgets:
                        raise ValueError(f"call to {event.callee} at {event.at} must preserve the {region} region")
                    if data:
                        if not _check_access(function, layout, trace, Touch(event.at, region, True, address, len(data))):
                            return trace
                        heaps[region] = heaps[region].stored(address, *data)
                versions.append(dict(heaps))
                continue
            address = evaluate(event.address, environment, known)
            active = evaluate(event.guard, environment, known)
            assert isinstance(address, int)
            if active:
                touch = Touch(event.at, event.region, isinstance(event, Store), address, event.size)
                if not _check_access(function, layout, trace, touch):
                    return trace
                trace.touches.append(touch)
            heap = heaps[event.region]
            if isinstance(event, Load):
                if active or event.otherwise is None:
                    value: object = int.from_bytes(bytes(heap[(address + i) % 2**64] for i in range(event.size)), "little")
                else:
                    value = evaluate(event.otherwise, environment, known)
                environment[event.result.param] = value  # type: ignore[index]
            elif active:
                value = evaluate(event.value, environment, known)
                assert isinstance(value, int)
                heaps[event.region] = heap.stored(address, *value.to_bytes(event.size, "little"))
            versions.append(dict(heaps))
        taken = [leave for leave in block.exits if leave.after < len(versions) and evaluate(leave.guard, environment, known)]
        if len(taken) != 1:
            raise AssertionError(f"{len(taken)} exits of {block.location} are enabled at once")
        changed = {name: evaluate(value, environment, known) for name, value in taken[0].registers.items()}
        here = Snapshot(taken[0].target, {**here.registers, **changed}, versions[taken[0].after])  # type: ignore[dict-item]
        trace.snapshots.append(here)
        trace.two_nans |= any(meets_two_nans(term, known) for term in block.arithmetic)
        if block.guesses or trace.guesses:
            trace.guesses.follow(block, len(versions) - 1, known, taken[0])
        if here.location == EXIT:
            trace.status, trace.detail = RETURNED, ""
            if caller is not None and (goes_to := here.registers["pc"]) != caller:
                trace.status, trace.detail = ASTRAY, f"it goes to {goes_to:#x} and not back to its caller"
            return trace
        if here.location not in function.blocks:
            trace.status, trace.detail = UNSUPPORTED, in_words(here.location)
            return trace
    return trace


def _check_access(function: Function, layout: Layout, trace: Trace, touch: Touch) -> bool:
    at, region, writes, address, size = touch
    ranges = layout.get(region, ())
    if not any(first <= address and address + size <= end and (writable or not writes) for first, end, writable in ranges):
        outside = next((end for first, end, writable in ranges if first <= address < end and (writable or not writes)), address)
        kind = "store" if writes else "load"
        trace.status, trace.strayed = UNSAFE, region
        trace.detail = f"{kind} of {size} bytes at {at} touches {outside:#x}, outside the {region} region"
        return False
    if writes and region == PUBLIC and (own := function.overwritten(address, size)):
        trace.status, trace.detail = UNSUPPORTED, f"store-to-its-own-{own} at {at}"
        return False
    return True


__all__ = [
    "BOOL", "CONSTANTS", "ENTRY", "EXIT", "FALSE", "FAULTED", "PUBLIC", "RETURNED", "STACK", "UNFINISHED", "UNSAFE", "UNSUPPORTED",
    "Access", "Block", "Call", "CallResult", "Calls", "Check", "Event", "Exit", "Fault", "Function", "Hazard", "Layout", "Load", "Open", "Path", "Refusal",
    "Runner", "Snapshot", "State", "Store", "Touch", "Trace", "Unsupported", "Visit", "entry_block", "merge_exits", "run", "visit", "was_open",
]  # fmt: skip
