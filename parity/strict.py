#!/usr/bin/env python3
"""The paper's string length functions under a contract that says what they may read.

    python3 parity/strict.py            write strict/ and states/strlen-strict.json
    python3 parity/strict.py --check    compare instead, and change nothing

The authors' claim about strlen is in cases/strlen.toml, and stays as it is. It lets both
functions read anywhere, and most of its proof is about programs that read the same bytes. In
fact they do not: func_2 stops at the first zero, and func_1 always reads whole words. So it
reads up to seven bytes behind the end of the string.

Here the string lies in a piece of memory that ends where a word ends, and some byte of the last
word is zero. Nothing else is known: not how long the string is, not where it starts, not which
bytes come behind its end, and not whether an earlier byte is zero as well. Neither function
learns how much memory there is. Every string that func_1 can read without a fault lies in such a
piece of memory, the one that ends with the word of its first zero.

The other cases next to it have to fail. Three of them compare func_2 with a wrong version of
func_1 from mutants.toml, and in the last one the memory ends with the zero itself.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import random
import sys
from collections.abc import Iterator

HERE = pathlib.Path(__file__).resolve().parent
CASES = HERE / "strict"
STATES = HERE / "states" / "strlen-strict.json"
IMAGE = "strlen-gcc-O1"

WORD = 8
#: Each case: the image of func_1, whether the memory ends where a word ends, and what the case is about.
WANTED = {
    "strlen-strict": (IMAGE, True, "The paper's two string length functions, with a limit on what they may read"),
    "strlen-strict-one-short": ("mutants/strlen-one-short", True, "The same, but some lengths come out one byte short"),
    "strlen-strict-skipped-zero": ("mutants/strlen-skipped-zero", True, "The same, but one byte of each word may be zero and nobody notices"),
    "strlen-strict-any-address": ("mutants/strlen-any-address", True, "The same, but words are read at any address, and the last one can reach too far"),
    "strlen-strict-no-padding": (IMAGE, False, "The paper's two functions, but the memory ends with the zero itself"),
}


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def zero(distance: int) -> str:
    """The condition that a byte at some distance from the end is there, and is zero."""
    return f"(and (bvule (_ bv{distance} 64) Room) (= (select memory (bvsub (bvadd S Room) (_ bv{distance} 64))) #x00))"


ENDS = '"the memory ends where a word ends" = "(= ((_ extract 2 0) (bvadd S Room)) #b000)"'
SOME = '"some byte of the last word is zero" = """\n(or {})"""'.format("\n    ".join(zero(n) for n in range(1, WORD + 1)))
LAST = f'"the last byte is zero" = "{zero(1)}"'


def case(name: str) -> str:
    """The case file."""
    image, whole, title = WANTED[name]
    lines = ["# Written by parity/strict.py. Change that file, not this one.", "schema = 2", f'name = "{name}"', f'title = "{title}"', ""]
    for side, binary, symbol in (("left", IMAGE, "func_2"), ("right", image, "func_1")):
        lines += [
            f"[{side}]",
            f'binary = "../binaries/{binary}"',
            f'sha256 = "{sha256(HERE / "binaries" / binary)}"',
            f'symbol = "{symbol}"',
            'isa = "x86_64"',
            'abi = "sysv"',
            'arguments = { S = "rdi" }',
            "",
        ]
    lines += [
        "[contract]",
        "# S is where the string starts, and Room is how many bytes of memory there are from",
        "# there on. No function is told about Room.",
        "inputs = { S = 64, Room = 64 }",
        'unseen = ["Room"]',
        "returns = 64",
        "",
        "[contract.assume]",
        *([ENDS, SOME] if whole else [LAST]),
        "",
        "[contract.must_admit]",
        '"an empty string at the end of the memory" = "(and (= Room (_ bv1 64)) (= (select memory S) #x00))"',
        '"a string with more than a word behind its end" = "(and (= Room (_ bv16 64)) (= (select memory S) #x00))"',
        '"more memory than any test has" = "(bvugt Room #x0000000100000000)"',
        "",
        "[[contract.regions]]",
        'name = "string"',
        'base = "S"',
        'count = "Room"',
        "stride = 1",
        'access = "read-only"',
    ]
    if whole:
        digest = hashlib.sha256(states().encode()).hexdigest()
        # A third to learn from, a third to check what was learned, and a third to run after the proof.
        lines += ["", "[tests]", f'states = {{ file = "../states/{STATES.name}", sha256 = "{digest}" }}', f"samples = {-(-len([*chosen()]) // 3)}"]
    return "\n".join(lines) + "\n"


def chosen() -> Iterator[tuple[str, int, bytes]]:
    """Strings for every start and every place of the first zero in its word: a name, an address and the memory.

    There are five for each pair. They differ in how many whole words come before the first
    zero, and in what comes behind it: other bytes, zeros, another zero among other bytes,
    or two more words with a zero in the last of them.
    """
    draw = random.Random("strlen-strict")
    for start in range(WORD):
        for place in range(WORD):
            address = 0x10000000 + 0x1000 * (WORD * start + place) + start
            for words, behind in ((0, "noise"), (1, "zeros"), (2, "a zero"), (5, "noise"), (1, "words")):
                length = (place - start) % WORD + WORD * words
                size = -(-(start + length + 1) // WORD) * WORD - start + (2 * WORD if behind == "words" else 0)
                memory = bytearray(draw.randrange(1, 256) for _ in range(size))
                memory[length] = 0
                if behind == "zeros":
                    memory[length:] = bytes(size - length)
                elif behind == "a zero":
                    memory[draw.randrange(length, size)] = 0
                elif behind == "words":
                    memory[draw.randrange(size - WORD, size)] = 0
                yield f"start {start}, zero {place}, {words} words before, {behind} behind", address, bytes(memory)


def states() -> str:
    found = [{"name": name, "inputs": {"S": hex(at), "Room": hex(len(memory))}, "memory": {hex(at): memory.hex()}} for name, at, memory in chosen()]
    return '{"states": [\n' + ",\n".join(json.dumps(state) for state in found) + "\n]}\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="change nothing, fail if a file would change")
    check = parser.parse_args().check
    wanted = {CASES / f"{name}.toml": case(name) for name in WANTED} | {STATES: states()}
    changed = [path for path, text in wanted.items() if not path.exists() or path.read_text() != text]
    unknown = sorted({*CASES.glob("*")} - wanted.keys())
    for path in () if check else changed:
        path.parent.mkdir(exist_ok=True)
        path.write_text(wanted[path])
    print(f"strict: {len(wanted)} files, {len(changed)} {'differ' if check else 'new or changed'}")
    for problem in [f"{path.name} differs" for path in changed if check] + [f"{path.name} belongs to no case" for path in unknown]:
        print(f"strict: {problem}")
    return 1 if unknown or (changed and check) else 0


if __name__ == "__main__":
    sys.exit(main())
