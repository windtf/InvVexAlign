import shutil
import subprocess

import pytest
from building import ARM, BUILD
from emulator import Emulator

from invexalign.alignment.learn import live_registers
from invexalign.lifting.lift import IMAGE_BASES, lift, lift_symbol, open_binary
from invexalign.model import traces
from invexalign.model.case import CaseError
from invexalign.model.contract import Contract, Party, Problem
from invexalign.model.isa import AAPCS64, SYSV
from invexalign.model.machine import (
    ENTRY,
    EXIT,
    PUBLIC,
    RETURNED,
    STACK,
    UNSAFE,
    UNSUPPORTED,
    Call,
    CallResult,
    Exit,
    Function,
    Load,
    Runner,
    Store,
    Touch,
    Unsupported,
    run,
)
from invexalign.smt.terms import HEAP, TRUE, HeapValue, add, bv, sub, var, write


def assemble(folder, *units):
    clang = shutil.which("clang-18") or shutil.which("clang")
    linker = shutil.which("ld.lld-18") or shutil.which("ld.lld")
    if not clang or not linker:
        pytest.skip("clang/ld.lld required")
    objects = []
    for i, functions in enumerate(units):
        source = "".join(f".type {name}, @function\n{name}:\n{code}\n.size {name}, . - {name}\n" for name, code in functions.items())
        objects.append(f"code{i}.o")
        subprocess.run([clang, "--target=x86_64-linux-gnu", "-x", "assembler", "-c", "-", "-o", objects[-1]], input=source, cwd=folder, text=True, check=True)
    subprocess.run([linker, "-shared", *objects, "-o", "code.so"], cwd=folder, check=True)
    return folder / "code.so"


@pytest.fixture(scope="module")
def strings(tmp_path_factory):
    functions = {f"store{suffix}": f"rep stos{suffix}\nret" for suffix in "bwlq"}
    functions.update({f"move{suffix}": f"rep movs{suffix}\nret" for suffix in "bwlq"})
    functions.update(scan="repne scasb", short=".byte 0x67, 0xf3, 0x48, 0xab", bare="stosb", reverse="repne stosb", equal="repe scasb")
    functions.update(ne_mov="repne movsb", short_mov=".byte 0x67, 0xf3, 0x48, 0xa5", bare_mov="movsb", segment_mov=".byte 0x64, 0xf3, 0xa4")
    return assemble(tmp_path_factory.mktemp("strings"), functions)


@pytest.mark.parametrize("name", ["scan", "short", "bare", "reverse", "equal", "ne_mov", "short_mov", "bare_mov", "segment_mov"])
def test_other_string_instructions_are_refused(strings, name):
    assert lift(strings, name, SYSV).refusals


@pytest.mark.parametrize(("suffix", "width"), [("b", 1), ("w", 2), ("l", 4), ("q", 8)])
@pytest.mark.parametrize("count", [0, 1, 10])
@pytest.mark.parametrize("operation", ["store", "move"])
def test_repeated_stores_and_moves_match_unicorn(strings, operation, suffix, width, count):
    function = lift(strings, f"{operation}{suffix}", SYSV)
    assert not function.refusals and not function.features
    buffer, stack, back = 0x100000, 0x200000, 0x300000
    registers = {"rax": 0x123456789ABCDEF0, "rcx": count, "rdi": buffer, "rsp": stack}
    if operation == "move":
        registers["rsi"] = buffer + 96
    data = {buffer: bytes(range(192)), stack: back.to_bytes(8, "little")}
    emulator = Emulator(SYSV.isa, strings.read_bytes(), IMAGE_BASES[0], tuple(registers))
    for address in (buffer, stack, back):
        emulator.map(address, 4096)
    real = emulator.run(function.address, back, registers, data)
    assert not real.problem and real.pc == back

    memory = {PUBLIC: HeapValue().stored(buffer, *data[buffer]), STACK: HeapValue().stored(stack, *data[stack])}
    layout = {PUBLIC: ((buffer, buffer + len(data[buffer]), True),), STACK: ((stack, stack + 8, False),)}
    trace = run(function, registers | SYSV.fixed, memory, layout, 20, back)
    assert trace.status == RETURNED
    assert {name: trace.last.registers[name] for name in registers} == real.registers
    assert bytes(trace.last.memory[PUBLIC][buffer + i] for i in range(len(data[buffer]))) == real.memory[buffer]
    assert [(t.writes, t.address + i) for t in trace.touches for i in range(t.size)] == real.touched
    assert [(t.address, t.size) for t in trace.touches if t.writes] == [(buffer + i * width, width) for i in range(count)]


