#!/usr/bin/env python3
"""Where this project does not follow a library, with the smallest example that shows why.

    python tools/exceptions.py              ask everybody again, and compare with docs/exceptions.json
    python tools/exceptions.py X05 X11      only these
    python tools/exceptions.py --write      write docs/exceptions.json and docs/exceptions.md

Each row below has one example, and three parties say what it does: the library with nothing of
ours, somebody who can judge it, and our own code. The library is wrong, or says nothing, and we
agree with the judge. If a library learns better one day, the row says so, and what we do instead
may be able to go. In the code, the number of a row stands at every place that it is about.
"""

from __future__ import annotations

import argparse
import collections
import functools
import importlib.metadata
import json
import pathlib
import re
import signal
import sys
import textwrap
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any

import archinfo
import pyvex
from angr import claripy
from angr.engines.vex.claripy import irop
from capstone import x86 as capstone_x86
from parties import (
    ARM,
    BACK,
    BUFFER,
    PLAIN,
    TOP,
    X86,
    After,
    Start,
    alone,
    by_angr,
    by_processor,
    by_us,
    in_angr,
    in_unicorn,
    library,
    lifted,
    lines,
    nothing_of_ours,
    on_arm,
    value_in,
    vex,
    vex_accesses,
)  # fmt: skip
from unicorn import x86_const

from invexalign import instructions as listing
from invexalign import isa, operations, tracing
from invexalign import terms as t
from invexalign.aliasing import settle
from invexalign.case import from_mapping
from invexalign.confirm import SKIPPED
from invexalign.contract import WITNESS
from invexalign.decoding import decode
from invexalign.engines import replay_on
from invexalign.lift import IMAGE_BASES
from invexalign.machine import MISALIGNED_STACK, Check, Load
from invexalign.rules import Obligation
from invexalign.semantics import FROM_ANGR
from invexalign.smtlib import Assertion
from invexalign.solver import Budget, find_bitwuzla
from invexalign.traces import Sample

ROOT = pathlib.Path(__file__).resolve().parents[1]
RECORD, PAGE = ROOT / "docs" / "exceptions.json", ROOT / "docs" / "exceptions.md"

#: Who judges, besides the manuals.
PROCESSOR, UNICORN = "the processor", "Unicorn"
#: Answers of our own that are right whatever the judge says.
ANYTHING, REFUSES, SILENT = "anything", "refuses it", "does not ask it"


@dataclass(frozen=True)
class Answers:
    library: str
    judge: str
    ours: str

    @property
    def problem(self) -> str:
        """What is wrong with this row, or nothing."""
        if self.library == self.judge:
            return f"the library is right by now: {self.library}"
        if self.ours != self.judge and not self.ours.startswith((ANYTHING, REFUSES, SILENT)):
            return f"we say {self.ours}, and the judge says {self.judge}"
        return ""


@dataclass(frozen=True)
class Row:
    library: str
    fault: str
    #: A function in ``fixtures/src/exceptions.c``, or something else in words.
    example: str
    question: str
    judge: str
    ask: Callable[[], Answers]
    #: What this project does instead.
    instead: str
    until: str
    #: What it does that for.
    scope: Callable[[], Iterable[str]]
    isa: str = X86
    #: Which instruction of the example it is about.
    position: int = 0


# ------------------------------------------------------------ what is accepted


@functools.cache
def accepted(name: str) -> tuple[Any, ...]:
    """One instruction of each form that the lifter accepts, from the examples that prove it."""
    sys.path[:0] = [str(ROOT / "fixtures")]
    import samples

    from invexalign import image

    file = image.load((ROOT / "fixtures" / "build" / name / "samples.so").read_bytes())
    decoder = {X86: archinfo.ArchAMD64, ARM: archinfo.ArchAArch64}[name]().capstone
    found = {}
    for sample in samples.SAMPLES[name]:
        place = file.symbol(sample.name)
        for line in () if sample.refused else decoder.disasm(file.read(place.address, place.size), IMAGE_BASES[0] + place.address):
            found.setdefault((line.mnemonic, listing.form(name, line)), line)
    return tuple(found.values())


def names(wanted: Callable[[Any], object], name: str = X86) -> list[str]:
    """The accepted instructions that something is true of, whatever their operands."""
    return sorted({line.mnemonic for line in accepted(name) if wanted(line)})


@functools.cache
def statements(name: str) -> tuple[tuple[Any, pyvex.IRSB], ...]:
    """The same instructions with VEX's code for them, or ours where VEX has none."""
    from invexalign.undecoded import install

    install()
    arch = {X86: archinfo.ArchAMD64, ARM: archinfo.ArchAArch64}[name]()
    return tuple((line, pyvex.lift(bytes(line.bytes), line.address, arch, max_inst=1, opt_level=0)) for line in accepted(name))


def operations_of(code: pyvex.IRSB) -> set[str]:
    return {expression.op for statement in code.statements for expression in statement.expressions if hasattr(expression, "op")}


@functools.cache
def ours() -> frozenset[str]:
    """The operations of VEX that accepted instructions need and that have a meaning of our own."""
    used = {operation for name in (X86, ARM) for _, code in statements(name) for operation in operations_of(code)}
    return frozenset(operation for operation in used if not FROM_ANGR.fullmatch(operation))


def on_floats(operation: str) -> bool:
    """Every name of VEX's for an operation on floating-point numbers has a capital F, as in ``Iop_Add32F0x4``."""
    return "F" in operation


# --------------------------------------------------------------- how they speak


def amount(loads: int, stores: int) -> str:
    """How much is loaded and stored, in words."""
    parts = [f"{verb} {size} byte{'s' * (size != 1)}" for verb, size in (("loads", loads), ("stores", stores)) if size]
    return " and ".join(parts) or "nothing"


def touched(accesses: Iterable[tuple[bool, int, int]]) -> str:
    sizes = {False: 0, True: 0}
    for writes, _, size in accesses:
        sizes[writes] += size
    return amount(sizes[False], sizes[True])


def among(found: Iterable[str]) -> str:
    return ", ".join(sorted(found)) or "none"


def seen(after: After, look: Callable[[After], str]) -> str:
    """What somebody saw after an example, or why there is nothing to see."""
    return after.problem or (signal.Signals(after.signal).name if after.signal else look(after))


def afterwards(symbol: str, look: Callable[[After], str], start: Start = PLAIN) -> Answers:
    """The state after an example: in angr alone, on the processor, and as we read it."""
    mine = seen(by_us(symbol, start), look)
    if not mine.startswith(REFUSES) and mine != seen(by_us(symbol, start, other=True), look):
        mine = ANYTHING
    return Answers(seen(by_angr(symbol, start), look), seen(by_processor(symbol, start), look), mine)


def register(name: str, bits: int = 64, first: int = 0) -> Callable[[After], str]:
    """Shows a part of a register."""
    return lambda after: hex(after[name] >> first & (1 << bits) - 1)


def still(value: int, name: str, bits: int = 64, first: int = 0) -> Callable[[After], str]:
    """Whether a part of a register has a value. This is for an example that leaves another number there each time."""
    return lambda after: "yes" if register(name, bits, first)(after) == hex(value) else "no"


def used(symbol: str, start: Start = PLAIN, at: int = 0) -> Answers:
    """How much memory an instruction uses: according to VEX, on the processor, and as we read it."""
    ours, real = by_us(symbol, start, at).accesses, by_processor(symbol, start, at).accesses
    return Answers(amount(*vex_accesses(lines(symbol)[at])), touched(real), touched(ours))


def named(symbol: str, start: Start = PLAIN) -> Answers:
    """The same according to Capstone, on the processor, and with our corrections of Capstone."""
    line = lines(symbol)[0]
    return Answers(raw_amount(line), touched(by_processor(symbol, start).accesses), amount(*listing._x86_memory(line)))


def raw_amount(line: Any) -> str:
    """What Capstone says about the memory that an instruction uses."""
    places = [operand for operand in line.operands if operand.type == capstone_x86.X86_OP_MEM]
    return amount(*(sum(place.size for place in places if place.access & bit) for bit in (1, 2)))


def raw_writes(line: Any) -> str:
    return among({line.reg_name(number) for number in line.regs_access()[1]} - {"rflags", "nzcv"})


