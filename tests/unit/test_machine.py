"""T04 on the machine model: symbolic and concrete runs of blocks agree."""

import json
import random

import pytest
import toy

from invexalign.model.isa import TOY
from invexalign.model.machine import (
    EXIT,
    PUBLIC,
    RETURNED,
    STACK,
    UNFINISHED,
    UNSAFE,
    UNSUPPORTED,
    Block,
    Exit,
    Function,
    Load,
    Open,
    Runner,
    Store,
    Unsupported,
    merge_exits,
    run,
    visit,
    was_open,
)  # fmt: skip
from invexalign.model.machine import State as Start
from invexalign.model.traces import TestPlan, observe, plan_samples, prepare
from invexalign.smt.smtlib import Assertion
from invexalign.smt.solver import UNSAT, Budget
from invexalign.smt.terms import (
    HEAP,
    TRUE,
    HeapValue,
    add,
    bv,
    bvand,
    eq,
    evaluate,
    ite,
    low,
    ne,
    not_,
    read,
    select,
    ult,
    var,
    variables,
    zext,
)  # fmt: skip

A, N, T = toy.A, toy.N, var("t", 64)
FUNCTIONS = [toy.words(), toy.pairs(), toy.pairs(skip_odd=True), toy.paper_f(), toy.paper_g(), toy.magic(), toy.past_the_end(), toy.calls_out(3)]


@pytest.mark.parametrize("function", FUNCTIONS, ids=lambda f: f"{f.symbol}-{len(f.blocks)}")
def test_saved_functions_read_back_the_same(function):
    text = json.dumps(function.to_json())
    assert Function.from_json(json.loads(text), TOY.registers) == function


@pytest.mark.parametrize("function", FUNCTIONS[:5], ids=lambda f: f.symbol)
def test_a_path_run_on_symbols_matches_the_run_on_numbers(function):
    problem = toy.problem(right=function)
    runner = problem.runners[1]
    for sample in plan_samples(problem, TestPlan(training=(0, 1, 2, 5), held_out=(), patterns=("random",))):
        pair = observe(problem, sample, 100)
        path, rows = pair.paths[1], pair.right.snapshots
        for start in range(0, len(path) - 1):
            values = pair.environment(("L", "R"), 0, start)
            stop = min(start + 4, len(path) - 1)
            guards, state = runner.after(path[start : stop + 1])
            assert all(evaluate(g, values) for g in guards)
            assert {n: evaluate(t, values) for n, t in state.registers.items()} == {n: rows[stop].registers[n] for n in state.registers}
            assert evaluate(state.memory[PUBLIC], values).differences(rows[stop].memory[PUBLIC]) == []


def test_exactly_one_exit_is_enabled_in_every_state():
    draw = random.Random(4)
    for block in toy.pairs().blocks.values():
        for _ in range(50):
            values = {name: draw.choice([0, 1, 2, draw.getrandbits(64)]) for name in TOY.registers} | {"load0": 0}
            assert sum(evaluate(leave.guard, values) for leave in block.exits) == 1


# ------------------------------------------------------------- memory, forward


def nothing_is_open(number, event):
    raise AssertionError(f"event {number} is an open value")


def accesses(first, second):
    """Store 8 bytes at ``a``, then load ``second`` bytes at ``n``."""
    store = Store("+0", A, var("t", 64) if first == 8 else low(var("t", 64), 8 * first))
    load = Load("+4", N, second, var("load0", 8 * second))
    return Block("+0", events=(store, load), exits=(Exit(TRUE, EXIT, {"r": zext(var("load0", 8 * second), 64)}, 2),))


