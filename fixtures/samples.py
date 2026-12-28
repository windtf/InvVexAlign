"""One small function for every form of every instruction the lifter accepts.

``build.py`` assembles these. ``tests/test_instructions.py`` runs each one from
random registers, once as lifted and once in the Unicorn emulator, and compares
all registers and all memory. Together they have to use every accepted
instruction, so none is accepted untested.

A sample that sets flags ends with one ``setcc`` or ``cset`` for each condition
that the flags settle, and stores the answers. So a comparison of memory also
compares the flags, seen through all sixteen (or fourteen) conditions.

What a sample can rely on: the first argument register points into a buffer, 64
bytes from its start and 192 from its end, the second holds an index from 0 to
7, and the low half of the third a signed index from -4 to 3. The other
registers are random.
"""

from __future__ import annotations

import random
from collections.abc import Iterator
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


class _Names:
    """Numbers the samples of each instruction."""

    def __init__(self) -> None:
        self.used: dict[str, int] = {}

    def __call__(self, about: str, *code: str, answers: tuple[str, ...] = (), refused: str = "") -> Sample:
        word = ("refused_" if refused else "") + about.replace(".", "_").replace("-", "_")
        self.used[word] = number = self.used.get(word, 0) + 1
        return Sample(f"{word}_{number}", about, code, answers, refused)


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


