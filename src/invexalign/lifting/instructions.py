"""Which machine instructions this tool supports.

The lifter refuses instructions with known hazards. It then compares the registers,
flags and memory accesses reported by Capstone with the effects in VEX. The engine
must also know how to execute each VEX operation. A proof must show that no input
can reach a refused instruction.

Condition flags need a second look, for two reasons. x86 instructions leave some
of them undefined, so processors may differ, yet the lifter quietly picks a
value. And at function entry the flags are whatever the caller left. So
:func:`flag_use` says which flags each instruction tests and sets, and code
which depends on an undefined flag is refused too.

Where Capstone or VEX is known to be wrong, a comment has the number of the row in
``docs/exceptions.md`` that shows it.
"""

from __future__ import annotations

import functools
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from ..model import isa as registers

#: A decoded instruction from Capstone, with its operands.
Instruction = Any

#: Capstone numbers the kinds of operand alike on both ISAs.
_REGISTER, _IMMEDIATE, _MEMORY = 1, 2, 3
_READ, _WRITE = 1, 2


def refusal(isa: str, instruction: Instruction) -> str | None:
    """Why the tool does not support an instruction, or None if it does."""
    return _TRAPS[isa](instruction)


def form(isa: str, instruction: Instruction) -> str:
    """The kinds of an instruction's operands, and its opcode. With its name, they make up its form."""
    return f"{', '.join(_KINDS[isa](instruction))} [{_OPCODES[isa](instruction)}]".lstrip()


# ------------------------------------------------------------ condition flags

_X86_FLAGS = frozenset(("CF", "PF", "AF", "ZF", "SF", "OF"))
#: AArch64 instructions set all four flags or none, and never leave one undefined.
_ARM_FLAGS = frozenset(("NZCV",))
FLAGS = {"x86_64": _X86_FLAGS, "aarch64": _ARM_FLAGS}


def flag_names(isa: str, flags: Iterable[str]) -> frozenset[str]:
    """The names used here for flags that a calling convention calls ``cf`` or ``zf``."""
    return frozenset(map(str.upper, flags)) if isa == "x86_64" else _ARM_FLAGS if flags else frozenset()


@dataclass(frozen=True)
class FlagUse:
    """What an instruction does with the condition flags."""

    tests: frozenset[str] = frozenset()
    #: Certain to get a value that the architecture manual defines.
    sets: frozenset[str] = frozenset()
    #: May get a value that the manual leaves open.
    spoils: frozenset[str] = frozenset()


def flag_use(isa: str, instruction: Instruction) -> FlagUse:
    """The effect of a supported instruction on the flags."""
    return {"x86_64": _x86_flag_use, "aarch64": _arm_flag_use}[isa](instruction)


# --------------------------------------------------------------------- x86-64

