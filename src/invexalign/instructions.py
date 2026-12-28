"""Which machine instructions this tool vouches for.

angr lifts far more instructions than anyone has checked here. One is accepted
only if it is listed below, and ``tests/test_instructions.py`` compares every
listed one with an independent emulator. Anything else becomes a location that
a proof has to show to be unreachable.

Condition flags need a second look, for two reasons. x86 instructions leave some
of them undefined, so processors may differ, yet the lifter quietly picks a
value. And at function entry the flags are whatever the caller left. The second
half of this file says which flags each instruction tests and sets, so that code
which depends on an undefined flag is refused too.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

#: A decoded instruction from Capstone, with its operands.
Instruction = Any

#: Capstone numbers the kinds of operand alike on both ISAs.
_REGISTER, _IMMEDIATE, _MEMORY = 1, 2, 3


def refusal(isa: str, instruction: Instruction) -> str | None:
    """Why the tool does not support an instruction, or None if it does."""
    return {"x86_64": _refuse_x86, "aarch64": _refuse_arm}[isa](instruction)


# --------------------------------------------------------------------- x86-64

_X86 = frozenset(
    [
        "mov",
        "movabs",
        "movzx",
        "movsx",
        "movsxd",
        "lea",
        "xchg",
        "push",
        "pop",
        "leave",
        "bswap",
        "add",
        "sub",
        "adc",
        "sbb",
        "inc",
        "dec",
        "neg",
        "cmp",
        "imul",
        "mul",
        "cbw",
        "cwde",
        "cdqe",
        "cwd",
        "cdq",
        "cqo",
        "and",
        "or",
        "xor",
        "not",
        "test",
        "bt",
        "shl",
        "shr",
        "sar",
        "rol",
        "ror",
        "stc",
        "clc",
        "cmc",
        "jmp",
        "ret",
        "nop",
        "endbr64",
    ]
)

#: Which flags each condition looks at, by the suffix of jcc, setcc and cmovcc.
_X86_CONDITIONS = {
    "o": "OF", "no": "OF", "b": "CF", "ae": "CF", "e": "ZF", "ne": "ZF", "be": "CF ZF", "a": "CF ZF", "s": "SF", "ns": "SF",
    "p": "PF", "np": "PF", "l": "SF OF", "ge": "SF OF", "le": "ZF SF OF", "g": "ZF SF OF",
}  # fmt: skip

_X86_REGISTERS = frozenset(
    [f"{a}{b}" for a in "abcd" for b in "hl"]
    + [f"{wide}{r}" for r in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp") for wide in ("", "e", "r")]
    + ["sil", "dil", "bpl", "spl"]
    + [f"r{n}{narrow}" for n in range(8, 16) for narrow in ("", "d", "w", "b")]
)


def _x86_condition(name: str) -> str | None:
    """The condition suffix of a jcc, setcc or cmovcc."""
    for prefix in ("cmov", "set", "j"):
        if name.startswith(prefix) and name[len(prefix) :] in _X86_CONDITIONS:
            return name[len(prefix) :]
    return None


def _refuse_x86(instruction: Instruction) -> str | None:
    name = instruction.mnemonic
    if name in ("nop", "repz ret"):  # padding may carry any prefix, and the second is a plain ret
        return None
    if name not in _X86 and _x86_condition(name) is None:
        return name.replace(" ", "-")
    lock_or_repeat, segment, _, address_size = instruction.prefix
    if lock_or_repeat or segment or address_size:
        return f"{name}-with-prefix"
    kinds = [operand.type for operand in instruction.operands]
    if any(o.type == _REGISTER and instruction.reg_name(o.reg) not in _X86_REGISTERS for o in instruction.operands):
        return f"{name}-with-special-register"
    if name == "xchg" and _MEMORY in kinds:
        return "atomic-xchg"
    # VEX runs `bt` with a bit number from a register through scratch space on
    # the stack, which a processor does not touch.
    if name == "bt" and kinds != [_REGISTER, _IMMEDIATE]:
        return "bt-with-variable-bit"
    if name in ("push", "pop") and instruction.operands[0].size == 2:
        return f"16-bit-{name}"
    if name == "jmp" and kinds != [_IMMEDIATE]:
        return "indirect-jump"
    return None


# -------------------------------------------------------------------- AArch64

_ARM_SETS_FLAGS = frozenset(["adds", "subs", "adcs", "sbcs", "ands", "bics", "negs", "ngcs", "cmp", "cmn", "tst", "ccmp", "ccmn"])
_ARM_TESTS_FLAGS = frozenset(
    ["adc", "adcs", "sbc", "sbcs", "ngc", "ngcs", "csel", "csinc", "csinv", "csneg", "cset", "csetm", "cinc", "cinv", "cneg", "ccmp", "ccmn"]
)
_ARM_MEMORY = frozenset(
    [
        "ldr",
        "ldrb",
        "ldrh",
        "ldrsb",
        "ldrsh",
        "ldrsw",
        "ldur",
        "ldurb",
        "ldurh",
        "ldursb",
        "ldursh",
        "ldursw",
        "ldp",
        "ldpsw",
        "str",
        "strb",
        "strh",
        "stur",
        "sturb",
        "sturh",
        "stp",
    ]
)
_ARM_PLAIN = frozenset(
    [
        "add",
        "sub",
        "neg",
        "and",
        "orr",
        "orn",
        "eor",
        "eon",
        "bic",
        "mvn",
        "mov",
        "movz",
        "movn",
        "movk",
        "adr",
        "adrp",
        "mul",
        "madd",
        "msub",
        "mneg",
        "smull",
        "umull",
        "smaddl",
        "umaddl",
        "smsubl",
        "umsubl",
        "smnegl",
        "umnegl",
        "smulh",
        "umulh",
        "lsl",
        "lsr",
        "asr",
        "ror",
        "extr",
        "ubfx",
        "sbfx",
        "bfi",
        "bfxil",
        "ubfiz",
        "sbfiz",
        "bfc",
        "uxtb",
        "uxth",
        "uxtw",
        "sxtb",
        "sxth",
        "sxtw",
        "clz",
        "cls",
        "rbit",
        "rev",
        "rev16",
        "rev32",
        "b",
        "cbz",
        "cbnz",
        "tbz",
        "tbnz",
        "ret",
        "nop",
        "bti",
    ]
)
_ARM_BRANCHES = frozenset(f"b.{c}" for c in ["eq", "ne", "hs", "lo", "mi", "pl", "vs", "vc", "hi", "ls", "ge", "lt", "gt", "le"])
_ARM = _ARM_PLAIN | _ARM_SETS_FLAGS | _ARM_TESTS_FLAGS | _ARM_MEMORY | _ARM_BRANCHES
_ARM_REGISTERS = frozenset([f"{view}{n}" for view in "wx" for n in range(31)] + ["sp", "wsp", "wzr", "xzr"])


def _refuse_arm(instruction: Instruction) -> str | None:
    name, operands = instruction.mnemonic, instruction.operands
    if name not in _ARM:
        return name
    moved = [instruction.reg_name(o.reg) for o in operands if o.type == _REGISTER]
    if not _ARM_REGISTERS.issuperset(moved):
        return f"{name}-with-special-register"
    if name in _ARM_MEMORY:
        # The architecture does not say what these do: "constrained unpredictable".
        bases = [instruction.reg_name(o.mem.base) for o in operands if o.type == _MEMORY]
        if instruction.writeback and {r.lstrip("wx") for r in moved} & {b.lstrip("wx") for b in bases}:
            return f"{name}-over-its-own-base"
        if name.startswith("ldp") and moved[0] == moved[1]:
            return f"{name}-to-one-register"
    return None


def stack_pointer_is_base(isa: str, instruction: Instruction) -> bool:
    """Whether an AArch64 load or store traps if the stack pointer is misaligned."""
    if isa != "aarch64" or instruction.mnemonic not in _ARM_MEMORY:
        return False
    return any(o.type == _MEMORY and instruction.reg_name(o.mem.base) == "sp" for o in instruction.operands)


# ------------------------------------------------------------ condition flags

_X86_FLAGS = frozenset(("CF", "PF", "AF", "ZF", "SF", "OF"))
#: AArch64 instructions set all four flags or none, and never leave one undefined.
_ARM_FLAGS = frozenset(("NZCV",))
FLAGS = {"x86_64": _X86_FLAGS, "aarch64": _ARM_FLAGS}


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


def _x86_flag_use(instruction: Instruction) -> FlagUse:
    name = instruction.mnemonic
    if condition := _x86_condition(name):
        return FlagUse(tests=frozenset(_X86_CONDITIONS[condition].split()))
    carry, adjust, both = frozenset(("CF",)), frozenset(("AF",)), frozenset(("CF", "OF"))
    match name:
        case "add" | "sub" | "cmp" | "neg":
            return FlagUse(sets=_X86_FLAGS)
        case "adc" | "sbb":
            return FlagUse(tests=carry, sets=_X86_FLAGS)
        case "inc" | "dec":
            return FlagUse(sets=_X86_FLAGS - carry)
        case "and" | "or" | "xor" | "test":
            return FlagUse(sets=_X86_FLAGS - adjust, spoils=adjust)
        case "imul" | "mul":
            return FlagUse(sets=both, spoils=_X86_FLAGS - both)
        case "bt":
            return FlagUse(sets=carry, spoils=_X86_FLAGS - carry - {"ZF"})
        case "stc" | "clc":
            return FlagUse(sets=carry)
        case "cmc":
            return FlagUse(tests=carry, sets=carry)
        case "shl" | "shr" | "sar" | "rol" | "ror":
            return _x86_shift_flags(name, *instruction.operands)
    return FlagUse()


def _x86_shift_flags(name: str, target: Any, amount: Any) -> FlagUse:
    bits = 8 * target.size
    rotates = name in ("rol", "ror")
    changed = frozenset(("CF", "OF")) if rotates else _X86_FLAGS
    spoils = set() if rotates else {"AF"}
    if amount.type != _IMMEDIATE:
        # A count of zero changes nothing, so no flag is certain to be set.
        return FlagUse(spoils=frozenset(spoils | {"OF"} | ({"CF"} if bits < 32 and name in ("shl", "shr") else set())))
    count = amount.imm & (63 if bits == 64 else 31)
    if count == 0:
        return FlagUse()
    if count > 1:
        spoils.add("OF")
    if count >= bits and name in ("shl", "shr"):
        spoils.add("CF")
    return FlagUse(sets=changed - spoils, spoils=frozenset(spoils))


def _arm_flag_use(instruction: Instruction) -> FlagUse:
    name = instruction.mnemonic
    tests = name in _ARM_TESTS_FLAGS or name in _ARM_BRANCHES
    return FlagUse(tests=_ARM_FLAGS if tests else frozenset(), sets=_ARM_FLAGS if name in _ARM_SETS_FLAGS else frozenset())