def raw_flags(line: Any, *verbs: str) -> set[str]:
    """The flags of which Capstone says that an instruction tests them, or sets them, or leaves them open."""
    return {flag for bit, verb, flag in listing._eflags() if line.eflags & bit and verb in verbs}


SETS = ("MODIFY", "SET", "RESET")
_FLAG_BITS = {"CF": 0, "PF": 2, "AF": 4, "ZF": 6, "SF": 7, "OF": 11}
EVERY_FLAG = sum(1 << bit for bit in _FLAG_BITS.values())


def flags_after(symbol: str, before: int, start: Start = PLAIN) -> int:
    return by_processor(symbol, Start(start.registers, start.memory, before)).registers["flags"] & EVERY_FLAG


def flags_in(word: int) -> set[str]:
    return {name for name, bit in _FLAG_BITS.items() if word >> bit & 1}


def certain(symbol: str, start: Start = PLAIN) -> set[str]:
    """The flags that end up the same on the processor, whatever they were."""
    return flags_in(EVERY_FLAG & ~(flags_after(symbol, 0, start) ^ flags_after(symbol, EVERY_FLAG, start)))


def written(symbol: str, *starts: Start) -> str:
    """The registers that an example changes on the processor."""
    found = set()
    for start in starts:
        after = by_processor(symbol, start)
        found |= {name for name, value in start.everything.items() if after[name] != value} - {"rsp"}
    return among({f"x{name[1:]}" if name.startswith("ymm") else name for name in found})


def _x86_names(places: set[int]) -> str:
    """The registers of our own account."""
    return among(name for name, bits in isa.SYSV.registers.items() if bits >= 64 and isa.place(X86, name)[0] in places)


# ------------------------------------------------------- the longer questions


def _forgotten() -> Answers:
    code = b"".join(bytes(line.bytes) for line in lines("addq"))
    with nothing_of_ours():
        together = pyvex.lift(code, 0x400000, archinfo.ArchAMD64(), opt_level=0)
        one_by_one = [vex(line).instructions for line in lines("addq")]
    function = lifted("addq")
    [refusal] = [refusal.at for refusal in function.refusals]
    return Answers(
        str(together.instructions), str(one_by_one.index(0)), str([line.address - lines("addq")[0].address for line in lines("addq")].index(int(refusal, 16)))
    )


def _far_shift() -> Answers:
    start = Start({"rax": 0x1234, "rsi": 0x5678, "rcx": 17})
    found = afterwards("shldw", register("rax", 16), start)
    return Answers(found.library, ANYTHING, found.ours)


def _stack_pointer() -> Answers:
    exits = lifted("ldr_stack", ARM).blocks["+0x0"].exits
    checks = vex(lines("ldr_stack", ARM)[0], ARM).exit_statements
    fault = "a fault"
    return Answers(fault if checks else "it goes on", fault, fault if any(MISALIGNED_STACK in leave.target for leave in exits) else "it goes on")


def _own_address() -> Answers:
    import angr
    from parties import BUILD

    [line, _] = lines("ldrsw", ARM)
    project = angr.Project(str(BUILD / ARM / "exceptions.so"), auto_load_libs=False, main_opts={"base_addr": IMAGE_BASES[0]})
    state = project.factory.blank_state(addr=line.address)
    state.regs.x0 = BUFFER
    state.memory.store(BUFFER, (5).to_bytes(4, "little"))
    ways = project.factory.successors(state, num_inst=1).flat_successors
    raw = {BUFFER + 8: "the address", 5: "the number"}[ways[0].solver.eval(ways[0].regs.x0)] if ways else REFUSES
    return Answers(raw, ANYTHING, REFUSES if listing.refusal(ARM, line) else raw)


def _exchange() -> Answers:
    line = lines("xchgl")[0]
    again = any(statement.dst.value == line.address for _, _, statement in vex(line).exit_statements)
    steps = by_processor("xchgl").accesses  # one load and one store, and then the next instruction
    function = lifted("xchgl")
    mine = function.successors("+0x0")
    return Answers("yes" if again else "no", "no" if len(steps) == 2 else "yes", "yes" if "+0x0" in mine else "no")


def _nowhere() -> Answers:
    start = Start({"rdi": 0x8000})
    line = lines("leaq")[0]
    real = by_processor("leaq", start, watched=False)
    return Answers(raw_amount(line), "nothing" if not real.signal else "something", amount(*listing._x86_memory(line)))


def _first_operand() -> Answers:
    line = lines("vcvtpd2ps")[0]
    start = Start(memory=b"\1" * 16, registers={"ymm0": 5})
    return Answers(raw_writes(line), written("vcvtpd2ps", start), _x86_names(listing._x86_writes(line)).replace("ymm", "xmm"))


def _compared_register() -> Answers:
    line = lines("cmpxchgb")[0]
    starts = Start({"rax": 1, "rcx": 2, "rdx": 1}), Start({"rax": 1, "rcx": 2, "rdx": 3})
    whole = {"dl": "rdx", "al": "rax"}
    raw = among(whole[line.reg_name(number)] for number in line.regs_access()[1] if line.reg_name(number) in whole)
    return Answers(raw, written("cmpxchgb", *starts), _x86_names(listing._x86_writes(line)))


def _constant() -> Answers:
    line = lines("testl_constant")[0]
    raw = among("rax" for number in line.regs_access()[1] if line.reg_name(number) == "eax")
    return Answers(raw, written("testl_constant", Start({"rax": 1 << 32 | 1})), _x86_names(listing._x86_writes(line)))


def _vector_comparison() -> Answers:
    line = lines("cmpltps")[0]
    changed = flags_after("cmpltps", 0) | flags_after("cmpltps", EVERY_FLAG) ^ EVERY_FLAG
    use = listing.flag_use(X86, line)
    return Answers(among(raw_flags(line, *SETS)), among(flags_in(changed)), among(use.sets | use.spoils))


def _turned_around() -> Answers:
    """A flag that comes out as the opposite of what it was has been read."""
    line = lines("cmc")[0]
    read = flags_in(flags_after("cmc", 0) & ~flags_after("cmc", EVERY_FLAG))
    return Answers(among(raw_flags(line, "TEST")), among(read), among(listing.flag_use(X86, line).tests))


def _multiplied() -> Answers:
    line = lines("imull")[0]
    return Answers("yes" if "SF" in raw_flags(line, *SETS) else "no", "no", "yes" if "SF" in listing.flag_use(X86, line).sets else "no")


def _tested() -> Answers:
    line = lines("testl_memory")[0]
    return Answers(among(raw_flags(line, *SETS)), among(certain("testl_memory") - {"AF"}), among(listing.flag_use(X86, line).sets))


def _counted() -> Answers:
    def answer(found: Iterable[str]) -> str:
        return "yes" if "CF" in found else "no"

    line = lines("lzcntl")[0]
    return Answers(answer(raw_flags(line, *SETS)), answer(certain("lzcntl")), answer(listing.flag_use(X86, line).sets))


def _shifted() -> Answers:
    def answer(found: Iterable[str]) -> str:
        return "yes" if "ZF" in found else "no"

    line = lines("shll")[0]
    return Answers(answer(raw_flags(line, *SETS)), answer(certain("shll", Start({"rcx": 0}))), answer(listing.flag_use(X86, line).sets))


def _raw_features(line: Any) -> set[str]:
    groups = {line.group_name(number) for number in line.groups} - listing._NO_FEATURE - listing._BASELINE
    return {listing._FEATURES.get(group, group.upper()) for group in groups}


def _older_processor() -> Answers:
    line = lines("popcntl")[0]
    knows = not in_unicorn("popcntl", model=x86_const.UC_CPU_X86_CORE2DUO).problem
    return Answers("no" if _raw_features(line) else "yes", "yes" if knows else "no", "no" if listing.features(X86, line) else "yes")


def _translated() -> Answers:
    line = lines("xlatb")[0]
    start = Start({"rbx": BUFFER, "rax": 3}, b"\1\2\3\4")
    real = by_processor("xlatb", start, watched=False)
    try:
        by_processor("xlatb", start)
        mine = "nothing"
    except tracing.Untraceable:
        mine = REFUSES
    return Answers(raw_amount(line), amount(int(real["rax"] == 4), 0), mine)


