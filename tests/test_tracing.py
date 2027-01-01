"""The list of all loads and stores of a run on the processor (R8 of the review).

First it is held against two other accounts: lists that were worked out by hand, and the lifted code of every example.
Then somebody makes a mistake in it, and the processor has to notice.
"""

import collections
import os
import pathlib
import random
import struct
import subprocess

import capstone
import oracle
import pytest
import samples
import test_instructions

from invexalign import native, tracing
from invexalign.machine import FAULTED, RETURNED
from invexalign.native import EXECUTE, PAGE, READ, WRITE, Area, Contradiction
from invexalign.tracing import SAID_AND_SEEN, TWICE_WATCHED, Untraceable, follow

X86 = "x86_64"
pytestmark = pytest.mark.skipif(oracle.runner(X86) != [], reason="this needs an x86-64 processor")

#: Two places in memory, the top of the stack, and the address after the code.
P, Q, TOP, STOP = 0x10000, 0x20000, 0x7FF000001000, 0x20000000
LOAD, STORE = False, True


def watched(code, seconds=20, **registers):
    """Run a few instructions. They end where the caller waits, so they need no ``ret``."""
    code = bytes.fromhex(code)
    home = struct.pack("<Q", STOP)
    areas = [
        Area(STOP - PAGE, bytes(PAGE - len(code)) + code, READ | EXECUTE),
        Area(P, home.ljust(PAGE, b"\0"), READ | WRITE),
        Area(Q, home.ljust(PAGE, b"\0"), READ | WRITE),
        Area(TOP - PAGE, (bytes(PAGE) + home).ljust(2 * PAGE, b"\0"), READ | WRITE),
    ]
    start = {**dict.fromkeys(samples.GENERAL, 0), "rdi": P, "rsi": Q, "rsp": TOP, "rbp": TOP + 64, **registers}
    return follow(X86, areas, start, STOP - len(code), STOP, seconds=seconds)


def listed(code, **registers):
    end, steps = watched(code, **registers)
    assert not end.signal
    return [access for step in steps for access in step.accesses]


# ---------------------------------------------------------- lists made by hand

