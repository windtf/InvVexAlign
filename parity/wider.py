#!/usr/bin/env python3
"""Loops with vectors on x86-64 and on AArch64, which the authors' checker cannot compare.

    python3 parity/wider.py            write wider/
    python3 parity/wider.py --check    compare instead, and change nothing

The programs come from fixtures/src/lanes.c. ``mix`` writes one array from another, and ``dot`` adds
up products. ``words`` is a loop that takes one number at a time, and ``lanes`` takes four at a
time with the vector instructions of its processor, and then the one to three that are left.

There are two pairings: words on x86-64 with lanes on AArch64, and lanes on both. Each comes in two
builds. ``again`` is the same source with other compiler settings, so that the machine code has
other registers and its blocks in another order. Next to each of these eight are the same programs
with a mistake in a single lane, on one of the two processors at a time.

The contract is as wide as it can be. The arrays can lie anywhere, as long as no word of one is a
word of the other, and may have any length, also none at all.
"""

from __future__ import annotations

import argparse
import hashlib
import pathlib
import sys
from collections.abc import Iterator

HERE = pathlib.Path(__file__).resolve().parent
CASES = HERE / "wider"
BUILT = HERE.parent / "fixtures" / "build"

#: How many words a vector has.
LANES = 4
#: The shortest lengths with every mixture of whole vectors and words that are left.
TRAINING = (0, 1, LANES - 1, LANES, LANES + 1, 2 * LANES - 1, 2 * LANES, 2 * LANES + 1)
#: Lengths that the search only uses to test what it has learned.
HELD_OUT = (6, 10, 12, 13, 15, 21, 32)
#: Lengths that run after a proof is complete.
BLIND = (2, 11, 16, 17, 31, 64, 100)

X86, ARM = "x86_64", "aarch64"
ABI = {X86: "sysv", ARM: "aapcs64"}
#: The registers of the first four arguments, for 64 and for 32 bits.
REGISTERS = {X86: (("rdi", "edi"), ("rsi", "esi"), ("rdx", "edx"), ("rcx", "ecx")), ARM: tuple((f"x{n}", f"w{n}") for n in range(4))}

#: The inputs of each function with their widths, and its two arrays.
INPUTS = {"mix": {"To": 64, "From": 64, "N": 64, "Key": 32}, "dot": {"A": 64, "B": 64, "N": 64}}
ARRAYS = {"mix": (("to", "To", "read-write"), ("from", "From", "read-only")), "dot": (("a", "A", "read-only"), ("b", "B", "read-only"))}
WORK = {"mix": "each word plus a key, and then the exclusive or with the word itself", "dot": "the sum of the products of two arrays"}


def names() -> Iterator[tuple[str, str, str, str, str]]:
    """Each case: its name, the function, the kind of loop on x86-64, the library, and which side is wrong, if any."""
    for library, build in (("lanes", ""), ("lanes_again", "-again")):
        for left in ("words", "lanes"):
            for function in INPUTS:
                for wrong in ("", ARM) if left == "words" else ("", X86, ARM):
                    yield f"{function}-{left}-lanes{build}{wrong and '-wrong-' + ('x86' if wrong == X86 else 'arm')}", function, left, library, wrong


def _side(side: str, isa: str, library: str, symbol: str, inputs: dict[str, int]) -> list[str]:
    path = BUILT / isa / f"{library}.so"
    places = (f'{name} = "{registers[bits == 32]}"' for (name, bits), registers in zip(inputs.items(), REGISTERS[isa], strict=False))
    return [
        f"[{side}]",
        f'binary = "../../{path.relative_to(HERE.parent).as_posix()}"',
        f'sha256 = "{hashlib.sha256(path.read_bytes()).hexdigest()}"',
        f'symbol = "{symbol}"',
        f'isa = "{isa}"',
        f'abi = "{ABI[isa]}"',
        f"arguments = {{ {', '.join(places)} }}",
        "",
    ]


def case(name: str) -> str:
    """The case file."""
    function, left, library, wrong = next(found for found_name, *found in names() if found_name == name)
    inputs = INPUTS[function]
    sides = " and ".join(f"{'one word' if kind == 'words' else 'four words'} at a time on {on}" for kind, on in ((left, "x86-64"), ("lanes", "AArch64")))
    lines = [
        "# Written by parity/wider.py. Change that file, not this one.",
        "schema = 2",
        f'name = "{name}"',
        f'title = "{WORK[function].capitalize()}: {sides}"',
        "",
        *_side("left", X86, library, f"{function}_{left}{'_wrong' if wrong == X86 else ''}", inputs),
        *_side("right", ARM, library, f"{function}_lanes{'_wrong' if wrong == ARM else ''}", inputs),
        "[contract]",
        f"inputs = {{ {', '.join(f'{name} = {bits}' for name, bits in inputs.items())} }}",
        *(["returns = 32"] if function == "dot" else []),
        "separate = true",
        "",
        "[contract.must_admit]",
        '"no words at all" = "(= N #x0000000000000000)"',
        '"one group of four and one word more" = "(= N #x0000000000000005)"',
        '"arrays that fill half of all addresses together" = "(= N #x1000000000000000)"',
    ]
    for region, base, access in ARRAYS[function]:
        lines += ["", "[[contract.regions]]", f'name = "{region}"', f'base = "{base}"', 'count = "N"', "stride = 4", "align = 4", f'access = "{access}"']
    lines += ["", "[tests]", f"training = {[*TRAINING]}", f"held_out = {[*HELD_OUT]}", f"blind = {[*BLIND]}"]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="change nothing, fail if a file would change")
    check = parser.parse_args().check
    wanted = {CASES / f"{name}.toml": case(name) for name, *_ in names()}
    changed = [path for path, text in wanted.items() if not path.exists() or path.read_text() != text]
    unknown = sorted({*CASES.glob("*")} - wanted.keys())
    for path in () if check else changed:
        path.parent.mkdir(exist_ok=True)
        path.write_text(wanted[path])
    print(f"wider: {len(wanted)} files, {len(changed)} {'differ' if check else 'new or changed'}")
    for problem in [f"{path.name} differs" for path in changed if check] + [f"{path.name} belongs to no case" for path in unknown]:
        print(f"wider: {problem}")
    return 1 if unknown or (changed and check) else 0


if __name__ == "__main__":
    sys.exit(main())
