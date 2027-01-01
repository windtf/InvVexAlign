"""The paper's running example as a small register machine, with no binary.

``words`` flips one 32-bit word per iteration and tests ``i < n`` at the top.
``pairs`` flips an odd first word, then two words per iteration. Both take a
buffer address in ``a`` and a 32-bit count in the low half of ``n``.
"""

import hashlib
from dataclasses import replace

from invexalign.execution.confirm import AGREES, INDEPENDENT, SIDES, Replay
from invexalign.model.contract import Contract, Input, Party, Problem, Region
from invexalign.model.graph import Edge
from invexalign.model.isa import TOY
from invexalign.model.machine import EXIT, Block, Exit, Function, Load, Store, entry_block, run
from invexalign.model.traces import output_of, prepare
from invexalign.smt.smtlib import Reader
from invexalign.smt.terms import TRUE, add, and_, bv, bvand, bvnot, bvxor, eq, ite, low, mask, not_, or_, shl, sub, ule, ult, var, zext

A, N, I, P, R, RA = (var(name, 64) for name in ("a", "n", "i", "p", "r", "ra"))
COUNT = low(N, 32)
#: No engine of the tool runs a toy, so the tests bring one of their own. Evidence cannot do that: the tool reads only rows of engines that it knows.
INDEPENDENT["stand-in"] = True


def flip(at, address, size, value_mask=None):
    """Load, invert and store ``size`` bytes."""
    loaded = var("load0", 8 * size)
    flipped = bvxor(loaded, bv(mask(8 * size) if value_mask is None else value_mask, 8 * size))
    return Load(at, address, size, loaded), Store(at, address, flipped)


def go(target, after=0, **registers):
    return (Exit(TRUE, target, registers, after),)


def branch(condition, then, otherwise, after=0, **registers):
    return Exit(condition, then, registers, after), Exit(not_(condition), otherwise, registers, after)


def function(symbol, *blocks):
    table = {b.location: b for b in (entry_block("+0"), *blocks)}
    return Function("toy", symbol, table, **stand_in(symbol))


def stand_in(text):
    """Evidence has to hold the machine code, and this machine has none. The text lies at address 0, and is all that there is of an image."""
    return {"code": text.encode(), "image": (0, len(text))}


def words():
    item = add(A, shl(I, bv(2, 64)))
    return function(
        "words",
        Block("+0", exits=go("+1", i=bv(0, 64))),
        Block("+1", exits=branch(ult(I, zext(COUNT, 64)), "+2", "+3")),
        Block("+2", events=flip("+2", item, 4), exits=go("+1", after=2, i=add(I, bv(1, 64)))),
        Block("+3", exits=go(EXIT, pc=RA)),
    )


def words_tested_below():
    """The same, but tested at the bottom of the loop, as compilers like it. Without any words the loop is skipped."""
    item, following = add(A, shl(I, bv(2, 64))), add(I, bv(1, 64))
    return function(
        "words_tested_below",
        Block("+0", exits=branch(eq(COUNT, bv(0, 32)), "+2", "+1", i=bv(0, 64))),
        Block("+1", events=flip("+1", item, 4), exits=branch(ult(following, zext(COUNT, 64)), "+1", "+2", after=2, i=following)),
        Block("+2", exits=go(EXIT, pc=RA)),
    )


def pairs(value_mask=None, skip_odd=False):
    odd = () if skip_odd else flip("+1", P, 4)
    return function(
        "pairs",
        Block("+0", exits=branch(eq(bvand(N, bv(1, 64)), bv(1, 64)), "+1", "+2", p=A, r=zext(COUNT, 64))),
        Block("+1", events=odd, exits=go("+2", after=len(odd), p=add(P, bv(4, 64)), r=sub(R, bv(1, 64)))),
        Block("+2", exits=branch(eq(R, bv(0, 64)), "+4", "+3")),
        Block("+3", events=flip("+3", P, 8, value_mask), exits=go("+2", after=2, p=add(P, bv(8, 64)), r=sub(R, bv(2, 64)))),
        Block("+4", exits=go(EXIT, pc=RA)),
    )


# ------------------------------------------------------------------- sabotage


def _with(original, *blocks):
    return replace(original, blocks={**original.blocks, **{b.location: b for b in blocks}})


def magic(value=0x1BADB0021BADB002):
    """Wrong for one 64-bit pair of words out of 2**64."""
    body = pairs().blocks["+3"]
    load, store = body.events
    kept = ite(eq(load.result, bv(value, 64)), load.result, bvnot(load.result))
    return _with(pairs(), replace(body, events=(load, replace(store, value=kept))))


def past_the_end():
    """Rewrites the word after the buffer with itself: no output changes."""
    return _with(pairs(), Block("+4", events=flip("+4", P, 4, 0), exits=go(EXIT, after=2, pc=RA)))


