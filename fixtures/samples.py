"""One small function for every form of every instruction the lifter accepts.

``build.py`` assembles these. ``tests/test_instructions.py`` runs each one from
random registers, once as lifted and once on a processor or in the Unicorn
emulator, and compares all registers and all memory. The lifter accepts exactly
the forms that occur here, so none is accepted untested: ``tools/forms.py`` writes
them down in ``src/invexalign/forms.py``.

A sample that sets flags ends with one ``setcc`` or ``cset`` for each condition
that the flags settle, and stores the answers. So a comparison of memory also
compares the flags, seen through all sixteen (or fourteen) conditions.

What a sample can rely on: the first argument register points into a buffer, 64
bytes from its start and 192 from its end, the second holds an index from 0 to
7, and the low half of the third a signed index from -4 to 3. The other
registers are random. That goes for vector registers too, and for the rounding mode.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass

#: Where the answers of the conditions go, from the pointer onwards.
ANSWERS = 128


@dataclass(frozen=True)
class Sample:
    name: str
    #: The instruction this sample is about.
    about: str
    code: tuple[str, ...]
    #: More code, which stores the answers of the conditions.
    answers: tuple[str, ...] = ()
    #: Why the lifter has to refuse some instruction here, if it has to.
    refused: str = ""
    #: Only a processor can judge it. Unicorn has no AVX, chooses NaNs in the way of the x87 unit, and has faults of its own.
    native: bool = False
    #: The result is an estimate, which the manual only wants to be close.
    close: bool = False
    #: The code uses addresses of 32 bits. The buffer is where they reach, and the upper halves of the pointer and of the index are random.
    short: bool = False


class _Names:
    """Numbers the samples of each instruction."""

    def __init__(self) -> None:
        self.used: dict[str, int] = {}

    def __call__(self, about: str, *code: str, answers: tuple[str, ...] = (), refused: str = "", **more: bool) -> Sample:
        word = ("refused_" if refused else "") + about.replace(".", "_").replace("-", "_")
        self.used[word] = number = self.used.get(word, 0) + 1
        return Sample(f"{word}_{number}", about, code, answers, refused, **more)


# --------------------------------------------------------------------- x86-64

WIDTHS = (8, 16, 32, 64)
_PTR = {8: "byte ptr", 16: "word ptr", 32: "dword ptr", 64: "qword ptr"}
#: Which flags each condition looks at: overflow, carry, zero, sign and parity.
_READS = {
    "o": "O", "no": "O", "b": "C", "ae": "C", "e": "Z", "ne": "Z", "be": "CZ", "a": "CZ", "s": "S", "ns": "S",
    "p": "P", "np": "P", "l": "SO", "ge": "SO", "le": "ZSO", "g": "ZSO",
}  # fmt: skip


def _r(name: str, width: int) -> str:
    """A register's name at some width: ``_r("a", 32)`` is ``eax``, ``_r("9", 8)`` is ``r9b``."""
    if name.isdigit():
        return f"r{name}{ {8: 'b', 16: 'w', 32: 'd', 64: ''}[width] }"
    return {8: f"{name}l", 16: f"{name}x", 32: f"e{name}x", 64: f"r{name}x"}[width]


def _m(width: int, address: str = "rdi") -> str:
    return f"{_PTR[width]} [{address}]"


#: Gives every flag a value, for instructions that keep or read some.
_BEFORE = "cmp r8, r10"
_INDEXED = "rdi + 4*rsi - 8"


#: Makes the samples of an instruction that sets flags.
_Judged = Callable[..., Iterator[Sample]]


