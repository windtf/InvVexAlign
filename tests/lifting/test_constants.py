"""What the lifter once got wrong: a constant that is not aligned (R6 of the review).

The lifter reads constants from the file, so a formula has a number where the code has a load. But the load is still
there, and the processor stops a program that loads sixteen bytes with ``movaps`` from an odd address. The number once
came first and the question about the address was never asked. Such a function then passed for one that returns.

Every function here also runs on this processor.
"""

import functools

import building
import pytest
from angr import claripy
from building import ARM, BUILD, X86

from invexalign.execution import image, native
from invexalign.execution.engines import Job
from invexalign.execution.engines import native as on_this_processor
from invexalign.lifting import instructions
from invexalign.lifting.instructions import Correction
from invexalign.lifting.lift import IMAGE_BASES, lift_symbol, open_binary
from invexalign.lifting.semantics import SymbolicMemory, Translator, fresh_state
from invexalign.model.isa import SYSV
from invexalign.model.machine import CONSTANTS, FAULTED, RETURNED, STACK, Check, run
from invexalign.model.traces import FOUND, Sample, prepare
from invexalign.proof.outcome import EQUIVALENT, UNDECIDED
from invexalign.smt.terms import FALSE, TRUE, evaluate

ALIGNED = "a 16-byte access has to be aligned"
#: What the two tables in constants.c hold.
TABLES = {
    "zeros": bytes(64),
    "bytes": bytes.fromhex("102132435465768798a9bacbdcedfe0f 1f2e3d4c5b6a798897a6b5c4d3e2f101").ljust(64, b"\0"),
}
DISTANCES = {"0": 0, "1": 1, "16": 16, "by_register_0": 0, "by_register_1": 1}
LOADS = [f"{how}_{table}_{way}" for how in ("aligned", "any") for table in TABLES for way in DISTANCES]


def lift_again(name, isa=X86, file="constants.so"):
    abi = {X86: "sysv", ARM: "aapcs64"}[isa]
    side = building.case((isa, file, name), (isa, file, name), {"X": 64}, [], returns=32).left
    assert side.abi.name == abi
    return lift_symbol(open_binary(side.binary, side.abi, IMAGE_BASES[0]), name, side.abi)


lifted = functools.cache(lift_again)


def ran(name, x=0):
    """What a function does for one input, as lifted and on this processor."""
    case = building.case((X86, "constants.so", name), (X86, "constants.so", name), {"X": 64}, [], returns=32)
    problem = case.problem(lifted(name), lifted(name))
    party, sample = problem.parties[0], Sample("one", FOUND, {"X": x}, seed=name)
    setup = prepare(problem, party, sample)
    trace = run(party.function, setup.registers, setup.memory, setup.layout, 100, setup.return_address)
    return trace, on_this_processor(Job(problem, party, sample, setup, case.left.binary, trace))


@pytest.fixture(autouse=True)
def processor():
    try:
        if native.runner(X86):
            pytest.skip("this needs an x86-64 processor")
    except native.Unavailable as problem:
        pytest.skip(str(problem))


def checks(function):
    return [e for block in function.blocks.values() for e in block.events if isinstance(e, Check)]


def asked(function, registers):
    """The conditions that the processor tests on the way, and whether they hold for some values of the registers."""
    return [(evaluate(e.condition, registers), e.fault, evaluate(e.reached, registers)) for e in checks(function)]


# ------------------------------------------------------------- one load at a time