def _on_arm(symbol: str, before: Mapping[str, int]) -> Answers:
    """The general registers that an instruction writes to."""
    line = lines(symbol, ARM)[0]
    after = on_arm(symbol, before)
    changed = {name for name, value in before.items() if after[name] != value}
    mine = {name for name, bits in isa.AAPCS64.registers.items() if bits == 64 and isa.place(ARM, name)[0] in listing._arm_writes(line)}
    return Answers(raw_writes(line).replace("w", "x"), among(changed), among(mine))


def _stored() -> Answers:
    line = lines("str", ARM)[0]
    [access] = [operand.access for operand in line.operands if operand.type == capstone_x86.X86_OP_MEM]
    raw = " and ".join(verb for verb, bit in (("loads", 1), ("stores", 2)) if access & bit)
    return Answers(f"{raw} something", touched(on_arm("str", {"x0": BUFFER}).accesses), amount(*listing._arm_memory(line)))


def _any_address() -> Answers:
    state = alone().factory.blank_state(addr=IMAGE_BASES[0] + library(X86).symbol("movl").address)
    state.regs.rsp = TOP
    state.memory.store(TOP, BACK.to_bytes(8, "little"))
    [after] = alone().factory.successors(state).flat_successors
    starts = [Start({"rdi": BUFFER + n}, bytes(range(1, 65))) for n in (0, 16)]
    real = {by_processor("movl", start)["rax"] for start in starts}
    [load] = [event for event in lifted("movl").blocks["+0x0"].events if isinstance(event, Load) and event.address is t.var("rdi", 64)]
    words = {True: "only one", False: "more than one"}
    return Answers(words[len(after.solver.eval_upto(after.regs.rdi, 2)) == 1], words[len(real) == 1], words[load.guard is not t.TRUE])


def _division() -> Answers:
    state = alone().factory.blank_state(addr=IMAGE_BASES[0] + library(X86).symbol("divl").address)
    ways = {way.history.jumpkind for way in alone().factory.successors(state).all_successors}
    checks = [event for event in lifted("divl").blocks["+0x0"].events if isinstance(event, Check) and event.signal == signal.SIGFPE]
    words = {True: "yes", False: "no"}
    return Answers(words["Ijk_SigFPE_IntDiv" in ways], words[by_processor("divl").signal == signal.SIGFPE], words[bool(checks)])


def _later_flags() -> Answers:
    import angr
    from parties import BUILD

    from invexalign.machine import PUBLIC, STACK, run

    project = angr.Project(str(BUILD / ARM / "exceptions.so"), auto_load_libs=False, main_opts={"base_addr": IMAGE_BASES[0]})
    [first, *_] = lines("cset", ARM)
    [before] = project.factory.successors(project.factory.blank_state(addr=first.address, add_options={"ZERO_FILL_UNCONSTRAINED_REGISTERS"})).flat_successors
    state = project.factory.blank_state(addr=first.address + 8)
    # What the first block leaves behind, but its number for the operation is only known to be one of those that there are.
    state.regs.cc_op, state.regs.cc_dep1, state.regs.cc_dep2, state.regs.cc_ndep = claripy.BVS("cc_op", 64), 5, 5, 0
    state.solver.add(state.regs.cc_op == before.regs.cc_op)
    [after] = project.factory.successors(state).all_successors
    registers = dict.fromkeys(isa.AAPCS64.registers, 0) | {"x0": 5, "x1": 5, "x30": BACK}
    trace = run(lifted("cset", ARM), registers, {PUBLIC: t.HeapValue({}), STACK: t.HeapValue({})}, {PUBLIC: (), STACK: ()}, 9)
    # `cmp` and `cset` in one piece, without the branch between them.
    judge = on_arm("cset", {"x0": 5, "x1": 5}, all_but=(1,))
    return Answers(str(after.solver.eval(after.regs.x0)), str(judge["x0"]), str(trace.last.registers["x0"]))


def _low_byte() -> Answers:
    [rsp] = [register for register in archinfo.ArchAMD64().register_list if register.name == "rsp"]
    raw = among(name for name, first, size in rsp.subregisters if size == 1)
    [line] = archinfo.ArchAMD64().capstone.disasm(bytes.fromhex("4088e0"), 0)
    return Answers(raw, line.reg_name(line.operands[1].reg), among(name for name in ("spl", "sph") if _is_ours(name, "rsp")))


def _is_ours(name: str, whole: str) -> bool:
    try:
        return isa.whole(X86, name) == whole
    except (KeyError, ValueError):
        return False


def _second_byte() -> Answers:
    [rsi] = [register for register in archinfo.ArchAMD64().register_list if register.name == "rsi"]
    raw = among(name for name, first, size in rsi.subregisters if (first, size) == (1, 1))
    # The code that means dh without a REX prefix means sil with one, and there is no other.
    decoder = archinfo.ArchAMD64().capstone
    known = {line.reg_name(line.operands[1].reg) for code in ("88f0", "4088f0") for line in decoder.disasm(bytes.fromhex(code), 0)}
    return Answers(raw, among(name for name in known if name == "sih"), among(name for name in ("sih",) if _is_ours(name, "rsi")))


def _replayed(
    symbol: str, address: int, look: Callable[[After], str], start: Start, registers: Mapping[str, int], result: tuple[str, int] | None = None
) -> Answers:
    """The same input in Unicorn, on the processor, and in a replay that could ask Unicorn. The replay may be about a register with a result."""
    file = ROOT / "fixtures" / "build" / X86 / "exceptions.so"
    side = {"binary": str(file), "sha256": library(X86).sha256, "symbol": symbol, "isa": X86, "abi": "sysv", "arguments": {"P": "rdi"}}
    contract = {"inputs": {"P": 64}, "regions": [], "profile": "historical"}
    if result:
        contract["results"], side["results"] = {"Y": result[1]}, {"Y": result[0]}
    case = from_mapping({"schema": 2, "name": "one-input", "left": side, "right": side, "contract": contract}, ROOT)
    sample = Sample("one", "one", {"P": address}, registers={f"L.{name}": value for name, value in registers.items()})
    found = replay_on(("unicorn",), [file, file])(case.problem(lifted(symbol), lifted(symbol)), sample)[0]
    real = by_processor(symbol, start, watched=address < 1 << 47)
    return Answers(seen(in_unicorn(symbol, start), look), seen(real, look), SILENT if found.result == SKIPPED else found.result)


#: Eight numbers of 16 bits, each of them twice the one before.
_DOUBLES = sum(1 << 17 * lane for lane in range(8))


def _goes_on(_: After) -> str:
    return "it goes on"


#: How many numbers of 32 bits the question about memory copies, and how many seconds it may take without any help.
COPIED, PATIENCE = 8, 1200


def copy(count: int) -> Obligation:
    """Does it matter whether some numbers are copied all at once or one after the other, if they come from somewhere else?"""

    def load(heap: t.Term, at: t.Term, size: int) -> t.Term:
        return t.concat(*(t.select(heap, t.add(at, t.bv(n, 64))) for n in reversed(range(size))))

    def store(heap: t.Term, at: t.Term, value: t.Term, size: int) -> t.Term:
        for n in range(size):
            heap = t.store(heap, t.add(at, t.bv(n, 64)), t.extract(8 * n + 7, 8 * n, value))
        return heap

    before, source, target = t.var("M", "Heap"), t.var("P", 64), t.var("Q", 64)
    at_once = store(before, target, load(before, source, 4 * count), 4 * count)
    each = before
    for n in range(0, 4 * count, 4):
        each = store(each, t.add(target, t.bv(n, 64)), load(each, t.add(source, t.bv(n, 64)), 4), 4)
    apart = [Assertion(t.ule(t.bv(4 * count, 64), t.sub(*pair))) for pair in ((source, target), (target, source))]
    differ = t.ne(t.select(at_once, WITNESS), t.select(each, WITNESS))
    return Obligation("copy", "output", "public memory is equal", tuple(apart), (), Assertion(differ))


def _without_layout(count: int = COPIED) -> Answers:
    """The question as it is, with as much time as it takes, and in two parts, with as much as a question gets."""
    solver, budget, question = find_bitwuzla(), Budget(), copy(count)
    plain = solver.run_text(question.text(), Budget(PATIENCE * 1000))
    parts = [part.answer.status for part in settle(question, solver, budget)]
    words = {"unsat": "no", "sat": "yes"}
    judge = words.get(plain.status, "no answer")
    return Answers("no answer" if plain.seconds > budget.timeout_ms / 1000 else judge, judge, words[parts[-1]] if parts == ["unsat", "unsat"] else "no answer")