def x86_64() -> Iterator[Sample]:
    s = _Names()

    def judged(about: str, *code: str, settled: str = "OCZSP", native: bool = False) -> Iterator[Sample]:
        """Look at every condition that the settled flags decide, and at none of the others."""
        asked = [c for c, flags in _READS.items() if set(flags) <= set(settled)]
        yield s(about, *code, answers=tuple(f"set{c} byte ptr [rdi + {ANSWERS + i}]" for i, c in enumerate(asked)), native=native)
        for c, flag in _READS.items():
            if flag not in settled and len(flag) == 1 and c[0] != "n" and c != "ae":
                yield s(about, *code, f"set{c} al", refused=f"undefined-flag-{flag}F")

    # Two operands, in every direction and with short and long constants.
    for op in "add sub adc sbb cmp and or xor test".split():
        first = [_BEFORE] if op in ("adc", "sbb") else []
        for w in WIDTHS:
            a, d, r9 = _r("a", w), _r("d", w), _r("9", w)
            long = {8: "0x5a", 16: "0x1234", 32: "0x89abcdef", 64: "0x12345678"}[w]
            yield from judged(op, *first, f"{op} {a}, {d}")
            yield from judged(op, *first, f"{op} {_m(w, _INDEXED)}, {r9}")
            yield from judged(op, *first, f"{op} {r9}, -3")
            yield from judged(op, *first, f"{op} {d}, {long}")
            yield from judged(op, *first, f"{op} {_m(w, 'rdi + 1')}, {long}")
            yield from judged(op, *first, f"{op} {a}, {long}")  # an opcode that only the accumulator has
            if op != "test":
                yield from judged(op, *first, f"{op} {r9}, {_m(w, _INDEXED)}")
                yield from judged(op, *first, f"{op} {_m(w)}, 5")
        for operands in ("ah, dl", "al, dh", "ch, ah", "dh, 0x7f", "byte ptr [rdi + 2], dh", *(["ch, byte ptr [rdi + 7]"] if op != "test" else [])):
            yield from judged(op, *first, f"{op} {operands}")
    # Two registers in the encoding whose second operand could be in memory. The assembler has no way to ask for it.
    for number, op in enumerate("add or adc sbb and sub xor cmp".split()):
        for w, registers in ((64, 0xC2), (32, 0xC2), (16, 0xC2), (8, 0xC2), (8, 0xC6), (8, 0xE2), (8, 0xE6)):
            code = (*{16: (0x66,), 64: (0x48,)}.get(w, ()), 8 * number + (2 if w == 8 else 3), registers)
            yield from judged(op, *([_BEFORE] if op in ("adc", "sbb") else []), f".byte {', '.join(map(hex, code))}")
    # A register against itself: compilers make zero, or test for it, this way.
    for code in ("xor eax, eax", "sub edx, edx", "and rax, rax", "cmp eax, eax"):
        yield from judged(code.split()[0], code)
    yield from judged("sbb", _BEFORE, "sbb eax, eax")

    for op in "inc dec neg not".split():
        for w in WIDTHS:
            yield from judged(op, _BEFORE, f"{op} {_r('d', w)}")
            yield from judged(op, _BEFORE, f"{op} {_m(w, _INDEXED)}")
        yield from judged(op, _BEFORE, f"{op} ah")

    for op in "shl shr sar rol ror".split():
        for w in WIDTHS:
            mask = 63 if w == 64 else 31
            for count in sorted({1, 2, 7, w - 1, w, w + 1}):
                kept = count & mask
                settled = "OCZSP" if kept <= 1 else "ZSP" if op in ("shl", "shr") and kept >= w else "CZSP"
                yield from judged(op, _BEFORE, f"{op} {_r('a', w)}, {count}", settled=settled)
            yield from judged(op, _BEFORE, f"{op} {_m(w, _INDEXED)}, 1")
            yield from judged(op, _BEFORE, f"{op} {_m(w)}, 3", settled="CZSP")
            settled = "ZSP" if w < 32 and op in ("shl", "shr") else "CZSP"
            yield from judged(op, _BEFORE, f"{op} {_r('d', w)}, cl", settled=settled)
            yield from judged(op, _BEFORE, f"{op} {_m(w)}, cl", settled=settled)
        yield from judged(op, _BEFORE, f"{op} ah, 1")
        yield from judged(op, _BEFORE, f"{op} ch, 3", settled="CZSP")
        yield from judged(op, _BEFORE, f"{op} dh, cl", settled="ZSP" if op in ("shl", "shr") else "CZSP")

    yield from _x86_long_shifts(judged)
    yield from _x86_divisions(s, judged)
    yield from _x86_single_bits(judged)

    for w in WIDTHS:
        for op in ("mul", "imul"):
            yield from judged(op, f"{op} {_r('d', w)}", settled="OC")
            yield from judged(op, f"{op} {_m(w, _INDEXED)}", settled="OC")
    for op in ("mul", "imul"):
        yield from judged(op, f"{op} dh", settled="OC")
    for w in WIDTHS[1:]:
        for operands in (f"{_r('a', w)}, {_r('d', w)}", f"{_r('9', w)}, {_m(w)}"):
            yield from judged("imul", f"imul {operands}", settled="OC")
            for constant in ("-7", "0x1234"):
                yield from judged("imul", f"imul {operands}, {constant}", settled="OC")

    for w in WIDTHS:
        a, d = _r("a", w), _r("d", w)
        for operands in (f"{a}, {d}", f"{a}, {_m(w, _INDEXED)}", f"{_m(w, _INDEXED)}, {d}", f"{a}, -2", f"{_m(w, 'rdi + 3')}, 0x7b"):
            yield s("mov", f"mov {operands}")
        yield s("mov", f"mov.s {a}, {d}")  # as in the comment about two registers above
        yield s("xchg", f"xchg {a}, {d}")
        yield s("xchg", f"xchg {_r('9', w)}, {_r('c', w)}")
    for operands in ("ah, dl", "dl, ah", "ah, dh", "byte ptr [rdi], ah", "ah, byte ptr [rdi + 5]", "ch, 9", "rax, rsp"):
        yield s("mov", f"mov {operands}")
    for operands in ("ah, dl", "dl, ah", "ah, dh"):
        yield s("mov", f"mov.s {operands}")
    # Constants for registers, in the encoding that is meant for memory.
    for code in ("0x66, 0xc7, 0xc2, 0x34, 0x92", "0xc7, 0xc2, 0x34, 0x12, 0, 0x80", "0xc6, 0xc2, 0x7b", "0xc6, 0xc6, 0x7b"):
        yield s("mov", f".byte {code}")
    yield s("xchg", "xchg al, ah")
    yield s("xchg", "xchg dh, ah")
    yield s("xchg", "xchg ah, dl")
    for w in WIDTHS:
        yield s("xchg", f"xchg {_m(w, _INDEXED)}, {_r('d', w)}")
        for operands in (f"{_r('a', w)}, {_r('d', w)}", f"{_r('c', w)}, {_r('c', w)}", f"{_m(w, _INDEXED)}, {_r('d', w)}"):
            yield from judged("xadd", f"xadd {operands}")
    yield s("xchg", "xchg byte ptr [rdi + 9], ah")
    for w in (8, 16, 64):  # what VEX makes of 32 bits is wrong, so the lifter refuses it
        for place in (_r("d", w), _r("a", w), _m(w, _INDEXED)):
            yield from judged("cmpxchg", f"cmpxchg {place}, {_r('c', w)}")
            # A random number is hardly ever equal to another one.
            yield from judged("cmpxchg", f"mov {_r('a', w)}, {place}", f"cmpxchg {place}, {_r('c', w)}")
    for operands in ("dl, ch", "dh, cl", "dh, ch", "ah, cl", "byte ptr [rdi + 9], ch"):
        yield from judged("cmpxchg", f"cmpxchg {operands}")
        yield from judged("cmpxchg", f"mov al, {operands.partition(',')[0]}", f"cmpxchg {operands}")
    for operands in ("ah, dl", "dl, ah", "ch, dh", "byte ptr [rdi + 9], ah"):
        yield from judged("xadd", f"xadd {operands}")
    yield s("movabs", "movabs rax, 0x123456789abcdef0")
    for op in ("movzx", "movsx"):
        for wide in (16, 32, 64):
            for narrow in (n for n in (8, 16) if n < wide):
                yield s(op, f"{op} {_r('a', wide)}, {_r('d', narrow)}")
                yield s(op, f"{op} {_r('9', wide)}, {_m(narrow, _INDEXED)}")
        yield s(op, f"{op} eax, dh")
        yield s(op, f"{op} cx, ah")
    yield s("movsxd", "movsxd rax, edx")
    yield s("movsxd", f"movsxd rax, {_m(32, _INDEXED)}")
    for target in ("rax", "eax"):
        for address in ("rdi + 4*rsi + 8", "rdx + 8*rcx - 100", "rdx", "4*rdx + 0x12345", "rip + table", "rsp + 8", "r9 + r10"):
            yield s("lea", f"lea {target}, [{address}]")
    for address in ("rdi + 4*rsi + 8", "rdx - 1", "rip + table", "8*r9"):
        yield s("lea", f"lea ax, [{address}]")
    yield s("bswap", "bswap eax")
    yield s("bswap", "bswap r9")
    for op in "cbw cwde cdqe cwd cdq cqo".split():
        yield s(op, op)
    for code in ("eax, dword ptr", "rax, qword ptr", "al, byte ptr"):
        yield s("mov", f"mov {code} [rip + table + 4]")
    # Addresses of 32 bits.
    for about, *code in (
        ("mov", "mov eax, dword ptr [edi + 4*esi + 8]"),
        ("mov", "mov word ptr [edi - 2], dx"),
        ("mov", "mov rax, qword ptr [edi]"),
        ("add", "add qword ptr [edi + esi], rdx"),
        ("movsx", "movsx ecx, byte ptr [edi + 5]"),
        ("imul", "imul r9, qword ptr [edi + 8*esi - 32], 3"),
        ("push", "push qword ptr [edi]", "pop qword ptr [edi + 16]"),
        ("bts", "bts dword ptr [edi], 7"),
        ("lea", "lea rax, [edi + 8*edx - 100]"),
        ("lea", "lea eax, [r9d + r10d]"),
        ("lea", "lea ax, [4*edx + 0x12345]"),
        ("lea", "lea r11, [edx - 1]"),
        ("lea", "lea rax, fs:[rdi + 1]"),  # the address within the segment
        ("pop", "push rdx", "push rcx", "pop word ptr [edi + 2*esi]", "add rsp, 6", "pop rax"),
        ("movdqu", "movdqu xmm1, xmmword ptr [edi + 3]"),
        ("movups", "movups xmmword ptr [edi + 2*esi + 5], xmm2"),
        ("movss", "movss xmm2, dword ptr [edi + 4*esi]"),
        ("paddd", "and rdi, -16", "paddd xmm3, xmmword ptr [edi]"),
        ("movaps", "and rdi, -16", "movaps xmmword ptr [edi + 32], xmm1"),
    ):
        yield s(about, *code, short=True)

    yield s(
        "push",
        "push rdx",
        "push 5",
        "push -5",
        "push 0x12345678",
        "push -0x1000",
        "push qword ptr [rdi]",
        "push rsp",
        "pop rax",
        "pop rcx",
        "pop r8",
        "pop r9",
        "pop r10",
        "pop qword ptr [rdi + 8]",
        "pop r11",
    )
    yield s("pop", "push rdx", "push rcx", "pop qword ptr [rsp]", "pop rax")
    yield s("push", "push dx", "push word ptr [rdi]", "push r9w", "pop ax", "pop word ptr [rdi + 8]", "pop r11w")
    yield s("push", ".byte 0x66, 0x68, 0x34, 0x92", ".byte 0x66, 0x6a, 0xfe", "pop ax", "pop cx")
    yield s("push", ".byte 0xff, 0xf2", ".byte 0x66, 0xff, 0xf1", "pop ax", "pop rcx")
    yield s("pop", "push dx", "push cx", "push r8w", "push r9w", "pop word ptr [rsp + 4]", "pop ax", "add rsp, 4")
    yield s("pop", "push rdx", "push rcx", ".byte 0x8f, 0xc0", ".byte 0x66, 0x8f, 0xc1", ".byte 0x66, 0x8f, 0xc3", "pop dx", "pop r8w")
    yield s("leave", "push rbp", "mov rbp, rsp", "sub rsp, 32", "mov qword ptr [rbp - 8], rdx", "mov eax, dword ptr [rsp + 24]", "leave")
    yield s("ret", "push rdx", "add rsp, 8")
    for size in (0, 8, 16, 0x7FF8):  # also takes away what the caller has pushed
        yield s("ret", "mov eax, edx", f"ret {size}")

    yield from judged("stc", _BEFORE, "stc")
    yield from judged("clc", _BEFORE, "clc")
    yield from judged("cmc", _BEFORE, "cmc")

    # Carries that travel from one instruction to the next.
    yield from judged("adc", "add rax, rdx", "adc rcx, r8", "adc r9, 0")
    yield from judged("sbb", "sub eax, edx", "sbb ecx, r8d", "sbb r9d, 0")
    yield from judged("adc", "cmp eax, edx", "inc r9d", "adc ecx, 0")
    yield from judged("adc", "stc", "adc eax, edx")
    yield from judged("sbb", "bt rdx, 17", "sbb eax, eax")
    yield from judged("rol", "add al, dl", "rol ecx, 3", "adc r9d, 1")
    yield from judged("dec", "shr eax, 1", "dec ecx", "adc r9d, r8d")

    for c in _READS:
        for w in WIDTHS[1:]:
            yield s(f"cmov{c}", f"cmp {_r('8', w)}, {_r('d', w)}", f"cmov{c} {_r('a', w)}, {_r('c', w)}")
        for w in WIDTHS[1:]:
            yield s(f"cmov{c}", "test r8d, edx", f"cmov{c} {_r('a', w)}, {_m(w)}")
        for code in ("cmp eax, edx", "cmp al, dl", "test r9, r9", "sub rax, rdx", "dec cx", "add r9d, edx"):
            yield s(f"j{c}", _BEFORE, code, f"j{c} 1f", "mov r11d, 1", "ret", "1:", "mov r11d, 2")
        yield s(f"j{c}", "cmp eax, edx", f"{{disp32}} j{c} 1f", "mov r11d, 1", "ret", "1:", "mov r11d, 2")
        yield s(f"set{c}", "cmp ax, dx", f"set{c} al", f"set{c} dh", f"set{c} r9b")
    yield s("jmp", "jmp 1f", "mov eax, 2", "ret", "1:", "mov eax, 3")
    yield s("jmp", "jmp 2f", "1: jmp 3f", "2: jmp 1b", "3:")
    yield s("jmp", "{disp32} jmp 1f", "mov eax, 2", "ret", "1:", "mov eax, 3")
    for code in ("and ecx, 1", "shl rcx, 40", "mov ecx, ecx"):  # sometimes zero, never zero with a low half that is, and hardly ever
        yield s("jrcxz", code, "jrcxz 1f", "mov r11d, 1", "ret", "1:", "mov r11d, 2")
    # Flags that one block sets and others test, along different ways.
    yield s("jb", "cmp eax, edx", "je 1f", "jb 2f", "mov r9d, 1", "ret", "1:", "mov r9d, 2", "ret", "2:", "mov r9d, 3")
    yield s("jg", "test sil, 1", "je 1f", "cmp eax, edx", "jmp 2f", "1:", "add r8, r9", "2:", "setg cl", "jg 3f", "mov r10d, 5", "3:")
    yield s("jns", "mov ecx, esi", "xor eax, eax", "1:", "lea eax, [rax + 2*rax + 1]", "dec ecx", "jns 1b")
    yield s("jne", "mov ecx, esi", "xor eax, eax", "1:", "add eax, dword ptr [rdi + 4*rcx]", "sub rcx, 1", "jae 1b")

    padding = "nop word ptr cs:[rax + rax]"
    registers = ("nop eax", "nop cx", "nop r9")
    for code in (
        "nop",
        "nop dword ptr [rax + rax]",
        "nop word ptr [rax + rax]",
        *registers,
        padding,
        f"data16 {padding}",
        "data16 nop",
        "xchg ax, ax",
        "endbr64",
    ):
        yield s("endbr64" if code == "endbr64" else "nop", code, "mov eax, edx")
    yield s("ret", "mov eax, edx", ".byte 0xf3, 0xc3")  # "repz ret", as older compilers wrote it

    yield from _x86_vectors(s)
    yield from _x86_avx(s)

    for reason, *code in (
        ("lock-add", "lock add dword ptr [rdi], eax"),
        ("lock-xadd", "lock xadd dword ptr [rdi], eax"),
        ("bit-of-the-stack-pointer", "bt rsp, rdx"),
        ("bit-of-the-stack-pointer", "bts rdx, rsp"),
        # Prefixes that have no business there. Both decoders read past them, and the processor takes none of the first three.
        ("shlx-with-prefix", ".byte 0x66", "shlx eax, edx, ecx"),
        ("vaddps-with-prefix", ".byte 0xf3", "vaddps xmm0, xmm0, xmm1"),
        ("vpaddd-with-prefix", ".byte 0x66", "vpaddd ymm0, ymm0, ymm1"),
        ("shld-with-prefix", ".byte 0xf2", "shld eax, edx, 3"),
        ("add-with-prefix", ".byte 0x66", "add rax, rdx"),
        ("pdep", "pdep eax, edx, ecx"),
        ("undecodable", "xlatb"),  # VEX does not know it
        ("rep-stosb", "xor ecx, ecx", "rep stosb"),
        ("stosb", "stosb"),
        ("mov-with-special-register", "mov eax, ds"),
        ("mov-with-special-register", "mov rax, cr0"),
        ("indirect-jump", "jmp rax"),
        ("indirect-jump", "jmp qword ptr [rdi]"),
        ("call", "call rax"),
        ("syscall", "syscall"),
        ("cpuid", "cpuid"),
        ("rdtsc", "rdtsc"),
        ("cmpxchg", "cmpxchg dword ptr [rdi], ecx"),
        ("lock-cmpxchg", "lock cmpxchg qword ptr [rdi], rcx"),
        ("fld", "fld qword ptr [rdi]"),
        ("load-from-fixed-address", "mov eax, dword ptr [rip + cell]"),
        ("store-to-fixed-address", "mov dword ptr [rip + cell], eax"),
        ("pushfq", "pushfq", "pop rax"),
        ("std", "std"),
        ("int3", "int3"),
        ("ud2", "ud2"),
        ("undefined-flag-CF", "setb al"),
        ("undefined-flag-CF", "adc eax, edx"),
        ("undefined-flag-CF", "inc eax", "setb al"),
        ("undefined-flag-ZF", "imul eax, edx", "sete al"),
        ("undefined-flag-OF", "shl eax, 2", "seto al"),
        ("undefined-flag-OF", "cmp eax, edx", "shl eax, cl", "seto al"),
        ("undefined-flag-CF", "shl eax, cl", "setb al"),
        ("undefined-flag-CF", "cmp eax, edx", "shl ax, cl", "setb al"),
        ("undefined-flag-ZF", "test esi, esi", "je 1f", "imul ecx, edx", "cmp eax, edx", "1:", "imul ecx, edx", "jb 2f", "dec ecx", "2:", "jbe 1b"),
    ):
        yield s(reason, *code, refused=reason)