@pytest.mark.parametrize("name", LOADS)
def test_a_constant_load_ends_as_it_does_on_the_processor(name):
    how, table, way = name.split("_", 2)
    # An address in the instruction is folded, and so is one that a register gets in the same block.
    start = DISTANCES[way]
    stops, data = how == "aligned" and start % 16 != 0, TABLES[table][start : start + 16]
    function, (trace, real) = lifted(name), ran(name)
    # The events, and how both engines end.
    after = trace.last.registers
    assert asked(function, after) == ([(False, ALIGNED, True)] if stops else [])  # an aligned number needs no question
    assert (trace.status, real.returned) == ((FAULTED, False) if stops else (RETURNED, True))
    # The address, and what lies there.
    [(address, contents)] = function.constants
    assert contents == data and address % 64 == start
    if stops:
        [check] = checks(function)
        assert real.detail == f"it was ended by signal 11 at {function.address + int(check.at, 16):#x}, exception 13"
        return
    for register, bits in (("rax", 32), ("ymm0", 128)):
        here, there = (seen[register] % (1 << bits) for seen in (after, real.registers))
        assert here == there == int.from_bytes(data[: bits // 8], "little")


@pytest.mark.parametrize("name", [name for name in LOADS if name.startswith("aligned") and name.endswith("_1")])
def test_the_processor_stops_at_the_very_instruction(name):
    """Started one instruction later, the function returns."""
    function, [check] = lifted(name), checks(lifted(name))
    table = ran(name)[0].last.registers["rdx"]  # where the address is not a part of the instruction
    file = image.load((BUILD / X86 / "constants.so").read_bytes())
    areas = [native.Area(segment.address + IMAGE_BASES[0], contents, native.READ | native.EXECUTE) for segment, contents in file.mapped(IMAGE_BASES[0])[0]]
    stack, back = 0x7FFF00000008, 0x600000000000
    areas.append(native.Area(stack, back.to_bytes(8, "little")))
    at = function.address + int(check.at, 16)
    lines = open_binary(BUILD / X86 / "constants.so", SYSV, IMAGE_BASES[0]).arch.capstone.disasm(function.code, function.address)
    [size] = [line.size for line in lines if line.address == at]
    registers = {**dict.fromkeys(SYSV.registers, 0), "rsp": stack, "rdx": table}
    assert [native.call(X86, areas, registers, start, back).signal for start in (at, at + size)] == [11, 0]


@pytest.mark.parametrize("table", TABLES)
@pytest.mark.parametrize("how", ["aligned", "any"])
@pytest.mark.parametrize("x", [0, 1, 7, 16, 17, 32])
def test_the_distance_can_be_an_input(how, table, x):
    """Then the address is a term, and so is the condition."""
    name = f"{how}_{table}_by_input"
    trace, real = ran(name, x)
    stops = how == "aligned" and x % 16 != 0
    assert [e.fault for e in checks(lifted(name))] == ([ALIGNED] if how == "aligned" else [])
    assert (trace.status, real.returned) == ((FAULTED, False) if stops else (RETURNED, True))
    if not stops:
        [touch] = [touch for touch in trace.touches if touch.region != STACK]
        data = TABLES[table][x : x + 16]
        assert (touch.region, touch.address, touch.size) == (CONSTANTS, real.registers["rdx"] + x, 16)
        assert trace.last.registers["ymm0"] % (1 << 128) == real.registers["ymm0"] % (1 << 128) == int.from_bytes(data, "little")


def test_an_operand_in_memory_counts_like_a_load():
    [check], (trace, real) = checks(lifted("add_zeros_1")), ran("add_zeros_1")
    assert check.condition is FALSE and trace.status == FAULTED and not real.returned


@pytest.mark.parametrize("x", [0, 1])
def test_a_load_behind_a_test_stops_only_who_gets_there(x):
    [check], (trace, real) = checks(lifted("aligned_zeros_1_if")), ran("aligned_zeros_1_if", x)
    assert check.condition is FALSE
    assert (trace.status, real.returned) == ((FAULTED, False) if x else (RETURNED, True))


@pytest.mark.parametrize("name", ["aligned_zeros_0", "aligned_bytes_by_register_0", "aligned_zeros_by_input"])
def test_a_fault_that_only_vex_knows_of_is_refused(name, monkeypatch):
    """VEX and our own table both say which loads need an aligned address. Where only VEX says so, nothing would ask for it."""
    assert not lifted(name).unsupported
    monkeypatch.setattr(instructions, "_x86_alignment", lambda instruction: 1)
    [refusal] = lift_again(name).unsupported
    assert refusal.startswith("alignment-check at +0x")


# ---------------------------------------------------- loads that may not happen


def events(address, guard, reached):
    """What the model of memory notes for one load of sixteen constant bytes that has to be aligned."""
    project = open_binary(BUILD / X86 / "constants.so", SYSV, IMAGE_BASES[0])
    translate = Translator(SYSV.registers)
    memory = SymbolicMemory(translate, lambda at, size: bytes(size), translate.variables["rsp"], 0x1000, corrections={0x1010: Correction(alignment=16)})
    state = fresh_state(project, SYSV, memory)
    state.scratch.ins_addr, state.scratch.guard = 0x1010, reached
    state.memory.load(claripy.BVV(address, 64), 16, "Iend_LE", condition=guard)
    return state.memory.events


FREE = claripy.BVS("rdi", 64, explicit_name=True) == 5
FREE_TERM = Translator(SYSV.registers)(FREE)


@pytest.mark.parametrize(
    ("guard", "reached", "when"),
    [
        (None, claripy.true(), TRUE),
        (claripy.true(), claripy.true(), TRUE),
        (claripy.false(), claripy.true(), None),
        (claripy.true(), claripy.false(), None),
        (FREE, claripy.true(), FREE_TERM),
        (claripy.true(), FREE, FREE_TERM),
        (FREE, claripy.Not(FREE), None),
    ],
)
def test_a_load_that_does_not_happen_does_not_fault(guard, reached, when):
    """A load has a guard of its own, and the block may have left before it."""
    assert events(0x2000, guard, reached) == ()
    found = events(0x2001, guard, reached)
    if when is None:
        # It is enough that no value of the register makes it fault.
        assert not any(evaluate(e.reached, {"rdi": x}) for e in found for x in (0, 5))
        return
    [check] = found
    assert (check.at, check.condition, check.fault, check.reached) == ("+0x10", FALSE, ALIGNED, when)


# ---------------------------------------------------------------- whole pairs


def outcome(left, right, sides=(X86, X86), **contract):
    pair = ((isa, "constants.so", name) for isa, name in zip(sides, (left, right), strict=True))
    return building.run(building.case(*pair, {"X": 64}, [], returns=32, **contract), building.find_bitwuzla(), jobs=2)


#: The historical profile has no table of constants without a contract that names one, so a load by a register is about any memory.
SAME = [
    ("aligned_zeros_0", "any_zeros_0", "strict"),
    ("aligned_zeros_0", "any_zeros_0", "historical"),
    ("aligned_bytes_16", "any_bytes_16", "strict"),
    ("aligned_bytes_16", "any_bytes_16", "historical"),
    ("aligned_zeros_by_register_0", "any_zeros_by_register_0", "strict"),
    ("any_zeros_1", "any_zeros_by_register_1", "strict"),
]
STOPPED = [
    ("aligned_zeros_1", "any_zeros_1"),
    ("any_zeros_1", "aligned_zeros_1"),
    ("aligned_zeros_by_register_1", "any_zeros_by_register_1"),
    ("add_zeros_1", "zero"),
    ("aligned_bytes_1", "any_bytes_1"),
    ("aligned_zeros_1", "aligned_zeros_1"),
]


@pytest.mark.parametrize(("left", "right", "profile"), SAME)
def test_an_aligned_constant_changes_nothing(left, right, profile):
    found = outcome(left, right, profile=profile)
    assert found.verdict == EQUIVALENT, found.reason


@pytest.mark.parametrize("profile", ["strict", "historical"])
@pytest.mark.parametrize("pair", STOPPED, ids="-".join)
def test_a_function_that_always_faults_is_not_proved_equivalent(pair, profile):
    """All the bytes are zeros in most of these. The results would be the same if there were any."""
    found, alike = outcome(*pair, profile=profile), pair[0] == pair[1]
    historical = "a fault stops both functions in every test" if alike else "is stopped by SIGSEGV at +0x"
    assert found.verdict == UNDECIDED and {"strict": ALIGNED, "historical": historical}[profile] in found.reason, found.reason
    assert (found.contrast is None) == alike


@pytest.mark.parametrize(("isa", "verdict"), [("0", EQUIVALENT), ("1", UNDECIDED)])
def test_the_other_processor_loads_from_anywhere(isa, verdict):
    assert outcome(f"aligned_zeros_{isa}", f"any_zeros_{isa}", (X86, ARM)).verdict == verdict


@pytest.mark.parametrize(
    ("left", "right", "assume", "verdict"),
    [
        ("aligned_zeros_1_if", "zero", "(= X #x0000000000000000)", EQUIVALENT),
        ("aligned_zeros_1_if", "zero", "(bvult X #x0000000000000002)", UNDECIDED),
        ("aligned_bytes_by_input", "any_bytes_by_input", "(or (= X #x0000000000000000) (= X #x0000000000000010))", EQUIVALENT),
        ("aligned_bytes_by_input", "any_bytes_by_input", "(bvult X #x0000000000000020)", UNDECIDED),
    ],
)
def test_a_fault_counts_only_where_the_contract_allows_it(left, right, assume, verdict):
    found = outcome(left, right, assume={"which X": assume})
    assert found.verdict == verdict, found.reason
