"""Running a test on something other than the lifted semantics.

A difference found through the lifter could be a mistake in the lifter. Two of the
engines here execute the machine code itself: Unicorn, a processor emulator built on
QEMU, and a real processor, or QEMU's own emulation of one. Both start from the program
file, loaded where the lifter had it: the same distance is added to every address that
the file was linked for. An engine that cannot be sure to run the same program on the
same input is skipped, and a skipped engine confirms nothing.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import pathlib
import re
import signal
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from itertools import zip_longest

from . import native as process
from .confirm import AGREES, DISAGREES, EXCEPTIONS, INDEPENDENT, SIDES, SKIPPED, Replay, Replayer
from .contract import HISTORICAL, Party, Problem
from .isa import FLAG_WORD, FLAGS_AT_ENTRY
from .machine import EXIT, PUBLIC, RETURNED, STACK, Fault, Trace
from .native import EXECUTE, PAGE, READ, WRITE, Area, Contradiction, Finished
from .terms import HeapValue
from .traces import Ending, Sample, Setup, flag_mask, left_behind, output_of, prepare, start

#: Longest run of the lifted code, in blocks, and of the others, in seconds.
BLOCKS, SECONDS = 1 << 20, 20
#: How many addresses of an x86-64 program Unicorn tells apart.
UNICORN_REACHES = 1 << 52
#: How many accesses the record of a run lists. It has a digest of all of them.
LISTED = 1000


class Skip(Exception):
    """This engine cannot run this input here."""


@dataclass(frozen=True)
class Job:
    """One function on one input."""

    problem: Problem
    party: Party
    sample: Sample
    setup: Setup
    binary: pathlib.Path
    #: What the lifted semantics make of it.
    trace: Trace

    @property
    def private(self) -> range:
        """The stack frame, up to and including the return address. It is empty where a frame is memory like any other."""
        if not (places := self.setup.layout[STACK]):
            return range(0)
        (first, end, _) = places[1]
        return range(first, end)

    def stack(self, after: Mapping[int, int]) -> HeapValue:
        """The private stack at the end of a run, from the bytes that an engine has seen there."""
        return self.setup.memory[STACK].updated({address: byte for address, byte in after.items() if address in self.private})

    @property
    def flags(self) -> int:
        """The condition flags that the caller has set, in the processor's own word."""
        return self.setup.registers[FLAGS_AT_ENTRY] & flag_mask(self.party) if self.party.abi.flags_in else 0

    @property
    def ends(self) -> tuple[int, ...]:
        """The return instructions, if the contract is only about what comes before them."""
        if not self.problem.contract.before_return:
            return ()
        function = self.party.function
        return tuple(function.address + int(at, 16) for at in function.blocks if EXIT in function.successors(at))

    @property
    def open(self) -> bool:
        """Whether every public address may be used."""
        return self.problem.contract.profile == HISTORICAL


@dataclass(frozen=True)
class Observed:
    """What one function did on one engine."""

    returned: bool
    #: What it left behind, or the fault that stopped it.
    output: Ending | None = None
    #: The registers afterwards.
    registers: Mapping[str, int] = field(default_factory=dict)
    detail: str = ""
    record: Mapping[str, object] = field(default_factory=dict)
    #: Every access that the lifted code makes, too, in order: whether it is a store, the first address and the size.
    #: None if the engine does not say.
    accesses: Sequence[tuple[bool, int, int]] | None = None
    #: How the engine has contradicted itself. Then nothing else that it says counts.
    conflict: str = ""


def lifted(job: Job) -> Observed:
    """The lifted semantics themselves, for reference."""
    trace = job.trace
    accesses = [(touch.writes, touch.address, touch.size) for touch in trace.touches]
    if trace.status != RETURNED:
        return Observed(False, trace.fault, detail=trace.detail, accesses=accesses)
    return Observed(True, output_of(job.problem, job.party, trace), trace.last.registers, accesses=accesses)


# --------------------------------------------------------------- the program


