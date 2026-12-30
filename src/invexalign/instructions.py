"""Which machine instructions this tool vouches for.

angr lifts far more instructions than anyone has checked here, and a lifter can leave
something out. So an instruction is accepted only if it passes three tests:

1. **No known trap.** Some forms do more than the lifted code says, or leave open what
   they do. :func:`refusal` names them, one by one, with the reason.
2. **The accounts agree.** Capstone and VEX describe the same bytes, each in its own
   way: which registers and flags change, and how many bytes of memory are read and
   written. :func:`audit` compares the two, statement by statement, and also asks for a
   meaning of every operation that VEX uses.
3. **Somebody has looked.** ``tests/test_instructions.py`` runs every form next to a
   processor or an emulator that shares no code with VEX. The forms that went through
   this are listed in :mod:`invexalign.forms`, which is generated from those tests. A
   form is a name with the kinds of its operands, such as ``paddd`` with ``xmm, m128``.

Anything else becomes a location that a proof has to show to be unreachable.

Condition flags need a second look, for two reasons. x86 instructions leave some
of them undefined, so processors may differ, yet the lifter quietly picks a
value. And at function entry the flags are whatever the caller left. So
:func:`flag_use` says which flags each instruction tests and sets, and code
which depends on an undefined flag is refused too.
"""

from __future__ import annotations

import functools
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from . import isa as registers
from .forms import FORMS

#: A decoded instruction from Capstone, with its operands.
Instruction = Any

#: Capstone numbers the kinds of operand alike on both ISAs.
_REGISTER, _IMMEDIATE, _MEMORY = 1, 2, 3
_READ, _WRITE = 1, 2


def refusal(isa: str, instruction: Instruction) -> str | None:
    """Why the tool does not support an instruction, or None if it does."""
    if trap := _TRAPS[isa](instruction):
        return trap
    return None if tested(isa, instruction) else instruction.mnemonic.replace(" ", "-")


def operands(isa: str, instruction: Instruction) -> str:
    """The kinds of an instruction's operands. With its name, they make up its form."""
    return ", ".join(_KINDS[isa](instruction))


def tested(isa: str, instruction: Instruction) -> bool:
    return operands(isa, instruction) in FORMS[isa].get(instruction.mnemonic, ())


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


# --------------------------------------------------------------------- x86-64