# ------------------------------------------------------------------- the rows

VEX, CAPSTONE, ANGR, ARCHINFO, EMULATOR, SOLVER = "VEX", "Capstone", "angr", "archinfo", "Unicorn", "Bitwuzla"
DECODED = "`undecoded.py` writes the statements, in VEX's own language. They are audited, executed and tested like those of VEX."
TWICE = "We load all of it, because the rest can lie outside the memory that a contract allows."
ACCOUNT = "A table in `instructions.py` corrects it."
BITS = ("bt", "btc", "btr", "bts")


def _both(name: str) -> Callable[[], list[str]]:
    """An instruction, and the one with a VEX prefix that does the same."""
    return lambda: names(lambda line: line.mnemonic.removeprefix("v") == name)


def _lacks_a_check(line: Any) -> bool:
    return listing.correction(X86, line).alignment > 1 and "Ijk_SigSEGV" not in {s.jumpkind for _, _, s in vex(line).exit_statements}


def _negates(line: Any) -> bool:
    return any(operation.startswith("Iop_NegF") for operation in operations_of(vex(line)))


def _says_otherwise(raw: tuple[bool, bool], real: tuple[bool, bool]) -> Callable[[], list[str]]:
    """The instructions with an operand in memory that Capstone says are loaded or stored, and what really happens."""

    def wrong(line: Any) -> bool:
        for operand in line.operands:
            if operand.type == capstone_x86.X86_OP_MEM and (bool(operand.access & 1), bool(operand.access & 2)) == raw:
                return any((loads, stores) == real for place, _, loads, stores in listing.x86_places(line) if place is not None)
        return False

    return lambda: names(wrong)


def _lacks_a_feature(line: Any) -> bool:
    return listing.features(X86, line) != _raw_features(line)


