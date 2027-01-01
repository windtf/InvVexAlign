import shutil
import subprocess

import pytest
from emulator import Emulator

from invexalign.lifting.lift import IMAGE_BASES, lift
from invexalign.model.isa import SYSV
from invexalign.model.machine import PUBLIC, RETURNED, STACK, run
from invexalign.smt.terms import HeapValue


def assemble(folder, functions):
    source = "".join(f".type {name}, @function\n{name}:\n{code}\n.size {name}, . - {name}\n" for name, code in functions.items())
    clang = shutil.which("clang-18") or "clang"
    linker = shutil.which("ld.lld-18") or "ld.lld"
    subprocess.run([clang, "--target=x86_64-linux-gnu", "-x", "assembler", "-c", "-", "-o", "code.o"], input=source, cwd=folder, text=True, check=True)
    subprocess.run([linker, "-shared", "code.o", "-o", "code.so"], cwd=folder, check=True)
    return folder / "code.so"


@pytest.fixture(scope="module")
def strings(tmp_path_factory):
    functions = {f"store{suffix}": f"rep stos{suffix}\nret" for suffix in "bwlq"}
    functions.update(mov="rep movsq", scan="repne scasb", short=".byte 0x67, 0xf3, 0x48, 0xab", bare="stosb", reverse="repne stosb", equal="repe scasb")
    return assemble(tmp_path_factory.mktemp("strings"), functions)


@pytest.mark.parametrize("name", ["mov", "scan", "short", "bare", "reverse", "equal"])
def test_other_string_instructions_are_refused(strings, name):
    assert lift(strings, name, SYSV).refusals


@pytest.mark.parametrize(("suffix", "width"), [("b", 1), ("w", 2), ("l", 4), ("q", 8)])
@pytest.mark.parametrize("count", [0, 1, 10])
def test_repeated_stores_match_unicorn(strings, suffix, width, count):
    function = lift(strings, f"store{suffix}", SYSV)
    assert not function.refusals and not function.features
    buffer, stack, back = 0x100000, 0x200000, 0x300000
    registers = {"rax": 0x123456789ABCDEF0, "rcx": count, "rdi": buffer, "rsp": stack}
    data = {buffer: bytes(range(96)), stack: back.to_bytes(8, "little")}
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
    assert [(t.address, t.size) for t in trace.touches if t.writes] == [(buffer + i * width, width) for i in range(count)]
