"""T04 and T12 at the border with angr: the translator and the memory plugin."""

import itertools
import pathlib
import random

import angr
import pytest
from angr import SimState, claripy
from angr.storage.memory_mixins.address_concretization_mixin import AddressConcretizationMixin
from claripy_helper import to_claripy

from invexalign.lifting.lift import lift
from invexalign.lifting.semantics import Refused, SymbolicMemory, Translator, Untranslatable, fresh_state
from invexalign.model import isa
from invexalign.model.machine import EXIT, PUBLIC, Load, Runner, Store
from invexalign.smt.smtlib import Assertion
from invexalign.smt.solver import SAT, UNSAT, Budget
from invexalign.smt.terms import HEAP, TRUE, add, and_, bv, concat, eq, evaluate, extract, low, mul, ne, or_, read, ule, var, zext

BUILD = pathlib.Path(__file__).resolve().parents[2] / "fixtures" / "build"
ABIS = {"x86_64": isa.SYSV, "aarch64": isa.AAPCS64}

# ------------------------------------------------------------- T12, translation

TWO = {
    "add": lambda a, b: a + b, "sub": lambda a, b: a - b, "mul": lambda a, b: a * b, "udiv": lambda a, b: a // b, "urem": lambda a, b: a % b,
    "sdiv": lambda a, b: a.SDiv(b), "srem": lambda a, b: a.SMod(b), "and": lambda a, b: a & b, "or": lambda a, b: a | b, "xor": lambda a, b: a ^ b,
    "shl": lambda a, b: a << b, "lshr": claripy.LShR, "ashr": lambda a, b: a >> b, "rol": claripy.RotateLeft, "ror": claripy.RotateRight,
    "eq": lambda a, b: a == b, "ne": lambda a, b: a != b, "ult": claripy.ULT, "ule": claripy.ULE, "ugt": claripy.UGT, "uge": claripy.UGE,
    "slt": claripy.SLT, "sle": claripy.SLE, "sgt": claripy.SGT, "sge": claripy.SGE,
    "concat": claripy.Concat, "if": lambda a, b: claripy.If(claripy.ULT(a, b), a, b), "three terms": lambda a, b: a + b + 1,
    "both": lambda a, b: claripy.And(a != 0, claripy.SLT(a, b)), "either": lambda a, b: claripy.Or(a == 0, claripy.UGT(a, b)),
}  # fmt: skip
ONE = {
    "not": lambda a: ~a, "neg": lambda a: -a, "zero_extend": lambda a: a.zero_extend(17), "sign_extend": lambda a: a.sign_extend(17),
    "low byte": lambda a: a[7:0], "top bit": lambda a: a[a.length - 1 :  a.length - 1], "middle": lambda a: a[a.length - 2 : 3],
    "reverse": lambda a: a.reversed,
    "negation": lambda a: claripy.Not(a == 1), "swapped extension": lambda a: a.sign_extend(8)[a.length + 7 : 8].zero_extend(9),
}  # fmt: skip


def corners(width: int) -> list[int]:
    top = 1 << (width - 1)
    values = {0, 1, 2, 7, 8, width - 1, width, width + 1, top - 1, top, top + 1, 2 * top - 2, 2 * top - 1, 0x7F, 0x80, 0xFF}
    return sorted(v for v in values if v < 2 * top)


def agree(expression, values: dict[str, int], width: int) -> None:
    """Our reading of an expression against angr's own evaluation of it."""
    translate = Translator({})
    ours = expression
    for name, value in values.items():
        translate.variables[name] = var(name, width)
        ours = claripy.replace(ours, claripy.BVS(name, width, explicit_name=True), claripy.BVV(value, width))
    theirs = claripy.Solver().eval(ours, 1)[0] if isinstance(ours, claripy.ast.BV) else claripy.Solver().is_true(ours)
    assert evaluate(translate(expression), values) == theirs, (expression, values)


@pytest.mark.parametrize("width", [8, 16, 32, 64])
@pytest.mark.parametrize("name", TWO)
def test_operators_with_two_operands(name, width):
    x, y = (claripy.BVS(n, width, explicit_name=True) for n in "xy")
    draw = random.Random(f"{name}/{width}")
    pairs = [*itertools.product(corners(width), repeat=2), *((draw.getrandbits(width), draw.getrandbits(width)) for _ in range(20))]
    for a, b in pairs:
        if name in ("udiv", "urem", "sdiv", "srem") and b == 0:
            continue  # angr's own evaluation refuses this one, see below
        agree(TWO[name](x, y), {"x": a, "y": b}, width)