@pytest.fixture(scope="module")
def callers(tmp_path_factory):
    functions = {
        "callee": "ret",
        "direct": "call callee; ret",
        "external": "call other@PLT; ret",
        "indirect": "call *%rax; ret",
        "through_memory": "call *(%rip); ret",
        "recursive": "call recursive; ret",
        "middle": "call inner; ret\n.type inner, @function\ninner: ret",
        "trailing": "call callee",
        "tail": "jmp callee",
        "tail_arg": "mov %rsp,%rdi; jmp callee",
        "tail_only": "mov -8(%rsp),%rax; jmp callee",
        "after_call": "sub $16,%rsp; call callee; mov (%rsp),%rax; add $16,%rsp; jmp callee",
        "jump_back": "jmp jump_back",
        "conditional": "test %rax,%rax; je callee; ret",
        "indirect_jump": "jmp *%rax",
        "unknown": "call direct+1; ret",
        "alias": ".type second, @function\nsecond: ret",
        "ambiguous": "call alias; ret",
        "flags": "cmp %rax,%rax; call callee; sete %al; ret",
        "reset": "call callee; test %rax,%rax; sete %al; ret",
        "argument": "lea -16(%rsp),%rdi; call callee; ret",
        "spill": "lea -16(%rsp),%rax; mov %rax,-24(%rsp); mov -24(%rsp),%rdi; call callee; ret",
        "bits": "mov %rsp,%rsi; or $1,%rsi; call callee; ret",
        "backlink": "sub $8,%rsp; lea 16(%rsp),%rax; mov %rax,(%rsp); call callee; add $8,%rsp; ret",
        "seventh": "lea 8(%rsp),%rax; mov %rax,(%rsp); call callee; ret",
        "reloaded_arg": "lea 8(%rsp),%rax; mov %rax,(%rsp); mov (%rsp),%rdi; sub $40,%rdi; call callee; ret",
        "reloaded_public": "lea 8(%rsp),%rax; mov %rax,(%rsp); mov (%rsp),%rax; mov %rax,(%rdi); call callee; ret",
        "entry_loop": "1: lea 8(%rsp),%rax; mov %rax,-16(%rsp); call callee; test %rax,%rax; jne 1b; ret",
        "static_chain": "lea 8(%rsp),%r10; call callee; ret",
        "vector": "movq %rsp,%xmm0; call callee; ret",
        "red_zone": "mov %rdi,-16(%rsp); call callee; mov -16(%rsp),%rax; ret",
        "deallocated": "sub $16,%rsp; mov %rdi,(%rsp); add $16,%rsp; call callee; mov -16(%rsp),%rax; ret",
        "saved": "sub $16,%rsp; mov %rbx,(%rsp); call callee; mov (%rsp),%rax; add $16,%rsp; ret",
        "write_only": "mov %rax,-16(%rsp); call callee; ret",
        "indexed": "call callee; mov (%rsp,%rax),%rax; ret",
        "dynamic": "sub %rax,%rsp; call callee; ret",
        "join": "test %rax,%rax; je 1f; sub $16,%rsp; 1: call callee; ret",
        "two_depths": "call callee; sub $16,%rsp; call callee; mov (%rsp),%rax; add $16,%rsp; ret",
        "other_offset": "lea 16(%rsp),%rax; mov %rax,-8(%rsp); call callee; ret",
        "public": "lea 8(%rsp),%rax; mov %rax,(%rdi); call callee; ret",
        "later": "call callee; lea 8(%rsp),%rax; mov %rax,-8(%rsp); ret",
        "twice": "call callee; mov %rsp,%r8; call callee; ret",
        "loop": "1: call callee; mov %rsp,%r9; test %rax,%rax; jne 1b; ret",
        "cleared": "mov %rsp,%rdi; jmp 1f; 1: xor %edi,%edi; call callee; ret",
        "reload": "mov %rdi,%rbx; call callee; mov (%rbx),%rdx; movq $0,(%rbx); mov (%rbx),%rsi; ret",
    }
    for suffix in ("isra", "constprop", "part", "cold"):
        functions[f"callee.{suffix}.0"] = "ret"
        functions[suffix] = f"call callee.{suffix}.0; ret"
    return assemble(tmp_path_factory.mktemp("calls"), functions)


