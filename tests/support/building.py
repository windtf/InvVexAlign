"""Cases made of two functions from the fixtures, for tests that need many small ones, and changes to their evidence."""

import functools
import hashlib
import json
import pathlib
import shutil

from invexalign.lifting.lift import IMAGE_BASES, lift
from invexalign.model.case import from_mapping, load
from invexalign.proof import bundle
from invexalign.run import run
from invexalign.smt.solver import find_bitwuzla

ROOT = pathlib.Path(__file__).resolve().parents[2]
BENCHMARKS = ROOT / "benchmarks"
PLDI19 = BENCHMARKS / "pldi19"
BUILD = ROOT / "fixtures" / "build"
X86, ARM = "x86_64", "aarch64"
ARGUMENTS = {
    X86: (("rdi", "edi"), ("rsi", "esi"), ("rdx", "edx"), ("rcx", "ecx"), ("r8", "r8d"), ("r9", "r9d")),
    ARM: tuple((f"x{n}", f"w{n}") for n in range(8)),
}


def prepare_case(path):
    case = load(path)
    sides = zip((case.left, case.right), IMAGE_BASES, strict=True)
    functions = [lift(side.binary, side.symbol, side.abi, base, case.contract) for side, base in sides]
    return case, case.problem(*functions)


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


def away_from_the_code(*pointers):
    """Conditions for memory that no region names. A function that stores there could change its own code otherwise.

    Both programs lie between these two addresses, and a store of up to 32 bytes at the pointer does not reach them.
    """
    return {f"{one} is away from the code": f"(or (bvult {one} #x00000000003fffe0) (bvule #x0000000020000000 {one}))" for one in pointers}


def above_the_code(*pointers):
    """The same for many stores one after another, from the pointer on."""
    return {f"{one} is above the code": f"(and (bvule #x0000000020000000 {one}) (bvule {one} #xefffffffffffffff))" for one in pointers}


def few(count):
    """A number of items of up to 16 bytes that does not lead from such an address around the end of the address space."""
    return {f"{count} is no more than a process can have": f"(bvule {count} #x00000000ffffffff)"}


#: One attempt at a proof, and no second one that learns from it. This is for two functions that differ in the test runs. The tool stops
#: there, so it never comes to this. But if nobody noticed the difference, a test would look for a proof for many minutes before it fails.
ONCE = {"candidates": 1, "learn_from_failures": False, "steps": 1}


def words(name, base, count, **more):
    """An array of 32-bit words at an address that is an input."""
    return {"name": name, "base": base, "count": count, "stride": 4, "align": 4, **more}


@functools.cache
def verdict(make):
    """The outcome for the case that a function returns. The same function is asked only once."""
    return run(make(), find_bitwuzla(), jobs=3)


def relift(some, side):
    """One function of a saved comparison, read from its file again."""
    party = getattr(some.case, side)
    return lift(party.binary, party.symbol, party.abi, some.problem.parties[side == "right"].function.image[0], some.case.contract)


def altered(folder, target, change):
    """A copy of some evidence in which somebody has changed one file and sealed the folder again."""
    shutil.copytree(folder, target)
    file, alter = change
    data = json.loads((target / file).read_text())
    alter(data)
    (target / file).write_text(json.dumps(data, indent=2))
    manifest = json.loads((target / "manifest.json").read_text())
    manifest["files"][file] = bundle.digest(target / file)
    (target / "manifest.json").write_text(json.dumps(manifest))
    return target
