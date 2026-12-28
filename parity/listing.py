"""Comparing a disassembly with an assembly listing that the authors archived.

The archived runs hold no binaries, only the text of both functions as the
authors' own tool printed it. It writes instructions in AT&T style, one ``nop``
for each byte of padding, and calls a label after its address (``.L_6020d0``).
A rebuilt function agrees with it if every instruction has the same name and
the same operands, and every label and branch target lies at the same distance.
Only the place where the function was loaded may differ.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Line:
    """One instruction of a disassembly: where, how many bytes, and its text."""

    address: int
    size: int
    text: str


@dataclass(frozen=True)
class Comparison:
    instructions: int
    #: Where the archived function started, if the listing has a label to tell.
    archived_address: int | None
    differences: tuple[str, ...]


def read_objdump(text: str) -> dict[str, list[Line]]:
    """The functions in the output of ``objdump -d -M suffix``."""
    functions: dict[str, list[Line]] = {}
    current: list[Line] = []
    for row in text.splitlines():
        if match := re.fullmatch(r"[0-9a-f]+ <(\w+)>:", row):
            current = functions[match[1]] = []
        elif match := re.fullmatch(r"\s*([0-9a-f]+):\t((?:[0-9a-f]{2} )+)\s*(?:\t(.*))?", row):
            address, size = int(match[1], 16), len(match[2].split())
            if match[3] is None:  # a long instruction goes on in the next row
                current[-1] = Line(current[-1].address, current[-1].size + size, current[-1].text)
            else:
                current.append(Line(address, size, re.sub(r"\s*#.*| <[^>]*>", "", match[3]).strip()))
    return functions


_NUMBER = r"-?(?:0x[0-9a-f]+|\d+)"
_OPERAND = re.compile(rf"({_NUMBER})?(?:\((%\w+)?(?:,(%\w+)(?:,(\d))?)?\))?")
#: Two names for one instruction: the disassembler's, and the one in the archive.
_SYNONYMS = {"movabsq": "movq", "jmp": "jmpq", "ret": "retq", "callq": "call"}


def _operands(text: str) -> list[str]:
    """Split at the commas outside parentheses."""
    return [part.strip().replace(" ", "") for part in re.split(r",(?![^(]*\))", text) if part.strip()]


def _operand(text: str, following: int) -> tuple:
    """An operand in one form for both notations. ``following`` is the next instruction's address."""
    if text.startswith("$"):
        return "constant", int(text[1:], 0)
    if text.startswith("%"):
        return "register", text
    match = _OPERAND.fullmatch(text)
    if match is None:
        raise ValueError(f"unknown operand {text!r}")
    offset, base, index, scale = int(match[1] or "0", 0), match[2], match[3], int(match[4] or 1)
    if base == "%rip":
        return "memory", offset + following, None, None, 1
    return "memory", offset, base, index, scale


def _agree(ours: tuple, theirs: tuple) -> bool:
    if ours[0] == theirs[0] == "constant":
        # The archive prints a negative constant with only as many bits as its encoding has.
        return any((ours[1] - theirs[1]) % (1 << bits) == 0 for bits in (8, 16, 32))
    if ours[0] == theirs[0] == "memory":
        return (ours[1] - theirs[1]) % (1 << 32) == 0 and ours[2:] == theirs[2:]
    return ours == theirs


def _is_branch(name: str) -> bool:
    return name.startswith("j")


def _shift(rebuilt: Sequence[Line], archived: Sequence[str]) -> int | None:
    """How far the rebuilt function lies above the archived one, from the first branch."""
    ours = next((line.text.split()[1] for line in rebuilt if _is_branch(line.text)), None)
    theirs = next((match[1] for row in archived if (match := re.fullmatch(r"j\w+ \.L_([0-9a-f]+)", row))), None)
    return int(ours, 16) - int(theirs, 16) if ours and theirs else None


def compare(rebuilt: Sequence[Line], archived: Sequence[str]) -> Comparison:
    """Compare a rebuilt function with the archived text, row by row."""
    rows = [row for row in archived if not row.startswith(".") or row.startswith(".L_")]
    shift = _shift(rebuilt, rows)
    differences: list[str] = []
    at = count = 0
    for line in rebuilt:
        while at < len(rows) and rows[at].startswith(".L_"):
            if int(rows[at][3:-1], 16) + (shift or 0) != line.address:
                differences.append(f"{rows[at]} is not at {line.address:#x}")
            at += 1
        if at == len(rows):
            break
        if re.search(r"\bnop\w?\b", line.text):
            padding = next((n for n, row in enumerate(rows[at:]) if row != "nop"), len(rows) - at)
            if padding < line.size and at + padding < len(rows):
                differences.append(f"{line.address:#x}: {line.size} bytes of padding, {padding} in the archive")
            at += min(padding, line.size)
            continue
        if line.text.startswith("repz ret") and rows[at] == "nop":
            at += 1  # the prefix, which the archive prints as an instruction
        name, _, rest = line.text.removeprefix("repz ").partition(" ")
        their_name, _, their_rest = rows[at].partition(" ")
        same = _SYNONYMS.get(name, name) == _SYNONYMS.get(their_name, their_name)
        if same and _is_branch(name):
            same = int(rest, 16) == int(their_rest.removeprefix(".L_"), 16) + (shift or 0)
        elif same:
            following = line.address + line.size
            ours = [_operand(o, following) for o in _operands(rest)]
            theirs = [_operand(o, following - (shift or 0)) for o in _operands(their_rest)]
            same = len(ours) == len(theirs) and all(map(_agree, ours, theirs))
        if not same:
            differences.append(f"{line.address:#x}: {' '.join(line.text.split())}, in the archive {rows[at]}")
        at += 1
        count += 1
    if at < len(rows):
        differences.append(f"{len(rows) - at} more rows in the archive")
    start = rebuilt[0].address - shift if shift is not None else None
    return Comparison(count, start, tuple(differences))