@pytest.mark.parametrize("first", [1, 2, 4, 8])
@pytest.mark.parametrize("second", [1, 2, 4, 8])
@pytest.mark.parametrize("offset", range(-9, 10))
def test_a_load_after_a_store_at_every_overlap(first, second, offset):
    block = accesses(first, second)
    base, word = 0x1000, 0x8877665544332211
    before = {base + i: (0xA0 + i) & 0xFF for i in range(-20, 20)}
    memory = bytearray(before[a] for a in sorted(before))
    memory[20 : 20 + first] = word.to_bytes(8, "little")[:first]
    expected = int.from_bytes(memory[20 + offset :][:second], "little")

    registers = dict.fromkeys(TOY.registers, 0) | {"a": base, "n": base + offset, "t": word}
    heap = HeapValue(before, 0)
    everywhere = {PUBLIC: ((0, 2**64, True),), STACK: ()}
    trace = run(Function("toy", "f", {"entry": block}), registers, {PUBLIC: heap, STACK: HeapValue({}, 0)}, everywhere, 5)
    assert trace.last.registers["r"] == expected

    # Symbolic addresses: the same block, with nothing fixed until afterwards.
    state = Start({name: var(name, 64) for name in TOY.registers}, {PUBLIC: var("m", HEAP), STACK: var("s", HEAP)})
    after = visit(block, state, nothing_is_open).exits[EXIT][1]
    assert evaluate(after.registers["r"], registers | {"m": heap}) == expected


def test_a_guarded_store_leaves_memory_alone_and_a_guarded_load_keeps_its_default(bitwuzla):
    small = ult(N, bv(4, 64))
    block = Block(
        "+0",
        events=(
            Store("+0", A, T, guard=small),
            Load("+4", A, 8, var("load0", 64), guard=not_(small), otherwise=bv(7, 64)),
        ),
        exits=(Exit(TRUE, EXIT, {"r": var("load0", 64)}, 2),),
    )
    state = Start({name: var(name, 64) for name in TOY.registers}, {PUBLIC: var("m", HEAP), STACK: var("s", HEAP)})
    after = visit(block, state, nothing_is_open).exits[EXIT][1]
    k = var("k", 64)
    unchanged = [Assertion(not_(small)), Assertion(ne(select(after.memory[PUBLIC], k), select(var("m", HEAP), k)))]
    assert bitwuzla.check(unchanged, Budget()).status == UNSAT
    wrong = [Assertion(ne(after.registers["r"], ite(small, bv(7, 64), read(var("m", HEAP), A, 8))))]
    assert bitwuzla.check(wrong, Budget()).status == UNSAT


def test_an_open_value_is_a_new_one_each_time():
    """A block that adds a value that the manual leaves open to ``r``, and goes round once more unless ``n`` is 0."""
    anything = Open("+4", var("open0", 64), bv(7, 64))
    ways = (Exit(ne(N, bv(0, 64)), "+0", {"r": add(toy.R, anything.result), "n": bv(0, 64)}, 1), Exit(eq(N, bv(0, 64)), EXIT, {"pc": toy.RA}, 1))
    function = toy.function("f", Block("+0", events=(anything,), exits=ways))

    _, state = Runner(function, "L", TOY.registers).after(("entry", "+0", "+0", "+0"))
    found = [v for v in (var(name, 64) for name in variables(state.registers["r"])) if was_open(v)]
    assert len(found) == 2 and variables(state.registers["r"]).keys() == {"L.r", *(v.param for v in found)}

    # A run on numbers takes what the lifter has.
    registers = dict.fromkeys(TOY.registers, 0) | {"n": 5, "r": 1}
    trace = run(function, registers, {PUBLIC: HeapValue({}, 0), STACK: HeapValue({}, 0)}, {PUBLIC: (), STACK: ()}, 9)
    assert (trace.status, trace.last.registers["r"]) == (RETURNED, 8)

    text = json.dumps(function.to_json())
    assert Function.from_json(json.loads(text), TOY.registers) == function