def x86_64() -> Iterator[Sample]:
    s = _Names()

    def judged(about: str, *code: str, settled: str = "OCZSP") -> Iterator[Sample]:
        """Look at every condition that the settled flags decide, and at none of the others."""
        asked = [c for c, flags in _READS.items() if set(flags) <= set(settled)]
        yield s(about, *code, answers=tuple(f"set{c} byte ptr [rdi + {ANSWERS + i}]" for i, c in enumerate(asked)))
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
            if op != "test":
                yield from judged(op, *first, f"{op} {r9}, {_m(w, _INDEXED)}")
        for operands in ("ah, dl", "al, dh", "ch, ah", "dh, 0x7f"):
            yield from judged(op, *first, f"{op} {operands}")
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

    for w in WIDTHS:
        for op in ("mul", "imul"):
            yield from judged(op, f"{op} {_r('d', w)}", settled="OC")
            yield from judged(op, f"{op} {_m(w, _INDEXED)}", settled="OC")
    for w in WIDTHS[1:]:
        for operands in (f"{_r('a', w)}, {_r('d', w)}", f"{_r('9', w)}, {_m(w)}", f"{_r('a', w)}, {_r('d', w)}, -7", f"{_r('c', w)}, {_m(w)}, 0x1234"):
            yield from judged("imul", f"imul {operands}", settled="OC")

    for w in WIDTHS:
        a, d = _r("a", w), _r("d", w)
        for operands in (f"{a}, {d}", f"{a}, {_m(w, _INDEXED)}", f"{_m(w, _INDEXED)}, {d}", f"{a}, -2", f"{_m(w, 'rdi + 3')}, 0x7b"):
            yield s("mov", f"mov {operands}")
        yield s("xchg", f"xchg {a}, {d}")
        yield s("xchg", f"xchg {_r('9', w)}, {_r('c', w)}")
    for operands in ("ah, dl", "dl, ah", "ah, dh", "byte ptr [rdi], ah", "ah, byte ptr [rdi + 5]", "ch, 9", "rax, rsp"):
        yield s("mov", f"mov {operands}")
    yield s("xchg", "xchg al, ah")
    yield s("movabs", "movabs rax, 0x123456789abcdef0")
    for op in ("movzx", "movsx"):
        for wide in (16, 32, 64):
            for narrow in (n for n in (8, 16) if n < wide):
                yield s(op, f"{op} {_r('a', wide)}, {_r('d', narrow)}")
                yield s(op, f"{op} {_r('9', wide)}, {_m(narrow, _INDEXED)}")
        yield s(op, f"{op} eax, dh")
    yield s("movsxd", "movsxd rax, edx")
    yield s("movsxd", f"movsxd rax, {_m(32, _INDEXED)}")
    for target in ("rax", "eax"):
        for address in ("rdi + 4*rsi + 8", "rdx + 8*rcx - 100", "rdx", "4*rdx + 0x12345", "rip + table", "rsp + 8", "r9 + r10"):
            yield s("lea", f"lea {target}, [{address}]")
    yield s("bswap", "bswap eax")
    yield s("bswap", "bswap r9")
    for op in "cbw cwde cdqe cwd cdq cqo".split():
        yield s(op, op)
    for code in ("eax, dword ptr", "rax, qword ptr", "al, byte ptr"):
        yield s("mov", f"mov {code} [rip + table + 4]")

    yield s("push", "push rdx", "push 5", "push -5", "push qword ptr [rdi]", "push rsp", "pop rax", "pop rcx", "pop r9", "pop qword ptr [rdi + 8]", "pop r11")
    yield s("pop", "push rdx", "push rcx", "pop qword ptr [rsp]", "pop rax")
    yield s("leave", "push rbp", "mov rbp, rsp", "sub rsp, 32", "mov qword ptr [rbp - 8], rdx", "mov eax, dword ptr [rsp + 24]", "leave")
    yield s("ret", "push rdx", "add rsp, 8")

    yield from judged("stc", _BEFORE, "stc")
    yield from judged("clc", _BEFORE, "clc")
    yield from judged("cmc", _BEFORE, "cmc")
    for operands in ("ax, 3", "edx, 31", "rdx, 63", "r9d, 37", "rcx, 5"):
        yield from judged("bt", _BEFORE, f"bt {operands}", settled="CZ")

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
        yield s(f"cmov{c}", "test r8d, edx", f"cmov{c} eax, dword ptr [rdi]")
        for code in ("cmp eax, edx", "cmp al, dl", "test r9, r9", "sub rax, rdx", "dec cx", "add r9d, edx"):
            yield s(f"j{c}", _BEFORE, code, f"j{c} 1f", "mov r11d, 1", "ret", "1:", "mov r11d, 2")
        yield s(f"set{c}", "cmp ax, dx", f"set{c} al", f"set{c} dh", f"set{c} r9b")
    yield s("jmp", "jmp 1f", "ud2", "1:", "mov eax, 3")
    # Flags that one block sets and others test, along different ways.
    yield s("jb", "cmp eax, edx", "je 1f", "jb 2f", "mov r9d, 1", "ret", "1:", "mov r9d, 2", "ret", "2:", "mov r9d, 3")
    yield s("jg", "test sil, 1", "je 1f", "cmp eax, edx", "jmp 2f", "1:", "add r8, r9", "2:", "setg cl", "jg 3f", "mov r10d, 5", "3:")
    yield s("jns", "mov ecx, esi", "xor eax, eax", "1:", "lea eax, [rax + 2*rax + 1]", "dec ecx", "jns 1b")
    yield s("jne", "mov ecx, esi", "xor eax, eax", "1:", "add eax, dword ptr [rdi + 4*rcx]", "sub rcx, 1", "jae 1b")

    for code in ("nop", "nop dword ptr [rax + rax]", "data16 nop", "xchg ax, ax", "endbr64"):
        yield s("endbr64" if code == "endbr64" else "nop", code, "mov eax, edx")
    yield s("ret", "mov eax, edx", ".byte 0xf3, 0xc3")  # "repz ret", as older compilers wrote it

    for reason, *code in (
        ("lock-add", "lock add dword ptr [rdi], eax"),
        ("rep-stosb", "xor ecx, ecx", "rep stosb"),
        ("stosb", "stosb"),
        ("atomic-xchg", "xchg dword ptr [rdi], eax"),
        ("bt-with-variable-bit", "bt eax, edx"),
        ("bt-with-variable-bit", "bt dword ptr [rdi], 3"),
        ("bts", "bts eax, 3"),
        ("mov-with-prefix", "mov rax, qword ptr fs:[0]"),
        ("mov-with-prefix", "mov eax, dword ptr [edi]"),
        ("lea-with-prefix", "lea eax, [edi + 1]"),
        ("undecodable", "lea ax, [rdi + 1]"),  # VEX does not decode it
        ("mov-with-special-register", "mov eax, ds"),
        ("mov-with-special-register", "mov rax, cr0"),
        ("16-bit-push", "push ax", "add rsp, 2"),
        ("16-bit-pop", "sub rsp, 2", "pop ax"),
        ("indirect-jump", "jmp rax"),
        ("indirect-jump", "jmp qword ptr [rdi]"),
        ("call", "call rax"),
        ("div", "div ecx"),
        ("idiv", "idiv ecx"),
        ("syscall", "syscall"),
        ("cpuid", "cpuid"),
        ("rdtsc", "rdtsc"),
        ("popcnt", "popcnt eax, edx"),
        ("bsf", "bsf eax, edx"),
        ("rcl", "rcl eax, 1"),
        ("shld", "shld eax, edx, 3"),
        ("cmpxchg", "cmpxchg dword ptr [rdi], ecx"),
        ("movups", "movups xmm0, xmmword ptr [rdi]"),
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


# -------------------------------------------------------------------- AArch64

_CONDITIONS = "eq ne hs lo mi pl vs vc hi ls ge lt gt le".split()
_NZCV = "cmp x5, x6"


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
                for extend in ("uxtb", "uxth #1", "uxtw #2", "sxtb #3", "sxth #4", "sxtw"):
                    yield make(op, f"{op} {nine}, {a}, w4, {extend}")
                if w == 64:
                    yield make(op, f"{op} x9, x3, x4, uxtx #3")
                    yield make(op, f"{op} x9, x3, x4, sxtx #1")
            elif op in ("and", "orr", "eor", "ands"):
                for constant in ("#0xff", "#0x7f8", "#0xaaaaaaaa" if w == 32 else "#0xaaaaaaaaaaaaaaaa", "#0xfffffffe" if w == 32 else "#0xffff00000000ffff"):
                    yield make(op, f"{op} {nine}, {a}, {constant}")
        for op in ("cmp", "cmn"):
            for operand in (b, "#7", f"{b}, lsl #3", f"{b}, asr #{w - 1}", "w4, uxtb", "w4, sxth #2"):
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
        for constant in ("#0", "#0x1234", "#-5", "#0xffff0000", "#0x7f8"):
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
        yield s(op, f"{op} {r}, [x0]")
        yield s(op, f"{op} {r}, [x0, #{8 * size}]")
        yield s(op, f"{op} {r}, [x0, #12]!")
        yield s(op, f"{op} {r}, [x0], #-20")
        for index in ("x1", f"x1, lsl #{scale}", f"w1, uxtw #{scale}", f"w2, sxtw #{scale}", "w2, sxtw"):
            yield s(op, f"{op} {r}, [x0, {index}]")
        unscaled = op.replace("ldr", "ldur").replace("str", "stur")
        yield s(unscaled, f"{unscaled} {r}, [x0, #-5]")
        yield s(unscaled, f"{unscaled} {r}, [x0, #3]")
    for op, r1, r2, size in (("ldp", "x9", "x10", 8), ("ldp", "w9", "w10", 4), ("ldpsw", "x9", "x10", 4)):
        for address in ("[x0]", f"[x0, #{-3 * size}]", f"[x0, #{2 * size}]!", f"[x0], #{5 * size}"):
            yield s(op, f"{op} {r1}, {r2}, {address}")
    for r1, r2, size in (("x3", "x4", 8), ("w3", "w4", 4), ("xzr", "xzr", 8), ("x3", "x3", 8)):
        for address in ("[x0]", f"[x0, #{-3 * size}]", f"[x0, #{2 * size}]!", f"[x0], #{5 * size}"):
            yield s("stp", f"stp {r1}, {r2}, {address}")
    # Loads that see earlier stores, fully, partly and not at all.
    yield s("ldr", "str x3, [x0]", "ldr w9, [x0, x1]", "strh w4, [x0, #2]", "ldr x10, [x0]")
    # A frame, as compilers build it.
    yield s("ldp", "stp x29, x30, [sp, #-32]!", "mov x29, sp", "str x3, [sp, #16]", "ldr w9, [sp, #20]", "ldp x29, x30, [sp], #32")
    yield s("stp", "sub sp, sp, #48", "stp x3, x4, [sp, #16]", "ldrb w9, [sp, #17]", "ldr x10, [sp, #24]", "add sp, sp, #48")

    yield s("b", "b 1f", "brk #0", "1:", "mov w9, #3")
    yield s("ret", "mov x9, x30", "mov x30, x3", "ret x9")
    yield s("nop", "nop", "mov x9, x3")
    yield s("bti", "bti c", "mov x9, x3")
    # Flags that one block sets and others test, along different ways.
    yield s("b.hi", "cmp w3, w4", "b.eq 1f", "b.hi 2f", "mov w9, #1", "ret", "1:", "mov w9, #2", "ret", "2:", "mov w9, #3")
    yield s("b.gt", "tbz w1, #0, 1f", "cmp w3, w4", "b 2f", "1:", "adds x9, x3, x4", "2:", "csel x10, x3, x4, gt", "b.gt 3f", "mov w11, #5", "3:")
    yield s("b.pl", "mov w9, #0", "1:", "add w9, w9, w9, lsl #1", "subs w1, w1, #1", "b.pl 1b")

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
        ("fmov", "fmov d0, x3"),
        ("ldr-with-special-register", "ldr q0, [x0]"),
        ("ldp-with-special-register", "ldp d0, d1, [x0]"),
        ("prfm", "prfm pldl1keep, [x0]"),
        ("load-from-fixed-address", "adrp x9, cell", "ldr x9, [x9, :lo12:cell]"),
        ("store-to-fixed-address", "adrp x9, cell", "str x3, [x9, :lo12:cell]"),
        ("brk", "brk #0"),
        # VEX does not decode these. The architecture leaves the last five open.
        ("undecodable", ".inst 0x00000000"),
        ("undecodable", "ldr x9, [x0, x1, sxtx]"),
        ("undecodable", ".inst 0xf8408400"),  # ldr x0, [x0], #8
        ("undecodable", ".inst 0xf8008400"),  # str x0, [x0], #8
        ("undecodable", ".inst 0xb84047bd"),  # ldr w29, [x29], #4
        ("undecodable", ".inst 0xa8c10400"),  # ldp x0, x1, [x0], #16
        ("undecodable", ".inst 0xa9400c03"),  # ldp x3, x3, [x0]
        ("undefined-flag-NZCV", "cset w9, eq"),
        ("undefined-flag-NZCV", "adc x9, x3, x4"),
        ("undefined-flag-NZCV", "ccmp x3, x4, #0, eq"),
        ("undefined-flag-NZCV", "cbz x3, 1f", "cmp x3, x4", "1:", "b.eq 2f", "nop", "2:"),
    ):
        yield s(reason, *code, refused=reason)