_X86_REGISTERS: Mapping[str, str] = {
    **{f"{a}{b}": kind for a in "abcd" for b, kind in (("l", "r8"), ("h", "r8h"))},
    **{f"{wide}{r}": kind for r in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp") for wide, kind in (("", "r16"), ("e", "r32"), ("r", "r64"))},
    **dict.fromkeys(("sil", "dil", "bpl", "spl"), "r8"),
    **{f"r{n}{narrow}": kind for n in range(8, 16) for narrow, kind in (("", "r64"), ("d", "r32"), ("w", "r16"), ("b", "r8"))},
    **{f"{kind}{n}": kind for n in range(16) for kind in ("xmm", "ymm")},
}
_X86_REFUSED = frozenset(
    """
    call lcall ljmp retf retfq syscall sysenter sysexit sysret sysretq int int1 int3 into ud0 ud1 ud2 hlt
    cpuid rdtsc rdpmc rdmsr wrmsr clts getsec in out cli sti cld std lahf sahf enter loop loope loopne
    pushf pushfd pushfq popf popfd popfq pdep pext xlatb pause wait emms vldmxcsr vstmxcsr cldemote
    dpps dppd vdpps vdppd
    """.split()
)
_X86_REFUSED_GROUPS = frozenset("call int iret privilege fpu mmx vm sgx rtm hle fsgsbase avx512 fma4 xop 3dnow".split())
_X86_SYSTEM_OPCODES = (b"\x0f\x00", b"\x0f\x01", b"\x0f\xae", b"\x0f\xc7")
_X86_EVEX = 0x62
_X86_OPCODE_EXTENSION = 0x38
_X86_REFUSED_WIDTH = {"cmpxchg": 4, "bswap": 2}
_X86_FLOAT_TO_INT = ("cvtss2si", "cvttss2si", "cvtsd2si", "cvttsd2si")
_X86_REP_STOS = {"rep stosb": 1, "rep stosw": 2, "rep stosd": 4, "rep stosq": 8}
_X86_REP_MOVS = {"rep movsb": 1, "rep movsw": 2, "rep movsd": 4, "rep movsq": 8}
_X86_REPEATED = _X86_REP_STOS | _X86_REP_MOVS
_X86_STRINGS = frozenset((0x6C, 0x6D, 0x6E, 0x6F, 0xA4, 0xA5, 0xA6, 0xA7, 0xAA, 0xAB, 0xAC, 0xAD, 0xAE, 0xAF))
_X86_SHIFTS = ("shl", "sal", "shr", "sar", "rol", "ror", "rcl", "rcr", "shld", "shrd")
#: Their memory operand is only an address (X26).
_X86_ADDRESS_ONLY = ("lea", "nop")
#: What Capstone's account of memory leaves out (X21, X23) or has wrong (X22, X24, X25).
_X86_STACK = {"push": (0, 1), "pop": (1, 0), "call": (0, 1), "ret": (1, 0), "repz ret": (1, 0), "leave": (1, 0)}
_X86_ACCESS = {
    **dict.fromkeys(_X86_REP_STOS, _WRITE),
    **{"test": _READ, "vcvtpd2ps": _READ},
    **dict.fromkeys(("rol", "ror", "rcl", "rcr", "cmpxchg"), _READ | _WRITE),
    **dict.fromkeys(("pextrb", "pextrw", "pextrd", "pextrq", "extractps"), _WRITE),
}
_X86_SIZE = {"comisd": 8}
#: These use only half of the 16 bytes that they read, and VEX reads only that half (X06).
_X86_READ_TWICE_AS_MUCH = frozenset(f"{v}ps{way}" for v in ("", "v") for way in "llw lld llq rlw rld rlq raw rad".split())
#: Capstone does not say that they change their first operand (X27).
_X86_CHANGES_FIRST = ("vcvtpd2ps",)
#: Between two registers, these can have the encoding of a store. Then VEX also clears the upper half of the register (X12), or for
#: ``movss`` takes the upper lanes from another register (X13). The processor changes only so many bytes.
_X86_CHANGES_LESS = {"movups": 16, "movdqu": 16, "movss": 4}
#: They get at a bit by its number.
_X86_BITS = ("bt", "btc", "btr", "bts")
_X86_FUSED = ("vfmadd", "vfmsub", "vfnmadd", "vfnmsub")
#: What an address has in place of an index: nothing, or Capstone's names for a code that stands for zero.
NO_INDEX = (None, "riz", "eiz")
#: The prefix that makes operands 16 bits wide.
_X86_SHORT = 0x66
_X86_LOCK, _X86_REPNE, _X86_REP = 0xF0, 0xF2, 0xF3
_X86_VEX = (0xC4, 0xC5)
_X86_REX = range(0x40, 0x50)
#: The prefixes for the two segments that do not start at zero, fs and gs.
_X86_SEGMENTS = (0x64, 0x65)
_X86_OF_OPCODE = (_X86_LOCK, _X86_REPNE, _X86_REP, _X86_SHORT)
_X86_PREFIXES = bytes((*_X86_OF_OPCODE, 0x2E, 0x36, 0x3E, 0x26, *_X86_SEGMENTS, 0x67))
_X86_ALL_PREFIXES = _X86_PREFIXES + bytes(_X86_REX)
#: Padding may carry any prefix, and the second is a plain ret.
_X86_PADDING = ("nop", "repz ret")
#: Opcodes of one and of two bytes whose last three bits name a register.
_X86_WITH_REGISTER = {1: (0x50, 0x58, 0x90, 0xB0, 0xB8), 2: (0xC8,)}
#: Opcodes that share a byte. A field of the next byte tells them apart.
_X86_GROUPS = frozenset("80 81 83 8f c0 c1 c6 c7 d0 d1 d2 d3 f6 f7 fe ff 0f00 0f01 0f0d 0f18 0f1f 0f71 0f72 0f73 0fae 0fba 0fc7 0f38f3".split())
#: Registers that Capstone calls written although they are only read (X29).
_X86_KEPT = {("cwd", "ax"), ("cdq", "eax"), ("cqo", "rax"), ("test", "eax")}
#: Legacy vector instructions that take 16 bytes from any address. The others fault if it is not a multiple of 16.
_X86_ANYWHERE = frozenset("movdqu movups movupd lddqu".split())
#: Of those with a VEX prefix, only these ask for an aligned address.
_X86_VEX_ALIGNED = ("vmovdqa", "vmovaps", "vmovapd")


def _x86_kinds(instruction: Instruction) -> list[str]:
    kinds = []
    for operand in instruction.operands:
        if operand.type == _REGISTER:
            kinds.append(_X86_REGISTERS.get(instruction.reg_name(operand.reg), "special"))
        else:
            kinds.append("i" if operand.type == _IMMEDIATE else f"m{8 * operand.size}")
    return kinds


def _x86_opcode(instruction: Instruction) -> str:
    """The opcode with everything that belongs to it, and before it the prefixes that can change what it means."""
    whole = bytes(instruction.bytes)
    code = whole.lstrip(_X86_PREFIXES)
    before = "" if instruction.mnemonic in _X86_PADDING else "".join(f"{one:02x} " for one in sorted(whole[: -len(code)]) if one in _X86_OF_OPCODE)
    marks = ""
    if code[0] in _X86_VEX:  # a VEX prefix, which names the table of the opcode
        table, wide, code = (1, 0, code[1:]) if code[0] == 0xC5 else (code[1] & 31, code[2] >> 7, code[2:])
        found, digit = {1: "0f", 2: "0f38", 3: "0f3a"}[table] + f"{code[1]:02x}", code[2:3]
        # Two bits that say how wide something is. Some instructions ignore them.
        marks = " W" * wide + " L" * (code[0] >> 2 & 1)
    else:
        code = code[code[0] in _X86_REX :]  # a REX prefix
        size = 1 if code[0] != 0x0F else 3 if code[1] in (0x38, 0x3A) else 2
        if code[size - 1] & 0xF8 in _X86_WITH_REGISTER.get(size, ()):
            code = bytes((*code[: size - 1], code[size - 1] & 0xF8))
        found, digit = code[:size].hex(), code[size : size + 1]
    return before + found + (f"/{digit[0] >> 3 & 7}" if found in _X86_GROUPS else "") + marks


def _x86_has_stray_prefix(instruction: Instruction) -> bool:
    whole = bytes(instruction.bytes)
    code = whole.lstrip(_X86_PREFIXES)
    prefixes = whole[: -len(code)]
    if len(code) > 1 and code[0] in _X86_REX and (code[1] in _X86_ALL_PREFIXES or code[1] in _X86_VEX):
        return True
    if not prefixes:
        return False
    if instruction.mnemonic == "nop":
        return any(p in (_X86_LOCK, _X86_REPNE, _X86_REP) for p in prefixes)
    _, segment, _, address_size = instruction.prefix
    memory = any(o.type == _MEMORY for o in instruction.operands)
    if (segment and segment not in _X86_SEGMENTS) or ((segment or address_size) and not memory):
        return True
    selectors = [p for p in prefixes if p in _X86_OF_OPCODE]
    if len(prefixes) != len(selectors) + bool(segment) + bool(address_size):
        return True
    if not selectors:
        return False
    if code[0] in _X86_VEX or _X86_LOCK in selectors:
        return True
    return not _x86_uses_selectors(instruction, selectors)


def _x86_uses_selectors(instruction: Instruction, selectors: list[int]) -> bool:
    name = instruction.mnemonic
    if name in _X86_REPEATED:
        expected = [_X86_SHORT, _X86_REP] if _X86_REPEATED[name] == 2 else [_X86_REP]
        return sorted(selectors) == expected and not instruction.prefix[1] and not instruction.prefix[3]
    if name == "repz ret":
        return instruction.bytes == b"\xf3\xc3"
    if name == "endbr64":
        return selectors == [_X86_REP]
    if name in _X86_FLOAT_TO_INT or any(o.type == _REGISTER and o.size == 16 for o in instruction.operands):
        return len(selectors) == 1
    if name.startswith("j") or name in ("ret", "call"):
        return False
    short = name in ("cbw", "cwd") or (bool(instruction.operands) and instruction.operands[0].size == 2)
    expected = [_X86_SHORT] if short else []
    if name in ("popcnt", "lzcnt", "tzcnt"):
        expected.append(_X86_REP)
    return sorted(selectors) == expected


def x86_call_target(instruction: Instruction) -> int | None:
    return _x86_direct_target(instruction, "call")


def x86_tail_call_target(instruction: Instruction) -> int | None:
    return _x86_direct_target(instruction, "jmp")


def _x86_direct_target(instruction: Instruction, mnemonic: str) -> int | None:
    if instruction.mnemonic != mnemonic or _x86_has_stray_prefix(instruction) or _x86_kinds(instruction) != ["i"]:
        return None
    return instruction.operands[0].imm


def _x86_trap(instruction: Instruction) -> str | None:
    name = instruction.mnemonic
    if " " in name and name != "repz ret" and name not in _X86_REPEATED:
        return name.replace(" ", "-")
    if _x86_has_stray_prefix(instruction):
        return f"{name}-with-prefix"
    kinds = _x86_kinds(instruction)
    if name in _X86_REPEATED:
        bits = 8 * _X86_REPEATED[name]
        source = f"m{bits}" if name in _X86_REP_MOVS else f"r{bits}"
        return None if kinds == [f"m{bits}", source] else name.replace(" ", "-")
    if "special" in kinds:
        return f"{name}-with-special-register"
    if name == "jmp" and kinds != ["i"]:
        return "indirect-jump"
    opcode = bytes(instruction.bytes).lstrip(_X86_ALL_PREFIXES)
    if name in _X86_REFUSED or opcode[0] in _X86_STRINGS or opcode[0] == _X86_EVEX:
        return name
    if name == "nop" and instruction.modrm & _X86_OPCODE_EXTENSION:
        return name
    if opcode.startswith(_X86_SYSTEM_OPCODES):
        return name
    if any(instruction.group_name(group) in _X86_REFUSED_GROUPS for group in instruction.groups):
        return name
    if name.startswith(("f", "prefetch", "movnt", "vmovnt", "maskmov", "vmaskmov", "vpmaskmov")):
        return name
    if name.startswith(("vcmpeq_uq", "vcmpeq_us", "vcmpneq_oq", "vcmpneq_os")):
        return name
    if name in _X86_REFUSED_WIDTH and instruction.operands[0].size == _X86_REFUSED_WIDTH[name]:
        return name
    if name in _X86_BITS and any(o.type == _REGISTER and instruction.reg_name(o.reg) in ("sp", "esp", "rsp") for o in instruction.operands):
        return "bit-of-the-stack-pointer"  # VEX moves it before it reads it (X10)
    return None


def _x86_writes(instruction: Instruction) -> set[int]:
    """The bytes of the register file that get a new value, or at least may."""
    _, written = instruction.regs_access()
    if instruction.mnemonic in _X86_CHANGES_FIRST:
        written = [instruction.operands[0].reg]
    names = {instruction.reg_name(number) for number in written}
    if instruction.mnemonic == "cmpxchg":  # Capstone leaves out the register that it compares with (X28)
        names.add({1: "al", 2: "ax", 4: "eax", 8: "rax"}[instruction.operands[0].size])
    found: set[int] = set()
    for name in names:
        if name in ("rflags", "eflags", "rip") or (instruction.mnemonic, name) in _X86_KEPT:
            continue
        kind = _X86_REGISTERS.get(name)
        if kind is None:
            return set()  # a register that this model does not have, so the comparison fails
        first, size = registers.place("x86_64", name)
        if kind == "r32":  # clears the other half
            size = 8
        if kind == "xmm" and _has_vex_prefix(instruction):  # clears the rest of the ymm register
            size = 32
        found.update(range(first, first + size))
    return found


def _has_vex_prefix(instruction: Instruction) -> bool:
    """Every vector instruction with a VEX prefix has a name with a v, and no other instruction with operands in vector registers does."""
    return instruction.mnemonic.startswith("v")


def x86_places(instruction: Instruction) -> list[tuple[Any, int, bool, bool]]:
    """Every place in memory that the instruction uses, in order: where it is, how many bytes, and whether it loads and stores them.

    An operand says where, or ``None`` for the top of the stack.
    """
    name = instruction.mnemonic
    if name in _X86_ADDRESS_ONLY:
        return []
    found: list[tuple[Any, int, bool, bool]] = []
    for position, operand in enumerate(instruction.operands):
        if operand.type != _MEMORY:
            continue
        access, size = _X86_ACCESS.get(name, operand.access), _X86_SIZE.get(name, operand.size)
        if name in _X86_REP_MOVS:
            access = _WRITE if position == 0 else _READ
        elif name.startswith("set") or (position == 0 and _moves_a_vector(instruction)):  # X24
            access = _WRITE
        found.append((operand.mem, size, bool(access & _READ), bool(access & _WRITE)))
    pops, pushes = _X86_STACK.get(name, (0, 0))
    # A pop loads first, and a push stores last.
    top = (None, 2 if instruction.prefix[2] == _X86_SHORT and name in ("push", "pop") else 8, bool(pops), bool(pushes))
    return [top, *found] if pops else [*found, top] if pushes else found


def _x86_memory(instruction: Instruction) -> tuple[int, int]:
    """How many bytes the instruction loads and stores."""
    places = x86_places(instruction)
    return sum(size for _, size, loads, _ in places if loads), sum(size for _, size, _, stores in places if stores)


def _moves_a_vector(instruction: Instruction) -> bool:
    name = instruction.mnemonic.removeprefix("v")
    return name.startswith("mov") and any(o.type == _REGISTER and o.size >= 16 for o in instruction.operands)


@functools.cache
def _eflags() -> tuple[tuple[int, str, str], ...]:
    """Capstone's bits for what an instruction does to the flags: the bit, the verb and the flag."""
    from capstone import x86

    names = [(name.split("_"), bit) for name, bit in vars(x86).items() if name.startswith("X86_EFLAGS_")]
    return tuple((bit, words[2], words[3]) for words, bit in names if words[-1] in _X86_FLAGS)


def _x86_flag_use(instruction: Instruction) -> FlagUse:
    name = instruction.mnemonic
    if name in _X86_SHIFTS:
        return _x86_shift_flags(name, instruction.operands[0], instruction.operands[-1])
    if name.startswith("cmp") and instruction.operands[0].size == 16:  # Capstone takes `cmpltps` for a relative of `cmp` (X30)
        return FlagUse()
    found: dict[str, set[str]] = {"tests": set(), "sets": set(), "spoils": set()}
    verbs = {"TEST": "tests", "MODIFY": "sets", "SET": "sets", "RESET": "sets", "UNDEFINED": "spoils"}
    # Instructions without flags have other numbers in the same place.
    for bit, verb, flag in _eflags():
        if instruction.eflags & bit and verb in verbs:
            found[verbs[verb]].add(flag)
    match name:  # what Capstone leaves out or has wrong
        case "cmc":  # X31
            found["tests"].add("CF")
        case "imul":  # X32
            found |= {"sets": {"CF", "OF"}, "spoils": set(_X86_FLAGS - {"CF", "OF"})}
        case "test":  # X33
            found |= {"sets": set(_X86_FLAGS - {"AF"}), "spoils": {"AF"}}
        case "lzcnt":  # X34
            found["sets"].add("CF")
    return FlagUse(**{key: frozenset(flags) for key, flags in found.items()})


def _x86_shift_flags(name: str, target: Any, amount: Any) -> FlagUse:
    """These depend on the count, about which Capstone says nothing (X35)."""
    bits = 8 * target.size
    rotates, through_carry = name in ("rol", "ror"), name in ("rcl", "rcr")
    changed = frozenset(("CF", "OF")) if rotates or through_carry else _X86_FLAGS
    tests = frozenset(("CF",)) if through_carry else frozenset()
    spoils = set() if rotates or through_carry else {"AF"}
    double = name in ("shld", "shrd")
    #: From this count on, the manual leaves more open.
    enough = {"shl": bits, "sal": bits, "shr": bits, "shld": bits + 1, "shrd": bits + 1}.get(name, 64)
    if amount.type != _IMMEDIATE:
        # A count of zero changes nothing, so no flag is certain to be set.
        lost = set() if enough > 31 else changed if double else {"CF"}
        return FlagUse(tests, spoils=frozenset(spoils | {"OF"} | lost))
    count = amount.imm & (63 if bits == 64 else 31)
    if count == 0:
        # VEX works out the overflow flag of a rotation through the carry flag even then, and the processor does not.
        return FlagUse(tests, spoils=frozenset(("OF",) if through_carry else ()))
    if count > 1:
        spoils.add("OF")
    if count >= enough:
        spoils |= changed if double else {"CF"}
    return FlagUse(tests, changed - spoils, frozenset(spoils))


# -------------------------------------------------------------------- AArch64

_ARM_REGISTERS: Mapping[str, str] = {
    **{f"{kind}{n}": kind for kind in "wx" for n in range(31)},
    **{f"{kind}{n}": kind for kind in "bhsdqv" for n in range(32)},
    **{"fp": "x", "x29": "x", "lr": "x", "x30": "x", "wzr": "w", "xzr": "x", "sp": "sp", "wsp": "wsp"},
}
_ARM_REFUSED = frozenset("udiv sdiv bl udf prfm prfum".split())
_ARM_SYSTEM_AND_REGISTER_BRANCHES = (0xD4, 0xD5, 0xD6, 0xD7)
_ARM_MEMORY = frozenset(
    """
    ld1 ld1r ldp ldpsw ldr ldrb ldrh ldrsb ldrsh ldrsw ldur ldurb ldurh ldursb ldursh ldursw
    st1 stp str strb strh stur sturb sturh
    """.split()
)
_ARM_COMPARES = ("cmp", "cmn", "tst")
#: Capstone does not always say that these write to their first operand (X39).
_ARM_LEFT_OUT = ("adds", "mov", "smov", "umov")
_ARM_TESTS_FLAGS = frozenset("adc adcs sbc sbcs ngc ngcs csel csinc csinv csneg cset csetm cinc cinv cneg ccmp ccmn".split())


def _arm_name(instruction: Instruction, register: int) -> str:
    name = instruction.reg_name(register)
    return {"fp": "x29", "lr": "x30"}.get(name, name)


def _arm_kinds(instruction: Instruction) -> list[str]:
    from capstone import arm64

    kinds = []
    for position, operand in enumerate(instruction.operands):
        if operand.type == _REGISTER:
            kind = _ARM_REGISTERS.get(instruction.reg_name(operand.reg), "special")
            if operand.vas:
                kind += "." + _constant_name(arm64, "ARM64_VAS_", operand.vas).lower()
            kind += "[]" if operand.vector_index >= 0 else ""
        elif operand.type == _MEMORY:
            at = operand.mem
            parts = [_ARM_REGISTERS.get(instruction.reg_name(at.base), "special")] if at.base else []
            parts += [_ARM_REGISTERS.get(instruction.reg_name(at.index), "special") + _arm_modifier(arm64, operand)] if at.index else []
            parts += ["i"] if at.disp else []
            kinds.append(f"[{', '.join(parts)}]" + ("!" if instruction.writeback and position == len(instruction.operands) - 1 else ""))
            continue
        else:
            kind = "i" if operand.type in (_IMMEDIATE, arm64.ARM64_OP_CIMM) else _constant_name(arm64, "ARM64_OP_", operand.type).lower()
        kinds.append(kind + _arm_modifier(arm64, operand))
    return kinds


def _arm_opcode(instruction: Instruction) -> str:
    """The highest byte, which tells the groups of instructions apart, such as the three ways to load a constant."""
    highest = instruction.bytes[3]
    if instruction.mnemonic in ("adr", "adrp"):  # two bits of the distance are in it
        highest &= 0x9F
    return f"{highest:02x}"


def _arm_modifier(names: Any, operand: Any) -> str:
    found = f", {_constant_name(names, 'ARM64_EXT_', operand.ext).lower()}" if operand.ext else ""
    return found + (f", {_constant_name(names, 'ARM64_SFT_', operand.shift.type).lower()} i" if operand.shift.type else "")


@functools.cache
def _constant_name(module: Any, prefix: str, value: int) -> str:
    return next(name.removeprefix(prefix) for name, number in vars(module).items() if name.startswith(prefix) and number == value)


def _arm_trap(instruction: Instruction) -> str | None:
    name = instruction.mnemonic
    if name in _ARM_REFUSED or name.startswith(("cas", "swp", "scvtf", "ucvtf", "bfcvt", "bfml", "bfdot")):
        return name
    if name.startswith("f") and name != "fmov":
        return name
    if name.startswith(("ld", "st")) and name not in _ARM_MEMORY:
        return name
    if instruction.bytes[3] in _ARM_SYSTEM_AND_REGISTER_BRANCHES and name not in ("nop", "bti", "ret"):
        return name
    if "special" in "".join(_arm_kinds(instruction)):
        return f"{instruction.mnemonic}-with-special-register"
    if instruction.writeback and _arm_moves_what_it_loads(instruction):
        return f"{instruction.mnemonic}-over-its-own-address"
    return None


def _arm_moves_what_it_loads(instruction: Instruction) -> bool:
    """Whether the register that holds the address gets a new address, and is loaded or stored as well. Arm's manual leaves the outcome open (X62)."""
    place = next(i for i, operand in enumerate(instruction.operands) if operand.type == _MEMORY)
    moved = _arm_name(instruction, instruction.operands[place].mem.base)
    return any(_arm_name(instruction, other.reg).replace("w", "x") == moved for other in instruction.operands[:place])


def _arm_writes(instruction: Instruction) -> set[int]:
    if instruction.mnemonic in _ARM_COMPARES:  # Capstone takes the first operand for the result (X38)
        return set()
    _, written = instruction.regs_access()
    names = {_arm_name(instruction, number) for number in written}
    if instruction.mnemonic in _ARM_LEFT_OUT:
        names.add(_arm_name(instruction, instruction.operands[0].reg))
    found: set[int] = set()
    for name in names - {"nzcv", "wzr", "xzr"}:
        kind = _ARM_REGISTERS.get(name)
        if kind is None:
            return set()
        # A write to half of a register clears the rest. One to a vector register does too, unless it replaces a lane.
        whole = {"w": f"x{name[1:]}", "wsp": "sp"}.get(kind, f"q{name[1:]}" if kind in "bhsdqv" else name)
        first, size = registers.place("aarch64", whole)
        found.update(range(first, first + size))
    return found


def _arm_memory(instruction: Instruction) -> tuple[int, int]:
    """How many bytes the instruction loads and stores. Capstone does not say (X40)."""
    operands = instruction.operands
    if not any(o.type == _MEMORY for o in operands) and not (instruction.mnemonic.startswith("ldr") and operands[-1].type == _IMMEDIATE):
        return 0, 0
    name = instruction.mnemonic
    narrow = {"b": 1, "h": 2, "w": 4}.get(name[-1], 0) if name not in ("stp", "ldp") and name[-1] in "bhw" else 0
    sizes = {"b": 1, "h": 2, "s": 4, "w": 4, "d": 8, "x": 8, "q": 16, "v": 16}
    if name == "ld1r":  # one lane, which goes to all of them
        return {"b": 1, "h": 2, "s": 4, "d": 8}[_arm_kinds(instruction)[0][-1]], 0
    total = sum(narrow or _arm_lane(o) or sizes[_ARM_REGISTERS[instruction.reg_name(o.reg)]] for o in operands if o.type == _REGISTER)
    return (total, 0) if name.startswith("ld") else (0, total)


def _arm_lane(operand: Any) -> int:
    """The size of a vector operand in memory, if it is not the whole register."""
    from capstone import arm64

    if not operand.vas:
        return 0
    count, lane = _constant_name(arm64, "ARM64_VAS_", operand.vas)[:-1], {"B": 1, "H": 2, "S": 4, "D": 8, "Q": 16}
    size = lane[_constant_name(arm64, "ARM64_VAS_", operand.vas)[-1]]
    return size if operand.vector_index >= 0 else int(count or 1) * size


def _arm_flag_use(instruction: Instruction) -> FlagUse:
    name = instruction.mnemonic
    tests = name in _ARM_TESTS_FLAGS or name.startswith("b.")
    return FlagUse(tests=_ARM_FLAGS if tests else frozenset(), sets=_ARM_FLAGS if instruction.update_flags else frozenset())


# ----------------------------------------------------------------- corrections

#: When the manual leaves the result of an instruction open (X14, X15). The last two are about a shift, by ``cl`` or by a constant.
EMPTY_SOURCE, LONG_SHIFT, ALWAYS = "the source is zero", "the count is larger than the operand", "always"


@dataclass(frozen=True)
class Correction:
    """What the processor does besides what the lifted code of an instruction says, or instead of it."""

    #: The address of a vector operand has to be a multiple of this, or the processor faults (X05).
    alignment: int = 1
    #: The processor reads so many times as many bytes. It could fault on the ones that the lifted code leaves out (X06, X07).
    widening: int = 1
    #: The stack pointer is the base of an address. AArch64 traps if it is not a multiple of 16 (X19).
    stack_is_base: bool = False
    #: The lifted code gets at a bit by way of the byte that holds it. This is where VEX keeps the register with the number of the bit:
    #: its first byte, and its size.
    bit_number: tuple[int, int] | None = None
    #: The processor loads and stores all of the operand with that bit, which has so many bytes (X09). If there are none, the operand is
    #: a register. VEX puts it into scratch space on the stack, and the processor does not touch memory at all (X08).
    word: int = 0
    #: The quotient has to fit into so many bits, or the processor faults (X11).
    quotient: int = 0
    #: The processor changes only so many bytes at the lower end of a vector register, and the lifted code changes more.
    changes: int = 0
    #: When the manual leaves the result open.
    open: str = ""
    #: A multiplication with an addition: whether the product and the other summand change their sign. The lifted code changes
    #: the sign of the result instead, which is wrong for zero, for NaNs, and when numbers are rounded up or down (X16). If every
    #: other lane subtracts, the second is None, and the lifted code says which lanes. Only the sign of a NaN is wrong then (X17).
    fused: tuple[bool, bool | None] | None = None


NOTHING = Correction()


def index_register(isa: str, instruction: Instruction) -> str:
    """The whole register that an access to memory multiplies or adds to its base, if there is one."""
    found = (instruction.reg_name(o.mem.index) for o in instruction.operands if o.type == _MEMORY and o.mem.index)
    if instruction.mnemonic in _X86_ADDRESS_ONLY or (index := next(found, None)) in NO_INDEX:
        return ""
    return registers.whole(isa, index)


def x86_bit_number(instruction: Instruction) -> str:
    """The register that says which bit an instruction gets at, if there is one. In memory, that bit can be far away from the operand."""
    second = instruction.operands[1] if instruction.mnemonic in _X86_BITS else None
    return instruction.reg_name(second.reg) if second and second.type == _REGISTER else ""


def correction(isa: str, instruction: Instruction) -> Correction:
    """How to read the lifted code of an instruction."""
    if isa == "aarch64":
        base = any(o.type == _MEMORY and instruction.reg_name(o.mem.base) == "sp" for o in instruction.operands)
        return Correction(stack_is_base=True) if base else NOTHING
    name = instruction.mnemonic
    if number := x86_bit_number(instruction):
        first = instruction.operands[0]
        return Correction(bit_number=registers.place(isa, number), word=first.size if first.type == _MEMORY else 0)
    if name in ("div", "idiv"):
        return Correction(quotient=8 * instruction.operands[0].size)
    if name in ("bsf", "bsr"):
        return Correction(open=EMPTY_SOURCE)
    if name in ("shld", "shrd") and instruction.operands[0].size == 2:
        count = instruction.operands[2]
        return Correction(open=LONG_SHIFT if count.type != _IMMEDIATE else ALWAYS if count.imm & 31 > 16 else "")
    if name in _X86_CHANGES_LESS and all(o.type == _REGISTER for o in instruction.operands):
        return Correction(changes=_X86_CHANGES_LESS[name])
    if name.startswith(_X86_FUSED):
        alternates = name.startswith(("vfmaddsub", "vfmsubadd"))
        return Correction(fused=(name.startswith("vfn"), None if alternates else "msub" in name))
    # With 256 bits, `vmovddup` leaves out every other 8 bytes (X07).
    half = name in _X86_READ_TWICE_AS_MUCH or (name == "vmovddup" and instruction.operands[1].size == 32)
    return Correction(alignment=_x86_alignment(instruction), widening=2 if half else 1)


def _x86_alignment(instruction: Instruction) -> int:
    size = max((_X86_SIZE.get(instruction.mnemonic, o.size) for o in instruction.operands if o.type == _MEMORY), default=0)
    if size < 16 or instruction.mnemonic in _X86_ADDRESS_ONLY:
        return 1
    if _has_vex_prefix(instruction):
        return size if instruction.mnemonic in _X86_VEX_ALIGNED else 1
    return 1 if instruction.mnemonic in _X86_ANYWHERE else 16


# -------------------------------------------------------------------- features

#: What every processor of the ISA has.
_BASELINE = frozenset("sse1 sse2 cmov neon fparmv8".split())
_NO_FEATURE = frozenset("jump call ret int privilege branch_relative mode64 not64bitmode novlx".split())
#: The manual's name for what Capstone calls otherwise.
_FEATURES = {"sse41": "SSE4.1", "sse42": "SSE4.2", "bmi": "BMI1"}
#: What Capstone does not say (X36).
_X86_UNSAID = {"popcnt": "POPCNT", "lzcnt": "LZCNT", "movbe": "MOVBE", **dict.fromkeys(("palignr", "pabsb", "pabsw", "pabsd"), "SSSE3")}


def features(isa: str, instruction: Instruction) -> set[str]:
    """What the processor needs besides the baseline of its instruction set, by the names in its manual."""
    groups = {instruction.group_name(number) for number in instruction.groups} - _NO_FEATURE - _BASELINE
    found, name = {_FEATURES.get(group, group.upper()) for group in groups}, instruction.mnemonic
    if isa == "x86_64":
        if name in _X86_UNSAID:
            found.add(_X86_UNSAID[name])
        elif name.startswith(_X86_FUSED):  # X36
            found.add("FMA")
        elif not found and _has_vex_prefix(instruction):  # integers in 256 bits came later
            found.add("AVX2" if name.startswith("vp") and "ymm" in _x86_kinds(instruction) else "AVX")
    return found


# ----------------------------------------------------------------------- audit

_STATEMENTS = frozenset(("Ist_IMark", "Ist_NoOp", "Ist_AbiHint", "Ist_WrTmp", "Ist_Put", "Ist_Store", "Ist_Exit", "Ist_CAS"))
_KINDS = {"x86_64": _x86_kinds, "aarch64": _arm_kinds}
_OPCODES = {"x86_64": _x86_opcode, "aarch64": _arm_opcode}
_TRAPS = {"x86_64": _x86_trap, "aarch64": _arm_trap}
_WRITES = {"x86_64": _x86_writes, "aarch64": _arm_writes}
_MEMORY_USE = {"x86_64": _x86_memory, "aarch64": _arm_memory}


@functools.cache
def _bytes(isa: str, names: tuple[str, ...]) -> frozenset[int]:
    found: set[int] = set()
    for name in names:
        first, size = registers.place(isa, name)
        found.update(range(first, first + size))
    return frozenset(found)


def audit(isa: str, instruction: Instruction, statements: Iterable[Any], types: Any, counter: int) -> str:
    """What the lifted code of one instruction does otherwise than the machine, or nothing if the two accounts agree.

    ``counter`` is where VEX keeps the program counter, which it writes when it likes.
    """
    differs = correction(isa, instruction)
    written: set[int] = set()
    loads = stores = 0
    for statement in statements:
        if statement.tag not in _STATEMENTS:
            return f"it has an effect of the kind {statement.tag.removeprefix('Ist_')}"
        if statement.tag == "Ist_Put":
            written.update(range(statement.offset, statement.offset + changed_bytes(differs, statement.data.result_size(types))))
        elif statement.tag == "Ist_Store":
            stores += statement.data.result_size(types) // 8
        elif statement.tag == "Ist_CAS":  # an exchange, which this model takes for a load and a store
            stores += statement.dataLo.result_size(types) // 8
        for expression in statement.expressions:
            loads += expression.result_size(types) // 8 if expression.tag == "Iex_Load" else 0
    abi = _ABI[isa]
    flags, general = _bytes(isa, registers.FLAGS), _general_registers(isa)
    expected, now = _WRITES[isa](instruction), written - flags - _bytes(isa, abi.ignored) - set(range(counter, counter + 8))
    if differs.bit_number and not differs.word:  # it moves the stack pointer out of the way and back
        now, loads, stores = now - _bytes(isa, (abi.stack_pointer,)), 0, 0
    if extra := now - expected:
        return f"the lifted code also writes to {_named(isa, extra)}"
    if lost := (expected - now) & general:
        return f"the lifted code does not write to {_named(isa, lost)}"
    loads, stores = loads * differs.widening * (differs.word or 1), stores * (differs.word or 1)
    if (loads, stores) != (memory := _MEMORY_USE[isa](instruction)):
        return f"the lifted code loads {loads} and stores {stores} bytes, but the instruction loads {memory[0]} and stores {memory[1]}"
    use = flag_use(isa, instruction)
    if use.sets and not written & flags:
        return "the lifted code does not change the flags"
    # A shift by nothing keeps the flags, and the lifted code says so by writing them back.
    if written & flags and not (use.sets | use.spoils or (isa == "x86_64" and instruction.mnemonic in _X86_SHIFTS)):
        return "the lifted code changes the flags"
    return ""


def changed_bytes(differs: Correction, bits: int) -> int:
    """How many bytes the processor changes where the lifted code writes so many bits to a register."""
    return differs.changes if differs.changes and bits >= 128 else bits // 8


_ABI = {"x86_64": registers.SYSV, "aarch64": registers.AAPCS64}


def _general_registers(isa: str) -> frozenset[int]:
    return _bytes(isa, tuple(name for name, bits in _ABI[isa].registers.items() if bits == 64 and name not in registers.FLAGS))


def _named(isa: str, places: set[int]) -> str:
    """The register that holds the first of some bytes of the register file."""
    first = min(places)
    for name in _ABI[isa].registers:
        start, size = registers.place(isa, name)
        if start <= first < start + size:
            return name
    return f"byte {first} of the register file"