_X86_REGISTERS: Mapping[str, str] = {
    **{f"{a}{b}": kind for a in "abcd" for b, kind in (("l", "r8"), ("h", "r8h"))},
    **{f"{wide}{r}": kind for r in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp") for wide, kind in (("", "r16"), ("e", "r32"), ("r", "r64"))},
    **dict.fromkeys(("sil", "dil", "bpl", "spl"), "r8"),
    **{f"r{n}{narrow}": kind for n in range(8, 16) for narrow, kind in (("", "r64"), ("d", "r32"), ("w", "r16"), ("b", "r8"))},
    **{f"{kind}{n}": kind for n in range(16) for kind in ("xmm", "ymm")},
}
_X86_SHIFTS = ("shl", "shr", "sar", "rol", "ror")
#: Their memory operand is only an address.
_X86_ADDRESS_ONLY = ("lea", "nop", "endbr64")
#: What Capstone's account of memory leaves out or has wrong.
_X86_STACK = {"push": (0, 1), "pop": (1, 0), "call": (0, 1), "ret": (1, 0), "repz ret": (1, 0), "leave": (1, 0)}
_X86_ACCESS = {
    **{"rol": _READ | _WRITE, "ror": _READ | _WRITE, "test": _READ},
    **dict.fromkeys(("pextrb", "pextrw", "pextrd", "pextrq", "extractps", "stmxcsr"), _WRITE),
}
_X86_SIZE = {"comisd": 8}
#: These use only half of the 16 bytes that they read, and the lifter reads only that half.
_X86_READ_TWICE_AS_MUCH = frozenset("psllw pslld psllq psrlw psrld psrlq psraw psrad".split())
#: Between two registers, these can have the encoding of a store. Then VEX also clears the upper half of the register, or for ``movss``
#: takes the upper lanes from another register. The processor changes only so many bytes.
_X86_CHANGES_LESS = {"movups": 16, "movdqu": 16, "movss": 4}
#: Registers that Capstone calls written although they are only read.
_X86_KEPT = {"cwd": "ax", "cdq": "eax", "cqo": "rax"}
#: Legacy vector instructions that take 16 bytes from any address. The others fault if it is not a multiple of 16.
_X86_ANYWHERE = frozenset("movdqu movups movupd lddqu".split())
#: Of those with a VEX prefix, only these ask for an aligned address.
_X86_VEX_ALIGNED = frozenset("vmovdqa vmovaps vmovapd vmovntdq vmovntps vmovntpd vmovntdqa".split())


def _x86_kinds(instruction: Instruction) -> list[str]:
    kinds = []
    for operand in instruction.operands:
        if operand.type == _REGISTER:
            kinds.append(_X86_REGISTERS.get(instruction.reg_name(operand.reg), "special"))
        else:
            kinds.append("i" if operand.type == _IMMEDIATE else f"m{8 * operand.size}")
    return kinds


def _x86_trap(instruction: Instruction) -> str | None:
    name = instruction.mnemonic
    if name in ("nop", "repz ret"):  # padding may carry any prefix, and the second is a plain ret
        return None
    if " " in name:  # lock, rep and the like
        return name.replace(" ", "-")
    lock_or_repeat, segment, _, address_size = instruction.prefix
    if (tested("x86_64", instruction) or name in ("mov", "lea")) and (lock_or_repeat or segment or address_size):
        return f"{name}-with-prefix"
    kinds = _x86_kinds(instruction)
    if "special" in kinds and name == "mov":
        return f"{name}-with-special-register"
    # The memory form is atomic, prefix or not.
    if name == "xchg" and any(kind.startswith("m") for kind in kinds):
        return "atomic-xchg"
    # VEX runs `bt` with a bit number from a register through scratch space on
    # the stack, which a processor does not touch.
    if name == "bt" and (not kinds[0].startswith("r") or kinds[1] != "i"):
        return "bt-with-variable-bit"
    if name in ("push", "pop") and instruction.operands[0].size == 2:
        return f"16-bit-{name}"
    if name == "jmp" and kinds != ["i"]:
        return "indirect-jump"
    return None


def _x86_writes(instruction: Instruction) -> set[int]:
    """The bytes of the register file that get a new value, or at least may."""
    _, written = instruction.regs_access()
    found: set[int] = set()
    for number in written:
        name = instruction.reg_name(number)
        if name in ("rflags", "eflags", "rip") or _X86_KEPT.get(instruction.mnemonic) == name:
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
        if name.startswith("set") or (position == 0 and _moves_a_vector(instruction)):
            access = _WRITE
        found.append((operand.mem, size, bool(access & _READ), bool(access & _WRITE)))
    pops, pushes = _X86_STACK.get(name, (0, 0))
    # Everything that goes on the stack has 8 bytes, since the 16-bit forms are refused. A pop loads first, and a push stores last.
    top = (None, 8, bool(pops), bool(pushes))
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
        return _x86_shift_flags(name, *instruction.operands)
    if name.startswith("cmp") and instruction.operands[0].size == 16:  # Capstone takes `cmpltps` for a relative of `cmp`
        return FlagUse()
    found: dict[str, set[str]] = {"tests": set(), "sets": set(), "spoils": set()}
    verbs = {"TEST": "tests", "MODIFY": "sets", "SET": "sets", "RESET": "sets", "UNDEFINED": "spoils"}
    # Instructions without flags have other numbers in the same place.
    for bit, verb, flag in _eflags():
        if instruction.eflags & bit and verb in verbs:
            found[verbs[verb]].add(flag)
    match name:  # what Capstone leaves out or has wrong
        case "cmc":
            found["tests"].add("CF")
        case "imul" | "mul":
            found |= {"sets": {"CF", "OF"}, "spoils": set(_X86_FLAGS - {"CF", "OF"})}
        case "test":
            found |= {"sets": set(_X86_FLAGS - {"AF"}), "spoils": {"AF"}}
        case "bt":
            found |= {"sets": {"CF"}, "spoils": set(_X86_FLAGS - {"CF", "ZF"})}
    return FlagUse(**{key: frozenset(flags) for key, flags in found.items()})


def _x86_shift_flags(name: str, target: Any, amount: Any) -> FlagUse:
    """These depend on the count, about which Capstone says nothing."""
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


# -------------------------------------------------------------------- AArch64

_ARM_REGISTERS: Mapping[str, str] = {
    **{f"{kind}{n}": kind for kind in "wx" for n in range(31)},
    **{f"{kind}{n}": kind for kind in "bhsdqv" for n in range(32)},
    **{"fp": "x", "x29": "x", "lr": "x", "x30": "x", "wzr": "w", "xzr": "x", "sp": "sp", "wsp": "wsp"},
}
_ARM_COMPARES = ("cmp", "cmn", "tst")
#: Capstone does not always say that these write to their first operand.
_ARM_LEFT_OUT = ("adds", "subs", "mov", "smov", "umov")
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


def _arm_modifier(names: Any, operand: Any) -> str:
    found = f", {_constant_name(names, 'ARM64_EXT_', operand.ext).lower()}" if operand.ext else ""
    return found + (f", {_constant_name(names, 'ARM64_SFT_', operand.shift.type).lower()} i" if operand.shift.type else "")


@functools.cache
def _constant_name(module: Any, prefix: str, value: int) -> str:
    return next(name.removeprefix(prefix) for name, number in vars(module).items() if name.startswith(prefix) and number == value)


def _arm_trap(instruction: Instruction) -> str | None:
    if "special" in "".join(_arm_kinds(instruction)):
        return f"{instruction.mnemonic}-with-special-register"
    return None


def _arm_writes(instruction: Instruction) -> set[int]:
    if instruction.mnemonic in _ARM_COMPARES:  # Capstone takes the first operand for the result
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
    """How many bytes the instruction loads and stores. Capstone does not say."""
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


# ------------------------------------------------------------------- alignment


def alignment(isa: str, instruction: Instruction) -> int:
    """What the address of a vector operand has to be a multiple of, so that the instruction does not fault. The lifter leaves this out."""
    if isa != "x86_64":
        return 1
    size = max((_X86_SIZE.get(instruction.mnemonic, o.size) for o in instruction.operands if o.type == _MEMORY), default=0)
    if size < 16 or instruction.mnemonic in _X86_ADDRESS_ONLY:
        return 1
    if _has_vex_prefix(instruction):
        return size if instruction.mnemonic in _X86_VEX_ALIGNED else 1
    return 1 if instruction.mnemonic in _X86_ANYWHERE else 16


def whole_operand(isa: str, instruction: Instruction) -> int:
    """How many times as many bytes the processor reads as the lifted code does. It could fault on the ones that are left out."""
    return 2 if isa == "x86_64" and instruction.mnemonic in _X86_READ_TWICE_AS_MUCH else 1


def changes(isa: str, instruction: Instruction) -> int:
    """How many bytes of a vector register the instruction changes, or 0 if the lifted code says it right."""
    if isa != "x86_64" or any(o.type != _REGISTER for o in instruction.operands):
        return 0
    return _X86_CHANGES_LESS.get(instruction.mnemonic, 0)


def changed_bytes(limit: int, bits: int) -> int:
    """How many bytes the processor changes where the lifted code writes so many bits to a register."""
    return limit if limit and bits >= 128 else bits // 8


def stack_pointer_is_base(isa: str, instruction: Instruction) -> bool:
    """Whether an AArch64 load or store traps if the stack pointer is misaligned."""
    if isa != "aarch64":
        return False
    return any(o.type == _MEMORY and instruction.reg_name(o.mem.base) == "sp" for o in instruction.operands)


# -------------------------------------------------------------------- features

#: What every processor of the ISA has. Capstone does not say everything.
_BASELINE = frozenset("sse1 sse2 cmov neon fparmv8".split())
_NO_FEATURE = frozenset("jump call ret int iret privilege branch_relative mode64 not64bitmode novlx vm pointer".split())
_X86_UNSAID = {"popcnt": "popcnt", "palignr": "ssse3", "lzcnt": "lzcnt", "tzcnt": "bmi"}


def features(isa: str, instruction: Instruction) -> set[str]:
    """What the processor needs besides the baseline."""
    found = {instruction.group_name(number) for number in instruction.groups} - _NO_FEATURE - _BASELINE
    if isa == "x86_64":
        found |= {_X86_UNSAID[instruction.mnemonic]} if instruction.mnemonic in _X86_UNSAID else set()
        found |= {"fma"} if instruction.mnemonic.startswith(("vfmadd", "vfmsub", "vfnmadd", "vfnmsub")) else set()
    return found


# ----------------------------------------------------------------------- audit

_STATEMENTS = frozenset(("Ist_IMark", "Ist_NoOp", "Ist_AbiHint", "Ist_WrTmp", "Ist_Put", "Ist_Store", "Ist_Exit"))
_KINDS = {"x86_64": _x86_kinds, "aarch64": _arm_kinds}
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
    written: set[int] = set()
    loads = stores = 0
    limit = changes(isa, instruction)
    for statement in statements:
        if statement.tag not in _STATEMENTS:
            return f"it has an effect of the kind {statement.tag.removeprefix('Ist_')}"
        if statement.tag == "Ist_Put":
            written.update(range(statement.offset, statement.offset + changed_bytes(limit, statement.data.result_size(types))))
        elif statement.tag == "Ist_Store":
            stores += statement.data.result_size(types) // 8
        for expression in statement.expressions:
            loads += expression.result_size(types) // 8 if expression.tag == "Iex_Load" else 0
    abi = _ABI[isa]
    flags, general = _bytes(isa, registers.FLAGS), _general_registers(isa)
    expected, now = _WRITES[isa](instruction), written - flags - _bytes(isa, abi.ignored) - set(range(counter, counter + 8))
    if extra := now - expected:
        return f"the lifted code also writes to {_named(isa, extra)}"
    if lost := (expected - now) & general:
        return f"the lifted code does not write to {_named(isa, lost)}"
    loads *= whole_operand(isa, instruction)
    if (loads, stores) != (memory := _MEMORY_USE[isa](instruction)):
        return f"the lifted code loads {loads} and stores {stores} bytes, but the instruction loads {memory[0]} and stores {memory[1]}"
    use = flag_use(isa, instruction)
    # A shift by nothing keeps the flags, and the lifted code says so by writing them back.
    if bool(written & flags) != bool(use.sets | use.spoils or (isa == "x86_64" and instruction.mnemonic in _X86_SHIFTS)):
        return f"the lifted code {'changes' if written & flags else 'does not change'} the flags"
    return ""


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