@dataclass(frozen=True)
class Program:
    """A program file in memory, where the lifter had it."""

    #: Code and constants, which nothing writes to.
    fixed: tuple[Area, ...]
    variables: tuple[Area, ...]
    #: Bytes that only a full loader could fill in.
    unknown: tuple[range, ...]
    record: Mapping[str, object]


def program(party: Party, binary: pathlib.Path) -> Program:
    """Load a file, and make sure that the function in it is the one that was lifted."""
    try:
        from . import image
    except ImportError as problem:
        raise Skip(f"reading the program file needs pyelftools ({problem})") from problem
    function = party.function
    try:
        file = image.load(binary.read_bytes())
        symbol = file.symbol(function.symbol)
        code = file.code(symbol)
    except (OSError, image.ImageError) as problem:
        raise Skip(f"cannot load {binary.name}: {problem}") from problem
    bias = function.image[0] - file.lowest
    if file.isa != party.abi.isa or (bias and file.kind != "ET_DYN") or bias % PAGE:
        raise Skip(f"{binary.name} cannot be loaded at {function.image[0]:#x}")
    if symbol.address + bias != function.address or code != function.code:
        raise Skip(f"{function.symbol} in {binary.name} is not the code that was lifted")
    segments, unknown = file.mapped(bias)
    parts: dict[bool, list[Area]] = {True: [], False: []}
    for segment, contents in segments:
        access = sum(bit for letter, bit in (("r", READ), ("w", WRITE), ("x", EXECUTE)) if letter in segment.permissions)
        variable = segment.writable and not access & EXECUTE
        parts[variable].append(Area(segment.address + bias, contents, access if variable else access & ~WRITE))
    record = {
        "program": file.sha256,
        "load bias": hex(bias),
        "entry point": hex(function.address),
        "machine code": hashlib.sha256(code).hexdigest(),
    }
    return Program(tuple(parts[False]), tuple(parts[True]), tuple(unknown), record)


def _memory(job: Job, loaded: Program, pages: Mapping[int, bool]) -> list[Area]:
    """What memory holds at the start. Where two areas overlap, the later one counts.

    Variables start with whatever the test says, not with what is in the file.
    """
    public, stack = job.setup.memory[PUBLIC], job.setup.memory[STACK]

    def taken(heap: Mapping[int, int] | object, first: int, size: int, access: int = READ | WRITE) -> Area:
        return Area(first, bytes(heap[first + i] for i in range(size)), access)  # type: ignore[index]

    if job.open:
        found = [taken(public, page * PAGE, PAGE, READ | WRITE if written else READ) for page, written in pages.items()]
        found += [taken(public, area.address, len(area.data)) for area in loaded.variables]
    else:
        found = [*loaded.variables, *(taken(public, first, end - first) for first, end, _ in job.setup.layout[PUBLIC])]
    frame = [taken(stack, job.private.start, len(job.private))] if job.private else []
    return [*found, *loaded.fixed, *frame]


# ------------------------------------------------------------------- unicorn