def test_two_ways_out_of_a_block_do_not_share_state():
    """An access after a side exit must not be visible on the side exit."""
    stop = eq(bvand(N, bv(1, 64)), bv(1, 64))
    block = Block(
        "entry",
        events=(Store("+0", A, bv(0x11, 8)), Store("+4", A, bv(0x22, 8), reached=not_(stop))),
        exits=(Exit(stop, "!side", {"r": bv(1, 64)}, 1), Exit(not_(stop), EXIT, {"t": bv(2, 64)}, 2)),
    )
    state = Start({name: var(name, 64) for name in TOY.registers}, {PUBLIC: var("m", HEAP), STACK: var("s", HEAP)})
    before = dict(state.memory), dict(state.registers)
    out = visit(block, state, nothing_is_open)
    values = {"a": 5, "m": HeapValue({}, 0)}
    side, main = out.exits["!side"][1], out.exits[EXIT][1]
    assert evaluate(select(side.memory[PUBLIC], A), values) == 0x11
    assert evaluate(select(main.memory[PUBLIC], A), values) == 0x22
    assert side.registers["t"] is T and main.registers["r"] is var("r", 64)
    assert (dict(state.memory), dict(state.registers)) == before
    for n, status, byte in ((1, UNSUPPORTED, 0x11), (2, RETURNED, 0x22)):
        registers = dict.fromkeys(TOY.registers, 0) | {"n": n, "a": 5}
        trace = run(Function("toy", "f", {"entry": block}), registers, {PUBLIC: HeapValue({}, 0), STACK: HeapValue({}, 0)}, {PUBLIC: ((0, 99, True),)}, 5)
        assert (trace.status, trace.last.memory[PUBLIC][5]) == (status, byte)


# ---------------------------------------------------------------- how runs end


def test_how_a_run_can_end():
    problem = toy.problem(right=toy.calls_out(2))
    statuses = {}
    for sample in plan_samples(problem, TestPlan(training=(1, 2), held_out=(), blind=(), patterns=("zeros",), residues=(0,))):
        statuses[sample.inputs["N"]] = observe(problem, sample, 100).right.status
        assert observe(problem, sample, 2).right.status == (UNFINISHED if sample.inputs["N"] == 1 else UNSUPPORTED)
    assert statuses == {1: RETURNED, 2: UNSUPPORTED}
    past = toy.problem(right=toy.past_the_end())
    trace = observe(past, plan_samples(past, TestPlan(training=(3,)))[0], 100).right
    assert trace.status == UNSAFE and "at +4" in trace.detail


def test_exits_to_one_place_are_merged_only_with_equal_effects():
    first = Exit(ult(N, bv(5, 64)), "+8", {"r": bv(1, 64)}, 0)
    second = Exit(not_(ult(N, bv(5, 64))), "+8", {"t": bv(2, 64)}, 0)
    (one,) = merge_exits([first, second])
    for n in (4, 5):
        values = {"n": n, "r": 10, "t": 20}
        assert evaluate(one.guard, values) is True
        assert [evaluate(one.registers[x], values) for x in ("r", "t")] == ([1, 20] if n < 5 else [10, 2])
    with pytest.raises(Unsupported):
        merge_exits([first, Exit(second.guard, "+8", {}, 1)])
    with pytest.raises(ValueError, match="two exits"):
        Block("+0", exits=(first, second))


def test_unwritten_registers_are_the_same_symbol_everywhere():
    problem = toy.problem()
    assert "L.a" not in problem.moving and "L.i" in problem.moving and "R.p" in problem.moving
    runner: Runner = problem.runners[0]
    _, state = runner.after(("+1", "+2", "+1"))
    assert state.registers["a"] is var("L.a", 64)
    assert state.registers["i"] is add(var("L.i", 64), bv(1, 64))


def test_junk_in_unspecified_registers_differs_between_the_two_sides():
    problem = toy.problem()
    sample = plan_samples(problem, TestPlan())[0]
    left, right = (prepare(problem, party, sample) for party in problem.parties)
    assert left.registers["n"] & 0xFFFFFFFF == right.registers["n"] & 0xFFFFFFFF == sample.inputs["N"]
    assert left.registers["n"] >> 32 != right.registers["n"] >> 32
    assert left.registers["t"] != right.registers["t"]
    assert left.stack0 != right.stack0