ROWS: dict[str, Row] = {
    # VEX turns machine code into simple statements. Everything that the lifter knows starts with them.
    "X01": Row(
        VEX, "It cannot decode `lea` into a register of 16 bits.",
        "leaw", "What is in ax if rdi is 0x10000?", PROCESSOR, lambda: afterwards("leaw", register("rax", 16)),
        DECODED, "VEX decodes the bytes 66 8d.", lambda: ["lea"],
    ),
    "X02": Row(
        VEX, "It cannot decode `pop` in the encoding that can also name memory, if that moves 16 bits or its target is a register after all.",
        "popq", "What is in rcx if 0x1234 is on top of the stack?", PROCESSOR, lambda: afterwards("popq", register("rcx"), Start(memory=b"\x34\x12")),
        DECODED, "VEX decodes the bytes 8f c1 and 66 8f.", lambda: ["pop"], position=1,
    ),
    "X03": Row(
        VEX, "It cannot decode `movq` between two vector registers in the encoding of a store.",
        "movq", "What is in xmm1 if xmm0 holds 5 and 7?", PROCESSOR, lambda: afterwards("movq", register("xmm1", 128), Start({"ymm0": 7 << 64 | 5})),
        DECODED, "VEX decodes the bytes 66 0f d6 c1.", lambda: ["movq"],
    ),
    "X04": Row(
        VEX, "One instruction that it cannot take can make it forget those before it. This one has a bit in its prefix that means nothing.",
        "addq", "How many instructions come before it?", "VEX, asked for one at a time", _forgotten,
        "If VEX returns nothing, the lifter asks for one instruction after the other. It cuts the code before the one that it then refuses.",
        "VEX returns what comes before such an instruction.", lambda: ["every instruction"], position=1,
    ),
    "X05": Row(
        VEX, "It does not say that a vector instruction faults if its operand in memory does not start at a multiple of 16.",
        "paddd", "What happens if rdi is 0x10004?", PROCESSOR, lambda: afterwards("paddd", _goes_on, Start({"rdi": BUFFER + 4})),
        "The lifter knows which instructions need such an address, and checks every load and store. Where VEX has a check of its own, ours has to be there "
        "too, or the instruction is refused.",
        "VEX has a check for each of them.", lambda: names(_lacks_a_check),
    ),
    "X06": Row(
        VEX, "It loads only the half of a count that matters.",
        "psllw", "What does it load?", PROCESSOR, lambda: used("psllw"),
        TWICE, "VEX loads 16 bytes for each of them.", lambda: listing._X86_READ_TWICE_AS_MUCH,
    ),
    "X07": Row(
        VEX, "It loads only the two numbers that matter.",
        "vmovddup", "What does it load?", PROCESSOR, lambda: used("vmovddup"),
        TWICE, "VEX loads 32 bytes.", lambda: ["vmovddup"],
    ),
    "X08": Row(
        VEX, "It puts a register into memory below the stack to get at one of its bits.",
        "btsl_register", "What does it load and store?", PROCESSOR, lambda: used("btsl_register", Start({"rsi": 3})),
        "The lifter changes the bit in the register, and leaves out the detour.", "VEX changes the bit in the register.", lambda: BITS,
    ),
    "X09": Row(
        VEX, "It loads and stores only the byte with the bit.",
        "btsl_memory", "What does it load and store if esi is 35?", PROCESSOR, lambda: used("btsl_memory", Start({"rsi": 35})),
        "The lifter loads and stores the whole operand.", "VEX loads and stores the whole operand.", lambda: BITS,
    ),
    "X10": Row(
        VEX, "It moves the stack pointer before it reads it, and changes a bit of another number.",
        "btsq_stack_pointer", "What is in rsp if bit 63 of 0x7ff000000ff8 is set?", PROCESSOR,
        lambda: afterwards("btsq_stack_pointer", register("rax"), Start({"rsi": 63})),
        "The lifter refuses these instructions for the stack pointer.", "VEX reads the stack pointer first.", lambda: BITS, position=1,
    ),
    "X11": Row(
        VEX, "It says that a division by zero faults, and not that a quotient can be too large.",
        "divl", "What happens if edx and eax hold 2^32 and esi is 1?", PROCESSOR, lambda: afterwards("divl", _goes_on, Start({"rdx": 1, "rsi": 1})),
        "The lifter adds the condition, on the dividend and the divisor.", "VEX has that condition.", lambda: ["div", "idiv"],
    ),
    "X12": Row(
        VEX, "In the encoding of a store it clears the upper half of the ymm register, and the processor leaves it alone.",
        "movups_registers", "What is in the upper half of ymm0 if it was 7?", PROCESSOR,
        lambda: afterwards("movups_registers", register("ymm0", 128, 128), Start({"ymm0": 7 << 128})),
        "The lifter writes only the lower 16 bytes.", "VEX writes 16 bytes.", lambda: ["movdqu", "movups"],
    ),
    "X13": Row(
        VEX, "In the encoding of a store it takes the other three numbers from xmm0, whatever the target is.",
        "movss_registers", "What is the second number in xmm2 if it was 3, and 1 in xmm0?", PROCESSOR,
        lambda: afterwards("movss_registers", register("xmm2", 32, 32), Start({"ymm0": 1 << 32, "ymm2": 3 << 32})),
        "The lifter writes only the lower 4 bytes.", "VEX writes 4 bytes.", lambda: ["movss"],
    ),
    "X14": Row(
        VEX, "Older editions of Intel's manual leave the result open if the source is zero. The present one says that the register stays as it is, except that "
        "some older processors clear its upper half after an operation on 32 bits. VEX always clears it.",
        "bsfl", "What is in rax if it was 2^32 and esi is 0?", PROCESSOR, lambda: afterwards("bsfl", register("rax"), Start({"rax": 1 << 32})),
        "The result is an open value, and a proof takes it for anything at all.", "The older processors do not matter any more.", lambda: ["bsf", "bsr"],
    ),
    "X15": Row(
        VEX, "Intel's manual also leaves the result open if 16 bits are shifted by more than 16. VEX picks one.",
        "shldw", "What is in ax after 0x1234, 0x5678 and a count of 17?", "Intel's manual", _far_shift,
        "The result is an open value, and a proof takes it for anything at all.", "The manual says what the result is.", lambda: ["shld", "shrd"],
    ),
    "X16": Row(
        VEX, "It changes the sign of the result and not of the product. That is wrong for zero, for NaNs, and when numbers are rounded up or down.",
        "vfnmadd", "What is 1 - 1 * 1?", PROCESSOR,
        lambda: afterwards("vfnmadd", register("xmm0", 32), Start(dict.fromkeys(("ymm0", "ymm1", "ymm2"), 0x3F800000))),
        "The lifter changes the sign of the product.", "VEX has an operation for each of them, or changes the sign of a factor.",
        lambda: names(lambda line: line.mnemonic.startswith("vfn")),
    ),
    "X17": Row(
        VEX, "It changes the sign of a NaN that is subtracted, and the processor does not.",
        "vfmaddsub", "What is the first number if the NaN 0x7fc00000 is subtracted from 0?", PROCESSOR,
        lambda: afterwards("vfmaddsub", register("xmm0", 32), Start({"ymm0": 0x7FC00000})),
        "The lifter changes the sign of numbers only.", "VEX has an operation for each of them.",
        lambda: names(lambda line: _negates(line) and not line.mnemonic.startswith("vfn")),
    ),
    "X18": Row(
        VEX, "It converts an integer of 64 bits by way of a wider number, and rounds twice.",
        "cvtsi2ss", "What is 2^62 + 2^38 + 1 as a number of 32 bits?", PROCESSOR,
        lambda: afterwards("cvtsi2ss", register("xmm0", 32), Start({"rsi": 2**62 + 2**38 + 1})),
        "The lifter makes one operation of the two.", "VEX converts it in one step.",
        lambda: names(lambda line: {"Iop_I64StoF64", "Iop_F64toF32"} <= operations_of(vex(line))),
    ),
    "X19": Row(
        VEX, "It does not say that an access by way of the stack pointer faults if that is not a multiple of 16.",
        "ldr_stack", "What happens if sp is 8 more than a multiple of 16?", "Arm's manual", _stack_pointer,
        "The lifter adds the condition. QEMU and Unicorn do not have it either.", "VEX has that condition.",
        lambda: names(lambda line: listing.correction(ARM, line).stack_is_base, ARM), isa=ARM,
    ),
    "X20": Row(
        VEX, "It writes an exchange with memory as a loop that starts again if another thread was faster. No other thread is part of the model.",
        "xchgl", "Can it run again before the next instruction does?", PROCESSOR, _exchange,
        "The lifter takes it for a load and a store.", "The model has several threads, or VEX has another way to say it.",
        lambda: names(lambda line: any(s.tag == "Ist_CAS" for s in vex(line).statements)),
    ),
    "X62": Row(
        VEX, "It takes a load that puts the loaded number where the address is, and moves the address on as well. It refuses most of the kind, but not all.",
        "ldrsw", "Is the number that it loads in x0 afterwards, or the new address?", "Arm's manual", _own_address,
        "The lifter refuses every load and store of this kind.", "VEX refuses them as well, or the manual says what comes out.",
        lambda: ["ldrsb", "ldrsh", "ldrsw"], isa=ARM,
    ),
    "X63": Row(
        VEX, "It reads past a prefix that has no business there, and so does Capstone. The processor takes none of these before a VEX prefix.",
        "shlxl", "What happens if a byte 0x66 comes first?", PROCESSOR, lambda: afterwards("shlxl", _goes_on),
        "The form of an instruction names the prefixes of its opcode. The lifter takes only those that an assembler has written in a tested example.",
        "VEX and Capstone refuse what the processor refuses.", lambda: ["every instruction"],
    ),
    # Capstone's account is held against VEX's statements, so an error in it can let a wrong one through.
    "X21": Row(
        CAPSTONE, "It does not count the stack as an operand.",
        "pushq", "What does it load and store?", PROCESSOR, lambda: named("pushq"),
        ACCOUNT, "Capstone lists the access.", lambda: listing._X86_STACK,
    ),
    "X22": Row(
        CAPSTONE, "It says that these only load.",
        "rolb", "What does it load and store?", PROCESSOR, lambda: named("rolb"),
        ACCOUNT, "Capstone says so for each of them.", _says_otherwise((True, False), (True, True)),
    ),
    "X23": Row(
        CAPSTONE, "It names the operand, and does not say what happens to it.",
        "testl_memory", "What does it load and store?", PROCESSOR, lambda: named("testl_memory"),
        ACCOUNT, "Capstone says so for each of them.", _says_otherwise((False, False), (True, False)),
    ),
    "X24": Row(
        CAPSTONE, "It takes the store for a load.",
        "movups_memory", "What does it load and store?", PROCESSOR, lambda: named("movups_memory"),
        "The first operand of a move from a vector register is stored to. A table in `instructions.py` has the others.",
        "Capstone says so for each of them.", _says_otherwise((True, False), (False, True)),
    ),
    "X25": Row(
        CAPSTONE, "It says that the operand is twice as large as it is.",
        "comisd", "What does it load?", PROCESSOR, lambda: named("comisd"),
        ACCOUNT, "Capstone says 8.", lambda: listing._X86_SIZE,
    ),
    "X26": Row(
        CAPSTONE, "It says that these load from an address that they only compute, or do not use at all.",
        "leaq", "What does it load if nothing is at rdi?", PROCESSOR, _nowhere,
        ACCOUNT, "Capstone says that they access nothing.", lambda: listing._X86_ADDRESS_ONLY,
    ),
    "X27": Row(
        CAPSTONE, "It does not say that the first operand is written to.",
        "vcvtpd2ps", "Which registers does it write to?", PROCESSOR, _first_operand,
        ACCOUNT, "Capstone says so.", lambda: listing._X86_CHANGES_FIRST,
    ),
    "X28": Row(
        CAPSTONE, "It leaves out the register that is compared, which gets the old value if they differ.",
        "cmpxchgb", "Which registers does it write to?", PROCESSOR, _compared_register,
        "`instructions.py` adds it.", "Capstone says so.", lambda: ["cmpxchg"],
    ),
    "X29": Row(
        CAPSTONE, "It says that these write to a register that they only read.",
        "testl_constant", "Which registers does it write to?", PROCESSOR, _constant,
        ACCOUNT, "Capstone does not say so for any of them.", lambda: (f"{name} ({register})" for name, register in listing._X86_KEPT),
    ),
    "X30": Row(
        CAPSTONE, "It takes the comparison of vectors for one that sets flags.",
        "cmpltps", "Which flags does it change?", PROCESSOR, _vector_comparison,
        "`instructions.py` leaves them out.", "Capstone says none.",
        lambda: names(lambda line: re.fullmatch(r"cmp\w+[ps][sd]", line.mnemonic)),
    ),
    "X31": Row(
        CAPSTONE, "It does not say that the carry flag is read.",
        "cmc", "Which flags does it turn around?", PROCESSOR, _turned_around,
        "`instructions.py` adds it.", "Capstone says so.", lambda: ["cmc"],
    ),
    "X32": Row(
        CAPSTONE, "It says that the sign flag is set, and Intel's manual leaves it open.",
        "imull", "Is the sign flag defined?", "Intel's manual", _multiplied,
        "`instructions.py` has the flags of the manual.", "Capstone says that it is undefined.", lambda: ["imul"],
    ),
    "X33": Row(
        CAPSTONE, "It mentions no flags if one operand is in memory.",
        "testl_memory", "Which flags does it set, not counting AF, which the manual leaves open?", PROCESSOR, _tested,
        "`instructions.py` has the flags of the manual.", "Capstone says so.", lambda: ["test"],
    ),
    "X34": Row(
        CAPSTONE, "It does not mention the carry flag.",
        "lzcntl", "Does it set the carry flag?", PROCESSOR, _counted,
        "`instructions.py` adds it.", "Capstone says so.", lambda: ["lzcnt"],
    ),
    "X35": Row(
        CAPSTONE, "The flags depend on the count, and a count of zero leaves them alone. Capstone does not say so.",
        "shll", "Is the zero flag certain to be set if the count is in cl?", PROCESSOR, _shifted,
        "`instructions.py` works the flags out from the count, as the manual does.", "Capstone tells flags that may be set from those that are.",
        lambda: names(lambda line: line.mnemonic in listing._X86_SHIFTS),
    ),
    "X36": Row(
        CAPSTONE, "It does not say that an older processor lacks the instruction.",
        "popcntl", "Can every x86-64 processor run it?", "Unicorn, as a Core 2 Duo", _older_processor,
        "`instructions.py` adds the feature. The evidence names it, and a processor without it is not asked.", "Capstone names the feature for each of them.",
        lambda: names(_lacks_a_feature),
    ),
    "X37": Row(
        CAPSTONE, "It does not say that some instructions use memory at all.",
        "xlatb", "What does it load?", PROCESSOR, _translated,
        "`tracing.py` has a list of them, and gives no account of a run with one. The lifter does not accept any.", "Capstone lists the access.",
        lambda: tracing._SILENT,
    ),
    "X38": Row(
        CAPSTONE, "It takes the first operand of a comparison for the result.",
        "cmp", "Which registers does it write to?", UNICORN, lambda: _on_arm("cmp", {"x0": 5, "x1": 7}),
        ACCOUNT, "Capstone says none.", lambda: listing._ARM_COMPARES, isa=ARM,
    ),
    "X39": Row(
        CAPSTONE, "It leaves out the result, for some forms.",
        "adds", "Which registers does it write to?", UNICORN, lambda: _on_arm("adds", {"x0": 5, "x1": 7}),
        ACCOUNT, "Capstone names it for each of them.",
        lambda: names(lambda line: line.mnemonic in listing._ARM_LEFT_OUT and line.operands[0].reg not in line.regs_access()[1], ARM), isa=ARM,
    ),
    "X40": Row(
        CAPSTONE, "It calls every store both a load and a store, says nothing about a load from a fixed address, and never says how much.",
        "str", "What does it load and store?", UNICORN, _stored,
        "`instructions.py` works it out from the name and the registers.", "Capstone says so.",
        lambda: names(lambda line: any(listing._arm_memory(line)), ARM), isa=ARM,
    ),
    # angr executes VEX's statements.
    "X41": Row(
        ANGR, "It has no meaning for these operations on integers.",
        "pavgb", "What is the average of 1 and 2?", PROCESSOR, lambda: afterwards("pavgb", register("xmm0", 8), Start({"ymm0": 1, "ymm1": 2})),
        "`operations.py` has one.", "angr knows them.", lambda: (name for name in ours() if not on_floats(name) and name not in irop.operations),
    ),
    "X42": Row(
        ANGR, "It has no meaning for a function that VEX calls.",
        "psadbw", "What is the distance of 1 and 3?", PROCESSOR, lambda: afterwards("psadbw", register("xmm0"), Start({"ymm0": 1, "ymm1": 3})),
        "`operations.py` has one.", "angr knows it.", lambda: operations.HELPERS,
    ),
    "X43": Row(
        ANGR, "It always rounds to the nearest number. VEX does not say that arithmetic uses the direction in the processor's control register.",
        "addss", "What is 1 + 2^-149 if results are rounded up?", PROCESSOR,
        lambda: afterwards("addss", register("xmm0", 32), Start({"ymm0": 0x3F800000, "ymm1": 1}, mode=2)),
        "`floats.py` and `operations.py` have a meaning for every operation on floating-point numbers. That includes those that angr gets right, because its "
        "answers are terms about floats, and the proofs only know bits.",
        "angr gets X43 to X46 right, and its answers have the bits of every NaN.", lambda: (name for name in ours() if on_floats(name)),
    ),
    "X44": Row(
        ANGR, "It turns the sign of a NaN around in a subtraction.",
        "subss", "What is 1 minus the NaN 0x7fc00001?", PROCESSOR,
        lambda: afterwards("subss", register("xmm0", 32), Start({"ymm0": 0x3F800000, "ymm1": 0x7FC00001})),
        "As for X43.", "X43 can.", lambda: (name for name in ours() if name.startswith("Iop_Sub")),
    ),
    "X45": Row(
        ANGR, "A number that is too large for an integer becomes 0.",
        "cvttsd2si", "What is 2^32 as an integer of 32 bits?", PROCESSOR,
        lambda: afterwards("cvttsd2si", register("rax", 32), Start({"ymm0": 0x41F0000000000000})),
        "As for X43.", "X43 can.", lambda: (name for name in ours() if re.search(r"F\d+toI", name)),
    ),
    "X46": Row(
        ANGR, "It has no meaning for these operations on floating-point numbers.",
        "sqrtps", "What is the square root of 4?", PROCESSOR, lambda: afterwards("sqrtps", register("xmm0", 32), Start({"ymm1": 0x40800000})),
        "As for X43.", "X43 can.", lambda: (name for name in ours() if on_floats(name) and name not in irop.operations),
    ),
    "X47": Row(
        ANGR, "It picks one value for an address that is not a number.",
        "movl", "How many addresses can rdi hold after it, if nothing was known about it?", PROCESSOR, _any_address,
        "The memory in `semantics.py` keeps the address as it is, and writes down every load and store in order.",
        "angr has a memory that never picks. The contract, section 5.3, leaves this part to the project.", lambda: ["every load and store"],
    ),
    "X48": Row(
        ANGR, "It leaves out the way that a division by zero takes, and every other way that its solver takes for impossible.",
        "divl", "Can it fault?", PROCESSOR, _division,
        "The engine in `semantics.py` writes down every way out with its condition, and lets the proof decide.",
        "angr can return all of them with their conditions. The contract, section 5.3, leaves this part to the project.", lambda: ["every way out of a block"],
    ),
    "X49": Row(
        ANGR, "It assumes that nothing special has set the flags, if it only knows that it was one of several operations.",
        "cset", "Is 5 equal to 5, if an earlier block has compared them?", UNICORN, _later_flags,
        "The engine in `semantics.py` asks angr about each operation that may have set them, and an unknown one is refused.",
        "angr does so itself.", lambda: (name for name, position in _flag_helpers()), isa=ARM, position=2,
    ),
    # archinfo has the names, places and sizes of registers.
    "X50": Row(
        ARCHINFO, "It lacks some names.",
        "%rsp", "What are its lowest 8 bits called?", CAPSTONE, _low_byte,
        "`tools/registers.py` adds them.", "archinfo has them. The tool then stops with an error.",
        lambda: (part for parts in _registers().MISSING[X86].values() for part in parts),
    ),
    "X51": Row(
        ARCHINFO, "It has names that no processor has.",
        "%rsi", "What is its second byte called?", CAPSTONE, _second_byte,
        "`tools/registers.py` leaves them out. It also calls the stack pointer of AArch64 sp, and not xsp.",
        "archinfo does not have them any more. The tool then stops with an error.", lambda: (*_registers().INVENTED[X86], *_registers().RENAMED[ARM]),
    ),
    # Unicorn runs both functions of a difference. It never decides a proof.
    "X52": Row(
        EMULATOR, "It does not know AVX, and takes some instructions for older ones that do something else.",
        "vmovd", "What is in the upper half of ymm0 if it was 7?", PROCESSOR,
        lambda: _replayed("vmovd", BUFFER, register("ymm0", 128, 128), Start({"ymm0": 7 << 128}), {"ymm0": 7 << 128}),
        "A replay decodes every block that ran, and Unicorn has no say if one has such an instruction. The processor has one, with `--native`.",
        "Unicorn is built from a newer QEMU.", lambda: ["every instruction with a VEX prefix"],
    ),
    "X53": Row(
        EMULATOR, "It does not care whether an address is aligned.",
        "paddd", "What happens if rdi is 0x10004?", PROCESSOR, lambda: _replayed("paddd", BUFFER + 4, _goes_on, Start({"rdi": BUFFER + 4}), {}),
        "Only the processor can confirm such a fault.", "Unicorn checks it.", lambda: ["every run that ends in such a fault"],
    ),
    "X54": Row(
        EMULATOR, "It does not pick the same NaN as a processor if there are two.",
        "addss", "What is the sum of the NaNs 0x7fc00001 and 0x7fc00002?", PROCESSOR,
        lambda: _replayed(
            "addss", BUFFER, register("xmm0", 32), Start({"ymm0": 0x7FC00001, "ymm1": 0x7FC00002}), {"ymm0": 0x7FC00001, "ymm1": 0x7FC00002}
        ),
        "Unicorn has no say about a run that combines two NaNs.", "Unicorn follows Intel's rule.", lambda: ["every run that combines two NaNs"],
    ),
    "X55": Row(
        EMULATOR, "It drops the upper bits of an address without a word.",
        "movl", "What does it load if rdi is 2^52 + 0x10000, and 5 is at 0x10000?", PROCESSOR,
        lambda: _replayed("movl", 2**52 + BUFFER, register("rax"), Start({"rdi": 2**52 + BUFFER}, b"\5"), {}),
        "Unicorn has no say about a run that uses such an address.", "Unicorn reports it.", lambda: ["every run with an address from 2^52 on"],
    ),
    "X57": Row(
        EMULATOR, "It gives the opposite of the carry flag.",
        "blsil", "Is the carry flag set if esi is 5?", PROCESSOR, lambda: _replayed("blsil", BUFFER, register("rax", 8), Start({"rsi": 5}), {"rsi": 5}),
        "Unicorn has no say about a run that has such an instruction. `engines.MISTAKES` lists them, and a test holds the list against the processor.",
        "Unicorn is built from a newer QEMU.", lambda: names(lambda line: line.mnemonic == "blsi"),
    ),
    "X58": Row(
        EMULATOR, "It looks at the upper half of an operand of 32 bits.",
        "bextrl", "Which four bits from bit 30 on does it take out of rdi = 2^32 + 2^30?", PROCESSOR,
        lambda: _replayed("bextrl", 2**32 + 2**30, register("rax"), Start({"rdi": 2**32 + 2**30, "rsi": 0x41E}), {"rsi": 0x41E}),
        "As for X57.", "Unicorn is built from a newer QEMU.", lambda: names(lambda line: line.mnemonic == "bextr" and line.operands[0].size == 4),
    ),
    "X59": Row(
        EMULATOR, "It takes the wrong numbers if both operands are one register.",
        "phaddw", "What is in xmm0 if its eight numbers were 1, 2, 4, 8, 16, 32, 64 and 128?", PROCESSOR,
        lambda: _replayed("phaddw", BUFFER, register("ymm0", 128), Start({"ymm0": _DOUBLES}), {"ymm0": _DOUBLES}),
        "As for X57.", "Unicorn is built from a newer QEMU.",
        lambda: names(lambda line: line.mnemonic.startswith(("phadd", "phsub")) and len({operand.reg for operand in line.operands if operand.type == 1}) == 1),
    ),
    "X60": Row(
        EMULATOR, "It changes the upper half of the register, and leaves another number there each time.",
        "pshufb", "Is the upper half of ymm0 still 7?", PROCESSOR,
        lambda: _replayed("pshufb", BUFFER, still(7, "ymm0", 128, 128), Start({"ymm0": 7 << 128}), {"ymm0": 7 << 128}, ("ymm0", 256)),
        "Unicorn has no say about a run that has such an instruction if a result is wider than 128 bits.",
        "Unicorn is built from a newer QEMU.", lambda: names(lambda line: line.mnemonic == "pshufb"),
    ),
    "X61": Row(
        EMULATOR, "It makes up a value where the manual leaves one to the processor.",
        "bsfl", "What is in rax if it was 2^32 and esi is 0?", PROCESSOR,
        lambda: _replayed("bsfl", BUFFER, register("rax"), Start({"rax": 1 << 32}), {"rax": 1 << 32, "rsi": 0}, ("rax", 64)),
        "The lifted code has to make one up as well, and it takes the same. So a run keeps track of what comes of such a value, and nobody has a say about a "
        "result that does. The processor has none either, because the manual allows another one to give another value.",
        "the manual says what comes out.", lambda: ["every estimate and every undefined result, as in X14 and X15"],
    ),
    # Bitwuzla decides every question of a proof.
    "X56": Row(
        SOLVER, "Many loads and stores at addresses that may overlap take longer than the 60 seconds that a question gets.",
        f"copy {4 * COPIED} bytes at once, or 4 bytes {COPIED} times", "Does it matter?", "Bitwuzla, with more time", _without_layout,
        "`aliasing.py` asks in two parts: whether some addresses always lie at the distances that they have in the solver's own examples, and then the same "
        "question with that knowledge. If the first part does not hold, the question is asked as it is.",
        "Bitwuzla answers the question as it is in time.", lambda: ["every question that compares memory"],
    ),
}  # fmt: skip