def unicorn(job: Job) -> Observed:
    """Run the machine code in the Unicorn emulator, watching every access."""
    try:
        import unicorn as uc
        from unicorn import arm64_const, x86_const

        from .decoding import decode
    except ImportError as problem:
        raise Skip(f"{problem.name} is not installed") from problem
    abi, setup = job.party.abi, job.setup
    if (fault := job.trace.fault) and fault.signal == signal.SIGSEGV:
        raise Skip("unicorn does not care whether an address is aligned")  # docs/exceptions.md, X53
    if abi.isa == "x86_64" and job.trace.two_nans:
        raise Skip("unicorn does not pick the same NaN as a processor if there are two")  # X54
    if abi.isa == "x86_64":
        machine, names, prefix = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_64), x86_const, "UC_X86_REG_"
    elif abi.isa == "aarch64":
        machine, names, prefix = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM), arm64_const, "UC_ARM64_REG_"
        machine.reg_write(names.UC_ARM64_REG_CPACR_EL1, 3 << 20)  # allow vector instructions
    else:
        raise Skip(f"unicorn does not run {abi.isa}")
    loaded = program(job.party, job.binary)
    public = setup.memory[PUBLIC]
    mapped: set[int] = set()

    def open_pages(address: int, size: int) -> None:
        for page in range(address // PAGE, (address + max(size, 1) - 1) // PAGE + 1):
            if page not in mapped:
                machine.mem_map(page * PAGE, PAGE)
                mapped.add(page)
                if job.open:
                    machine.mem_write(page * PAGE, bytes(public[page * PAGE + i] for i in range(PAGE)))

    # On x86-64 it drops the upper bits of an address without a word, and then uses another place (X55).
    ends = [end for places in setup.layout.values() for _, end, _ in places if end < 1 << 64]
    stops = job.ends or (setup.return_address,)
    used = [*stops, *ends, *(page * PAGE for page in job.trace.pages)]
    if abi.isa == "x86_64" and max(used) >= UNICORN_REACHES:
        raise Skip(f"unicorn cannot use the address {max(used):#x}")
    try:
        if not job.ends:
            open_pages(setup.return_address, 1)
        for area in _memory(job, loaded, {}):
            open_pages(area.address, len(area.data))
            machine.mem_write(area.address, area.data)
        for name, value in setup.registers.items():
            if name == "sseround":
                machine.reg_write(names.UC_X86_REG_MXCSR, _mxcsr(value))
            elif name in ("fs", "gs"):  # the names without BASE are those of the selectors
                machine.reg_write(getattr(names, f"{prefix}{name.upper()}_BASE"), value)
            elif (number := getattr(names, prefix + name.upper(), None)) is not None:
                machine.reg_write(number, value)
        flags = names.UC_X86_REG_EFLAGS if abi.isa == "x86_64" else names.UC_ARM64_REG_NZCV
        machine.reg_write(flags, job.flags | 2 if abi.isa == "x86_64" else job.flags)  # the second bit of EFLAGS is always set
    except uc.UcError as problem:
        raise Skip(f"unicorn cannot start from this state: {problem}") from problem

    watched = _Watch(job, loaded)
    blocks: set[tuple[int, int]] = set()

    def access(_: object, kind: int, address: int, size: int, *__: object) -> None:
        watched.saw(address, size, kind == uc.UC_MEM_WRITE)

    def missing(_: object, __: int, address: int, size: int, *___: object) -> bool:
        if job.open:
            open_pages(address, size)
        return job.open

    def block(_: object, address: int, size: int, *__: object) -> None:
        watched.ran.update(range(address, address + size))
        blocks.add((address, size))

    stopped: list[Fault] = []

    def exception(_: object, number: int, *__: object) -> None:
        if abi.isa == "x86_64" and number == EXCEPTIONS[signal.SIGFPE]:
            stopped.append(Fault(signal.SIGFPE, _within(job.party, machine.reg_read(names.UC_X86_REG_RIP))))
        machine.emu_stop()

    machine.hook_add(uc.UC_HOOK_INTR, exception)
    machine.hook_add(uc.UC_HOOK_BLOCK, block)
    machine.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, access)
    machine.hook_add(uc.UC_HOOK_MEM_READ_UNMAPPED | uc.UC_HOOK_MEM_WRITE_UNMAPPED, missing)
    for stop in stops[1:]:
        machine.hook_add(uc.UC_HOOK_CODE, lambda *_: machine.emu_stop(), begin=stop, end=stop)
    ending = ""
    try:
        machine.emu_start(job.party.function.address, stops[0], timeout=SECONDS * 1_000_000)
    except uc.UcError as problem:
        if problem.errno == uc.UC_ERR_INSN_INVALID:
            raise Skip("unicorn does not know one of the instructions") from problem
        ending = str(problem)
    if abi.isa == "x86_64":  # the code itself says so, whatever the lifter made of it (X52)
        code = (line for address, size in sorted(blocks) for line in decode(bytes(machine.mem_read(address, size)), address))
        ran = [f"{line.text} at {_within(job.party, line.address)}" for line in code]
        if vector := next((line for line in ran if line.startswith("v")), None):
            raise Skip(f"unicorn does not know AVX, and may take {vector} for something else")
        if mistake := _mistake(job, ran):
            raise Skip(f"unicorn {mistake}")
    if watched.unknown:
        raise Skip(watched.unknown)
    record = {"version": f"unicorn {importlib.metadata.version('unicorn')}", **loaded.record, **watched.record()}
    if stopped and not watched.stray:
        return Observed(False, stopped[0], detail=f"it was stopped by {stopped[0]}", record=record, accesses=watched.accesses)
    counter = machine.reg_read(names.UC_X86_REG_RIP if abi.isa == "x86_64" else names.UC_ARM64_REG_PC)
    if ending or watched.stray or counter not in stops:
        return Observed(False, detail=watched.stray or ending or "it did not return in time", record=record, accesses=watched.accesses)
    after = {address: machine.mem_read(address, 1)[0] for address in watched.written}
    changed = {address: byte for address, byte in after.items() if address not in job.private and byte != public[address]}
    registers = {name: machine.reg_read(getattr(names, prefix + name.upper())) for name in _compared(job)}
    if abi.flags_out:
        registers[FLAG_WORD] = machine.reg_read(flags)
    output = left_behind(job.problem, job.party, changed, registers, job.setup.memory[STACK], job.stack(after))
    return Observed(True, output, registers, record=record, accesses=watched.accesses)