def calls_in(function):
    assert not function.unsupported
    return [event for block in function.blocks.values() for event in block.events if isinstance(event, Call)]


def test_refusal_after_a_call_preserves_the_call_block(tmp_path):
    binary = assemble(tmp_path, {"callee": "ret", "caller": "nop; call callee; cpuid; ret; .space 400"})
    function = lift(binary, "caller", SYSV, calls=True)
    assert function.unsupported == ("cpuid at +0x6",)
    assert isinstance(function.blocks["+0x1"].events[-1], Call)


def test_calls_are_opt_in(callers):
    project = open_binary(callers, SYSV, IMAGE_BASES[0])
    for name in ("callee", "direct"):
        default = lift_symbol(project, name, SYSV)
        assert default.to_json() == lift_symbol(project, name, SYSV, calls=False).to_json()
        if name == "callee":
            assert default.to_json() == lift_symbol(project, name, SYSV, calls=True).to_json()
        else:
            assert default.unsupported == ("call at +0x0",)
    with pytest.raises(CaseError, match="private stack"):
        lift_symbol(project, "direct", SYSV, Contract((), shared_stack=True), calls=True)


def test_calls_require_x86_64():
    with pytest.raises(CaseError, match="x86-64"):
        lift(BUILD / ARM / "bitflip.so", "flip_words", AAPCS64, calls=True)


def test_each_caller_can_call_its_own_local_helper(tmp_path):
    binary = assemble(tmp_path, {"first": "call helper; ret", "helper": "ret"}, {"second": "call helper; ret", "helper": "ret"})
    for name in ("first", "second"):
        [call] = calls_in(lift(binary, name, SYSV, calls=True))
        assert call.callee == "helper"


@pytest.mark.parametrize("body", ["call other; ret", "jmp other"])
def test_caller_cannot_call_another_function_with_its_own_name(tmp_path, body):
    binary = assemble(tmp_path, {"helper": ".globl other\n.hidden other\nother: ret"}, {"helper": body})
    function = lift(binary, "helper", SYSV, calls=True)
    assert function.unsupported == ("call at +0x0",)
    assert function.refusals[0].detail == "more than one function has this name"


def test_one_caller_cannot_call_two_helpers_with_the_same_name(tmp_path):
    binary = assemble(
        tmp_path,
        {"caller": "call helper; call other; ret", "helper": "ret"},
        {"helper": ".globl other\n.hidden other\nother: ret"},
    )
    function = lift(binary, "caller", SYSV, calls=True)
    assert function.unsupported == ("call at +0x5",)
    assert function.refusals[0].detail == "more than one function has this name"


@pytest.mark.parametrize(("name", "callee"), [("direct", "callee"), ("external", "other"), ("recursive", "recursive")])
def test_direct_call_block(callers, name, callee):
    function = lift(callers, name, SYSV, calls=True)
    [call] = calls_in(function)
    block = function.blocks["+0x0"]
    saved = Store("+0x0", sub(var("rsp", 64), bv(8, 64)), bv(function.address + 5, 64), STACK)
    assert block.events == (saved, call)
    assert call.at == "+0x0" and call.callee == callee and call.frame == () and call.forgets == (PUBLIC,)
    names = {"rax", "rcx", "rdx", "rdi", "rsi", "r8", "r9", "r10", "r11", *(f"ymm{n}" for n in range(16))}
    assert call.results == {name: var(f"call_reg_{name}", SYSV.registers[name]) for name in names}
    assert block.exits == (Exit(TRUE, "+0x5", call.results, 2),)
    assert function.written() >= {PUBLIC, STACK, *names}


@pytest.mark.parametrize("name", ["indirect", "through_memory", "middle", "unknown", "ambiguous", "isra", "constprop", "part", "cold"])
def test_calls_without_a_unique_supported_target_are_refused(callers, name):
    assert lift(callers, name, SYSV, calls=True).unsupported == ("call at +0x0",)


def test_tail_call_returns_to_the_original_caller(callers):
    function = lift(callers, "tail", SYSV, calls=True)
    [call] = calls_in(function)
    block = function.blocks["+0x0"]
    saved, _ = block.events
    rsp = var("rsp", 64)
    assert saved == Load(call.at, rsp, 8, saved.result, STACK)
    assert call.callee == "callee" and call.forgets == (PUBLIC,)
    assert block.exits == (Exit(TRUE, EXIT, {**call.results, "pc": saved.result, "rsp": add(rsp, bv(8, 64))}, 2),)


