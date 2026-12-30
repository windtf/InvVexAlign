"""Cases made of two functions from the fixtures, for tests that need many small ones."""

import functools
import hashlib
import pathlib

from invexalign.case import from_mapping
from invexalign.run import run
from invexalign.solver import find_bitwuzla

ROOT = pathlib.Path(__file__).resolve().parents[1]
BUILD = ROOT / "fixtures" / "build"
X86, ARM = "x86_64", "aarch64"
ARGUMENTS = {
    X86: (("rdi", "edi"), ("rsi", "esi"), ("rdx", "edx"), ("rcx", "ecx"), ("r8", "r8d"), ("r9", "r9d")),
    ARM: tuple((f"x{n}", f"w{n}") for n in range(8)),
}


def side(isa, file, symbol, inputs):
    """One function, with the inputs in its first argument registers."""
    path = BUILD / isa / file
    registers = {name: pair[bits == 32] for (name, bits), pair in zip(inputs.items(), ARGUMENTS[isa], strict=False)}
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    abi = {X86: "sysv", ARM: "aapcs64"}[isa]
    return {"binary": str(path), "sha256": digest, "symbol": symbol, "isa": isa, "abi": abi, "arguments": registers}


def described(left, right, inputs, regions, tests=None, search=None, **contract):
    """What the case file of a comparison would say. A side is an ISA, a file and a symbol."""
    name = "-".join((left[2], "x86" if left[0] == X86 else "arm", right[2], "x86" if right[0] == X86 else "arm")).replace("_", "-")
    data = {"schema": 2, "name": name, "left": side(*left, inputs), "right": side(*right, inputs)}
    more = {key: table for key, table in (("tests", tests), ("search", search)) if table}
    return {**data, "contract": {"inputs": inputs, "regions": regions, **contract}, **more}


def case(*arguments, **more):
    return from_mapping(described(*arguments, **more), ROOT)


def words(name, base, count, **more):
    """An array of 32-bit words at an address that is an input."""
    return {"name": name, "base": base, "count": count, "stride": 4, "align": 4, **more}


@functools.cache
def verdict(make):
    """The outcome for the case that a function returns. The same function is asked only once."""
    return run(make(), find_bitwuzla(), jobs=3)