@pytest.mark.parametrize("width", [8, 16, 32, 64])
@pytest.mark.parametrize("name", ONE)
def test_operators_with_one_operand(name, width):
    x = claripy.BVS("x", width, explicit_name=True)
    for a in corners(width):
        agree(ONE[name](x), {"x": a}, width)


def test_what_the_translator_does_not_know_is_an_error():
    translate = Translator({"rax": 64})
    rax = claripy.BVS("rax", 64, explicit_name=True)
    assert translate(rax) is var("rax", 64)
    for stranger in (
        claripy.BVS("rax", 32, explicit_name=True),
        claripy.BVS("rbx", 64, explicit_name=True),
        claripy.FPS("f", claripy.FSORT_DOUBLE).raw_to_bv(),
    ):
        with pytest.raises(Untranslatable):
            translate(stranger + 1)


def test_shared_parts_stay_shared():
    x = claripy.BVS("x", 64, explicit_name=True)
    total = x
    for _ in range(200):  # written out in full, this would have 2**200 leaves
        total = total * total + 1
    term = Translator({"x": 64})(total)
    assert evaluate(term, {"x": 3}) == evaluate(term, {"x": 3 + 2**64 * 5})


def test_a_contract_condition_survives_the_way_to_angr_and_back():
    x, y = var("x", 32), var("y", 32)
    names = {n: claripy.BVS(n, 32, explicit_name=True) for n in "xy"}
    translate = Translator({})
    translate.variables |= {"x": x, "y": y}
    condition = or_(and_(ule(x, y), ne(low(x, 3), bv(5, 3))), eq(zext(add(x, y), 40), concat(bv(1, 8), y)))
    draw = random.Random(12)
    for _ in range(200):
        values = {"x": draw.choice([0, 5, 13, draw.getrandbits(32)]), "y": draw.choice([0, 7, 2**32 - 1, draw.getrandbits(32)])}
        assert evaluate(translate(to_claripy(condition, names)), values) == evaluate(condition, values)


# ----------------------------------------------------------- T04, memory plugin


def fresh(events=()) -> tuple[SimState, dict]:
    """A state with symbolic registers and our memory, outside any function."""
    project = angr.load_shellcode(b"\x90", "amd64")
    translate = Translator(isa.SYSV.registers)
    memory = SymbolicMemory(translate, lambda address, size: b"\x11" * size if address < 0x1000 else None, var("rsp", 64), 0, events)
    state = fresh_state(project, isa.SYSV, memory)
    state.scratch.ins_addr = 0
    state.scratch.guard = claripy.true()
    return state, {name: state.registers.load(name) for name in ("rdi", "rsi", "rsp", "rax")}


def test_a_symbolic_address_is_kept_as_it_is():
    state, r = fresh()
    loaded = state.memory.load(r["rdi"] + 4 * r["rsi"], 4, endness="Iend_LE")
    state.memory.store(r["rsp"] - 8, loaded.zero_extend(32), endness="Iend_LE")
    load, store = state.memory.events
    assert isinstance(load, Load) and isinstance(store, Store)
    assert load.address is add(var("rdi", 64), mul(var("rsi", 64), bv(4, 64)))
    assert (load.size, load.region, store.size, store.region) == (4, "public", 8, "stack")
    assert loaded.length == 32 and loaded.op == "BVS"
    assert state.solver.constraints == []  # nothing was assumed about the address


def test_forked_states_share_nothing_that_can_change():
    state, r = fresh()
    state.memory.store(r["rdi"], r["rax"], endness="Iend_LE")
    taken, untaken = state.copy(), state.copy()
    assert taken.memory is not state.memory
    taken.memory.store(r["rdi"], claripy.BVV(0, 64), endness="Iend_LE")
    assert [len(s.memory.events) for s in (state, taken, untaken)] == [1, 2, 1]
    assert untaken.memory.events == state.memory.events


def test_states_are_never_merged():
    state, _ = fresh()
    with pytest.raises(NotImplementedError, match="never merged"):
        state.merge(state.copy())
    with pytest.raises(NotImplementedError, match="never widened"):
        state.memory.widen([state.memory])


def test_guards_are_recorded_and_not_decided():
    state, r = fresh()
    guard = r["rax"] == 0
    state.memory.load(r["rdi"], 8, endness="Iend_LE", condition=guard)
    state.memory.store(r["rdi"], r["rax"], endness="Iend_LE", condition=guard)
    load, store = state.memory.events
    assert load.guard is store.guard is eq(var("rax", 64), bv(0, 64))
    assert load.otherwise is bv(0, 64)