def _mixtures(samples: tuple[Sample, ...], seed: str) -> Iterator[Sample]:
    """Longer blocks, made of the code of twelve samples in a row.

    They show how instructions combine: registers written in part, flags carried
    along, and stores that later loads see in full, in part or not at all.
    """

    def fits(sample: Sample) -> bool:
        """Whether the sample is one straight block that leaves the pointer to the buffer alone."""
        jumps = sample.refused or any(line.endswith(":") for line in sample.code)
        return not jumps and sample.about not in ("ret", "leave") and "], #" not in str(sample.code) and "]!" not in str(sample.code)

    draw = random.Random(seed)
    first = [x for x in samples if fits(x)]
    last = [x for x in first if x.answers]
    for number in range(1, 61):
        *some, end = [*draw.choices(first, k=11), draw.choice(last)]
        yield Sample(f"mixture_{number}", "mixture", tuple(line for x in (*some, end) for line in x.code), end.answers)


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


def source(isa: str) -> str:
    """The assembly file with all samples for one ISA."""
    mark = "@" if isa == "x86_64" else "%"
    lines = [".intel_syntax noprefix"] if isa == "x86_64" else []
    lines.append(".text")
    for sample in SAMPLES[isa]:
        lines += [f".globl {sample.name}", f".type {sample.name}, {mark}function", ".balign 16", f"{sample.name}:"]
        lines += [f"    {line}" for line in (*sample.code, *sample.answers, "ret")]
        lines.append(f".size {sample.name}, . - {sample.name}")
    return "\n".join(lines) + _DATA.format(mark=mark)