def test_only_direct_jumps_out_of_the_function_are_tail_calls(callers):
    assert lift(callers, "tail", SYSV).unsupported == ("leaves-the-function at +0x0",)
    assert lift(callers, "tail", SYSV, contract=Contract((), before_return=True), calls=True).unsupported == ("call at +0x0",)
    assert lift(callers, "indirect_jump", SYSV, calls=True).unsupported == ("indirect-jump at +0x0",)
    assert lift(callers, "conditional", SYSV, calls=True).unsupported == ("leaves-the-function at +0x3",)
    loop = lift(callers, "jump_back", SYSV, calls=True)
    assert not calls_in(loop) and loop.successors("+0x0") == ("+0x0",)


def test_trailing_call_has_no_return_path_in_the_function(callers):
    function = lift(callers, "trailing", SYSV, calls=True)
    block = function.blocks["+0x0"]
    saved, call = block.events
    assert isinstance(call, Call) and call.callee == "callee"
    assert saved == Store(call.at, sub(var("rsp", 64), bv(8, 64)), bv(function.address + 5, 64), STACK)
    assert block.exits == (Exit(TRUE, "!call-falls-off@+0x0", call.results, 2),)


def test_calls_leave_flags_undefined(callers):
    assert lift(callers, "tail", SYSV.changed((), (), ("zf",)), calls=True).unsupported == ("undefined-flag-ZF at +0x0",)
    assert lift(callers, "flags", SYSV, calls=True).unsupported == ("undefined-flag-ZF at +0x8",)
    assert calls_in(lift(callers, "reset", SYSV, calls=True))


@pytest.mark.parametrize(
    ("name", "frames", "escapes"),
    [
        ("argument", [("rdi",)], True),
        ("tail_arg", [("rdi",)], True),
        ("tail_only", [()], False),
        ("after_call", [(), ()], False),
        ("bits", [("rsi",)], True),
        ("spill", [()], True),
        ("backlink", [()], True),
        ("seventh", [()], True),
        ("reloaded_arg", [()], True),
        ("reloaded_public", [()], True),
        ("entry_loop", [()], True),
        ("static_chain", [("r10",)], True),
        ("vector", [("ymm0",)], True),
        ("red_zone", [()], True),
        ("deallocated", [()], True),
        ("saved", [()], False),
        ("write_only", [()], False),
        ("indexed", [()], True),
        ("dynamic", [()], True),
        ("join", [()], True),
        ("two_depths", [(), ()], True),
        ("other_offset", [()], True),
        ("public", [()], True),
        ("later", [()], True),
        ("twice", [(), ("r8",)], True),
        ("loop", [("r9",)], True),
        ("cleared", [()], False),
    ],
)
def test_frame_escape_applies_to_every_call(callers, name, frames, escapes):
    function = lift(callers, name, SYSV, calls=True)
    calls = calls_in(function)
    assert [call.frame for call in calls] == frames
    live = live_registers(Party("L", function, SYSV, {}), Contract(()))
    for call in calls:
        assert set(call.frame) <= live[call.at]
        assert call.terms == (TRUE, *(var(name, SYSV.registers[name]) for name in call.frame))
        assert call.forgets == ((PUBLIC, STACK) if escapes else (PUBLIC,))


class Stub:
    def __init__(self, writes=()):
        self.writes = writes
        self.states = []
        self.inputs = []
        self.numbers = []

    def symbolic(self, runner, path, call, state):
        self.states.append(state)
        registers = {name: runner.symbol(f"result_{name}", term.sort) for name, term in call.results.items()}
        return registers | {region: runner.symbol(f"after_{region}", HEAP) for region in call.forgets}

    def concrete(self, call, number, registers, memory, layout):
        self.numbers.append(number)
        self.inputs.append((registers, memory, layout))
        return CallResult(dict.fromkeys(call.results, 42 + number), self.writes)


def test_calls_require_a_handler_and_cannot_enter_saved_proofs(callers):
    function = lift(callers, "direct", SYSV, calls=True)
    with pytest.raises(Unsupported, match="call to callee"):
        Runner(function, "L", SYSV.registers).visit((ENTRY, "+0x0"))
    with pytest.raises(Unsupported, match="call to callee"):
        run(function, {"rsp": 16}, {STACK: HeapValue()}, {STACK: ((0, 16, True),)}, 5)
    with pytest.raises(Unsupported, match="call"):
        function.to_json()
    saved = lift(callers, "callee", SYSV).to_json()
    for kind in ("call", "unknown"):
        saved["blocks"]["+0x0"]["events"][0]["kind"] = kind
        with pytest.raises(ValueError, match="unknown event kind"):
            Function.from_json(saved, SYSV.registers)