def test_fixed_addresses_are_constants_or_refused():
    state, r = fresh()
    assert state.memory.load(claripy.BVV(0x10, 64), 2, endness="Iend_LE").args[0] == 0x1111
    assert state.memory.events == ()
    for reason, access in {
        "load-from-fixed-address": lambda: state.memory.load(claripy.BVV(0x2000, 64), 2, endness="Iend_LE"),
        "store-to-fixed-address": lambda: state.memory.store(claripy.BVV(0x10, 64), r["rax"], endness="Iend_LE"),
        "big-endian-access": lambda: state.memory.load(r["rdi"], 2, endness="Iend_BE"),
    }.items():
        with pytest.raises(Refused, match=reason):
            access()


# --------------------------------------------- T04, stores and loads that overlap


@pytest.fixture(params=ABIS)
def aliasing(request):
    """What store_then_load and store_if compute, on symbols."""
    abi, library = ABIS[request.param], BUILD / request.param / "alias.so"
    base, i, j, v = abi.arguments[:4]

    def ends(symbol: str):
        runner = Runner(lift(library, symbol, abi), "F", abi.registers)
        found, waiting = [], [("entry",)]
        while waiting:
            path = waiting.pop()
            if path[-1] == EXIT:
                found.append(runner.after(path))
            else:
                waiting += [(*path, leave) for leave in runner.visit(path).exits]
        now = {name: runner.symbol(register) for name, register in (("p", base), ("i", i), ("j", j), ("v", v))}
        places = {name: add(now["p"], zext(low(now[name], 32), 64)) for name in "ij"}
        return [(and_(*guards), low(state.registers[abi.result], 32), state.memory[PUBLIC]) for guards, state in found], places, low(now["v"], 32)

    return ends


HEAP0 = var("F.public", HEAP)


def refuted(bitwuzla, *claim) -> str:
    return bitwuzla.check([Assertion(c) for c in claim], Budget()).status


def test_a_load_after_a_store_at_every_distance(bitwuzla, aliasing):
    ((guard, result, _),), at, stored = aliasing("store_then_load")
    old = read(HEAP0, at["j"], 4)
    for distance in range(-5, 6):
        here = eq(at["j"], add(at["i"], bv(distance, 64)))
        # Byte n of the result was stored if it lies in the four bytes at i.
        expected = concat(
            *(extract(8 * (n + distance) + 7, 8 * (n + distance), stored) if 0 <= n + distance < 4 else extract(8 * n + 7, 8 * n, old) for n in (3, 2, 1, 0))
        )
        assert refuted(bitwuzla, guard, here) == SAT  # the two accesses can lie this way
        assert refuted(bitwuzla, guard, here, ne(result, expected)) == UNSAT, distance
        assert refuted(bitwuzla, guard, here, ne(result, stored)) == (UNSAT if distance == 0 else SAT)
    far = and_(ne(at["i"], at["j"]), *(ne(add(at["i"], bv(d, 64)), at["j"]) for d in (-3, -2, -1, 1, 2, 3)))
    assert refuted(bitwuzla, guard, far, ne(result, old)) == UNSAT


def test_the_branch_without_the_store_leaves_memory_alone(bitwuzla, aliasing):
    ends, at, stored = aliasing("store_if")
    odd = eq(low(stored, 1), bv(1, 1))
    place = var("k", 64)
    changed = {}
    for guard, _, heap in ends:
        differs = ne(read(heap, place, 1), read(HEAP0, place, 1))
        taken = refuted(bitwuzla, guard, odd) == SAT
        changed[taken] = refuted(bitwuzla, guard, differs)
        if taken:
            outside = and_(*(ne(place, add(at["i"], bv(n, 64))) for n in range(4)))
            assert refuted(bitwuzla, guard, differs, outside) == UNSAT
    assert changed == {True: SAT, False: UNSAT}


def test_no_address_is_ever_turned_into_a_number(monkeypatch):
    def never(*_, **__):
        raise AssertionError("an address was concretized")

    monkeypatch.setattr(AddressConcretizationMixin, "_apply_concretization_strategies", never)
    for name, abi in ABIS.items():
        for library, symbol in (("bitflip", "flip_words"), ("bitflip", "flip_pairs"), ("alias", "poke_257"), ("alias", "store_if"), ("step", "step_1x64")):
            function = lift(BUILD / name / f"{library}.so", symbol, abi)
            assert all(e.reached is TRUE and e.guard is TRUE for b in function.blocks.values() for e in b.events)