def calls_out(count, huge=None):
    """Makes a system call, but only for one length, and maybe for every one from a huge one on."""
    head, rare = pairs().blocks["+0"], eq(COUNT, bv(count, 32))
    if huge is not None:
        rare = or_(rare, ule(bv(huge, 32), COUNT))
    usual = tuple(replace(leave, guard=and_(leave.guard, not_(rare))) for leave in head.exits)
    return _with(pairs(), replace(head, exits=(*usual, Exit(rare, "!syscall@+0", {}, 0))))


def goes_astray(count):
    """Returns to the place after its caller's, but only for one length."""
    return _with(pairs(), Block("+4", exits=go(EXIT, pc=ite(eq(COUNT, bv(count, 32)), add(RA, bv(4, 64)), RA))))


def lost_successor():
    """What a lifter that dropped one way out of a branch would report."""
    head = pairs().blocks["+2"]
    return _with(pairs(), replace(head, exits=head.exits[1:]))


INPUTS = (Input("B", 64), Input("N", 32))
B_, N_ = var("B", 64), var("N", 32)
ADMIT = ("(= N #x00000000)", "(= ((_ extract 0 0) N) #b1)", "(and (= ((_ extract 0 0) N) #b0) (distinct N #x00000000))")


def contract(**changes):
    reader = Reader({"B": B_, "N": N_})
    settings = {
        "inputs": INPUTS,
        "regions": (Region("buffer", base=B_, count=N_, stride=4, align=4),),
        "must_admit": tuple((text, reader.read(text)) for text in ADMIT),
    }
    return Contract(**{**settings, **changes})


def problem(left=None, right=None, **changes):
    arguments = {"B": "a", "N": "nw"}
    return Problem(
        contract(**changes),
        Party("L", left or words(), TOY, arguments),
        Party("R", right or pairs(), TOY, arguments),
    )


#: The graph that proves the two equal: one word or none before the loop, two words in every round, and the way out.
ODD = Edge(("entry", "+0", "+1", "+2", "+1"), ("entry", "+0", "+1", "+2"))
EVEN = Edge(("entry", "+0", "+1"), ("entry", "+0", "+2"))
LOOP = Edge(("+1", "+2", "+1", "+2", "+1"), ("+2", "+3", "+2"))
DONE = Edge(("+1", "+3", "exit"), ("+2", "+4", "exit"))


# ------------------------------------------------- figures 2 to 6 of the paper


def paper_f():
    """Program points q1, q2, q3 with blocks a: q1->q2, b: q2->q2, c: q2->q3."""
    more = ult(I, zext(COUNT, 64))
    load, store = flip("q2", add(A, shl(I, bv(2, 64))), 4)
    body = (Load(load.at, load.address, 4, load.result, reached=more), Store(store.at, store.address, store.value, reached=more))
    blocks = [
        Block("entry", exits=go("q2", i=bv(0, 64))),
        Block("q2", events=body, exits=(Exit(more, "q2", {"i": add(I, bv(1, 64))}, 2), Exit(not_(more), EXIT, {"pc": RA}, 0))),
    ]
    return Function("toy", "f", {b.location: b for b in blocks}, **stand_in("f"))


def paper_g():
    """Program points q1', q2', q3' with blocks a' (odd), b' (even), c' and d'."""
    done = eq(R, bv(0, 64))
    load, store = flip("q2", A, 8)
    body = (Load(load.at, A, 8, load.result, reached=not_(done)), Store(store.at, A, store.value, reached=not_(done)))
    step = {"a": add(A, bv(8, 64)), "r": sub(R, bv(2, 64))}
    blocks = [
        Block("entry", exits=branch(eq(bvand(N, bv(1, 64)), bv(1, 64)), "a'", "b'", r=zext(COUNT, 64))),
        Block("a'", events=flip("a'", A, 4), exits=go("q2", after=2, a=add(A, bv(4, 64)), r=sub(R, bv(1, 64)))),
        Block("b'", exits=go("q2")),
        Block("q2", events=body, exits=(Exit(not_(done), "q2", step, 2), Exit(done, EXIT, {"pc": RA}, 0))),
    ]
    return Function("toy", "g", {b.location: b for b in blocks}, **stand_in("g"))


def confirm(problem, sample):
    """Stands in for an engine that reads the machine code by itself. This machine has no code but the one above, and no file for it."""
    found = []
    for side, party in zip(SIDES, problem.parties, strict=True):
        function, setup = party.function, prepare(problem, party, sample)
        trace = run(function, setup.registers, setup.memory, setup.layout, 10_000, setup.return_address)
        record = {"program": "0" * 64, "entry point": hex(function.address), "machine code": hashlib.sha256(function.code).hexdigest()}
        found.append(Replay("stand-in", side, AGREES, independent=True, output=output_of(problem, party, trace), record=record))
    return found
