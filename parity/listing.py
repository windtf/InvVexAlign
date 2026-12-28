"""Comparing the machine code of a function with a listing that the authors' tools printed.

The archived runs hold no binaries, only the text of both functions. Our side of the
comparison is never text: Capstone decodes the bytes that the symbol table assigns to the
function. The archive's side is read by a small parser that knows the authors' notation and
refuses everything else. Both sides become typed operands, and the first one that differs is
reported with its address, its bytes and both readings.

The notation has a few spellings of its own. Each follows from the source of the authors'
tools (``src/disassembler/disassembler.cc`` and ``x64asm/src``), and each use is counted:

``padding``
    ``fix_instruction`` turns every no-op into ``nop``, and ``parse_function`` prints one
    row for each of its bytes. Only ``66 90`` keeps its other name, ``xchgw %ax, %ax``.
``repeated return``
    ``f3 c3`` becomes the two rows ``nop`` and ``retq``.
``jmpq``, ``movq``
    ``jmp`` gets a suffix, and ``movabsq`` loses its middle.
``signed constant``
    x64asm keeps a constant as the field of the widest form that the instruction has, which
    is 32 bits for 32-bit and 64-bit operations (``parser.cc``, ``is_a``). A 64-bit operation
    extends the sign of that field. So ``addq $0xfffffffc, %rcx`` adds -4.
``relative address``
    Operands relative to ``%rip`` show the distance from the next instruction. We compare the
    address that comes out. The data has not moved, the code has.

Branch targets are labels named after their address, ``.L_6020d0``. The archived functions lie
at other addresses than ours, so all labels of a function must agree on one distance.
"""

from __future__ import annotations

import itertools
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace

from invexalign.decoding import Constant, Instruction, Memory, Operand, Register, Target

# ------------------------------------------------------------ the archive's side

_OLD = {"rax": "a", "rbx": "b", "rcx": "c", "rdx": "d"}
#: Bytes of each register that the notation can name.
REGISTERS: dict[str, int] = {
    **{name: 8 for name in (*_OLD, "rsi", "rdi", "rbp", "rsp")},
    **{f"e{name[1:]}": 4 for name in (*_OLD, "rsi", "rdi", "rbp", "rsp")},
    **{name[1:]: 2 for name in (*_OLD, "rsi", "rdi", "rbp", "rsp")},
    **{f"{letter}{half}": 1 for letter in _OLD.values() for half in "lh"},
    **{name: 1 for name in ("sil", "dil", "bpl", "spl")},
    **{f"r{n}{suffix}": size for n in range(8, 16) for suffix, size in (("", 8), ("d", 4), ("w", 2), ("b", 1))},
    **{f"xmm{n}": 16 for n in range(16)},
}
_SUFFIX = {"b": 1, "w": 2, "l": 4, "q": 8}
#: Instructions whose last letter tells how wide the operation and its memory operand are.
_BY_SUFFIX = {
    f"{name}{suffix}": size
    for name in "add and cmp dec imul inc mov mul neg not or pop push shl shr sub test xchg xor".split()
    for suffix, size in _SUFFIX.items()
}
_CONDITIONS = "a ae b be e g ge l le ne ns s".split()
#: The other instructions, with the bytes that they access in memory. ``lea`` accesses none.
ACCESS: dict[str, int] = {
    **_BY_SUFFIX,
    **{f"cmov{condition}{suffix}": size for condition in _CONDITIONS for suffix, size in (("w", 2), ("l", 4), ("q", 8))},
    **{f"set{condition}": 1 for condition in _CONDITIONS},
    **{f"j{condition}": 0 for condition in (*_CONDITIONS, "mpq")},
    **dict.fromkeys(("leal", "leaq", "cltq", "retq", "nop"), 0),
    **dict.fromkeys(("movslq", "movd", "addss", "mulss", "cvtsi2ssl", "cvttss2si"), 4),
    **dict.fromkeys(("addps", "mulps", "xorps", "cvtdq2ps", "cvttps2dq", "movaps", "movups", "movdqa", "movdqu", "movhlps"), 16),
    **dict.fromkeys(("paddd", "pmulld", "phaddd", "pcmpeqd", "pshufd", "psrldq", "punpckhdq", "punpckldq", "pxor"), 16),
}


class Unreadable(ValueError):
    """A row that is not in the notation of the archive."""


@dataclass(frozen=True)
class Row:
    """One row of a listing: a label, or an instruction with its operands."""

    text: str
    label: str | None = None
    name: str = ""
    operands: tuple[Register | Constant | Memory | Target, ...] = ()


_NUMBER = r"-?0x[0-9a-f]+"
_PLACE = re.compile(rf"({_NUMBER})?(?:\((?:%(\w+))?(?:,%(\w+)(?:,([1248]))?)?\))?")