def _x86_long_shifts(judged: _Judged) -> Iterator[Sample]:
    """Rotations through the carry flag, and shifts that take their new bits from a second register."""
    for op in ("rcl", "rcr"):
        for w in WIDTHS:
            for count in sorted({1, 2, 7, w - 1, w, w + 1, 31}):
                yield from judged(op, _BEFORE, f"{op} {_r('a', w)}, {count}", settled="OCZSP" if count & (63 if w == 64 else 31) == 1 else "CZSP")
            yield from judged(op, _BEFORE, f"{op} {_m(w, _INDEXED)}, 1")
            for operands in (f"{_m(w)}, 3", f"{_r('d', w)}, cl", f"{_m(w)}, cl"):
                yield from judged(op, _BEFORE, f"{op} {operands}", settled="CZSP")
        yield from judged(op, _BEFORE, f"{op} ah, 1")
        yield from judged(op, _BEFORE, f"{op} ch, 3", settled="CZSP")
        yield from judged(op, _BEFORE, f"{op} dh, cl", settled="CZSP")
    for op in ("shld", "shrd"):
        for w in WIDTHS[1:]:
            for count in sorted({0, 1, 2, w // 2, w - 1, *((16, 17, 31) if w == 16 else ())}):
                settled = "" if w == 16 and count > 16 else "OCZSP" if count <= 1 else "CZSP"
                yield from judged(op, _BEFORE, f"{op} {_r('a', w)}, {_r('9', w)}, {count}", settled=settled)
            yield from judged(op, _BEFORE, f"{op} {_m(w, _INDEXED)}, {_r('d', w)}, 5", settled="CZSP")
            # Beyond 16, a word is no longer defined, and neither are the flags.
            for operands in (f"{_r('a', w)}, {_r('d', w)}, cl", f"{_m(w)}, {_r('9', w)}, cl"):
                yield from judged(op, _BEFORE, f"{op} {operands}", settled="" if w == 16 else "CZSP")
    # These have a separate target, and keep the flags.
    for w in WIDTHS[2:]:
        a, d, c, e = _r("a", w), _r("d", w), _r("c", w), _r("9", w)
        for op in ("sarx", "shlx", "shrx"):
            for operands in (f"{a}, {d}, {c}", f"{e}, {_m(w, _INDEXED)}, {d}"):
                yield from judged(op, _BEFORE, f"{op} {operands}", native=True)
        for count in (0, 1, 7, w - 1, w, 255):
            yield from judged("rorx", _BEFORE, f"rorx {a}, {d}, {count}", native=True)
        yield from judged("rorx", _BEFORE, f"rorx {e}, {_m(w, _INDEXED)}, 11", native=True)


def _x86_divisions(s: _Names, judged: _Judged) -> Iterator[Sample]:
    """The tests leave out the states in which the quotient does not fit, and try those on their own."""
    for w in WIDTHS:
        high, *divisors = ("ah", "cl", "ch") if w == 8 else (_r("d", w), _r("c", w))
        for place in (*divisors, _m(w, "rdi + 6")):
            yield s("div", f"div {place}")
            yield s("idiv", f"idiv {place}")
            # As compilers write it, for a dividend that is no wider than the divisor.
            yield s("div", f"xor {high}, {high}", f"div {place}")
            yield s("idiv", {8: "cbw", 16: "cwd", 32: "cdq", 64: "cqo"}[w], f"idiv {place}")
    for op in ("div", "idiv"):
        yield from judged(op, "movzx eax, al", "cdq", f"{op} ecx", settled="")


def _x86_single_bits(judged: _Judged) -> Iterator[Sample]:
    """Bits that an instruction finds, or that it gets at by their number."""
    for op in ("bt", "btc", "btr", "bts"):
        for operands in ("ax, 3", "edx, 31", "rdx, 63", "r9d, 37", "rcx, 5", "ax, dx", "ecx, r9d", "r9, rax", "rdx, rdx"):
            yield from judged(op, _BEFORE, f"{op} {operands}", settled="CZ")
        for w in WIDTHS[1:]:
            # The number of the bit can lead away from the operand, in both directions. Here it is from 0 to 7 first, then from -4 to 3, then larger.
            number = {16: "dx", 32: "edx", 64: "rdx"}[w]
            yield from judged(op, _BEFORE, f"{op} {_m(w)}, {w - 3}", settled="CZ")
            yield from judged(op, _BEFORE, f"{op} {_m(w)}, {({16: 'si', 32: 'esi', 64: 'rsi'})[w]}", settled="CZ")
            yield from judged(op, _BEFORE, "movsxd rdx, edx", f"{op} {_m(w)}, {number}", settled="CZ")
            yield from judged(op, "movsxd rdx, edx", "shl rdx, 6", "lea rdx, [rdx + 8*rsi + 3]", _BEFORE, f"{op} {_m(w)}, {number}", settled="CZ")
    for w in WIDTHS[1:]:
        a, d, c = _r("a", w), _r("d", w), _r("c", w)
        # An emulator without the newer two takes them for the older two, as a processor would.
        for op, settled, native in (("bsf", "Z", False), ("bsr", "Z", False), ("popcnt", "OCZSP", False), ("tzcnt", "CZ", True), ("lzcnt", "CZ", True)):
            yield from judged(op, _BEFORE, f"{op} {a}, {d}", settled=settled, native=native)
            yield from judged(op, _BEFORE, f"{op} {c}, {_m(w, _INDEXED)}", settled=settled, native=native)
            yield from judged(op, _BEFORE, f"{op} {a}, {a}", settled=settled, native=native)
            yield from judged(op, f"and {d}, {c}", f"and {d}, {_r('9', w)}", f"{op} {a}, {d}", settled=settled, native=native)
            if native:
                yield from judged(op, f"and {d}, 0", f"{op} {a}, {d}", settled=settled, native=native)
    for w in WIDTHS[2:]:
        a, d, c, e = _r("a", w), _r("d", w), _r("c", w), _r("9", w)
        for operands in (f"{a}, {d}, {c}", f"{e}, {d}, {_m(w, _INDEXED)}"):
            yield from judged("andn", _BEFORE, f"andn {operands}", settled="OCZS", native=True)
        for op in ("blsr", "blsi", "blsmsk"):
            for operands in (f"{a}, {d}", f"{e}, {_m(w, _INDEXED)}"):
                yield from judged(op, _BEFORE, f"{op} {operands}", settled="OCZS", native=True)
            yield from judged(op, f"and {d}, 0", f"{op} {a}, {d}", settled="OCZS", native=True)
        for operands in (f"{a}, {d}, {c}", f"{e}, {_m(w, _INDEXED)}, {c}"):
            yield from judged("bextr", _BEFORE, f"bextr {operands}", settled="OCZ", native=True)
            # A random start and length are nearly always too large.
            yield from judged("bextr", f"and {c}, 0x1f1f", f"bextr {operands}", settled="OCZ", native=True)


# ............................................................. x86-64 vectors

_WIDE = {16: "xmmword ptr", 32: "ymmword ptr", 8: "qword ptr", 4: "dword ptr", 2: "word ptr", 1: "byte ptr"}

#: Vector instructions that combine two registers, by the number of bytes that memory can supply in place of the second.
_COMBINE = {
    16: """
        paddb paddw paddd paddq paddsb paddsw paddusb paddusw psubb psubw psubd psubq psubsb psubsw psubusb psubusw
        pmullw pmulld pmulhw pmulhuw pmuludq pmuldq pmulhrsw pmaddwd pmaddubsw
        pand pandn por pxor andps andpd andnps andnpd orps orpd xorps xorpd
        pcmpeqb pcmpeqw pcmpeqd pcmpeqq pcmpgtb pcmpgtw pcmpgtd pcmpgtq
        pminub pminuw pminud pminsb pminsw pminsd pmaxub pmaxuw pmaxud pmaxsb pmaxsw pmaxsd
        pavgb pavgw psadbw pshufb psignb psignw psignd phaddw phaddd phaddsw phsubw phsubd phsubsw
        packsswb packssdw packuswb packusdw punpcklbw punpcklwd punpckldq punpcklqdq punpckhbw punpckhwd punpckhdq punpckhqdq
        unpcklps unpcklpd unpckhps unpckhpd""",
}
_COMBINE_FLOATS = {
    16: "addps addpd subps subpd mulps mulpd divps divpd minps minpd maxps maxpd addsubps addsubpd haddps haddpd hsubps hsubpd",
    8: "addsd subsd mulsd divsd minsd maxsd sqrtsd cvtsd2ss",
    4: "addss subss mulss divss minss maxss sqrtss cvtss2sd",
}
#: The same for instructions that read one register and write another.
_CONVERT = {
    16: "pabsb pabsw pabsd movshdup movsldup",
    8: "movddup pmovzxbw pmovsxbw pmovzxwd pmovsxwd pmovzxdq pmovsxdq",
    4: "pmovzxbd pmovsxbd pmovzxwq pmovsxwq",
    2: "pmovzxbq pmovsxbq",
}
_CONVERT_FLOATS = {
    16: "sqrtps sqrtpd cvtdq2ps cvtps2dq cvttps2dq cvtpd2ps cvtpd2dq cvttpd2dq",
    8: "cvtdq2pd cvtps2pd",
}
#: What the bits of a constant choose, tried in enough ways that each choice is made once.
_CHOICES = (0x00, 0x1B, 0xE4, 0x39, 0x93, 0x4E, 0xFF)
_PREDICATES = "eq lt le unord neq nlt nle ord".split()


def _x86_vectors(s: _Names) -> Iterator[Sample]:
    """Every operand of 16 bytes in memory has to be aligned here, except for the moves that say otherwise.

    Unicorn 2.1.4 gets some of these wrong: ``pshufb`` overwrites the upper half of the ymm register,
    and additions within a register go wrong if both operands are the same one.
    """

    def aligned(size: int) -> list[str]:
        return ["and rdi, -16"] if size == 16 else []

    for op, size in (("rcpps", 16), ("rsqrtps", 16), ("rcpss", 4), ("rsqrtss", 4)):
        yield s(op, f"{op} xmm1, xmm2", native=True, close=True)
        yield s(op, *aligned(size), f"{op} xmm3, {_WIDE[size]} [rdi]", native=True, close=True)
    for op in ("cvtpi2ps", "cvtpi2pd"):  # with a register, it would be one of the x87 unit
        yield s(op, f"{op} xmm1, qword ptr [rdi + 1]", native=True)

    for table, native in ((_COMBINE, False), (_COMBINE_FLOATS, True), (_CONVERT, False), (_CONVERT_FLOATS, True)):
        for size, names in table.items():
            for op in names.split():
                alone = native or op == "pshufb"
                yield s(op, f"{op} xmm1, xmm2", native=alone)
                yield s(op, f"{op} xmm9, xmm9", native=alone or op.startswith("ph"))
                yield s(op, *aligned(size), f"{op} xmm3, {_WIDE[size]} [rdi]", native=alone)

    for op, width in (("psllw", 16), ("pslld", 32), ("psllq", 64), ("psrlw", 16), ("psrld", 32), ("psrlq", 64), ("psraw", 16), ("psrad", 32)):
        for amount in (0, 1, width // 2, width - 1, width, 255):
            yield s(op, f"{op} xmm1, {amount}")
        # A random amount is nearly always too large.
        yield s(op, f"{op} xmm1, xmm2")
        yield s(op, "movd xmm2, esi", f"{op} xmm1, xmm2")
        yield s(op, "and rdi, -16", f"{op} xmm1, xmmword ptr [rdi]")
        yield s(op, "and rdi, -16", "mov qword ptr [rdi], rsi", f"{op} xmm1, xmmword ptr [rdi]")
    for op in ("pslldq", "psrldq"):
        for amount in (0, 1, 8, 15, 16, 255):
            yield s(op, f"{op} xmm1, {amount}")

    for op in ("pshufd", "pshuflw", "pshufhw", "shufps", "shufpd", "pblendw", "blendps", "blendpd"):
        for choice in _CHOICES if op != "shufpd" and op != "blendpd" else range(4):
            yield s(op, f"{op} xmm1, xmm2, {choice}")
        yield s(op, "and rdi, -16", f"{op} xmm3, xmmword ptr [rdi], {2 if op.endswith('pd') else 0x6C}")
    for amount in (0, 1, 7, 15, 16, 17, 31, 32, 255):
        yield s("palignr", f"palignr xmm1, xmm2, {amount}")
    yield s("palignr", "and rdi, -16", "palignr xmm3, xmmword ptr [rdi], 5")
    for op in ("pblendvb", "blendvps", "blendvpd"):
        yield s(op, f"{op} xmm1, xmm2, xmm0")
        yield s(op, "and rdi, -16", f"{op} xmm1, xmmword ptr [rdi], xmm0")

    # Moves. Here the names say whether an address has to be aligned.
    for op in "movdqa movdqu movaps movups movapd movupd".split():
        first = [] if "u" in op.removeprefix("mov") else ["and rdi, -16"]
        yield s(op, f"{op} xmm1, xmm2")
        yield s(op, *first, f"{op} xmm1, xmmword ptr [rdi + 16]")
        yield s(op, *first, f"{op} xmmword ptr [rdi - 32], xmm2")
    yield s("lddqu", "lddqu xmm1, xmmword ptr [rdi + 1]")
    for code in ("xmm1, edx", "edx, xmm1", "xmm1, dword ptr [rdi]", "dword ptr [rdi], xmm1"):
        yield s("movd", f"movd {code}")
    for code in ("xmm1, rdx", "rdx, xmm1", "xmm1, xmm2", "xmm1, qword ptr [rdi]", "qword ptr [rdi], xmm1"):
        yield s("movq", f"movq {code}")
    # Between two registers, a move can also have the encoding of a store. Compilers do not write it, and VEX gets three of them wrong.
    for op in "movq movups movupd movdqu movdqa movaps movapd movss movsd".split():
        yield s(op, f"{op}.s xmm1, xmm2", f"{op} xmm3, xmm1")
    # The other encoding of a move from and to memory, which is the one between a vector register and a general one.
    yield s("movq", ".byte 0x66, 0x48, 0x0f, 0x7e, 0x0f", ".byte 0x66, 0x48, 0x0f, 0x6e, 0x57, 0x08")
    for op, size in (("movss", 4), ("movsd", 8)):
        for code in (f"xmm1, {_WIDE[size]} [rdi + 5]", f"{_WIDE[size]} [rdi + 5], xmm1", "xmm1, xmm2"):
            yield s(op, f"{op} {code}")
    for op in "movlps movhps movlpd movhpd".split():
        yield s(op, f"{op} xmm1, qword ptr [rdi + 3]")
        yield s(op, f"{op} qword ptr [rdi + 3], xmm1")
    for op in ("movhlps", "movlhps"):
        yield s(op, f"{op} xmm1, xmm2")
    for op in "pmovmskb movmskps movmskpd".split():
        yield s(op, f"{op} edx, xmm1")
    for op, size, whole, lanes in (
        ("pextrb", 1, "edx", 16),
        ("pextrw", 2, "edx", 8),
        ("pextrd", 4, "edx", 4),
        ("pextrq", 8, "rdx", 2),
        ("extractps", 4, "edx", 4),
    ):
        for lane in sorted({0, 1, lanes - 1, lanes}):
            yield s(op, f"{op} {whole}, xmm1, {lane}")
        yield s(op, f"{op} {_WIDE[size]} [rdi + 1], xmm1, {lanes - 1}")
    for op, size, whole, lanes in (("pinsrb", 1, "edx", 16), ("pinsrw", 2, "edx", 8), ("pinsrd", 4, "edx", 4), ("pinsrq", 8, "rdx", 2)):
        for lane in sorted({0, 1, lanes - 1, lanes}):
            yield s(op, f"{op} xmm1, {whole}, {lane}")
        yield s(op, f"{op} xmm1, {_WIDE[size]} [rdi + 1], {lanes - 1}")

    # Floating point: comparisons, and conversions from and to integers.
    for kind, size in (("ps", 16), ("pd", 16), ("ss", 4), ("sd", 8)):
        for predicate in _PREDICATES:
            op = f"cmp{predicate}{kind}"
            yield s(op, f"{op} xmm1, xmm2", native=True)
            yield s(op, *aligned(size), f"{op} xmm3, {_WIDE[size]} [rdi]", native=True)
    for op, size in (("ucomiss", 4), ("comiss", 4), ("ucomisd", 8), ("comisd", 8)):
        for second in ("xmm2", "xmm1", f"{_WIDE[size]} [rdi]"):
            answers = tuple(f"set{c} byte ptr [rdi + {ANSWERS + i}]" for i, c in enumerate(_READS))
            yield s(op, _BEFORE, f"{op} xmm1, {second}", answers=answers, native=True)
    for kind, size in (("ss", 4), ("sd", 8)):
        for source in ("edx", "rdx", "dword ptr [rdi]", "qword ptr [rdi]"):
            yield s(f"cvtsi2{kind}", f"cvtsi2{kind} xmm1, {source}", native=True)
        for op in (f"cvt{kind}2si", f"cvtt{kind}2si"):
            for target in ("edx", "rdx"):
                yield s(op, f"{op} {target}, xmm1", native=True)
                yield s(op, f"{op} {target}, {_WIDE[size]} [rdi]", native=True)

    # How compilers combine them.
    yield s("pxor", "pxor xmm0, xmm0", "movdqa xmm1, xmm0", "punpcklbw xmm2, xmm0", "paddd xmm1, xmm2", "movd eax, xmm1")
    yield s("movsd", "movsd xmm0, qword ptr [rdi]", "movhpd xmm0, qword ptr [rdi + 8]", "addpd xmm0, xmm0", "movlpd qword ptr [rdi], xmm0", native=True)
    yield s("movdqu", "movdqu xmm0, xmmword ptr [rdi]", "mov dword ptr [rdi + 6], edx", "movdqu xmm1, xmmword ptr [rdi]", "movups xmmword ptr [rdi + 3], xmm0")


#: What only the AVX instructions have.
_COMBINE_MORE = "psllvd psllvq psrlvd psrlvq psravd"


def _x86_avx(s: _Names) -> Iterator[Sample]:
    """The encodings of AVX, with a separate target and with 256 bits. Memory does not have to be aligned, except for the moves that say so.

    An instruction that writes 128 bits clears the upper half of the ymm register.
    """
    sizes = (("xmm", 16), ("ymm", 32))
    for op in f"{_COMBINE[16]} {_COMBINE_MORE} {_COMBINE_FLOATS[16]}".split():
        for r, size in sizes:
            yield s(f"v{op}", f"v{op} {r}1, {r}2, {r}3", native=True)
            yield s(f"v{op}", f"v{op} {r}9, {r}9, {r}9", native=True)
            yield s(f"v{op}", f"v{op} {r}3, {r}4, {_WIDE[size]} [rdi]", native=True)
    for size in (8, 4):
        for op in _COMBINE_FLOATS[size].split():
            yield s(f"v{op}", f"v{op} xmm1, xmm2, xmm3", native=True)
            yield s(f"v{op}", f"v{op} xmm3, xmm4, {_WIDE[size]} [rdi]", native=True)

    # One operand. Some fill a wide register from a narrower one.
    for table in (_CONVERT, _CONVERT_FLOATS):
        for size, names in table.items():
            for op in names.split():
                shrinks = op.startswith(("cvtpd2", "cvttpd2"))
                wider = "xmm" if size < 16 and op != "movddup" else "ymm"
                yield s(f"v{op}", f"v{op} xmm1, xmm2", native=True)
                yield s(f"v{op}", f"v{op} xmm1, {_WIDE[size]} [rdi]", native=True)
                yield s(f"v{op}", f"v{op} {'xmm' if shrinks else 'ymm'}1, {wider}2", native=True)
                yield s(f"v{op}", f"v{op} {'xmm' if shrinks else 'ymm'}1, {_WIDE[32 if op == 'movddup' else 2 * size]} [rdi]", native=True)
    for op in ("vrcpps", "vrsqrtps"):
        for r, size in sizes:
            yield s(op, f"{op} {r}1, {r}2", native=True, close=True)
            yield s(op, f"{op} {r}1, {_WIDE[size]} [rdi]", native=True, close=True)
    for op in ("vrcpss", "vrsqrtss"):
        yield s(op, f"{op} xmm1, xmm2, xmm3", native=True, close=True)
        yield s(op, f"{op} xmm3, xmm4, dword ptr [rdi]", native=True, close=True)
    for kind, size in (("ss", 4), ("sd", 8)):
        for source in ("edx", "rdx", "dword ptr [rdi]", "qword ptr [rdi]"):
            yield s(f"vcvtsi2{kind}", f"vcvtsi2{kind} xmm1, xmm2, {source}", native=True)
        for op in (f"vcvt{kind}2si", f"vcvtt{kind}2si"):
            for target in ("edx", "rdx"):
                yield s(op, f"{op} {target}, xmm1", native=True)
                yield s(op, f"{op} {target}, {_WIDE[size]} [rdi]", native=True)

    for op in "vfmadd vfmsub vfnmadd vfnmsub vfmaddsub vfmsubadd".split():
        for order in (132, 213, 231):
            for kind, r, size in (("ps", "xmm", 16), ("ps", "ymm", 32), ("pd", "xmm", 16), ("pd", "ymm", 32), ("ss", "xmm", 4), ("sd", "xmm", 8)):
                if size < 16 and op in ("vfmaddsub", "vfmsubadd"):  # these add in every other lane
                    continue
                name = f"{op}{order}{kind}"
                yield s(name, f"{name} {r}1, {r}2, {r}3", native=True)
                yield s(name, f"{name} {r}1, {r}2, {_WIDE[size]} [rdi]", native=True)

    for op, width in (("vpsllw", 16), ("vpslld", 32), ("vpsllq", 64), ("vpsrlw", 16), ("vpsrld", 32), ("vpsrlq", 64), ("vpsraw", 16), ("vpsrad", 32)):
        for r, _ in sizes:
            for amount in (0, 1, width - 1, width, 255):
                yield s(op, f"{op} {r}1, {r}2, {amount}", native=True)
            yield s(op, f"{op} {r}1, {r}2, xmm3", native=True)
            yield s(op, "vmovd xmm3, esi", f"{op} {r}1, {r}2, xmm3", native=True)
            yield s(op, f"{op} {r}1, {r}2, xmmword ptr [rdi]", native=True)
            yield s(op, "mov qword ptr [rdi], rsi", f"{op} {r}1, {r}2, xmmword ptr [rdi]", native=True)

    for r, size in sizes:
        for op in ("vpshufd", "vpshuflw", "vpshufhw"):
            for choice in _CHOICES:
                yield s(op, f"{op} {r}1, {r}2, {choice}", native=True)
            yield s(op, f"{op} {r}1, {_WIDE[size]} [rdi], 0x6c", native=True)
        for op, choices in (("vshufps", _CHOICES), ("vshufpd", (0, 5, 10, 15)), ("vpalignr", (0, 1, 7, 15, 16, 17, 31, 32, 255))):
            for choice in choices:
                yield s(op, f"{op} {r}1, {r}2, {r}3, {choice}", native=True)
            yield s(op, f"{op} {r}1, {r}2, {_WIDE[size]} [rdi], 6", native=True)

        for op in "vmovdqa vmovdqu vmovaps vmovups vmovapd vmovupd".split():
            first = [] if "u" in op.removeprefix("vmov") else [f"and rdi, -{size}"]
            yield s(op, f"{op} {r}1, {r}2", native=True)
            yield s(op, f"{op}.s {r}1, {r}2", native=True)
            yield s(op, *first, f"{op} {r}1, {_WIDE[size]} [rdi + 32]", native=True)
            yield s(op, *first, f"{op} {_WIDE[size]} [rdi - 32], {r}2", native=True)
        yield s("vlddqu", f"vlddqu {r}1, {_WIDE[size]} [rdi + 1]", native=True)
        yield s("vpmovmskb", f"vpmovmskb edx, {r}1", native=True)
        for op in ("vmovmskps", "vmovmskpd"):
            yield s(op, f"{op} edx, {r}1", native=True)
        for op, narrow in (("vpbroadcastb", 1), ("vpbroadcastw", 2), ("vpbroadcastd", 4), ("vpbroadcastq", 8)):
            yield s(op, f"{op} {r}1, xmm2", native=True)
            yield s(op, f"{op} {r}1, {_WIDE[narrow]} [rdi + 3]", native=True)
        yield s("vbroadcastss", f"vbroadcastss {r}1, xmm2", native=True)
        yield s("vbroadcastss", f"vbroadcastss {r}1, dword ptr [rdi + 3]", native=True)
    yield s("vbroadcastsd", "vbroadcastsd ymm1, xmm2", native=True)
    yield s("vbroadcastsd", "vbroadcastsd ymm1, qword ptr [rdi + 3]", native=True)
    yield s("vbroadcastf128", "vbroadcastf128 ymm1, xmmword ptr [rdi + 3]", native=True)
    for op, size in (("vmovss", 4), ("vmovsd", 8)):
        for code in (f"xmm1, {_WIDE[size]} [rdi + 5]", f"{_WIDE[size]} [rdi + 5], xmm1", "xmm1, xmm2, xmm3"):
            yield s(op, f"{op} {code}", native=True)
        yield s(op, f"{op}.s xmm1, xmm2, xmm3", native=True)
    for code in ("xmm1, edx", "edx, xmm1", "xmm1, dword ptr [rdi]", "dword ptr [rdi], xmm1"):
        yield s("vmovd", f"vmovd {code}", native=True)
    for code in ("xmm1, rdx", "rdx, xmm1", "xmm1, xmm2", "xmm1, qword ptr [rdi]", "qword ptr [rdi], xmm1"):
        yield s("vmovq", f"vmovq {code}", native=True)
    yield s("vmovq", "vmovq.s xmm1, xmm2", native=True)
    # The encodings with W, which are between a vector register and a general one, or memory.
    yield s("vmovq", ".byte 0xc4, 0xe1, 0xf9, 0x7e, 0x0f", ".byte 0xc4, 0xe1, 0xf9, 0x6e, 0x57, 0x08", native=True)
    for op in ("vmovhlps", "vmovlhps"):
        yield s(op, f"{op} xmm1, xmm2, xmm3", native=True)
    for op in "vmovlps vmovhps vmovlpd vmovhpd".split():
        yield s(op, f"{op} xmm1, xmm2, qword ptr [rdi + 3]", native=True)
        yield s(op, f"{op} qword ptr [rdi + 3], xmm1", native=True)
    yield s("vzeroupper", "vzeroupper", native=True)
    yield s("vzeroall", "vzeroall", native=True)
    # An older instruction keeps the upper half, and a newer one clears it.
    yield s("vpaddd", "vpaddd ymm1, ymm2, ymm3", "paddd xmm1, xmm2", "vpaddd ymm3, ymm1, ymm1", "vpaddd xmm1, xmm1, xmm2", native=True)
    yield s("vaddps", "vaddps ymm1, ymm2, ymm3", "vzeroupper", "addps xmm1, xmm2", native=True)


# -------------------------------------------------------------------- AArch64

_CONDITIONS = "eq ne hs lo mi pl vs vc hi ls ge lt gt le".split()
_NZCV = "cmp x5, x6"


def _extends(width: int) -> Iterator[str]:
    """Every way in which ``add`` and its relatives extend their last register, with and without a shift."""
    for sign in "us":
        for shift, size in enumerate("bhw", start=2):
            yield f"w4, {sign}xt{size}"
            yield f"w4, {sign}xt{size} #{shift}"
        if width == 64:
            yield f"x4, {sign}xtx"
            yield f"x4, {sign}xtx #1"


#: The registers that an access can start from, and two steps by which to move them. The stack pointer has to stay a multiple of 16.
_BASES = (("x0", 12, -20), ("sp", -32, 48))


def _around(base: str, access: str) -> tuple[str, ...]:
    """The code for one access. By way of the stack pointer, it needs a frame."""
    return ("mov x12, sp", "sub sp, sp, #192", access, "mov sp, x12") if base == "sp" else (access,)


def aarch64() -> Iterator[Sample]:
    s = _Names()

    asked = tuple(line for i, c in enumerate(_CONDITIONS) for line in (f"cset w17, {c}", f"strb w17, [x0, #{ANSWERS + i}]"))

    def judged(about: str, *code: str) -> Sample:
        return s(about, *code, answers=asked)

    for r, w in (("w", 32), ("x", 64)):
        nine, a, b, c = (f"{r}{n}" for n in (9, 3, 4, 5))
        zero = f"{r}zr"
        for op in "add sub adds subs and orr eor bic orn eon ands bics".split():
            sets, sums = op in ("adds", "subs", "ands", "bics"), op[:3] in ("add", "sub")
            make = judged if sets else s
            yield make(op, f"{op} {nine}, {a}, {b}")
            for shift in ("lsl", "lsr", "asr") if sums else ("lsl", "lsr", "asr", "ror"):
                yield make(op, f"{op} {nine}, {a}, {b}, {shift} #1")
                yield make(op, f"{op} {nine}, {a}, {b}, {shift} #{w - 1}")
            yield make(op, f"{op} {nine}, {zero}, {b}, lsl #2")
            if sums:
                for constant in ("#0", "#1", "#4095", "#1, lsl #12", "#4095, lsl #12"):
                    yield make(op, f"{op} {nine}, {a}, {constant}")
                for extend in _extends(w):
                    yield make(op, f"{op} {nine}, {a}, {extend}")
            elif op in ("and", "orr", "eor", "ands"):
                for constant in ("#0xff", "#0x7f8", "#0xaaaaaaaa" if w == 32 else "#0xaaaaaaaaaaaaaaaa", "#0xfffffffe" if w == 32 else "#0xffff00000000ffff"):
                    yield make(op, f"{op} {nine}, {a}, {constant}")
        for op in ("cmp", "cmn"):
            for operand in (b, "#7", f"{b}, lsl #3", f"{b}, asr #{w - 1}", *_extends(w)):
                yield judged(op, f"{op} {a}, {operand}")
        for operand in (b, "#0xf0", f"{b}, ror #5"):
            yield judged("tst", f"tst {a}, {operand}")
        yield s("neg", f"neg {nine}, {a}")
        yield s("neg", f"neg {nine}, {a}, lsl #3")
        yield judged("negs", f"negs {nine}, {a}")
        yield judged("negs", f"negs {nine}, {a}, asr #2")
        yield s("mvn", f"mvn {nine}, {a}")
        yield s("mvn", f"mvn {nine}, {a}, lsr #7")
        for op in ("adc", "sbc"):
            yield s(op, _NZCV, f"{op} {nine}, {a}, {b}")
            yield judged(f"{op}s", _NZCV, f"{op}s {nine}, {a}, {b}")
        yield s("ngc", _NZCV, f"ngc {nine}, {a}")
        yield judged("ngcs", _NZCV, f"ngcs {nine}, {a}")
        # Conditional comparisons, with a register and with a small constant.
        for op in ("ccmp", "ccmn"):
            for i, cond in enumerate(_CONDITIONS):
                yield judged(op, _NZCV, f"{op} {a}, {b}, #{(5 * i + 3) % 16}, {cond}")
                yield judged(op, _NZCV, f"{op} {a}, #{2 * i}, #{(7 * i + 1) % 16}, {cond}")

        yield s("mul", f"mul {nine}, {a}, {b}")
        yield s("mneg", f"mneg {nine}, {a}, {b}")
        yield s("madd", f"madd {nine}, {a}, {b}, {c}")
        yield s("msub", f"msub {nine}, {a}, {b}, {c}")
        for op in "lsl lsr asr ror".split():
            yield s(op, f"{op} {nine}, {a}, {b}")
            for amount in (1, 7, w - 1):
                yield s(op, f"{op} {nine}, {a}, #{amount}")
        yield s("extr", f"extr {nine}, {a}, {b}, #1")
        yield s("extr", f"extr {nine}, {a}, {b}, #{w - 3}")
        for op in ("ubfx", "sbfx", "ubfiz", "sbfiz", "bfi", "bfxil"):
            for low, count in ((0, 1), (3, 9), (w - 4, 4), (5, w - 5)):
                yield s(op, f"{op} {nine}, {a}, #{low}, #{count}")
        yield s("bfc", f"bfi {nine}, {zero}, #4, #9")
        for op in ("sxtb", "sxth", *(("sxtw",) if w == 64 else ("uxtb", "uxth"))):
            yield s(op, f"{op} {nine}, w3")
        for op in ("clz", "cls", "rbit", "rev", "rev16", *(("rev32",) if w == 64 else ())):
            yield s(op, f"{op} {nine}, {a}")
        yield s("clz", f"and {a}, {a}, #0xff", f"clz {nine}, {a}")
        yield s("mov", f"mov {nine}, {a}")
        yield s("mov", f"mov {nine}, {zero}")
        for constant in ("#0", "#0x1234", "#-5", "#0xffff0000", "#0x7f8", "#0x0f0f0f0f" if w == 32 else "#0x0f0f0f0f0f0f0f0f"):
            yield s("mov", f"mov {nine}, {constant}")
        for op in ("movz", "movn", "movk"):
            for shift in range(0, w, 16):
                yield s(op, f"{op} {nine}, #0x9abc, lsl #{shift}")

        for cond in _CONDITIONS:
            for op in "csel csinc csinv csneg".split():
                yield s(op, _NZCV, f"{op} {nine}, {a}, {b}, {cond}")
            for op in "cinc cinv cneg".split():
                yield s(op, _NZCV, f"{op} {nine}, {a}, {cond}")
            for op in "cset csetm".split():
                yield s(op, "adds w9, w3, w4", f"{op} {nine}, {cond}")
            for code in (f"cmp {a}, {b}", f"tst {a}, {b}", f"adds {nine}, {a}, {b}"):
                yield s(f"b.{cond}", code, f"b.{cond} 1f", "mov w10, #1", "ret", "1:", "mov w10, #2")
        for op in ("cbz", "cbnz"):
            yield s(op, f"and {a}, {a}, #3", f"{op} {a}, 1f", "mov w10, #1", "ret", "1:", "mov w10, #2")
        for op in ("tbz", "tbnz"):
            for bit in (0, 5, w - 1):
                yield s(op, f"{op} {a}, #{bit}, 1f", "mov w10, #1", "ret", "1:", "mov w10, #2")

    for op in "smull umull smnegl umnegl".split():
        yield s(op, f"{op} x9, w3, w4")
    for op in "smaddl umaddl smsubl umsubl".split():
        yield s(op, f"{op} x9, w3, w4, x5")
    for op in "smulh umulh".split():
        yield s(op, f"{op} x9, x3, x4")
    yield s("mov", "mov x9, sp")
    yield s("add", "add x9, sp, #16")
    yield s("add", "add x9, sp, w4, uxtw #2")
    yield s("add", "add x9, sp, x4, lsl #3")
    yield s("add", "add x9, sp, x4")
    yield s("adr", "adr x9, 1f", "1:")
    yield s("adrp", "adrp x9, table", "add x9, x9, :lo12:table")
    yield s("adrp", "adrp x9, table", "ldr w10, [x9, :lo12:table]", "ldrsh x11, [x9, :lo12:table+6]")
    yield s("ldr", "ldr x9, table", "ldr w10, table + 4")
    yield s("ldrsw", "ldrsw x9, table")

    # Every width, and every way to write an address.
    for op, r, size in (
        ("ldrb", "w9", 1), ("ldrh", "w9", 2), ("ldr", "w9", 4), ("ldr", "x9", 8), ("ldrsb", "w9", 1), ("ldrsb", "x9", 1),
        ("ldrsh", "w9", 2), ("ldrsh", "x9", 2), ("ldrsw", "x9", 4), ("strb", "w3", 1), ("strh", "w3", 2), ("str", "w3", 4), ("str", "x3", 8),
        ("str", "xzr", 8), ("strb", "wzr", 1),
    ):  # fmt: skip
        scale = size.bit_length() - 1
        for base, before, after in _BASES:
            for address in (f"[{base}]", f"[{base}, #{8 * size}]", f"[{base}, #{before}]!", f"[{base}], #{after}"):
                yield s(op, *_around(base, f"{op} {r}, {address}"))
            for index in ("x1", "w1, uxtw", "w2, sxtw", f"x1, lsl #{scale}", f"w1, uxtw #{scale}", f"w2, sxtw #{scale}"):
                yield s(op, *_around(base, f"{op} {r}, [{base}, {index}]"))
            unscaled = op.replace("ldr", "ldur").replace("str", "stur")
            for offset in (-5, 3):
                yield s(unscaled, *_around(base, f"{unscaled} {r}, [{base}, #{offset}]"))
    for op, r1, r2, size in (
        ("ldp", "x9", "x10", 8), ("ldp", "w9", "w10", 4), ("ldpsw", "x9", "x10", 4),
        ("stp", "x3", "x4", 8), ("stp", "w3", "w4", 4), ("stp", "xzr", "xzr", 8), ("stp", "x3", "x3", 8),
    ):  # fmt: skip
        for base, before, after in (("x0", 2 * size, 5 * size), _BASES[1]):
            for address in (f"[{base}]", f"[{base}, #{-3 * size}]", f"[{base}, #{before}]!", f"[{base}], #{after}"):
                yield s(op, *_around(base, f"{op} {r1}, {r2}, {address}"))
    # Loads that see earlier stores, fully, partly and not at all.
    yield s("ldr", "str x3, [x0]", "ldr w9, [x0, x1]", "strh w4, [x0, #2]", "ldr x10, [x0]")
    # A frame, as compilers build it.
    yield s("ldp", "stp x29, x30, [sp, #-32]!", "mov x29, sp", "str x3, [sp, #16]", "ldr w9, [sp, #20]", "ldp x29, x30, [sp], #32")
    yield s("stp", "sub sp, sp, #48", "stp x3, x4, [sp, #16]", "ldrb w9, [sp, #17]", "ldr x10, [sp, #24]", "add sp, sp, #48")
    yield s(
        "mov",
        "stp x29, x30, [sp, #-32]!",
        "mov x29, sp",
        "sub sp, sp, #64",
        "str x3, [sp, #8]",
        "ldur w9, [x29, #-56]",
        "mov sp, x29",
        "ldp x29, x30, [sp], #32",
    )
    # Frames whose size depends on an argument, or that have to be aligned.
    yield s("sub", "mov x12, sp", "sub sp, sp, #32", "sub sp, sp, x1, lsl #4", "str x3, [sp, #8]", "ldur x9, [x12, #-24]", "mov sp, x12")
    yield s("sub", "sub x12, sp, #48", "sub sp, x12, #16", "str x3, [sp, #24]", "ldr x9, [x12, #8]", "add sp, x12, #48")
    yield s("sub", "mov x12, sp", "and x13, x3, #0x70", "sub sp, sp, x13", "str x3, [sp, #-16]", "ldr x9, [sp, #-16]", "mov sp, x12")
    yield s("and", "mov x12, sp", "sub x13, sp, #75", "and sp, x13, #0xfffffffffffffff0", "str x3, [sp, #8]", "ldur x9, [x12, #-72]", "mov sp, x12")

    yield s("b", "b 1f", "mov w9, #2", "ret", "1:", "mov w9, #3")
    yield s("b", "b 2f", "1: b 3f", "2: b 1b", "3:")
    yield s("ret", "mov x9, x30", "mov x30, x3", "ret x9")
    yield s("nop", "nop", "mov x9, x3")
    yield s("bti", "bti c", "mov x9, x3")
    # Flags that one block sets and others test, along different ways.
    yield s("b.hi", "cmp w3, w4", "b.eq 1f", "b.hi 2f", "mov w9, #1", "ret", "1:", "mov w9, #2", "ret", "2:", "mov w9, #3")
    yield s("b.gt", "tbz w1, #0, 1f", "cmp w3, w4", "b 2f", "1:", "adds x9, x3, x4", "2:", "csel x10, x3, x4, gt", "b.gt 3f", "mov w11, #5", "3:")
    yield s("b.pl", "mov w9, #0", "1:", "add w9, w9, w9, lsl #1", "subs w1, w1, #1", "b.pl 1b")

    yield from _arm_vectors(s)

    for reason, *code in (
        ("svc", "svc #0"),
        ("bl", "bl ret_1"),
        ("blr", "blr x9"),
        ("br", "br x9"),
        ("udiv", "udiv x9, x3, x4"),
        ("sdiv", "sdiv w9, w3, w4"),
        ("ldxr", "ldxr x9, [x0]"),
        ("stxr", "stxr w9, x3, [x0]"),
        ("ldar", "ldar x9, [x0]"),
        ("stlr", "stlr x3, [x0]"),
        ("dmb", "dmb ish"),
        ("mrs", "mrs x9, nzcv"),
        ("msr", "msr nzcv, x9"),
        ("fmadd", "fmadd d0, d1, d2, d3"),
        ("prfm", "prfm pldl1keep, [x0]"),
        ("load-from-fixed-address", "adrp x9, cell", "ldr x9, [x9, :lo12:cell]"),
        ("store-to-fixed-address", "adrp x9, cell", "str x3, [x9, :lo12:cell]"),
        ("brk", "brk #0"),
        # The architecture leaves these open, and VEX decodes them.
        ("ldrsw-over-its-own-address", ".inst 0xb8808400"),  # ldrsw x0, [x0], #8
        ("ldrsw-over-its-own-address", ".inst 0xb8808c00"),  # ldrsw x0, [x0, #8]!
        ("ldrsh-over-its-own-address", ".inst 0x78808400"),  # ldrsh x0, [x0], #8
        ("ldrsb-over-its-own-address", ".inst 0x38808c00"),  # ldrsb x0, [x0, #8]!
        # VEX does not decode these. The architecture leaves the last six open.
        ("undecodable", ".inst 0x00000000"),
        ("undecodable", "ldr x9, [x0, x1, sxtx]"),
        ("undecodable", ".inst 0xf8408400"),  # ldr x0, [x0], #8
        ("undecodable", ".inst 0xf8008400"),  # str x0, [x0], #8
        ("undecodable", ".inst 0xb84047bd"),  # ldr w29, [x29], #4
        ("undecodable", ".inst 0x9b447869"),  # smulh x9, x3, x4, with x30 where the manual asks for ones
        ("undecodable", ".inst 0xa8c10400"),  # ldp x0, x1, [x0], #16
        ("undecodable", ".inst 0xa9400c03"),  # ldp x3, x3, [x0]
        ("undefined-flag-NZCV", "cset w9, eq"),
        ("undefined-flag-NZCV", "adc x9, x3, x4"),
        ("undefined-flag-NZCV", "ccmp x3, x4, #0, eq"),
        ("undefined-flag-NZCV", "cbz x3, 1f", "cmp x3, x4", "1:", "b.eq 2f", "nop", "2:"),
    ):
        yield s(reason, *code, refused=reason)


# ............................................................ AArch64 vectors

#: How a vector register can be divided: into how many lanes, of what width.
_BYTES, _HALVES, _WORDS, _DOUBLES = ("8b", "16b"), ("4h", "8h"), ("2s", "4s"), ("2d",)
_SMALL = (*_BYTES, *_HALVES, *_WORDS)
_LANES = (*_SMALL, *_DOUBLES)
#: The arrangement with half as many lanes, each twice as wide, for the lower or upper half of the first.
_LONGER = {"8b": "8h", "16b": "8h", "4h": "4s", "8h": "4s", "2s": "2d", "4s": "2d"}
_LETTER = {"b": 8, "h": 16, "s": 32, "d": 64}


def _arm_vectors(s: _Names) -> Iterator[Sample]:
    def lane(arrangement: str) -> int:
        return _LETTER[arrangement[-1]]

    for names, arrangements in (
        ("add sub cmeq cmgt cmge cmhi cmhs cmtst sshl ushl sqadd uqadd sqsub uqsub addp zip1 zip2 uzp1 uzp2 trn1 trn2", _LANES),
        ("mul mla mls smax smin umax umin smaxp sminp umaxp uminp shadd uhadd srhadd urhadd sabd uabd saba uaba", _SMALL),
        ("and orr eor bic orn bsl bit bif", _BYTES),
    ):
        for op in names.split():
            for kind in arrangements:
                yield s(op, f"{op} v9.{kind}, v1.{kind}, v2.{kind}")
            yield s(op, f"{op} v3.{kind}, v3.{kind}, v3.{kind}")
    for names, arrangements in (
        ("neg abs", _LANES),
        ("cls clz", _SMALL),
        ("mvn cnt rbit rev16", _BYTES),
        ("rev32", (*_BYTES, *_HALVES)),
        ("rev64", _SMALL),
    ):
        for op in names.split():
            for kind in arrangements:
                yield s(op, f"{op} v9.{kind}, v1.{kind}")
    for op in "cmeq cmgt cmge cmle cmlt".split():
        for kind in _LANES:
            yield s(op, f"{op} v9.{kind}, v1.{kind}, #0")
    for op in "shl sshr ushr ssra usra sli sri".split():
        for kind in _LANES:
            width = lane(kind)
            for amount in (0, 1, width - 1) if op in ("shl", "sli") else (1, width // 2, width):
                yield s(op, f"{op} v9.{kind}, v1.{kind}, #{amount}")
    for kind, wide in _LONGER.items():
        two = "2" if kind in ("16b", "8h", "4s") else ""
        for op in "saddl uaddl ssubl usubl smull umull smlal umlal smlsl umlsl sabdl uabdl".split():
            yield s(f"{op}{two}", f"{op}{two} v9.{wide}, v1.{kind}, v2.{kind}")
        for op in "saddw uaddw ssubw usubw".split():
            yield s(f"{op}{two}", f"{op}{two} v9.{wide}, v1.{wide}, v2.{kind}")
        for op in "xtn sqxtn uqxtn sqxtun".split():
            yield s(f"{op}{two}", f"{op}{two} v9.{kind}, v1.{wide}")
        for op in ("sxtl", "uxtl"):
            yield s(f"{op}{two}", f"{op}{two} v9.{wide}, v1.{kind}")
        for amount in (1, lane(kind) - 1):
            for op in ("sshll", "ushll"):
                yield s(f"{op}{two}", f"{op}{two} v9.{wide}, v1.{kind}, #{amount}")
            yield s(f"shrn{two}", f"shrn{two} v9.{kind}, v1.{wide}, #{amount}")
    for op in "saddlp uaddlp sadalp uadalp".split():
        for kind, wide in (("8b", "4h"), ("16b", "8h"), ("4h", "2s"), ("8h", "4s"), ("2s", "1d"), ("4s", "2d")):
            yield s(op, f"{op} v9.{wide}, v1.{kind}")
    for kind in ("8b", "16b", "4h", "8h", "4s"):
        letter = kind[-1]
        for op in "addv smaxv sminv umaxv uminv".split():
            yield s(op, f"{op} {letter}9, v1.{kind}")
        for op in "saddlv uaddlv".split():
            yield s(op, f"{op} { {'b': 'h', 'h': 's', 's': 'd'}[letter] }9, v1.{kind}")
    yield s("addp", "addp d9, v1.2d")
    for kind, size in (("8b", 8), ("16b", 16)):
        for start in (0, 1, size // 2, size - 1):
            yield s("ext", f"ext v9.{kind}, v1.{kind}, v2.{kind}, #{start}")
        yield s("tbl", f"tbl v9.{kind}, {{v1.16b}}, v2.{kind}")

    # Between general and vector registers, and single lanes.
    for kind in _LANES:
        letter, count = kind[-1], int(kind[:-1])
        r = "x" if letter == "d" else "w"
        yield s("dup", f"dup v9.{kind}, {r}3")
        for number in sorted({0, 1, 128 // _LETTER[letter] - 1}):
            yield s("dup", f"dup v9.{kind}, v1.{letter}[{number}]")
        if count * _LETTER[letter] == 128:
            for number in sorted({0, 1, count - 1}):
                yield s("mov", f"mov v9.{letter}[{number}], {r}3")
                yield s("mov", f"mov v9.{letter}[{number}], v1.{letter}[{count - 1}]")
                yield s("mov", f"mov {letter}9, v1.{letter}[{number}]")
                if letter in "sd":
                    yield s("mov", f"mov {r}9, v1.{letter}[{number}]")
                if letter in "bh":
                    yield s("umov", f"umov w9, v1.{letter}[{number}]")
                if letter != "d":
                    yield s("smov", f"smov x9, v1.{letter}[{number}]")
                if letter in "bh":
                    yield s("smov", f"smov w9, v1.{letter}[{number}]")
    for kind in _BYTES:
        yield s("mov", f"mov v9.{kind}, v1.{kind}")
        yield s("movi", f"movi v9.{kind}, #0x5a")
    for kind in (*_HALVES, *_WORDS):
        for op in ("movi", "mvni"):
            for shift in range(0, _LETTER[kind[-1]], 8):
                yield s(op, f"{op} v9.{kind}, #0x9c, lsl #{shift}")
    yield s("movi", "movi v9.2d, #0")
    yield s("movi", "movi v9.2d, #0xff00ff00ff0000ff")
    yield s("movi", "movi d9, #0xff00ff00ff0000ff")
    for code in ("d9, x3", "x9, d1", "s9, w3", "w9, s1", "v9.d[1], x3", "x9, v1.d[1]", "d9, d1", "s9, s1"):
        yield s("fmov", f"fmov {code}")

    # Memory, with every way to write an address.
    for r, size in (("b", 1), ("h", 2), ("s", 4), ("d", 8), ("q", 16)):
        scale = size.bit_length() - 1
        for op in ("ldr", "str"):
            some = f"{r}{9 if op == 'ldr' else 1}"
            unscaled = "ldur" if op == "ldr" else "stur"
            for base, before, after in _BASES:
                for address in (f"[{base}]", f"[{base}, #{2 * size}]", f"[{base}, #{before}]!", f"[{base}], #{after}"):
                    yield s(op, *_around(base, f"{op} {some}, {address}"))
                for index in ("x1", "w1, uxtw", "w2, sxtw", *((f"x1, lsl #{scale}", f"w1, uxtw #{scale}", f"w2, sxtw #{scale}") if 1 < size < 16 else ())):
                    yield s(op, *_around(base, f"{op} {some}, [{base}, {index}]"))
                yield s(unscaled, *_around(base, f"{unscaled} {some}, [{base}, #-5]"))
    yield s("ldr", "sub x3, x0, x1, lsl #4", "ldr q9, [x3, x1, lsl #4]")
    yield s("ldr", "ldr q9, table", "ldr d10, table")
    for r, size in (("s", 4), ("d", 8), ("q", 16)):
        for base, before, after in (("x0", 2 * size, 3 * size), _BASES[1]):
            for address in (f"[{base}]", f"[{base}, #{-2 * size}]", f"[{base}, #{before}]!", f"[{base}], #{after}"):
                yield s("ldp", *_around(base, f"ldp {r}9, {r}10, {address}"))
                yield s("stp", *_around(base, f"stp {r}1, {r}2, {address}"))
    for kind in _LANES:
        size = 16 if kind in ("16b", "8h", "4s", "2d") else 8
        for base, *_ in _BASES:
            for op in ("ld1", "st1"):
                yield s(op, *_around(base, f"{op} {{v9.{kind}}}, [{base}]"))
                yield s(op, *_around(base, f"{op} {{v9.{kind}}}, [{base}], #{size}"))
            yield s("ld1r", *_around(base, f"ld1r {{v9.{kind}}}, [{base}]"))

    # How compilers combine them.
    yield s("addv", "movi v0.2d, #0", "ldp q1, q2, [x0]", "add v0.4s, v0.4s, v1.4s", "add v0.4s, v0.4s, v2.4s", "addv s0, v0.4s", "fmov w9, s0")
    yield s("ldr", "ldr q1, [x0]", "str w3, [x0, #6]", "ldr q2, [x0], #16", "eor v1.16b, v1.16b, v2.16b", "str q1, [x0, #-32]!")


def _mixtures(samples: tuple[Sample, ...], seed: str) -> Iterator[Sample]:
    """Longer blocks, made of the code of twelve samples in a row.

    They show how instructions combine: registers written in part, flags carried
    along, and stores that later loads see in full, in part or not at all.
    """

    def fits(sample: Sample) -> bool:
        """Whether the sample is one straight block with exact results. It leaves the pointer to the buffer alone, and no sample before
        it can lead its addresses astray."""
        jumps = sample.refused or any(line.endswith(":") for line in sample.code)
        moves = any(part in str(sample.code) for part in ("], #", "]!", "and rdi", "movsxd rdx, edx"))
        return not (jumps or moves or sample.short or sample.close) and sample.about not in ("ret", "leave")

    draw = random.Random(seed)
    first = [x for x in samples if fits(x)]
    last = [x for x in first if x.answers]
    for number in range(1, 61):
        *some, end = [*draw.choices(first, k=11), draw.choice(last)]
        native = any(x.native for x in (*some, end))
        yield Sample(f"mixture_{number}", "mixture", tuple(line for x in (*some, end) for line in x.code), end.answers, native=native)


SAMPLES = {isa: (*every, *_mixtures(every, isa)) for isa, every in (("x86_64", tuple(x86_64())), ("aarch64", tuple(aarch64())))}

#: What some samples read from the library's own image: constants, and a variable.
_DATA = """
    .section .rodata,"a",{mark}progbits
    .balign 8
table:
    .quad 0x8877665544332211, 0xfedcba9876543210
    .data
    .balign 8
cell:
    .quad 1
"""


#: How the test hands a state to :func:`_driver`: 16 registers, 16 vector registers, flags, control register, and where to go.
RECORD = 704
AT_VECTORS, AT_FLAGS, AT_CONTROL, AT_TARGET = 128, 640, 648, 656
#: In the order in which instructions number them.
GENERAL = tuple(f"r{r}" for r in ("ax", "cx", "dx", "bx", "sp", "bp", "si", "di", *range(8, 16)))


def _driver() -> str:
    """A function that calls samples, one after another, from the states in an array of records, and saves the state after each.

    So one process can run many of them. Each finds the address of ``driver_back`` on its stack.
    """
    others = [(8 * n, r) for n, r in enumerate(GENERAL) if r != "rdi"]
    vectors = [(AT_VECTORS + 32 * n, f"ymm{n}") for n in range(16)]
    lines = [
        "driver:",
        "mov qword ptr [rip + driver_end], rsi",
        "mov qword ptr [rip + driver_stack], rsp",
        "1: cmp rdi, qword ptr [rip + driver_end]",
        "jae 2f",
        "mov qword ptr [rip + driver_now], rdi",
        *(f"vmovdqu {name}, ymmword ptr [rdi + {at}]" for at, name in vectors),
        f"ldmxcsr dword ptr [rdi + {AT_CONTROL}]",
        f"mov rax, qword ptr [rdi + {AT_TARGET}]",
        "mov qword ptr [rip + driver_target], rax",
        f"push qword ptr [rdi + {AT_FLAGS}]",
        "popfq",
        *(f"mov {name}, qword ptr [rdi + {at}]" for at, name in others),
        "mov rdi, qword ptr [rdi + 56]",
        "jmp qword ptr [rip + driver_target]",
        "driver_back:",
        "mov qword ptr [rip + driver_target], rdi",
        "mov rdi, qword ptr [rip + driver_now]",
        *(f"mov qword ptr [rdi + {at}], {name}" for at, name in others),
        "mov rsp, qword ptr [rip + driver_stack]",
        "pushfq",
        f"pop qword ptr [rdi + {AT_FLAGS}]",
        "cld",
        "mov rax, qword ptr [rip + driver_target]",
        "mov qword ptr [rdi + 56], rax",
        f"stmxcsr dword ptr [rdi + {AT_CONTROL}]",
        *(f"vmovdqu ymmword ptr [rdi + {at}], {name}" for at, name in vectors),
        f"add rdi, {RECORD}",
        "jmp 1b",
        "2: ret",
        ".size driver, . - driver",
        ".size driver_back, . - driver_back",
        ".data",
        *(f"driver_{name}: .quad 0" for name in ("end", "stack", "now", "target")),
        ".text",
    ]
    marks = [f"{mark} {name}{kind}" for name in ("driver", "driver_back") for mark, kind in ((".globl", ""), (".type", ", @function"))]
    return "\n".join([*marks, *lines, ""])


def source(isa: str) -> str:
    """The assembly file with all samples for one ISA."""
    mark = "@" if isa == "x86_64" else "%"
    lines = [".intel_syntax noprefix"] if isa == "x86_64" else []
    lines.append(".text")
    for sample in SAMPLES[isa]:
        lines += [f".globl {sample.name}", f".type {sample.name}, {mark}function", ".balign 16", f"{sample.name}:"]
        lines += [f"    {line}" for line in (*sample.code, *sample.answers, "ret")]
        lines.append(f".size {sample.name}, . - {sample.name}")
    if isa == "x86_64":
        lines.append(_driver())
    return "\n".join(lines) + _DATA.format(mark=mark)