def test_call_handlers_see_inputs_before_results_replace_them(callers):
    function = lift(callers, "argument", SYSV, calls=True)
    handler = Stub()
    left, right = (Party(label, function, SYSV, {}, calls=handler) for label in ("L", "R"))
    problem = Problem(Contract(()), left, right)
    runner = problem.runners[0]
    [call] = calls_in(function)
    path = (ENTRY, "+0x0", call.at)
    visit = runner.visit(path)
    [before] = handler.states
    assert before.registers["rdi"] is sub(runner.symbol("rsp"), bv(16, 64))
    assert before.registers == runner.after(path)[1].registers
    [access] = visit.accesses
    assert access.region == STACK and access.address is sub(runner.symbol("rsp"), bv(8, 64))
    saved = function.blocks[call.at].events[0]
    assert before.memory[STACK] is write(runner.symbol(STACK, HEAP), access.address, saved.value)
    [(_, state)] = visit.exits.values()
    assert state.memory == {region: runner.symbol(f"after_{region}", HEAP) for region in call.forgets}
    assert all(state.registers[name] is runner.symbol(f"result_{name}", term.sort) for name, term in call.results.items())
    assert state.registers["rsp"] is runner.symbol("rsp")
    assert state.registers["rbx"] is runner.symbol("rbx")

    setup = traces.prepare(problem, left, traces.Sample("call", traces.TRAINING, {}))
    trace = traces.start(problem, left, setup, 10)
    assert trace.status == RETURNED and handler.numbers == [0]
    assert trace.last.memory[PUBLIC] is setup.memory[PUBLIC]
    assert all(trace.last.registers[name] == 42 for name in call.results)
    assert trace.guesses.registers >= set(call.results)
    assert all(12345 in trace.guesses.memory[region] for region in call.forgets)


def test_concrete_call_writes_change_memory_without_adding_caller_accesses(callers):
    function = lift(callers, "direct", SYSV, calls=True)
    layout = {STACK: ((0, 24, True),), PUBLIC: ((32, 36, True),)}
    memory = {STACK: HeapValue(), PUBLIC: HeapValue()}
    handler = Stub(((PUBLIC, 32, b"abc"), (PUBLIC, 34, b"de"), (PUBLIC, 99, b"")))
    trace = run(function, {"rsp": 16, "rdi": 32}, memory, layout, 10, calls=handler)
    assert trace.status == RETURNED
    [(registers, before, bounds)] = handler.inputs
    assert registers == {"rsp": 16, "rdi": 32} and bounds == layout
    assert bytes(before[STACK][8 + i] for i in range(8)) == (function.address + 5).to_bytes(8, "little")
    assert before[PUBLIC] is memory[PUBLIC]
    assert bytes(trace.last.memory[PUBLIC][32 + i] for i in range(4)) == b"abde"
    assert trace.touches == [Touch("+0x0", STACK, True, 8, 8), Touch("+0x5", STACK, False, 16, 8)]


def test_concrete_call_cannot_change_memory_by_replacing_heaps(callers):
    class MutatingStub(Stub):
        def concrete(self, call, number, registers, memory, layout):
            memory[STACK] = memory[STACK].stored(0, 99)
            memory[PUBLIC] = memory[PUBLIC].stored(32, 99)
            return super().concrete(call, number, registers, memory, layout)

    function = lift(callers, "direct", SYSV, calls=True)
    layout = {STACK: ((0, 24, True),), PUBLIC: ((32, 36, False),)}
    memory = {STACK: HeapValue(), PUBLIC: HeapValue()}
    trace = run(function, {"rsp": 16}, memory, layout, 10, calls=MutatingStub())
    assert trace.status == RETURNED
    assert trace.last.memory[STACK][0] == 0
    assert trace.last.memory[PUBLIC] is memory[PUBLIC]