def _register(name: str) -> Register:
    if name not in REGISTERS:
        raise Unreadable(f"no register is called %{name}")
    return Register(name, REGISTERS[name])


def _operand(text: str, name: str) -> Register | Constant | Memory | Target:
    if match := re.fullmatch(r"%(\w+)", text):
        return _register(match[1])
    if match := re.fullmatch(r"\$(0x[0-9a-f]+)", text):
        return Constant(int(match[1], 16), 0)  # its width depends on the operation
    if match := re.fullmatch(r"\.L_([0-9a-f]+)", text):
        return Target(int(match[1], 16))
    match = _PLACE.fullmatch(text)
    if match is None or not text or text == "()":
        raise Unreadable(f"unknown operand {text!r}")
    for register in (match[2], match[3]):
        if register and register != "rip" and _register(register).size != 8:
            raise Unreadable(f"%{register} cannot be part of an address")
    relative = match[2] == "rip"
    if relative and match[3]:
        raise Unreadable(f"unknown operand {text!r}")
    base = None if relative else match[2]
    return Memory(int(match[1] or "0", 16), base, match[3], int(match[4] or 1), ACCESS[name], relative=relative)


def read_row(text: str) -> Row:
    """Read one row of the archive, or refuse it."""
    if match := re.fullmatch(r"(\.\w+):", text):
        return Row(text, label=match[1])
    name, _, rest = text.partition(" ")
    if name not in ACCESS:
        raise Unreadable(f"unknown instruction {text!r}")
    parts = [part.strip() for part in re.split(r",(?![^(]*\))", rest)] if rest.strip() else []
    operands = tuple(_operand(part, name) for part in parts)
    if name.startswith("j") != any(isinstance(o, Target) for o in operands):
        raise Unreadable(f"only a branch goes to a label: {text!r}")
    return Row(text, name=name, operands=operands)


@dataclass(frozen=True)
class Extracted:
    """A file that ``stoke extract`` wrote, which is what the authors' checker reads.

    Next to each row it says where the row lies and how many bytes it takes.
    """

    rows: tuple[str, ...]
    places: tuple[tuple[int, int], ...]
    address: int
    capacity: int


def read_extracted(text: str) -> Extracted:
    """Read an extracted function. Every row must have an address and a size."""
    head = {name: int(value.split()[0], 0) for name, value in re.findall(r"^#! (rip-offset|capacity)\s+(.*)$", text, re.MULTILINE)}
    if head.keys() != {"rip-offset", "capacity"}:
        raise Unreadable("the file does not say where the function lies")
    rows, places = [], []
    for line in text.splitlines():
        if not line.strip() or line.startswith("#") or re.match(r"\s*\.(text|globl|type|size)\b", line):
            continue
        match = re.fullmatch(r"\s*(\S.*?)\s*#\s+(?:\d+\s+)?(0|0x[0-9a-f]+)\s+(\d+)\s+OPC=\S+\s*", line)
        if match is None:
            raise Unreadable(f"unknown row {line!r}")
        rows.append(match[1])
        places.append((int(match[2], 16), int(match[3])))
    return Extracted(tuple(rows), tuple(places), head["rip-offset"], head["capacity"])


# ----------------------------------------------------------------- the comparison


@dataclass(frozen=True)
class Divergence:
    """The first place where the two sides differ."""

    #: What differs: ``name``, ``register``, ``constant``, ``width``, ``label`` and so on.
    kind: str
    address: int
    encoding: bytes
    ours: str
    theirs: str

    def __str__(self) -> str:
        return f"{self.kind} at {self.address:#x}: {self.encoding.hex(' ') or 'no bytes'} is {self.ours}, the listing has {self.theirs}"


@dataclass(frozen=True)
class Reference:
    """A fixed address that an instruction reads or writes relative to itself."""

    address: int
    size: int


@dataclass(frozen=True)
class Comparison:
    #: Instructions and bytes of the function that agree with the listing.
    instructions: int
    size: int
    #: How far our function lies above the listed one. ``None`` if no label tells.
    distance: int | None
    #: How often each spelling of the archive was used.
    spellings: Mapping[str, int]
    references: tuple[Reference, ...]
    #: Bytes of padding that the listing shows after the function.
    padding_after: int
    divergence: Divergence | None

    @property
    def agrees(self) -> bool:
        return self.divergence is None


class _Differs(Exception):
    def __init__(self, kind: str, ours: object, theirs: object):
        self.kind, self.ours, self.theirs = kind, str(ours), str(theirs)


