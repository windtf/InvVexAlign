#!/usr/bin/env python3
"""Flip every bit of flip_pairs, one at a time, and judge what the verifier says.

    make mutants

A mutant differs from the fixture in one bit of its machine code. The verifier
compares it with flip_words, as the two bit-flip cases do, but it gets no test
run longer than seven words. So a mistake that shows up later is left to the
proof. Then an emulator runs the mutant on buffers of up to 20,001 words. It does
not share the lifter, and it does not know the verdict.

This writes docs/mutants.md. It fails if a claim and the emulator contradict
each other.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import multiprocessing
import os
import pathlib
import random
import re
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import capstone
import unicorn

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from emulator import Emulator  # noqa: E402

from invexalign import image  # noqa: E402
from invexalign.case import load  # noqa: E402
from invexalign.run import run  # noqa: E402
from invexalign.solver import find_bitwuzla  # noqa: E402
from invexalign.traces import TestPlan  # noqa: E402
from invexalign.verify import DIFFERENT, EQUIVALENT, UNDECIDED, Outcome  # noqa: E402

REPORT = ROOT / "docs" / "mutants.md"
CASES = {"x86_64": "bitflip-x86", "aarch64": "bitflip-cross"}
ISA = {"x86_64": "x86-64", "aarch64": "AArch64"}
MODE = {"x86_64": (capstone.CS_ARCH_X86, capstone.CS_MODE_64), "aarch64": (capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)}

#: What the verifier gets to see, and how long the emulator's buffers are.
SHORT = TestPlan(training=(0, 1, 2, 3, 4, 5), held_out=(6, 7))
LENGTHS = (*range(42), 63, 64, 65, 127, 128, 129, 255, 256, 257, 511, 1000, 1001, 4097, 20000, 20001)


# ------------------------------------------------------------------- mutants


def library(isa: str) -> bytes:
    return (ROOT / "fixtures" / "build" / isa / "bitflip.so").read_bytes()


def entry(isa: str) -> tuple[int, int]:
    """Address and size of flip_pairs."""
    symbol = json.loads((ROOT / "fixtures" / "manifest.json").read_text())["files"][f"{isa}/bitflip.so"]["symbols"]["flip_pairs"]
    return symbol["address"], symbol["size"]


def machine_code(isa: str) -> bytes:
    file = image.load(library(isa))
    return file.code(file.symbol("flip_pairs"))


@dataclass(frozen=True)
class Mutant:
    isa: str
    byte: int
    bit: int

    def code(self) -> bytes:
        code = bytearray(machine_code(self.isa))
        code[self.byte] ^= 1 << self.bit
        return bytes(code)

    def library(self) -> bytes:
        before, code = library(self.isa), machine_code(self.isa)
        assert before.count(code) == 1
        return before.replace(code, self.code())

    def change(self) -> tuple[str, str, str]:
        """The place of the first instruction that changed, what it was and what it is."""
        old, new = ({i.address: (bytes(i.bytes), f"{i.mnemonic} {i.op_str}".strip()) for i in capstone.Cs(*MODE[self.isa]).disasm(code, 0)}
                    for code in (machine_code(self.isa), self.code()))  # fmt: skip
        place = next(at for at in sorted(old) if old[at] != new.get(at))
        was, now = old[place][1], new[place][1] if place in new else "no instruction"
        return f"`+{place:#x}`", f"`{was}`", f"`{now}`" if now != was else "the same in other bytes"


def verdict(mutant: Mutant, jobs: int) -> Outcome:
    """Compare flip_words with the mutant, as the case for this ISA does."""
    image = mutant.library()
    case = load(ROOT / "cases" / f"{CASES[mutant.isa]}.toml")
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder) / "mutant.so"
        path.write_bytes(image)
        right = dataclasses.replace(case.right, binary=path, sha256=hashlib.sha256(image).hexdigest())
        return run(dataclasses.replace(case, right=right, tests=SHORT), find_bitwuzla(), jobs=jobs)


# ----------------------------------------------------------------- the judge


@dataclass(frozen=True)
class Convention:
    """What a caller relies on. The verifier has its own list, and the judge must not borrow it."""

    registers: tuple[str, ...]
    pointer: str
    count: str
    stack: str
    kept: tuple[str, ...]
    #: Bytes that the return address takes on the stack. On AArch64 it is in x30.
    slot: int


CONVENTIONS = {
    "x86_64": Convention(
        tuple("rax rbx rcx rdx rsi rdi rbp rsp r8 r9 r10 r11 r12 r13 r14 r15".split()), "rdi", "rsi", "rsp", tuple("rbx rbp r12 r13 r14 r15".split()), 8
    ),
    "aarch64": Convention((*(f"x{n}" for n in range(31)), "sp"), "x0", "x1", "sp", tuple(f"x{n}" for n in range(19, 30)), 0),
}
BASE, BUFFER, STACK, CALLER = 0x10000000, 0x520001000, 0x7FF000004000, 0x640000000
FENCE, DEPTH = 64, 4096


def fault(isa: str, image: bytes) -> str:
    """The first thing that goes wrong when flip_pairs runs in the emulator, or nothing."""
    rules = CONVENTIONS[isa]
    emulator = Emulator(isa, image, BASE, rules.registers)
    for address, size in ((BUFFER - FENCE, 4 * max(LENGTHS) + 4 + 2 * FENCE), (STACK - DEPTH, DEPTH + 8), (CALLER, 1)):
        emulator.map(address, size)
    top = STACK + rules.slot
    allowed: list[tuple[int, int, bool]] = []
    strays: list[str] = []

    def watch(_: object, access: int, address: int, size: int, *__: object) -> None:
        writes = access == unicorn.UC_MEM_WRITE
        if not any(first <= address and address + size <= last and (writable or not writes) for first, last, writable in allowed):
            strays.append("a store" if writes else "a load")

    emulator.machine.hook_add(unicorn.UC_HOOK_MEM_READ | unicorn.UC_HOOK_MEM_WRITE, watch)
    draw = random.Random(0)
    for length, base in ((length, base) for length in LENGTHS for base in (BUFFER, BUFFER + 4)):
        words, low, high = draw.randbytes(4 * length), draw.randbytes(FENCE), draw.randbytes(FENCE)
        before = {name: draw.getrandbits(64) for name in rules.registers}
        before |= {rules.pointer: base, rules.count: draw.getrandbits(32) << 32 | length, rules.stack: top}
        memory = {base - FENCE: low + words + high}
        if rules.slot:
            memory[top] = CALLER.to_bytes(rules.slot, "little")
        else:
            before["x30"] = CALLER
        allowed[:] = [(base, base + 4 * length, True), (top - DEPTH, top, True), (top, top + rules.slot, False)]
        after = emulator.run(BASE + entry(isa)[0], CALLER, before, memory, draw.getrandbits(32), limit=200_000)
        if after.problem or after.pc != CALLER:
            what = after.problem or "it does not return"
        elif strays:
            what = f"{strays[0]} outside the buffer and the stack"
        elif after.memory[base - FENCE] != low + bytes(255 - byte for byte in words) + high:
            what = "wrong bytes in or around the buffer"
        elif after.registers[rules.stack] != top + rules.slot or any(after.registers[name] != before[name] for name in rules.kept):
            what = "a register that the caller relies on has changed"
        else:
            continue
        return f"{length} words: {what}"
    return ""


# ---------------------------------------------------------------- the report


@dataclass(frozen=True)
class Result:
    mutant: Mutant
    verdict: str
    kind: str
    reason: str
    fault: str

    @property
    def contradiction(self) -> bool:
        return (self.verdict, bool(self.fault)) in ((EQUIVALENT, True), (DIFFERENT, False))


def examine(mutant: Mutant) -> Result:
    outcome = verdict(mutant, jobs=1)
    return Result(mutant, outcome.verdict, outcome.kind, outcome.reason, fault(mutant.isa, mutant.library()))


def table(head: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    """A Markdown table with counts on the right."""
    cells = [[str(cell) for cell in row] for row in rows]
    rule = ["---:" if all(row[i].strip("*").isdigit() for row in cells) else "---" for i in range(len(head))]
    return "\n".join(f"| {' | '.join(line)} |" for line in (head, rule, *cells))


def verdicts(results: Sequence[Result]) -> str:
    counts = Counter((r.verdict, r.mutant.isa, bool(r.fault)) for r in results)
    columns = [(isa, broken) for isa in ISA for broken in (False, True)]
    rows = []
    for answer in (EQUIVALENT, DIFFERENT, UNDECIDED):
        cells = [str(counts[answer, *column]) for column in columns]
        bugs = {EQUIVALENT: (1, 3), DIFFERENT: (0, 2), UNDECIDED: ()}[answer]
        rows.append([f"`{answer}`", *(f"**{cell}**" if i in bugs else cell for i, cell in enumerate(cells))])
    return table(["Verdict", *(f"{ISA[isa]}, {'broken' if broken else 'works'}" for isa, broken in columns)], rows)


def reasons(unsure: Sequence[Result]) -> str:
    counts = Counter((r.kind, r.mutant.isa) for r in unsure)
    rows = []
    for kind, _ in Counter(r.kind for r in unsure).most_common():
        example = next(r.reason for r in unsure if r.kind == kind)
        rows.append([f"`{kind}`", *(counts[kind, isa] for isa in ISA), example])
    return table(["Kind", *ISA.values(), "For example"], rows)


def report(results: Sequence[Result], seconds: float) -> str:
    unsure = [r for r in results if r.verdict == UNDECIDED]
    missed = [r for r in unsure if not r.fault]
    proved = [r for r in results if r.verdict == EQUIVALENT]
    active = [r for r in proved if "nop" not in r.mutant.change()[1]]
    head = ["ISA", "Place", "It was", "It is"]
    filled = {
        "total": len(results),
        "minutes": round(seconds / 60),
        "cores": os.cpu_count(),
        "short": max(SHORT.held_out),
        "long": f"{max(LENGTHS):,}",
        "runs": 2 * len(LENGTHS),
        "verdicts": verdicts(results),
        "reasons": reasons(unsure),
        "missed": len(missed),
        "why_missed": table([*head, "Why not"], [[ISA[r.mutant.isa], *r.mutant.change(), r.reason] for r in missed]),
        "proved": len(proved),
        "padding": len(proved) - len(active),
        "changes": table(head, [[ISA[r.mutant.isa], *r.mutant.change()] for r in active]),
    }
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(filled[m[1]]), (ROOT / "tools" / "mutants.template.md").read_text())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=pathlib.Path, default=REPORT, help="where to write the markdown report")
    options = parser.parse_args()
    started = time.perf_counter()
    mutants = [Mutant(isa, byte, bit) for isa in CASES for byte in range(entry(isa)[1]) for bit in range(8)]
    results: list[Result] = []
    # New workers from time to time, because angr keeps what it has loaded.
    with multiprocessing.get_context("spawn").Pool(os.cpu_count(), maxtasksperchild=40) as pool:
        for result in pool.imap(examine, mutants):
            results.append(result)
            if result.contradiction:
                print(f"CONTRADICTION: {result}", flush=True)
            if len(results) % 100 == 0:
                print(f"{len(results)} of {len(mutants)}", flush=True)
    options.out.parent.mkdir(parents=True, exist_ok=True)
    options.out.write_text(report(results, time.perf_counter() - started))
    label = options.out.relative_to(ROOT) if options.out.resolve().is_relative_to(ROOT) else options.out
    print(f"wrote {label}")
    return 1 if any(r.contradiction for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
