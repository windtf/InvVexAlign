"""Running a counterexample on something other than the lifted semantics.

A difference found through the lifter could be a mistake in the lifter. These
engines execute the actual instruction bytes: Unicorn, a CPU emulator built on
QEMU, and optionally this machine's own processor.
"""

from __future__ import annotations

import json
import pathlib
import platform
import struct
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from .contract import Party, Problem
from .machine import PUBLIC, RETURNED, STACK, run
from .terms import mask
from .traces import Sample, Setup, extent, prepare
from .verify import AGREES, DISAGREES, SKIPPED, Mismatch, Replayer

PAGE = 4096


@dataclass(frozen=True)
class Observed:
    """What one function did on one engine."""

    returned: bool
    #: What is in each region of the contract afterwards.
    memory: Mapping[str, bytes] = field(default_factory=dict)
    result: int = 0
    detail: str = ""


class Skip(Exception):
    """This engine cannot run this input here."""


def lifted(problem: Problem, party: Party, setup: Setup, sample: Sample, binary: pathlib.Path) -> Observed:
    """The lifted semantics themselves, for reference."""
    trace = run(party.function, setup.registers, setup.memory, setup.layout, limit=1 << 20, caller=setup.return_address)
    heap = trace.last.memory[PUBLIC]
    memory = {name: bytes(heap[address] for address in place) for name, place in _places(problem, sample).items()}
    return Observed(trace.status == RETURNED, memory, trace.last.registers[party.abi.result], trace.detail)


def _places(problem: Problem, sample: Sample) -> dict[str, range]:
    """Where each region of the contract is."""
    return {r.name: extent(r, sample.inputs) for r in problem.contract.regions}


# ------------------------------------------------------------------- unicorn


def segments(image: bytes) -> list[tuple[int, bytes, int]]:
    """The loadable parts of a 64-bit ELF file: address, contents, size in memory."""
    if image[:6] != b"\x7fELF\x02\x01":
        raise Skip("the binary is not a little-endian 64-bit ELF file")
    (table,) = struct.unpack_from("<Q", image, 32)
    size, count = struct.unpack_from("<HH", image, 54)
    found = []
    for n in range(count):
        kind, _, offset, address, _, filled, total, _ = struct.unpack_from("<IIQQQQQQ", image, table + n * size)
        if kind == 1:
            found.append((address, image[offset : offset + filled], total))
    return found


def unicorn(problem: Problem, party: Party, setup: Setup, sample: Sample, binary: pathlib.Path) -> Observed:
    """Run the machine code in the Unicorn emulator, watching every access."""
    try:
        import unicorn as uc
        from unicorn import arm64_const, x86_const
    except ImportError as problem_:
        raise Skip("unicorn is not installed") from problem_
    if party.abi.isa == "x86_64":
        machine, names, prefix = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_64), x86_const, "UC_X86_REG_"
    elif party.abi.isa == "aarch64":
        machine, names, prefix = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM), arm64_const, "UC_ARM64_REG_"
    else:
        raise Skip(f"unicorn does not run {party.abi.isa}")

    mapped: set[int] = set()

    def place(address: int, data: bytes, size: int) -> None:
        for page in range(address // PAGE, (address + max(size, 1) - 1) // PAGE + 1):
            if page not in mapped:
                machine.mem_map(page * PAGE, PAGE)
                mapped.add(page)
        machine.mem_write(address, data)

    try:
        base = party.function.image[0]
        for address, data, size in segments(binary.read_bytes()):
            place(base + address, data, size)
        first, last, _ = setup.layout[STACK][1]
        place(first, bytes(setup.memory[STACK][a] for a in range(first, last)), last - first)
        regions = _places(problem, sample)
        for name, where in regions.items():
            if where:
                place(where.start, sample.contents[name], len(where))
        place(setup.return_address, b"", 1)
    except uc.UcError as problem_:
        raise Skip(f"unicorn cannot map these addresses: {problem_}") from problem_

    if party.abi.isa == "aarch64":  # allow vector instructions
        machine.reg_write(names.UC_ARM64_REG_CPACR_EL1, 3 << 20)
    for name, value in setup.registers.items():
        if name == "sseround":
            machine.reg_write(names.UC_X86_REG_MXCSR, 0x1F80 | value << 13)
        elif hasattr(names, prefix + name.upper()):
            machine.reg_write(getattr(names, prefix + name.upper()), value)

    strays: list[str] = []

    def watch(_: object, access: int, address: int, size: int, *__: object) -> None:
        writes = access == uc.UC_MEM_WRITE
        allowed = [r for region in setup.layout.values() for r in region]
        if not any(a <= address and address + size <= b and (w or not writes) for a, b, w in allowed):
            strays.append(f"{'store' if writes else 'load'} of {size} bytes at {address:#x} is outside the allowed memory")

    machine.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, watch)
    try:
        machine.emu_start(party.function.address, setup.return_address, timeout=20_000_000)
    except uc.UcError as problem_:
        return Observed(False, detail=str(problem_))
    counter = names.UC_X86_REG_RIP if party.abi.isa == "x86_64" else names.UC_ARM64_REG_PC
    if machine.reg_read(counter) != setup.return_address:
        return Observed(False, detail="did not return in time")
    if strays:
        return Observed(False, detail=strays[0])
    after = {name: bytes(machine.mem_read(where.start, len(where))) if where else b"" for name, where in regions.items()}
    return Observed(True, after, machine.reg_read(getattr(names, prefix + party.abi.result.upper())))