KNOWN = {
    "pushq (%rdi)": ("ff37", [(LOAD, P, 8), (STORE, TOP - 8, 8)]),
    "popq 8(%rsp)": ("8f442408", [(LOAD, TOP, 8), (STORE, TOP + 16, 8)]),
    "popq (%rsp)": ("8f0424", [(LOAD, TOP, 8), (STORE, TOP + 8, 8)]),
    "pushw %ax": ("6650", [(STORE, TOP - 2, 2)]),
    "popw 8(%rsp)": ("668f442408", [(LOAD, TOP, 2), (STORE, TOP + 10, 2)]),
    "callq *(%rdi)": ("ff17", [(LOAD, P, 8), (STORE, TOP - 8, 8)]),
    "retq": ("c3", [(LOAD, TOP, 8)]),
    "rep retq": ("f3c3", [(LOAD, TOP, 8)]),
    "leave": ("c9", [(LOAD, TOP + 64, 8)]),
    "pushfq": ("9c", [(STORE, TOP - 8, 8)]),
    "popfq": ("9d", [(LOAD, TOP, 8)]),
    "movl -32(%rip), %eax": ("8b05e0ffffff", [(LOAD, STOP - 32, 4)]),
    "movl (%edi,%esi,2), %eax": ("678b0477", [(LOAD, P, 4)]),
    "movq %fs:(%rdi), %rax": ("64488b07", [(LOAD, P, 8)]),
    "xchgq %rax, (%rdi)": ("488707", [(LOAD, P, 8), (STORE, P, 8)]),
    "addl %eax, (%rdi)": ("0107", [(LOAD, P, 4), (STORE, P, 4)]),
    "cmpl %eax, (%rdi)": ("3907", [(LOAD, P, 4)]),
    "testb $1, (%rdi)": ("f60701", [(LOAD, P, 1)]),
    "sete (%rdi)": ("0f9407", [(STORE, P, 1)]),
    "movsb": ("a4", [(LOAD, Q, 1), (STORE, P, 1)]),
    "stosl": ("ab", [(STORE, P, 4)]),
    "cmpxchgl %esi, (%rdi), and the two are equal": ("0fb137", [(LOAD, P, 4), (STORE, P, 4)]),
    "cmpxchgl %esi, (%rdi), and they are not": ("0fb137", [(LOAD, P, 4), (STORE, P, 4)]),
    "btl $9, (%rdi)": ("0fba2709", [(LOAD, P, 4)]),
    "btl %esi, (%rdi), for a bit further on": ("0fa337", [(LOAD, P + 124, 4)]),
    "btsw %si, 64(%rdi), for a bit before": ("660fab7740", [(LOAD, P + 62, 2), (STORE, P + 62, 2)]),
    "btcq %rsi, 64(%rdi), for a bit before": ("480fbb7740", [(LOAD, P + 56, 8), (STORE, P + 56, 8)]),
    "movl (%rdi,%riz), %eax, which has no index": ("8b0427", [(LOAD, P, 4)]),
    "btsl %esi, 64(%rdi,%riz), which has no index": ("0fab742740", [(LOAD, P + 188, 4), (STORE, P + 188, 4)]),
    "movups (%rdi), %xmm0": ("0f1007", [(LOAD, P, 16)]),
    "movsd (%rdi), %xmm0": ("f20f1007", [(LOAD, P, 8)]),
    "movhps (%rdi), %xmm0": ("0f1607", [(LOAD, P, 8)]),
    "movhps %xmm0, (%rdi)": ("0f1707", [(STORE, P, 8)]),
    "psrlw (%rdi), %xmm0": ("660fd107", [(LOAD, P, 16)]),
    "stmxcsr (%rdi)": ("0fae1f", [(STORE, P, 4)]),
    "leaq (%rdi), %rax": ("488d07", []),
    "nopl (%rdi)": ("0f1f07", []),
}
REGISTERS = {
    "movl (%edi,%esi,2), %eax": {"rdi": 0xAFFFFFFF0, "rsi": (P + 16) // 2},  # it only fits because the instruction counts with 32 bits
    "cmpxchgl %esi, (%rdi), and the two are equal": {"rax": STOP},
    "btl %esi, (%rdi), for a bit further on": {"rsi": 1000},
    "btsw %si, 64(%rdi), for a bit before": {"rsi": 0xFFFF},
    "btsl %esi, 64(%rdi,%riz), which has no index": {"rsi": 1000},
    "btcq %rsi, 64(%rdi), for a bit before": {"rsi": (1 << 64) - 1},
}
#: Unicorn does not run these. Here the processor is the only witness.
WIDE = {
    "vmovups (%rdi), %ymm0": ("c5fc1007", [(LOAD, P, 32)]),
    "vmovups %ymm0, (%rdi)": ("c5fc1107", [(STORE, P, 32)]),
    "vpsrlw (%rdi), %ymm0, %ymm0": ("c5fdd107", [(LOAD, P, 16)]),
    "vinserti128 $1, (%rdi), %ymm0, %ymm0": ("c4e37d380701", [(LOAD, P, 16)]),
    "vbroadcastss (%rdi), %ymm0": ("c4e27d1807", [(LOAD, P, 4)]),
}


@pytest.mark.parametrize("text", [*KNOWN, *WIDE])
def test_what_an_instruction_loads_and_stores(text):
    if text in WIDE and "avx2" not in pathlib.Path("/proc/cpuinfo").read_text().split():
        pytest.skip("this processor has no AVX2")
    code, wanted = (KNOWN | WIDE)[text]
    assert listed(code, **REGISTERS.get(text, {})) == wanted


def test_a_run_is_listed_in_the_order_of_its_instructions():
    # pushq (%rdi); movl (%rsi), %eax; movl %eax, 4(%rdi); popq 8(%rsi); leaq -8(%rsp), %rsp; retq
    end, steps = watched("ff37 8b06 894704 8f4608 488d6424f8 c3")
    assert not end.signal
    assert [step.size for step in steps] == [2, 2, 3, 3, 5, 1]
    assert [step.address for step in steps] == [STOP - 16 + n for n in (0, 2, 4, 7, 10, 15)]
    assert [step.accesses for step in steps] == [
        ((LOAD, P, 8), (STORE, TOP - 8, 8)),
        ((LOAD, Q, 4),),
        ((STORE, P + 4, 4),),
        ((LOAD, TOP - 8, 8), (STORE, Q + 8, 8)),
        (),
        ((LOAD, TOP - 8, 8),),
    ]


#: movl (%rdi), %eax; then movaps 1(%rdi), %xmm0 or divl 8(%rdi); then movl (%rsi), %eax. The divisor is zero.
FAULTS = {"a misaligned address": ("8b07 0f284701 8b06", 11, ()), "a division by zero": ("8b07 f77708 8b06", 8, ((LOAD, P + 8, 4),))}


@pytest.mark.parametrize("fault", FAULTS)
def test_a_run_that_faults_has_a_list_up_to_there(fault):
    """The processor says nothing about the instruction that it did not complete. The divisor has been loaded, though."""
    code, number, last = FAULTS[fault]
    end, steps = watched(code)
    assert (end.signal, end.at) == (number, steps[-1].address)
    assert [(step.accesses, step.confirmed) for step in steps] == [(((LOAD, P, 4),), True), (last, False)]


def test_a_run_can_stop_before_some_instructions():
    # start: movl (%rdi), %eax; jz last; popq %rcx; retq; last: popq %rdx; retq
    code = bytes.fromhex("8b07 7402 59c3 5ac3")
    areas = [Area(STOP, code, READ | EXECUTE), Area(P, bytes(PAGE)), Area(TOP, bytes(PAGE))]
    start = {**dict.fromkeys(samples.GENERAL, 0), "rdi": P, "rsp": TOP}
    for flags, pop in ((0, 4), (0x40, 6)):
        end, steps = follow(X86, areas, start, STOP, 0, before=(STOP + 5, STOP + 7), flags=flags)
        assert (end.signal, end.registers["rsp"], end.flags & 0x40) == (0, TOP + 8, flags)
        assert [(step.address - STOP, step.accesses) for step in steps] == [(0, ((LOAD, P, 4),)), (2, ()), (pop, ((LOAD, TOP, 8),))]
    end, steps = follow(X86, areas, start, STOP + 5, 0, before=(STOP + 5,))
    assert not end.signal and not steps


# ------------------------------------------------------ the lifted code agrees

EXAMPLES = [sample for sample in samples.SAMPLES[X86] if not sample.refused]
GROUPS = 24


@pytest.fixture(scope="module")
def bench():
    return test_instructions.Bench(X86)


def compared(bench, function, state, trace):
    """Follow a function on the processor. Every byte that it loads or stores, in order, has to be the one that the lifted code says."""
    control = 0x1F80 | state.mode << 13
    end, steps = follow(X86, bench.areas([state]), state.registers, function.address, state.back, flags=state.flags & 0x8D5, control=control)
    built_in = {address + i for address, data in function.constants for i in range(len(data))}
    seen = [(writes, address + i) for step in steps for writes, address, size in step.accesses for i in range(size)]
    wanted = [(touch.writes, touch.address + i) for touch in trace.touches for i in range(touch.size)]
    assert [(writes, at) for writes, at in seen if writes or at not in built_in] == wanted, function.symbol
    return end, steps


@pytest.mark.parametrize("group", range(GROUPS))
def test_the_lifted_code_makes_the_same_accesses(bench, group):
    """Two accounts that share nothing: VEX read the code, and Capstone did, and the processor has confirmed the second one."""
    for sample in EXAMPLES[group::GROUPS]:
        function = bench.lift(sample.name)
        for state, trace in zip(*bench.returning(function, sample, random.Random(sample.name), 2), strict=True):
            end, steps = compared(bench, function, state, trace)
            assert (trace.status, end.signal) == (RETURNED, 0) and all(step.confirmed for step in steps), sample.name


def test_a_division_without_a_result_has_loaded_the_divisor(bench):
    """Up to its last instruction the processor confirms the list. The lifted code says the same about this one, too."""
    found = collections.Counter()
    for sample in (s for s in EXAMPLES if s.about in ("div", "idiv")):
        function, draw = bench.lift(sample.name), random.Random(sample.name)
        for state in (bench.state(draw, 0, sample.short) for _ in range(8)):
            trace = bench.lifted(function, state)
            if trace.status == FAULTED:
                end, steps = compared(bench, function, state, trace)
                assert end.signal == 8 and [step.confirmed for step in steps] == [True] * (len(steps) - 1) + [False], sample.name
                found[len(steps[-1].accesses)] += 1
    assert found[0] > 20 < found[1], found


def test_capstone_names_every_memory_operand(bench):
    """If it left one out, nobody would look at that place. The encoding of an instruction says whether there is one."""
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    decoder.detail = True
    count = 0
    for sample in EXAMPLES:
        place = bench.file.symbol(sample.name)
        for instruction in decoder.disasm(bench.file.read(place.address, place.size), place.address):
            named = any(operand.type == capstone.x86.X86_OP_MEM for operand in instruction.operands)
            encoded = instruction.encoding.modrm_offset > 0 and instruction.modrm >> 6 != 3
            assert named == encoded or instruction.mnemonic.startswith(("movs", "movabs")), f"{sample.name}: {instruction}"
            count += named
    assert count > 1000


# ---------------------------------------------------------- the processor's say


def on_the_word(change):
    """A mistake in the account of every instruction that uses the word at P."""

    def told(instruction, registers):
        found = right(instruction, registers)
        return change(found) if any(address == P for _, address, _ in found) else found

    right = tracing.accesses
    return told


MISTAKES = {
    "half as wide": lambda found: [(writes, at, size // 2) for writes, at, size in found],
    "twice as wide": lambda found: [(writes, at, size * 2) for writes, at, size in found],
    "one byte further": lambda found: [(writes, at + 1, size) for writes, at, size in found],
    "one byte before": lambda found: [(writes, at - 1, size) for writes, at, size in found],
    "somewhere else, too": lambda found: [*found, (LOAD, Q, 4)],
    "the other direction": lambda found: [(not writes, at, size) for writes, at, size in found],
}
#: movl (%rdi), %eax; movl %eax, (%rdi); movups (%rdi), %xmm0; movups %xmm0, (%rdi); vmovups (%rdi), %ymm0
WORDS = {"load 4": "8b07", "store 4": "8907", "load 16": "0f1007", "store 16": "0f1107", "load 32": "c5fc1007"}


@pytest.mark.parametrize("code", WORDS.values(), ids=WORDS)
@pytest.mark.parametrize("mistake", MISTAKES.values(), ids=MISTAKES)
def test_the_processor_contradicts_a_wrong_account(monkeypatch, mistake, code):
    if code.startswith("c5") and "avx" not in pathlib.Path("/proc/cpuinfo").read_text().split():
        pytest.skip("this processor has no AVX")
    assert len(listed(code)) == 1
    monkeypatch.setattr(tracing, "accesses", on_the_word(mistake))
    with pytest.raises(Contradiction, match="the processor does not agree that") as caught:
        watched(code)
    assert caught.value.stage == SAID_AND_SEEN and caught.value.first["expected"] is not caught.value.second["seen"]


def test_a_store_in_an_instruction_that_also_loads_is_not_forgotten(monkeypatch):
    monkeypatch.setattr(tracing, "accesses", on_the_word(lambda found: found[:1]))
    with pytest.raises(Contradiction, match=r"'add dword ptr \[rdi\], eax' at 0x1ffffffe never stores to 0x10000"):
        watched("0107")


#: Instructions with rules of their own, and what is said about each. The lifter accepts none of them.
OTHERS = {
    "vpmaskmovd (%rdi), %ymm0, %ymm1, with a mask that takes nothing": ("c4e27d8c0f", Contradiction, "the processor does not agree that"),
    "vpgatherdd %ymm2, (%rdi,%ymm0), %ymm1": ("c4e26d900c07", Untraceable, "an address depends on ymm0"),
}


@pytest.mark.parametrize("name", OTHERS)
def test_an_instruction_with_another_rule_has_no_list(name):
    """The processor contradicts what is said about the first one. Nobody can follow the second one at all."""
    code, kind, why = OTHERS[name]
    with pytest.raises(kind, match=why):
        watched(code)


#: What nobody could check. The names are Capstone's.
SILENT = {"xlatb": "d7", "enter": "c8100000", "maskmovdqu": "660ff7c1", "rep movsb": "f3a4", "int3": "cc", "syscall": "0f05"}


@pytest.mark.parametrize("name", SILENT)
def test_an_instruction_that_does_not_name_its_memory_has_no_list(name):
    with pytest.raises(Untraceable, match=f"nobody has said what '{name}' does to memory"):
        watched(SILENT[name])


# --------------------------------------------------------- runs without a list


@pytest.fixture
def started(monkeypatch):
    """Every process that begins during a test."""

    class Noted(subprocess.Popen):
        def __init__(self, *arguments, **options):
            super().__init__(*arguments, **options)
            found.append(self)

    found = []
    monkeypatch.setattr(subprocess, "Popen", Noted)
    return found


def gone(process):
    return process.returncode is not None and not os.path.exists(f"/proc/{process.pid}")


def test_a_run_that_does_not_end_is_stopped(started, monkeypatch):
    monkeypatch.setattr(tracing, "INSTRUCTIONS", 1000)
    with pytest.raises(Untraceable, match="it had not come back after 1000 instructions"):
        watched("ebfe")
    assert len(started) == 1 and gone(started[0])


def test_a_run_that_takes_too_long_is_stopped(started):
    with pytest.raises(Untraceable, match="it had not come back after"):
        watched("ebfe", seconds=0.2)
    assert len(started) == 1 and gone(started[0])


def test_no_process_is_left_behind(started, monkeypatch):
    listed("0107")
    watched("0f284701")  # it faults
    monkeypatch.setattr(tracing, "accesses", on_the_word(MISTAKES["half as wide"]))
    with pytest.raises(Contradiction):
        watched("8b07")
    assert len(started) > 3 and all(map(gone, started))


def test_a_function_that_ends_in_another_way_each_time_contradicts_itself():
    # rdtsc; movl %eax, %ecx; movl (%rdi), %eax
    with pytest.raises(Contradiction, match="two watched runs") as caught:
        watched("0f31 89c1 8b07")
    assert caught.value.stage == TWICE_WATCHED and caught.value.first != caught.value.second


def test_a_kernel_that_does_not_allow_it(monkeypatch):
    ask = native._X86.wait
    monkeypatch.setattr(native._X86, "wait", lambda self: ask(self).replace(b"\x31\xff", b"\xbf\xff\xff\0\0"))  # movl $0xffff, %edi
    with pytest.raises(Untraceable, match="the kernel lets nobody trace a process here"):
        watched("8b07")


def test_a_machine_without_debug_registers(started, monkeypatch):
    def refusing(request, pid, address=0, data=0):
        if request == tracing._POKE and address >= tracing._DEBUG:
            raise OSError(22, "Invalid argument")
        return ask(request, pid, address, data)

    ask = tracing._ptrace
    monkeypatch.setattr(tracing, "_ptrace", refusing)
    with pytest.raises(Untraceable, match="this machine does not let anybody watch an address: Invalid argument"):
        watched("8b07")
    assert all(map(gone, started))


def test_a_kernel_that_stops_answering(started, monkeypatch):
    def refusing(request, *arguments):
        if request == tracing._STEP:
            raise OSError(1, "Operation not permitted")
        return ask(request, *arguments)

    ask = tracing._ptrace
    monkeypatch.setattr(tracing, "_ptrace", refusing)
    with pytest.raises(Untraceable, match="the kernel does not let anybody follow it: Operation not permitted"):
        watched("8b07")
    assert all(map(gone, started))


def test_code_for_another_processor_has_no_list():
    with pytest.raises(Untraceable, match="nothing here watches aarch64 code while it runs"):
        follow("aarch64", [], {}, P, Q)


def test_amd_half_watch_checks_byte_seven_on_amd_only(monkeypatch):
    access = [(False, 0x1000, 16)]
    monkeypatch.setattr(tracing, "_is_amd", lambda: True)
    amd = tracing._questions(access, "psrlw")
    assert (0x1007, tracing._TOUCH, True) in amd and (0x100F, tracing._TOUCH, True) not in amd
    assert (0xFFF, tracing._TOUCH, False) in amd and (0x1010, tracing._TOUCH, False) in amd
    monkeypatch.setattr(tracing, "_is_amd", lambda: False)
    intel = tracing._questions(access, "psrlw")
    assert (0x100F, tracing._TOUCH, True) in intel and (0x1007, tracing._TOUCH, True) not in intel
