"""Wrote the bundles next to this file, which the checker of commit fe53001 accepted. It needs that commit.

    git worktree add --detach /tmp/before fe53001
    cp -r tests/evidence.py tests/accepted_once /tmp/before/tests/
    cp fixtures/build/x86_64/{order,constants,encodings}.so /tmp/before/fixtures/build/x86_64/
    cd /tmp/before && PYTHONPATH=src:tests python tests/accepted_once/make.py [NAME...]

Today's code refuses to write the layout, and to read the contract without an output. It reads the functions of the last
two bundles in another way.
"""

import pathlib
import shutil
import sys

import building
import evidence
import toy

from invexalign.aliasing import Layout
from invexalign.case import from_mapping
from invexalign.graph import Edge
from invexalign.lift import IMAGE_BASES, lift_symbol, open_binary
from invexalign.machine import EXIT, Load, Store
from invexalign.recheck import recheck
from invexalign.solver import find_bitwuzla
from invexalign.terms import add, bv, var, zext
from invexalign.traces import Sample, observe

HERE = pathlib.Path(__file__).resolve().parent
SIDE = {"binary": "none", "sha256": "0" * 64, "symbol": "f", "isa": "toy", "abi": "toy"}
X86 = building.X86
SECOND = {"Q is the second byte": "(= Q (bvadd B #x0000000000000001))"}
BUFFER = [{"name": "buffer", "base": "B", "count": 2, "stride": 1}]
HIDDEN = [{"name": "buffer", "base": "B", "count": 2, "stride": 4, "align": 4, "observable": False}]
WORDS, NONE = [{"name": "buffer", "base": "B", "count": "N", "stride": 4, "align": 4}], {"there are no words": "(= N #x00000000)"}


def constant(value):
    return toy.function("constant", toy.Block("+0", exits=toy.go(EXIT, pc=toy.RA, r=bv(value, 64))))


def writes(value):
    return toy.function("writes", toy.Block("+0", events=(Store("+0", toy.A, bv(value, 32)),), exits=toy.go(EXIT, after=1, pc=toy.RA)))


def order():
    """The two functions of the review: Q is the second byte of the buffer, and they store and load in another order."""
    load, store = Load("+0", toy.N, 1, var("load0", 8)), Store("+0", add(toy.A, bv(1, 64)), bv(0, 8))
    exits = toy.go(EXIT, after=2, pc=toy.RA, r=zext(load.result, 64))
    return [toy.function("order", toy.Block("+0", events=events, exits=exits)) for events in ((store, load), (load, store))]


def toy_case(name, inputs, **contract):
    side = {**SIDE, "arguments": {name: {"B": "a", "Q": "n", "N": "nw"}[name] for name in inputs}}
    return from_mapping({"schema": 2, "name": name, "left": side, "right": side, "contract": {"inputs": inputs, **contract}}, HERE)


def lifted(case):
    sides = (case.left, case.right)
    return [lift_symbol(open_binary(side.binary, side.abi, base), side.symbol, side.abi, case.contract) for side, base in zip(sides, IMAGE_BASES, strict=True)]


def ways(problem):
    """The two ways from the entry to the exit, for an input without words. No other function here has a branch."""
    pair = observe(problem, Sample("nothing", "training", {"A": 0, "B": 0x500000, "Q": 0x500001, "N": 0, "X": 0, "Y": 0}), 100)
    return [tuple(snapshot.location for snapshot in trace.snapshots) for trace in (pair.left, pair.right)]


def from_the_root(data):
    """Name the binaries as they are called in this repository, wherever this runs."""
    for side in ("left", "right"):
        data[side]["binary"] = data[side]["binary"].removeprefix(f"{building.ROOT}/")


def relabel(folder):
    """The question about the results failed. Call it a rank, which nobody needs for equivalence."""
    evidence.rows(lambda row: row.update(kind="rank"), lambda row: row["actual"] != row["expected"])(folder)
    evidence.reseal(folder)


def main(chosen):
    solver = find_bitwuzla()
    # The buffer and Q are in groups of their own, and the distance between them is said to be anything but 0 to 2^64.
    gaps = {
        "gap-toy": Layout(((0, 0), (1, 0), (1, 0)), ((0, 1, 0, 2**64),)),
        "gap-x86": Layout(((0, 0), (1, 0), (2, 0), (3, 0), (3, 0)), ((2, 3, 0, 2**64),)),  # the first two are the stacks
    }
    machine = {
        "relabelled": building.case((X86, "mix.so", "mix_xor"), (X86, "mix.so", "mix_one_bit"), {"A": 32, "B": 32}, [], returns=32),
        "gap": building.case(*((X86, "order.so", f) for f in ("store_then_load", "load_then_store")), {"B": 64, "Q": 64}, BUFFER, returns=64, assume=SECOND),
        "empty": building.case(*((X86, "step.so", f) for f in ("step_2x32", "step_1x64_low_half")), {"B": 64}, HIDDEN),
        "zero": building.case((X86, "bitflip.so", "flip_words"), (X86, "bitflip_mutants.so", "flip_pairs_skip_odd"), {"B": 64, "N": 32}, WORDS, assume=NONE),
        "fault": building.case(*((X86, "constants.so", f) for f in ("aligned_zeros_1", "any_zeros_1")), {"X": 64}, [], returns=32),
        "movss": building.case(*((X86, "encodings.so", f) for f in ("merge_like_a_store", "first")), {"X": 32, "Y": 32}, [], returns=32),
    }
    bundles = {
        "relabelled-toy": (toy_case("relabelled", {}, returns=64), (constant(0), constant(1))),
        "gap-toy": (toy_case("gap", {"B": 64, "Q": 64}, returns=64, assume=SECOND, regions=BUFFER), order()),
        "empty-toy": (toy_case("empty", {"B": 64}, regions=HIDDEN), (writes(0), writes(1))),
        "zero-toy": (toy_case("zero", {"B": 64, "N": 32}, regions=WORDS, assume=NONE), (toy.words(), toy.pairs(skip_odd=True))),
        **{f"{name}-x86": (case, lifted(case)) for name, case in machine.items()},
    }
    for name in chosen or bundles:
        case, functions = bundles[name]
        folder = HERE / name
        shutil.rmtree(folder, ignore_errors=True)
        edges = [Edge(*ways(case.problem(*functions)))]
        checked = evidence.claim(folder, case, functions, edges, solver)
        if name in gaps:
            [wrong] = {c.obligation.id for c in checked if not c.holds}
            evidence.claim(folder, case, functions, edges, solver, answers=evidence.divided(wrong, gaps[name]))
        evidence.edit("case.json", from_the_root)(folder)
        evidence.reseal(folder)
        if name.startswith("relabelled"):
            relabel(folder)
        print(name, recheck(folder, solver))


if __name__ == "__main__":
    main(sys.argv[1:])