#: What Unicorn 2.1.4 gets wrong on x86-64 (X57 to X60), by a pattern for the text of an instruction, as ``decode`` gives it.
#: A test holds the list against a processor.
MISTAKES = {
    r"blsi[lq] ": "gives the opposite of the carry flag",
    r"bextrl ": "looks at the upper half of a 32-bit operand",
    r"ph(add|sub)\w+ (%\w+), \2\b": "takes the wrong lanes if both operands are one register",
}
#: These results are wrong only for somebody who looks at the upper half of a vector register.
WIDE_MISTAKES = {r"pshufb ": "changes the upper half of the register"}


def _mistake(job: Job, ran: Sequence[str]) -> str:
    """The first of some instructions that Unicorn gets wrong, as far as it matters here."""
    contract, party = job.problem.contract, job.party
    places = [party.leaves(result) for result in contract.outputs]
    wide = any(p.low + p.width > 128 for p in places) or any(bits >> 128 for bits in contract.asked(party.label).values())
    known = {**MISTAKES, **(WIDE_MISTAKES if wide else {})}
    found = (f"{what} in {line}" for line in ran for pattern, what in known.items() if re.match(pattern, line))
    return next(found, "")


def _within(party: Party, address: int) -> str:
    """An address in a function, as the lifted code names it."""
    return f"+{address - party.function.address:#x}"


class _Watch:
    """Every access of a run, held against what the contract allows."""

    def __init__(self, job: Job, loaded: Program):
        self.allowed = [place for region in job.setup.layout.values() for place in region]
        self.fixed = [range(a.address, a.address + len(a.data)) for a in loaded.fixed]
        self.missing = loaded.unknown
        #: The lifted code has the values here built in, so it does not load them. Older files do not list these places.
        function = job.party.function
        self.known = [range(address, address + len(data)) for address, data in function.constants]
        if not function.constants and not function.tables:
            self.known = self.fixed
        self.accesses: list[tuple[bool, int, int]] = []
        #: All of them, with the loads of these values.
        self.every: list[tuple[bool, int, int]] = []
        self.read: set[int] = set()
        self.written: set[int] = set()
        #: Every byte of code that ran.
        self.ran: set[int] = set()
        #: The first access that was not allowed, and the first one that has no known answer.
        self.stray = self.unknown = ""

    def saw(self, address: int, size: int, writes: bool) -> None:
        end, what = address + size, f"{'store' if writes else 'load'} of {size} bytes at {address:#x}"
        self.every.append((writes, address, size))
        (self.written if writes else self.read).update(range(address, end))
        if writes or not any(address in place and end - 1 in place for place in self.known):
            self.accesses.append((writes, address, size))
        constant = any(address < place.stop and place.start < end for place in self.fixed)
        if writes and constant:
            self.stray = self.stray or f"{what} hits code or constants"
        elif not any(a <= address and end <= b and (w or not writes) for a, b, w in self.allowed) and (
            writes or not any(address in place and end - 1 in place for place in self.fixed)
        ):
            self.stray = self.stray or f"{what} is outside the allowed memory"
        elif not writes and any(address < place.stop and place.start < end for place in self.missing):
            self.unknown = self.unknown or f"a {what} asks for something that only a full loader fills in"

    def record(self) -> dict[str, object]:
        lines = [_line(access) for access in self.every]
        stores = sum(writes for writes, _, _ in self.every)
        return {
            "executed": ranges(self.ran),
            "loads": len(lines) - stores,
            "stores": stores,
            "read": ranges(self.read),
            "written": ranges(self.written),
            **_listed("accesses", lines),
        }