@dataclass
class _Walk:
    """The state of a comparison between two rows."""

    rows: Sequence[str]
    distance: int | None
    at: int = 0
    spellings: Counter = field(default_factory=Counter)
    references: list[Reference] = field(default_factory=list)

    def next(self, ours: object) -> Row:
        if self.at == len(self.rows):
            raise _Differs("end of the listing", ours, "nothing more")
        try:
            row = read_row(self.rows[self.at])
        except Unreadable as problem:
            raise _Differs("unreadable row", ours, f"{self.rows[self.at]!r}: {problem}") from None
        self.at += 1
        return row

    def labels(self, address: int) -> None:
        """Take the labels at this point. Each says at which address it stood in the archive."""
        while self.at < len(self.rows) and self.rows[self.at].startswith(".L_"):
            label = self.next("a label").label
            if label is None or not re.fullmatch(r"\.L_[0-9a-f]+", label):
                raise _Differs("unreadable row", "a label", repr(self.rows[self.at - 1]))
            there = int(label[3:], 16)
            if self.distance is None:
                raise _Differs("label", "a function without branches", label)
            if there + self.distance != address:
                raise _Differs("label", f"{address - self.distance:#x}, after a move by {self.distance:#x}", label)

    def padding(self, ours: Instruction) -> None:
        """A no-op. The archive has one row for each byte, except for the two-byte one that has another name."""
        if ours.encoding == b"\x66\x90" and self.rows[self.at : self.at + 1] == ["xchgw %ax, %ax"]:
            self.at += 1
        else:
            for n in range(len(ours.encoding)):
                row = self.next(f"padding of {len(ours.encoding)} bytes")
                if row.name != "nop" or row.operands:
                    raise _Differs("padding", f"{len(ours.encoding)} bytes", f"{n} rows of nop, then {row.text}")
        self.spellings["padding"] += 1

    def instruction(self, ours: Instruction) -> None:
        name = ours.name
        lock_or_repeat, segment, _, address_size = ours.prefixes
        if segment or address_size or lock_or_repeat == 0xF0:
            raise _Differs("prefix", f"{ours} with a prefix that the listing cannot show", "no prefix")
        if ours.encoding == b"\xf3\xc3":
            if self.next(ours).text != "nop":
                raise _Differs("padding", "a prefix before the return", self.rows[self.at - 1])
            self.spellings["repeated return"] += 1
            name = "retq"
        elif name == "jmp":
            name = "jmpq"
            self.spellings["jmpq"] += 1
        elif name == "movabsq":
            name = "movq"
            self.spellings["movq"] += 1
        row = self.next(ours)
        if row.name != name:
            if row.text in ("nop", "xchgw %ax, %ax"):
                raise _Differs("padding", ours, row.text)
            same_but_wider = name in _BY_SUFFIX and row.name in _BY_SUFFIX and name[:-1] == row.name[:-1]
            raise _Differs("width" if same_but_wider else "name", ours, row.text)
        if len(row.operands) != len(ours.operands):
            raise _Differs("number of operands", ours, row.text)
        for one, other in zip(ours.operands, row.operands, strict=True):
            self.operand(ours, one, other, row)

    def operand(self, ours: Instruction, one: Operand, other: Operand, row: Row) -> None:
        if type(one) is not type(other):
            raise _Differs("operand type", ours, row.text)
        if isinstance(one, Register) and isinstance(other, Register):
            if one.size != other.size:
                raise _Differs("width", one, other)
            if one.name != other.name:
                raise _Differs("register", one, other)
        elif isinstance(one, Constant) and isinstance(other, Constant):
            self.constant(one, other)
        elif isinstance(one, Target) and isinstance(other, Target):
            if self.distance is None or other.address + self.distance != one.address:
                raise _Differs("branch target", one, f".L_{other.address:x}")
            if f".L_{other.address:x}:" not in self.rows:
                raise _Differs("label", f"{one} inside the function", f"no row .L_{other.address:x}:")
        elif isinstance(one, Memory) and isinstance(other, Memory):
            self.memory(ours, one, other)

    def constant(self, one: Constant, other: Constant) -> None:
        # The widest field that a constant can have here. Only a 64-bit move has one of 64 bits.
        wide = one.size == 8 and other.value >> 32 != 0
        bits = 64 if wide else min(32, 8 * one.size)
        if other.value >> bits:
            raise _Differs("constant", one, f"{other.value:#x}, which has more than {bits} bits")
        value = other.value - (1 << bits) if bits < 8 * one.size and other.value >> bits - 1 else other.value
        if value % (1 << 8 * one.size) != one.value:
            raise _Differs("constant", one, f"{other.value:#x}, which is {value:#x} here")
        if value != other.value:
            self.spellings["signed constant"] += 1

    def memory(self, ours: Instruction, one: Memory, other: Memory) -> None:
        for kind, a, b in (
            ("width", one.size, other.size),
            ("relative address", one.relative, other.relative),
            ("base register", one.base, other.base),
            ("index register", one.index, other.index),
            ("scale", one.scale, other.scale),
        ):
            if a != b:
                raise _Differs(kind, one, other if not isinstance(b, int) else f"{b} in {other}")
        if not -(1 << 31) <= other.offset < 1 << 31:
            raise _Differs("displacement", one, f"{other.offset:#x}, which has more than 32 bits")
        if not one.relative:
            if one.offset != other.offset % (1 << 64):
                raise _Differs("displacement", one, other)
            return
        if self.distance is None:
            raise _Differs("relative address", one, "a distance from an address that no label tells")
        there = other.offset + ours.end - self.distance
        if there != one.offset:
            raise _Differs("relative address", f"{one.offset:#x}", f"{there:#x}")
        self.references.append(Reference(one.offset, one.size))
        self.spellings["relative address"] += 1