def _flag_helpers() -> Iterator[tuple[str, int]]:
    from invexalign.semantics import _HELPERS

    return ((name, position) for name, position in _HELPERS.items() if position is not None)


def _registers() -> Any:
    sys.path[:0] = [str(ROOT / "tools")]
    import registers

    return registers


# ---------------------------------------------------- everything that differs


def reasons(line: Any) -> set[str]:
    """The rows because of which angr alone may get the result of an instruction wrong."""
    code, name = vex(line), line.mnemonic
    if code.jumpkind == "Ijk_NoDecode":
        return {{"lea": "X01", "pop": "X02", "movq": "X03"}[name]}
    differs, used = listing.correction(X86, line), operations_of(code)
    helpers = {e.cee.name for statement in code.statements for e in statement.expressions if e.tag == "Iex_CCall"}
    unknown = {operation for operation in used if not FROM_ANGR.fullmatch(operation)}
    found = {
        "X12": differs.changes == 16,
        "X13": differs.changes == 4,
        "X14": differs.open == listing.EMPTY_SOURCE,
        "X15": differs.open in (listing.LONG_SHIFT, listing.ALWAYS),
        "X16": _negates(line) and name.startswith("vfn"),
        "X17": _negates(line) and not name.startswith("vfn"),
        "X18": {"Iop_I64StoF64", "Iop_F64toF32"} <= used,
        "X41": any(not on_floats(operation) for operation in unknown),
        "X42": bool(helpers & operations.HELPERS.keys()),
        "X43": any(map(on_floats, unknown)),
    }
    return {row for row, applies in found.items() if applies}