# -------------------------------------------------------------------- native


def native(problem: Problem, party: Party, setup: Setup, sample: Sample, binary: pathlib.Path) -> Observed:
    """Call the function on this machine's processor, in a separate process.

    This loads the library, so only use it on binaries you trust.
    """
    if platform.machine() != party.abi.isa or platform.system() != "Linux":
        raise Skip(f"this machine does not run {party.abi.isa} Linux code")
    regions = _places(problem, sample)
    request = {
        "library": str(binary.resolve()),
        "symbol": party.function.symbol,
        "arguments": [setup.registers[r] for r in party.abi.arguments],
        "regions": {name: {"base": place.start, "contents": sample.contents[name].hex()} for name, place in regions.items()},
    }
    child = pathlib.Path(__file__).with_name("native_call.py")
    try:
        done = subprocess.run([sys.executable, "-I", str(child)], input=json.dumps(request), capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        return Observed(False, detail="did not return in time")
    if done.returncode < 0:
        return Observed(False, detail=f"killed by signal {-done.returncode}")
    if done.returncode:
        raise Skip(done.stderr.strip().splitlines()[-1] if done.stderr.strip() else "the native call could not be set up")
    reply = json.loads(done.stdout)
    if not reply["guards intact"]:
        return Observed(False, detail="a byte next to a region changed")
    return Observed(True, {name: bytes.fromhex(contents) for name, contents in reply["regions"].items()}, reply["result"])


ENGINES = {"lifted": lifted, "unicorn": unicorn, "native": native}


def replay_on(engines: Sequence[str], binaries: Sequence[pathlib.Path]) -> Replayer:
    """A replayer that compares each engine's outputs with the lifted ones."""

    def replay(problem: Problem, sample: Sample, _: Mismatch | None) -> list[dict]:
        found = []
        for side, party, binary in zip(("left", "right"), problem.parties, binaries, strict=True):
            setup = prepare(problem, party, sample)
            expected = lifted(problem, party, setup, sample, binary)
            for name in engines:
                entry = {"engine": name, "side": side}
                try:
                    seen = ENGINES[name](problem, party, setup, sample, binary)
                except Skip as reason:
                    found.append({**entry, "result": SKIPPED, "detail": str(reason)})
                    continue
                difference = _compare(problem, expected, seen)
                found.append({**entry, "result": DISAGREES if difference else AGREES, "detail": difference})
        return found

    return replay


def _compare(problem: Problem, expected: Observed, seen: Observed) -> str:
    """Say how two runs of one function differ, or return an empty string."""
    if expected.returned != seen.returned:
        return f"returned: {expected.returned} when lifted, {seen.returned} here ({seen.detail or expected.detail})"
    if not expected.returned:
        return ""
    returns = problem.contract.returns
    for name, contents in expected.memory.items():
        for i, (a, b) in enumerate(zip(contents, seen.memory[name], strict=True)):
            if a != b:
                return f"byte {i} of {name} is {a:#04x} when lifted and {b:#04x} here"
    if returns is not None and (expected.result ^ seen.result) & mask(returns):
        return f"the return value is {expected.result & mask(returns):#x} when lifted and {seen.result & mask(returns):#x} here"
    return ""