def _line(access: tuple[bool, int, int]) -> str:
    writes, address, size = access
    return f"{'store' if writes else 'load'} {size} {address:#x}"


def ranges(addresses: Iterable[int]) -> list[str]:
    """Addresses as a list of stretches, each with its first and last."""
    found: list[list[int]] = []
    for address in sorted(addresses):
        if found and found[-1][1] + 1 == address:
            found[-1][1] = address
        else:
            found.append([address, address])
    return [f"{first:#x}-{last:#x}" for first, last in found]


# -------------------------------------------------------------------- native


def native(job: Job) -> Observed:
    """Run the machine code on this processor, or under QEMU if it is for another one.

    This really executes the code, in a process of its own. Only use it on binaries you trust. It runs once at full
    speed, and then again step by step for a list of its loads and stores. Under QEMU there is no such list. If one of
    these runs contradicts another, that is the result, and neither of them is taken for the right one.
    """
    from . import tracing  # a recheck that needs no processor does not load it

    abi, setup = job.party.abi, job.setup
    loaded = program(job.party, job.binary)
    control = _mxcsr(setup.registers["sseround"]) if "sseround" in setup.registers else None
    way = setup.registers, job.party.function.address, setup.return_address
    how = {"before": job.ends, "flags": job.flags, "control": control, "seconds": SECONDS}
    try:
        by = process.describe(abi.isa)
        if not process.runner(abi.isa) and (line := _taken_for_another(job.party)):
            raise Skip(f"this processor is too old for {line}, and would take it for something else")
        areas = _memory(job, loaded, job.trace.pages)
        end = process.call(abi.isa, areas, *way, **how)
    except process.Unavailable as problem:
        raise Skip(str(problem)) from problem
    if any(page in job.trace.pages for place in loaded.unknown for page in (place.start // PAGE, (place.stop - 1) // PAGE)):
        raise Skip("it uses memory that only a full loader fills in")
    record = {"version": by, **loaded.record}
    if end.signal == signal.SIGILL:
        raise Skip("this processor does not know one of the instructions")
    if end.signal < 0:
        return Observed(False, detail="it did not return in time", record=record)
    if end.signal:
        found = Observed(False, detail=f"it was ended by signal {end.signal}{end.where}", record=record)
        # A missing page is no fault that the lifted code speaks about. So the reason has to be the right one, too.
        if EXCEPTIONS.get(end.signal) != end.trap:
            return found
        found = replace(found, output=Fault(signal.Signals(end.signal), _within(job.party, end.at)))
    else:
        changed = {address: byte for address, byte in end.changed.items() if address not in job.private}
        if stray := next((a for a in changed if not any(first <= a < last and w for first, last, w in setup.layout[PUBLIC])), None):
            return Observed(False, detail=f"it changed the byte at {stray:#x}, which is outside the allowed memory", record=record)
        registers = {**end.registers, FLAG_WORD: end.flags}
        output = left_behind(job.problem, job.party, changed, registers, job.setup.memory[STACK], job.stack(end.changed))
        found = Observed(True, output, registers, record=record)
    try:
        again, steps = tracing.follow(abi.isa, areas, *way, **how, first=end)
        if difference := end.differs(again):
            raise Contradiction(tracing.UNWATCHED_AND_WATCHED, end, again, difference)
    except Contradiction as problem:
        return replace(found, record={**record, "conflict": _contradiction(problem)}, conflict=str(problem))
    except tracing.Untraceable as problem:
        return replace(found, record={**record, "accesses": None, "no accesses because": str(problem)})
    watched = _Watch(job, loaded)
    for step in steps:
        watched.ran.update(range(step.address, step.address + step.size))
        for writes, address, size in step.accesses:
            watched.saw(address, size, writes)
    record |= watched.record()
    if unsure := [_line(access) for step in steps if not step.confirmed for access in step.accesses]:
        record["not confirmed by the processor"] = unsure
    if watched.unknown:
        raise Skip(watched.unknown)
    if watched.stray:
        return Observed(False, detail=watched.stray, record=record, accesses=watched.accesses)
    return replace(found, record=record, accesses=watched.accesses)


#: Instructions that an older processor takes for others without a word, and the feature that they need.
_SILENT = {"lzcnt": "abm", "tzcnt": "bmi1"}


def _taken_for_another(party: Party) -> str:
    """The first such instruction of a function, if this processor lacks its feature."""
    names = {name for name, feature in _SILENT.items() if feature not in process.features()}
    return next((line for line in _listing(party) if line.split()[0] in names), "")


def _listing(party: Party) -> Iterable[str]:
    """The instructions of a function, as people read them."""
    return (f"{text} at {at}" for block in party.function.blocks.values() for at, text in block.instructions)


def _contradiction(problem: Contradiction) -> dict[str, object]:
    """Both observations in full, for the record."""

    def told(observation: object) -> object:
        if isinstance(observation, Finished):
            changed = [f"{address:#x}: {byte:#04x}" for address, byte in sorted(observation.changed.items())]
            registers = {name: hex(value) for name, value in observation.registers.items()}
            where = {"where": observation.where.strip()} if observation.where else {}
            return {"signal": observation.signal, **where, "registers": registers, "flags": hex(observation.flags), **_listed("changed bytes", changed)}
        if isinstance(observation, tuple):  # the steps of a watched run
            lines = [
                " ".join([hex(step.address), *(f"{'store' if writes else 'load'} {size} {address:#x}" for writes, address, size in step.accesses)])
                for step in observation
            ]
            return _listed("instructions", lines)
        return observation

    found = {"between": problem.stage, "difference": problem.difference, "first": told(problem.first), "second": told(problem.second)}
    lines = json.dumps(found, sort_keys=True)
    return {**found, "sha256": hashlib.sha256(lines.encode()).hexdigest()}


def _listed(name: str, lines: Sequence[str]) -> dict[str, object]:
    """A list that is cut if it is long, and a digest of all of it."""
    more = {f"{name} left out": len(lines) - LISTED} if len(lines) > LISTED else {}
    return {name: list(lines[:LISTED]), **more, f"sha256 of all {name}": hashlib.sha256("\n".join(lines).encode()).hexdigest()}


def _mxcsr(rounding: int) -> int:
    """The control register for a rounding mode, with every exception masked."""
    return 0x1F80 | rounding << 13


# ----------------------------------------------------------------- comparing


@dataclass(frozen=True)
class Engine:
    run: Callable[[Job], Observed]
    #: Whether it reads the machine code by itself.
    independent: bool


ENGINES = {name: Engine(way, INDEPENDENT[name]) for name, way in (("lifted", lifted), ("unicorn", unicorn), ("native", native))}


def replay_on(engines: Sequence[str], binaries: Sequence[pathlib.Path]) -> Replayer:
    """A replayer that holds what each engine does against the lifted semantics."""

    def replay(problem: Problem, sample: Sample) -> list[Replay]:
        found = []
        for side, party, binary in zip(SIDES, problem.parties, binaries, strict=True):
            setup = prepare(problem, party, sample)
            job = Job(problem, party, sample, setup, binary, start(problem, party, setup, BLOCKS))
            found += [_replay(name, side, job) for name in engines]
        return found

    return replay


def _replay(name: str, side: str, job: Job) -> Replay:
    engine = ENGINES[name]
    try:
        if engine.independent and (what := _made_up(job)):
            raise Skip(f"the manual leaves a value to the processor, the lifted code has made one up, and {what} depends on it")  # X61
        seen = engine.run(job)
    except Skip as reason:
        return Replay(name, side, SKIPPED, str(reason), engine.independent)
    difference = seen.conflict or _compare(job, lifted(job), seen)
    return Replay(name, side, DISAGREES if difference else AGREES, difference or seen.detail, engine.independent, seen.output, seen.record)


def _made_up(job: Job) -> str:
    """What the engines are compared by, and yet comes of a value that the lifted code had to make up. Nothing if they can be compared."""
    guesses = job.trace.guesses
    if guesses.way:
        return "the way through the function"
    if job.trace.status != RETURNED:
        return ""
    if registers := sorted((_compared(job) | {FLAG_WORD}) & guesses.registers):
        return registers[0]
    counts = (PUBLIC, STACK) if STACK in job.problem.contract.asked(job.party.label) else (PUBLIC,)
    return next(("memory" if region == PUBLIC else "the stack" for region in counts if guesses.memory[region]), "")


def _compared(job: Job) -> set[str]:
    """The registers that matter to a caller."""
    contract, party = job.problem.contract, job.party
    results = {party.leaves(result).register for result in contract.outputs} | contract.asked(party.label).keys()
    return results - {FLAG_WORD, PUBLIC, STACK} | {place.register for place in party.kept.values()}


def _compare(job: Job, expected: Observed, seen: Observed) -> str:
    """Say how two runs of one function differ, or return an empty string."""
    if expected.returned != seen.returned:
        return f"it returned: {expected.returned} when lifted, {seen.returned} here ({seen.detail or expected.detail})"
    if isinstance(expected.output, Fault) and seen.output != expected.output:
        return f"it was stopped by {expected.output} when lifted, but here {seen.detail}"
    if expected.output is None or seen.output is None:
        return ""
    if seen.accesses is not None and (difference := _first_difference(expected.accesses or (), seen.accesses)):
        return difference
    if isinstance(expected.output, Fault) or isinstance(seen.output, Fault):
        return ""
    before = job.setup.memory[PUBLIC]
    for address in sorted(expected.output.changed.keys() | seen.output.changed.keys()):
        a, b = (run.changed.get(address, before[address]) for run in (expected.output, seen.output))
        if a != b:
            return f"the byte at {address:#x} is {a:#04x} when lifted and {b:#04x} here"
    for name, value in expected.output.values.items():
        if value != seen.output.values[name]:
            return f"the {name} is {value:#x} when lifted and {seen.output.values[name]:#x} here"
    for name, value in expected.output.asked.items():
        if value != seen.output.asked[name]:
            return f"{name} is {value:#x} at the end when lifted and {seen.output.asked[name]:#x} here"
    if (ours := expected.output.stack) is not None and (places := ours.differences(seen.output.stack)):  # type: ignore[arg-type]
        return f"the byte at {places[0]:#x} on the stack is {ours[places[0]]:#04x} when lifted and {seen.output.stack[places[0]]:#04x} here"  # type: ignore[index]
    for name, place in job.party.kept.items():
        a, b = (place.of(run.registers[place.register]) for run in (expected, seen))
        if a != b:
            return f"{name} is {a:#x} when lifted and {b:#x} here"
    return ""


def _first_difference(expected: Sequence[tuple[bool, int, int]], seen: Sequence[tuple[bool, int, int]]) -> str:
    """Where two runs do not load and store the same bytes in the same order. An engine may split an access into parts."""

    def one_by_one(accesses: Iterable[tuple[bool, int, int]]) -> Iterable[tuple[bool, int] | None]:
        return ((writes, address + i) for writes, address, size in accesses for i in range(size))

    def told(step: tuple[bool, int] | None) -> str:
        return "nothing more" if step is None else f"a {'store to' if step[0] else 'load from'} {step[1]:#x}"

    for number, (a, b) in enumerate(zip_longest(one_by_one(expected), one_by_one(seen)), start=1):
        if a != b:
            return f"byte {number} of all that it loads and stores is {told(a)} when lifted and {told(b)} here"
    return ""


__all__ = ["ENGINES", "Engine", "Job", "Observed", "Program", "Skip", "native", "program", "ranges", "replay_on", "unicorn"]