def everything(part: int = 0, parts: int = 1, states: int = 3) -> tuple[int, dict[str, list[str]]]:
    """Run the accepted examples for x86-64 in angr alone and on the processor. Gives their number, and the reasons of each that differs."""
    sys.path[:0] = [str(ROOT / "tests")]
    import random

    import angr
    import samples
    from test_instructions import BUILD, DEPTH, Bench

    bench = Bench(X86)
    project = angr.Project(str(BUILD / X86 / "samples.so"), auto_load_libs=False, main_opts={"base_addr": IMAGE_BASES[0]})
    some = [sample for sample in samples.SAMPLES[X86] if not sample.refused][part::parts]
    found = {}
    for sample in some:
        function = bench.lift(sample.name)
        starts, _ = bench.returning(function, sample, random.Random(sample.name), states)
        for start, real in zip(starts, bench.executed(function, starts), strict=True):
            end = in_angr(project, function.address, start.registers, start.memory, start.back, start.flags & EVERY_FLAG, start.mode)
            # Of the stack, only what lies below the return address is the function's own.
            if (
                isinstance(end, str)
                or any(value_in(end, name) != real.registers[name] for name in bench.names)
                or any(
                    end.solver.eval(end.memory.load(at, size), cast_to=bytes) != data[:size]
                    for at, data in real.memory.items()
                    for size in [DEPTH if at < start.registers["rsp"] <= at + len(data) else len(data)]
                )
            ):
                lines_of = project.arch.capstone.disasm(function.code, function.address)
                found[sample.name] = sorted(set().union(*(reasons(line) for line in lines_of if line.mnemonic != "ret")))
                break
    return len(some), found


# ------------------------------------------------------------------- the page