@pytest.mark.parametrize("value", [-1, 1 << 64, True])
def test_concrete_call_rejects_invalid_register_values(callers, value):
    class InvalidResult(Stub):
        def concrete(self, call, number, registers, memory, layout):
            return CallResult(dict.fromkeys(call.results, 0) | {"rax": value})

    function = lift(callers, "direct", SYSV, calls=True)
    with pytest.raises(ValueError, match=r"callee.*rax.*64"):
        run(function, {"rsp": 16}, {STACK: HeapValue()}, {STACK: ((0, 24, True),)}, 10, calls=InvalidResult())


def test_tail_call_loads_the_return_address_before_calling_the_handler(callers):
    function = lift(callers, "tail_arg", SYSV, calls=True)
    handler = Stub(((STACK, 16, b"x"),))
    trace = run(function, {"rsp": 16}, {STACK: HeapValue({16: 42})}, {STACK: ((0, 24, True),)}, 10, 42, calls=handler)
    assert trace.status == RETURNED and trace.last.registers["rsp"] == 24
    assert trace.last.memory[STACK][16] == ord("x")
    assert handler.inputs[0][0] == {"rsp": 16, "rdi": 16}


def test_concrete_call_cannot_write_a_region_it_preserves(callers):
    function = lift(callers, "direct", SYSV, calls=True)
    with pytest.raises(ValueError, match="stack"):
        run(function, {"rsp": 16}, {STACK: HeapValue()}, {STACK: ((0, 24, True),)}, 10, calls=Stub(((STACK, 8, b"x"),)))


@pytest.mark.parametrize(("address", "writable"), [(35, True), (32, False)])
def test_concrete_call_cannot_write_outside_writable_memory(callers, address, writable):
    function = lift(callers, "direct", SYSV, calls=True)
    layout = {STACK: ((0, 24, True),), PUBLIC: ((32, 36, writable),)}
    trace = run(function, {"rsp": 16}, {STACK: HeapValue(), PUBLIC: HeapValue()}, layout, 10, calls=Stub(((PUBLIC, address, b"ab"),)))
    assert trace.status == UNSAFE and trace.strayed == PUBLIC and "+0x0" in trace.detail


def test_concrete_call_cannot_overwrite_the_caller_code(callers):
    function = lift(callers, "direct", SYSV, calls=True)
    layout = {STACK: ((0, 24, True),), PUBLIC: ((0, 2**64, True),)}
    trace = run(function, {"rsp": 16}, {STACK: HeapValue(), PUBLIC: HeapValue()}, layout, 10, calls=Stub(((PUBLIC, function.address, b"x"),)))
    assert trace.status == UNSUPPORTED and trace.detail == "store-to-its-own-code at +0x0"


def test_each_call_has_its_own_number(callers):
    handler = Stub()
    function = lift(callers, "twice", SYSV, calls=True)
    trace = run(function, {"rsp": 16}, {STACK: HeapValue()}, {STACK: ((0, 24, True),)}, 10, calls=handler)
    assert trace.status == RETURNED and handler.numbers == [0, 1]
    assert trace.last.registers["rax"] == 43


def test_stores_can_replace_unknown_bytes_after_a_call(callers):
    function = lift(callers, "reload", SYSV, calls=True)
    layout = {STACK: ((0, 24, True),), PUBLIC: ((32, 48, True),)}
    memory = {STACK: HeapValue(), PUBLIC: HeapValue(background=1)}
    trace = run(function, {"rsp": 16, "rdi": 32}, memory, layout, 10, calls=Stub())
    assert trace.status == RETURNED
    assert "rdx" in trace.guesses.registers and "rsi" not in trace.guesses.registers
    assert 32 not in trace.guesses.memory[PUBLIC] and 40 in trace.guesses.memory[PUBLIC]
    assert not trace.guesses.memory[STACK]


def test_rsp_wraparound_below_call_forgets_stack(tmp_path):
    binary = assemble(
        tmp_path,
        {
            "callee": "ret",
            "wrap_read": (
                "call callee\n"
                "movabs $0x7fffffffffffffff, %rax\n"
                "add %rax, %rsp\n"
                "jmp 1f\n"
                "1:\n"
                "movabs $0x7fffffffffffffff, %rax\n"
                "add %rax, %rsp\n"
                "jmp 2f\n"
                "2:\n"
                "mov -14(%rsp), %rax\n"
                "add $2, %rsp\n"
                "ret"
            ),
        },
    )
    function = lift(binary, "wrap_read", SYSV, calls=True)
    [call] = [event for block in function.blocks.values() for event in block.events if isinstance(event, Call)]
    assert STACK in call.forgets