def compare(name: str, body: Sequence[Instruction], listed: Sequence[str], distance: int | None = None) -> Comparison:
    """Compare a function, given as all its instructions, with a listing of it.

    ``distance`` says how far our code lies above the listed one, if that is known. Otherwise
    the labels tell, and must agree with each other.
    """
    walk = _Walk(list(listed), distance)
    done = size = 0
    divergence = None
    here = body[0]
    if walk.distance is None:
        walk.distance = _distance(body, listed)
    try:
        first = walk.next(name)
        if first.label != f".{name}":
            raise _Differs("function", name, first.text)
        for here in body:
            walk.labels(here.address)
            if here.padding:
                walk.padding(here)
            else:
                walk.instruction(here)
            done += 1
            size += len(here.encoding)
        rest = walk.rows[walk.at :]
        if extra := next((row for row in rest if row not in ("nop", "xchgw %ax, %ax")), None):
            raise _Differs("end of the function", "nothing more", extra)
        after = sum(2 if row.startswith("xchgw") else 1 for row in rest)
    except _Differs as found:
        after = 0
        divergence = Divergence(found.kind, here.address, here.encoding, found.ours, found.theirs)
    return Comparison(done, size, walk.distance, dict(walk.spellings), tuple(walk.references), after, divergence)


def compare_extracted(name: str, body: Sequence[Instruction], text: str) -> Comparison:
    """Compare a function with the file that the authors' checker gets for it.

    Nothing may have moved here. The addresses in the file must be the ones of our instructions,
    because the checker computes relative addresses from them.
    """
    file = read_extracted(text)
    found = compare(name, body, file.rows, distance=0)
    if not found.agrees:
        return found
    starts = {address for address, size in file.places if size}
    wrong = next((i for i in body if i.address not in starts), None)
    at = file.address
    for address, size in file.places:
        if address != at:
            wrong = wrong or body[0]
        at += size
    if wrong or file.address != body[0].address or at != file.address + file.capacity or file.capacity != found.size + found.padding_after:
        here = wrong or body[0]
        layout = Divergence("layout", here.address, here.encoding, f"an instruction at {here.address:#x}", "rows that lie elsewhere")
        return replace(found, divergence=layout)
    return found


def first_difference(ours: Sequence[Instruction], theirs: Sequence[Instruction]) -> Divergence | None:
    """Where two functions stop being the same code, if one of them may have been moved.

    Encodings may differ only where they show a distance that the move changed. What the
    instructions refer to has to stay the same: the places in the function, and all data.
    """
    distance = ours[0].address - theirs[0].address
    for one, other in itertools.zip_longest(ours, theirs):
        if one is None or other is None:
            here = one or other
            return Divergence("length", here.address, here.encoding, str(one), str(other))
        same = one.name == other.name and one.prefixes == other.prefixes and len(one.encoding) == len(other.encoding)
        expected = tuple(Target(o.address + distance) if isinstance(o, Target) else o for o in other.operands)
        if not same or one.address != other.address + distance or one.operands != expected:
            return Divergence("instruction", one.address, one.encoding, one.text, other.text)
    return None


def _distance(body: Sequence[Instruction], listed: Sequence[str]) -> int | None:
    """The distance that most labels would need.

    One wrong label must not decide for all others, or the first difference would be
    reported at the wrong place.
    """
    ours = sorted({o.address for i in body for o in i.operands if isinstance(o, Target)})
    theirs = [int(row[3:-1], 16) for row in listed if re.fullmatch(r"\.L_[0-9a-f]+:", row)]
    votes = Counter(a - b for a in ours for b in theirs)
    return votes.most_common(1)[0][0] if votes else None