INTRODUCTIONS = {
    VEX: "VEX turns machine code into simple statements, and everything that the lifter knows starts with them.",
    CAPSTONE: "Capstone says which registers, flags and bytes of memory an instruction uses. VEX's statements have to agree with that, or the instruction is "
    "refused. So a mistake in Capstone's account would stop a good instruction, or let bad statements through.",
    ANGR: "angr executes VEX's statements, with symbols in place of numbers.",
    ARCHINFO: "archinfo has the name, place and size of every register.",
    EMULATOR: "Unicorn runs both functions again when the lifted code has found a difference. It has no part in a proof.",
    SOLVER: "Bitwuzla answers every question of a proof.",
}
HEAD = """# Where we do not follow a library

This project leaves the reading of machine code to libraries ([what comes from them](reuse.md)). Sometimes a
library is wrong, or has nothing to say, or says it in a way that a proof cannot use. This page lists all {count}
such places. For each there is a smallest example and a question about it, and three parties answer: the
library with nothing of ours, somebody who can judge it, and our code. The library's answer is always another
one than the judge's. Ours is the judge's, or we refuse to answer.

`tools/exceptions.py` has the table, asks everybody and writes this page. The examples are in
`fixtures/src/exceptions.c`. `make exceptions` asks again. `tests/test_exceptions.py` does so too, and fails as
soon as a library gives the right answer, so that what we do instead can go. In the code, the number of a row
stands in a comment at each place that it is about.

{versions}
"""
ACCOUNT_OF_ALL = """## Is that all?

angr alone has run each of the {examples:,} examples for x86-64 that the lifter accepts, from {states} states, next to the
processor. {agree:,} come out the same, and {differ} do not. Every one of those has an instruction that a row above is about:

| Rows | Examples that differ |
| --- | ---: |
{table}

The other rows are about faults, about memory, about flags and about code that the lifter refuses, so they do not show in the
results of these examples. With our corrections, all {examples:,} agree with the processor (`tests/test_instructions.py`), and
so does every load and store (`tests/test_tracing.py`).
"""


def marks(file: pathlib.Path) -> set[str]:
    """The numbers of the rows that a file names, one by one or as in ``X01 to X03``."""
    found = re.findall(r"\bX(\d\d)(?: to X(\d\d))?\b", file.read_text())
    return {f"X{number:02}" for first, last in found for number in range(int(first), int(last or first) + 1)}


def places(name: str) -> list[str]:
    """The files with the number of a row."""
    files = [*sorted((ROOT / "src" / "invexalign").glob("*.py")), ROOT / "tools" / "registers.py"]
    return [file.name if file.parent.name == "invexalign" else f"tools/{file.name}" for file in files if name in marks(file)]


def shown(name: str) -> str:
    """The instruction of a row in AT&T notation."""
    row = ROWS[name]
    if row.example not in {symbol.name for symbol in library(row.isa).symbols}:
        return row.example
    line = lines(row.example, row.isa)[row.position]
    if row.isa == X86:
        [line] = decode(bytes(line.bytes), line.address)
        return line.text
    return f"{line.mnemonic} {line.op_str}".strip()


def versions() -> dict[str, str]:
    packages = {VEX: "pyvex", CAPSTONE: "capstone", ANGR: "angr", ARCHINFO: "archinfo", EMULATOR: "unicorn"}
    return {name: importlib.metadata.version(package) for name, package in packages.items()} | {SOLVER: find_bitwuzla().version}


def processor() -> str:
    found = re.search(r"^model name\s*: (.*)$", pathlib.Path("/proc/cpuinfo").read_text(), re.M)
    return re.sub(r"\((R|TM)\)", "", found[1]).strip() if found else "unknown"


def asked(name: str) -> dict[str, Any]:
    """What the record keeps of a row."""
    found, row = ROWS[name].ask(), ROWS[name]
    if found.problem:
        raise SystemExit(f"{name}: {found.problem}")
    return {
        "example": shown(name),
        "library": found.library,
        "judge": found.judge,
        "ours": found.ours,
        "for": sorted({entry.removeprefix("Iop_") for entry in row.scope()}),
        "in": places(name),
    }


#: As many names as the page lists. The record has all of them.
ENOUGH = 8


def _names(found: list[str]) -> str:
    listed = ", ".join(f"`{name}`" if " " not in name.removeprefix("repz ").partition(" (")[0] else name for name in found[:ENOUGH])
    return f"{listed} and {len(found) - ENOUGH} more" if len(found) > ENOUGH else listed


def page(record: Mapping[str, Any]) -> str:
    known = ", ".join(f"{name} {version}" for name, version in record["versions"].items())
    about = (
        f'The versions are {known}. "The processor" is the one that this page was written on, {record["processor"]}. '
        "Its debug registers show what an instruction loads and stores."
    )
    parts = [HEAD.format(count=len(ROWS), versions=textwrap.fill(about, 110))]
    for party, introduction in INTRODUCTIONS.items():
        rows = {name: row for name, row in ROWS.items() if row.library == party}
        parts.append(f"## {party}\n\n{introduction}\n")
        table = [f"| | Example | Question | {party} | The judge | We |", "| --- | --- | --- | --- | --- | --- |"]
        details = []
        for name, row in rows.items():
            found = record["rows"][name]
            example = f"`{found['example']}`" if row.example in {s.name for s in library(row.isa).symbols} or row.example.startswith("%") else found["example"]
            ours = "the same" if found["ours"] == found["judge"] else found["ours"].partition(":")[0]
            table.append(f"| {name} | {example} | {row.question} | {found['library']} | {found['judge']} ({row.judge}) | {ours} |")
            details.append(
                f"* **{name}.** {row.fault} {row.instead}\n"
                f"  * For {_names(found['for'])}, in {', '.join(f'`{file}`' for file in found['in'])}.\n"
                f"  * It can go when {row.until[0].lower() if row.until.startswith('The ') else row.until[0]}{row.until[1:]}"
            )
        parts.append("\n".join(table) + "\n")
        parts.append("\n".join(details) + "\n")
    account = record["account"]
    table = "\n".join(f"| {rows} | {count} |" for rows, count in account["reasons"].items())
    numbers = {name: account[name] for name in ("examples", "states", "differ")}
    parts.append(ACCOUNT_OF_ALL.format(**numbers, agree=account["examples"] - account["differ"], table=table))
    return "\n".join(parts)


def account() -> dict[str, Any]:
    """Go through all examples, in three processes."""
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(3) as pool:
        found = list(pool.map(everything, range(3), [3] * 3))
    differ = {name: rows for _, some in found for name, rows in some.items()}
    if unexplained := sorted(name for name, rows in differ.items() if not rows):
        raise SystemExit(f"exceptions: no row explains {', '.join(unexplained)}")
    counts = collections.Counter(", ".join(rows) for rows in differ.values())
    ordered = dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))
    return {"examples": sum(number for number, _ in found), "states": 3, "differ": len(differ), "reasons": ordered}


def recorded() -> dict[str, Any]:
    return json.loads(RECORD.read_text()) if RECORD.exists() else {"account": None, "rows": {}}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("rows", nargs="*", metavar="ROW", help="without any, all but X56, which takes five minutes")
    parser.add_argument("--account", action="store_true", help="also run every example in angr alone, which takes a minute")
    parser.add_argument("--write", action="store_true", help="write down what comes out")
    options = parser.parse_args()
    if unknown := set(options.rows) - ROWS.keys():
        parser.error(f"there is no row {', '.join(sorted(unknown))}")
    saved = recorded()
    rows, wrong = {}, 0
    for name in options.rows or [name for name in ROWS if name != "X56"]:
        found = rows[name] = asked(name)
        same = saved["rows"].get(name) == found
        wrong += not same
        answers = " | ".join(found[party] for party in ("library", "judge", "ours"))
        print(f"{name}  {found['example']:36} {answers}{'' if same else '  NOT WHAT THE RECORD SAYS'}", flush=True)
    counted = account() if options.account else saved["account"]
    if options.account:
        same = counted == saved["account"]
        wrong += not same
        print(f"{counted['differ']} of {counted['examples']} examples differ{'' if same else '  NOT WHAT THE RECORD SAYS'}")
    if options.write:
        saved = recorded()  # again, since another run may have written its rows by now
        rows = saved["rows"] | rows
        now = {
            "versions": versions(),
            "processor": processor(),
            "account": counted if options.account else saved["account"],
            "rows": {name: rows[name] for name in ROWS if name in rows},
        }
        RECORD.write_text(json.dumps(now, indent=1) + "\n")
        if now["rows"].keys() == ROWS.keys() and now["account"]:
            PAGE.write_text(page(now))
            print(f"exceptions: wrote {PAGE.name}")
        else:
            print("exceptions: the page has to wait for the rest")
        return 0
    if PAGE.read_text() != page(saved):
        print(f"exceptions: {PAGE.name} is not what the record says")
        wrong += 1
    return int(bool(wrong))


if __name__ == "__main__":
    sys.exit(main())
