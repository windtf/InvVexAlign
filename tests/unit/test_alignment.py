"""T03 and T08: finding the alignment, and refusing graphs that miss something."""

from collections import Counter
from dataclasses import replace

import pytest
import toy
from toy import DONE, EVEN, LOOP, ODD

from invexalign.alignment import loops, search
from invexalign.alignment.learn import Value, Vocabulary, _frame_bounds, candidate_facts, stack_slots, states_at_nodes
from invexalign.alignment.search import LoopByLoop, Predicate, candidates, cuts, matches, predicates
from invexalign.model.case import Given, Limits
from invexalign.model.contract import Contract, Party, Problem
from invexalign.model.graph import END, START, Edge, Graph, align, components, explore, find_cycle, make_graph, simplify, structural_problems
from invexalign.model.isa import SYSV, TOY
from invexalign.model.machine import EXIT, PUBLIC, RETURNED, STACK, Block, Call, CallResult, Load, Path, Store
from invexalign.model.traces import HELD_OUT, TRAINING, Sample, TestPlan, observe, plan_samples
from invexalign.proof.outcome import CHOICES, PREDICATES
from invexalign.smt.terms import add, bv, eq, extract, low, read, shl, sle, sub, ule, var, zext


def fresh_paper_runs():
    problem = toy.problem(toy.paper_f(), toy.paper_g())
    pairs = [observe(problem, s, 1000) for s in plan_samples(problem, TestPlan())]
    return problem, [p for p in pairs if p.sample.split == TRAINING], [p for p in pairs if p.sample.split == HELD_OUT]


@pytest.fixture(scope="module")
def paper():
    return fresh_paper_runs()


POINTER = Predicate(
    Value("array + 4*i", add(var("L.a", 64), shl(var("L.i", 64), bv(2, 64)))),
    Value("array'", var("R.a", 64)),
    a=1, b=1, offset=0, heap=False,
)  # fmt: skip


def paper_rows(path: Path) -> dict[int, int]:
    """Trace positions to the paper's row numbers, which count only q1, q2, q3."""
    rows = [i for i, at in enumerate(path) if at in ("entry", "q2", "exit")]
    return {position: row for row, position in enumerate(rows)}


def test_the_length_five_trace_of_figure_4(paper):
    problem, _, _ = paper
    words = bytes(range(20))
    pair = observe(problem, Sample("figure-4", TRAINING, {"B": 0x100000, "N": 5}, {"buffer": words}, seed="figure-4"), 100)
    left, right = (paper_rows(p) for p in pair.paths)
    assert [pair.right.snapshots[p].registers["r"] for p in right][1:4] == [4, 2, 0]
    assert [hex(pair.right.snapshots[p].registers["a"]) for p in right][:4] == ["0x100000", "0x100004", "0x10000c", "0x100014"]
    found = {(left[i], right[j]) for i, j in [(0, 0), *matches(problem, POINTER, pair)] if i in left and j in right}
    # Exactly the lines e00 to e74 of the figure. The brief singles out (2,1'), (4,2') and (6,3').
    assert found == {(0, 0), (1, 0), (2, 1), (4, 2), (6, 3), (6, 4), (7, 3), (7, 4)}


def test_only_live_registers_can_match_in_a_loop():
    temp = var("t", 64)
    function = toy.function(
        "overwrite",
        Block("+0", exits=toy.go("+1", i=bv(0, 64), t=bv(0, 64))),
        Block("+1", exits=toy.branch(eq(add(toy.I, temp), bv(4, 64)), "+3", "+2", t=toy.I)),
        Block("+2", exits=toy.go("+1", i=add(toy.I, bv(1, 64)), t=bv(0, 64))),
        Block("+3", exits=toy.go(EXIT, pc=toy.RA)),
    )
    problem = toy.problem(function, function)
    pair = observe(problem, Sample("live", TRAINING, {"B": 0x100000, "N": 0}, {"buffer": b""}), 100)
    locations = frozenset({"+1", "+2"})
    left, right = (Value(f"{p.label}.t", p.now("t")) for p in problem.parties)
    temp_equal = Predicate(left, right, 1, 1, 0, False)
    given = Given(temp_equal.text, eq(left.term, right.term))
    counter = Predicate(Value("L.i", var("L.i", 64)), Value("R.i", var("R.i", 64)), 1, 1, 0, False)
    nested = LoopByLoop(((locations, locations, (temp_equal, counter)),))
    live = {i for i, at in enumerate(pair.paths[0]) if at == "+1"}
    dead = {i for i, at in enumerate(pair.paths[0]) if at == "+2"}
    assert dead and all((i, i) in set(matches(problem, temp_equal, pair)) for i in dead)
    for rule in (temp_equal, given, nested):
        points = set(cuts(problem, rule, pair, locations, locations))
        assert points and all(i in live and j in live for i, j in points)
    assert {(i, i) for i in live | dead} <= set(cuts(problem, counter, pair, locations, locations))
    ranked = [p for _, p in predicates(problem, [pair], False)]
    assert counter in ranked and all(".t" not in p.text for p in ranked)


def test_given_predicate_can_use_an_unmodified_register_dead_in_a_loop():
    problem = toy.problem()
    left, right = problem.parties
    remaining = sub(zext(low(right.now("n"), 32), 64), left.now("i"))
    given = Given("R.r = zext(low(R.n)) - L.i", eq(right.now("r"), remaining))
    assert "R.n" not in right.moving
    assert "n" not in search.live_registers(right, problem.contract)["+2"]

    def run(n, split):
        return observe(problem, Sample(str(n), split, {"B": 0x100000, "N": n}, {"buffer": bytes(n * 4)}), 100)

    training = [run(n, TRAINING) for n in (4, 5)]
    held_out = [run(n, HELD_OUT) for n in (6, 7)]
    candidate = next(candidates(problem, training, held_out, Limits(), given=given))
    assert candidate.usable and not candidate.uncut
    assert {pair.sample.id for pair, walk in candidate.explored if walk.accepted} == {"4", "5", "6", "7"}


@pytest.mark.parametrize(
    ("store_region", "shared_stack", "expected"),
    [(None, False, []), (PUBLIC, True, []), (STACK, False, ["L.stack[0]"])],
    ids=["leaf", "shared-stack", "private-stack-write"],
)
def test_sysv_return_slot_requires_a_private_stack_write(store_region, shared_stack, expected):
    sp, address = var("rsp", 64), var("return_address", 64)
    stores = () if store_region is None else (Store("+0", sub(sp, bv(8, 64)), bv(0, 64), store_region),)
    events = (*stores, Load("+0", sp, 8, address, PUBLIC if shared_stack else STACK))
    function = replace(toy.function("return", Block("+0", events=events, exits=toy.go(EXIT, after=len(events), pc=address))), isa=SYSV.isa)
    problem = Problem(Contract((), shared_stack=shared_stack), Party("L", function, SYSV, {}), Party("R", function, SYSV, {}))
    assert [slot.text for slot in stack_slots(problem, 0, [])] == expected


def test_stack_slots_keep_fixed_loads_and_requested_stores():
    sp = var("sp", 64)
    buffer = sub(sp, bv(64, 64))
    fixed = sub(sp, bv(72, 64))
    function = toy.function(
        "stack",
        Block("+0", events=(Store("+0", buffer, bv(0, 512), STACK),), exits=toy.go("+1", after=1, i=bv(0, 64))),
        Block(
            "+1",
            events=(Load("+1", add(buffer, toy.I), 8, var("item", 64), STACK), Load("+1", fixed, 8, var("saved", 64), STACK)),
            exits=toy.branch(eq(toy.I, bv(16, 64)), "+3", "+1", after=2, i=add(toy.I, bv(8, 64))),
        ),
        Block("+3", exits=toy.go(EXIT, pc=toy.RA)),
    )
    problem = toy.problem(function)
    pair = observe(problem, Sample("stack", TRAINING, {"B": 0x100000, "N": 0}, {"buffer": b""}), 100)
    assert [v.text for v in stack_slots(problem, 0, [pair])] == ["L.stack[-72]"]
    stored = read(var("L.stack", "Heap"), sub(var("L.sp", 64), bv(64, 64)), 8)
    asked = toy.problem(function, ensure=(("saved", eq(stored, bv(0, 64))),))
    assert [v.text for v in stack_slots(asked, 0, [pair])] == [f"L.stack[{offset}]" for offset in range(-72, 0, 8)]


@pytest.mark.parametrize("outputs", [False, True])
def test_stack_slots_do_not_call_symbolic_handlers(outputs):
    class Calls:
        def symbolic(self, runner, path, call, state):
            pytest.fail(f"stack slot inspection invoked the call handler for {path}")

        def concrete(self, call, number, registers, memory, layout):
            return CallResult({"r": registers["sp"] - 24})

    sp, result = var("sp", 64), var("call_result", 64)
    stored = sub(sp, bv(16, 64))
    events = (
        Load("+0", sub(sp, bv(8, 64)), 8, var("saved", 64), STACK),
        Store("+0", stored, bv(0, 64), STACK),
        Call("+0", "callee", (), {"r": result}, (STACK,)),
        Load("+0", result, 8, var("after_call", 64), STACK),
    )
    function = toy.function("stack_call", Block("+0", events=events, exits=toy.go(EXIT, after=len(events), pc=toy.RA)))
    stored_word = read(var("L.stack", "Heap"), sub(var("L.sp", 64), bv(16, 64)), 8)
    ensure = (("stored", eq(stored_word, bv(0, 64))),) if outputs else ()
    base = toy.problem(function, ensure=ensure, shared_stack=False)
    left, right = base.parties
    problem = Problem(base.contract, replace(left, calls=Calls()), right)
    pair = observe(problem, Sample("stack-call", TRAINING, {"B": 0x100000, "N": 0}, {"buffer": b""}), 100)
    assert pair is not None
    assert pair.left.status == RETURNED
    expected = ["L.stack[-16]", "L.stack[-8]"] if outputs else ["L.stack[-8]"]
    assert [slot.text for slot in stack_slots(problem, 0, [pair])] == expected


def test_stack_slots_compare_load_offsets_across_runs_and_skip_guarded_loads():
    sp = var("sp", 64)
    varying = add(sub(sp, bv(64, 64)), zext(toy.COUNT, 64))
    guarded = Load("+0", sub(sp, bv(72, 64)), 8, var("skipped", 64), STACK, guard=eq(toy.COUNT, bv(16, 32)), otherwise=bv(0, 64))
    events = (Store("+0", sub(sp, bv(64, 64)), bv(0, 64), STACK), Load("+0", varying, 8, var("item", 64), STACK), guarded)
    function = toy.function("stack", Block("+0", events=events, exits=toy.go(EXIT, after=len(events), pc=toy.RA)))
    problem = toy.problem(function)
    pairs = [observe(problem, Sample(str(n), TRAINING, {"B": 0x100000, "N": n}, {"buffer": bytes(n * 4)}), 100) for n in (0, 8)]
    for pair, offset in zip(pairs, (-64, -56), strict=True):
        assert [slot.text for slot in stack_slots(problem, 0, [pair])] == [f"L.stack[{offset}]"]
    assert stack_slots(problem, 0, pairs) == []


@pytest.mark.parametrize(
    ("offsets", "signed_bounds"),
    [((-8, 16), True), ((-65, 16), False), ((-8, 33), False), ((16, 16), False)],
    ids=["inside-frame", "below-frame", "above-frame", "constant-distance"],
)
def test_frame_bounds_require_varying_addresses_inside_the_frame(offsets, signed_bounds):
    problem = toy.problem(stack=64, stack_above=32)
    left, right = problem.parties
    address = Value("L.i", left.now("i"))
    tops = (0x1000, 0x2000)
    states = [{left.stack0.param: top, right.stack0.param: 0x3000} for top in tops]
    addresses = [top + offset for top, offset in zip(tops, offsets, strict=True)]
    facts = list(_frame_bounds(problem, address, states, addresses))
    distance = sub(left.stack0, address.term)
    assert [fact.term for fact in facts] == ([sle(bv(-16, 64), distance), sle(distance, bv(8, 64))] if signed_bounds else [])


def test_frame_pointer_distance_can_vary_with_stack_alignment():
    problem = toy.problem()
    party = problem.parties[0]
    pair = observe(problem, Sample("frame", TRAINING, {"B": 0x100000, "N": 2}, {"buffer": bytes(8)}), 100)
    state = pair.environment(("L", "R"), 2, 2)
    states = [state | {"L.i": state[party.stack0.param] - distance} for distance in (1832, 1848)]
    facts = candidate_facts(problem, Vocabulary(problem, [pair], data=False), Graph(()), ("+1", "+2"), states)
    distance = sub(party.stack0, party.now("i"))
    assert {ule(bv(1832, 64), distance), ule(distance, bv(1848, 64))} <= {fact.term for fact in facts if fact.kind == "range"}


def test_the_paper_model_gives_one_reusable_two_to_one_loop(paper):
    problem, training, held_out = paper
    best = next(c for c in candidates(problem, training, held_out, Limits()) if not c.outcome.startswith("rejected"))
    assert best.predicate.text == "L.a + 4*L.i = R.a and public memory is equal"
    loop = ("q2", "q2")
    assert set(best.graph.edges) == {
        Edge(("entry", "q2"), ("entry", "b'", "q2")),
        Edge(("entry", "q2", "q2"), ("entry", "a'", "q2")),
        Edge(("q2", "q2", "q2"), ("q2", "q2")),
        Edge(("q2", "exit"), ("q2", "exit")),
    }
    assert best.graph.nodes == (START, loop, END)


def test_search_can_skip_public_memory_entirely():
    problem, training, held_out = fresh_paper_runs()
    found = list(candidates(problem, training, held_out, Limits(predicates=12), heap=False))
    assert any(c.usable for c in found)
    assert all(not c.predicate.heap for c in found)
    assert all("memories" not in vars(pair) for pair in [*training, *held_out])


def test_search_can_try_public_memory_last_and_reuse_the_first_search():
    problem, training, held_out = fresh_paper_runs()
    limits = Limits(predicates=12)
    memory = {}
    first = list(candidates(problem, training, held_out, limits, memory=memory, heap=False))
    ranking = memory[False, None, limits.predicates]
    assert first and all(not c.predicate.heap for c in first)
    assert (True, None, limits.predicates) not in memory

    second = list(candidates(problem, training, held_out, limits, memory=memory))
    assert any(c.predicate.heap for c in second)
    assert memory[False, None, limits.predicates] is ranking
    repeated = {c.predicate: c for c in second if not c.predicate.heap}
    assert all(repeated[c.predicate] is c for c in first)


@pytest.mark.parametrize("reverse", [False, True])
def test_bounded_rankings_agree_with_exhaustive_search(reverse):
    import random

    draw = random.Random(17)
    functions = toy.paper_f(), toy.paper_g()
    problem = toy.problem(*(functions[::-1] if reverse else functions))
    for lengths in [(5,), (3, 5), (4, 7, 10)]:
        pairs = []
        for n in lengths:
            pair = observe(problem, Sample(str(n), TRAINING, {"B": 0x100000, "N": n}, {"buffer": draw.randbytes(n * 4)}), 100)
            names = ("r", "i") if reverse else ("i", "r")
            for trace, name in zip((pair.left, pair.right), names, strict=True):
                trace.snapshots = [replace(s, registers={**s.registers, name: draw.randrange(4)}) for s in trace.snapshots]
            pairs.append(pair)
        for memory in (False, True):
            full = predicates(problem, pairs, memory, limit=None)
            assert full and len({round(score, 6) for score, _ in full}) < len(full)
            for limit in (0, 1, 3, 17, len(full), len(full) + 1):
                assert predicates(problem, pairs, memory, limit=limit) == full[:limit]


def test_bounded_search_skips_chains_and_counts_omitted_predicates(paper, monkeypatch):
    problem, training, _ = paper
    original = search._longest_chain
    chains = []

    def counted(rows):
        chains.append(len(rows))
        return original(rows)

    monkeypatch.setattr(search, "_longest_chain", counted)
    full = predicates(problem, training, False)
    exhaustive = len(chains)
    chains.clear()
    memory, left_out = {}, Counter()
    for limit in (1, 3):
        left_out.clear()
        found = list(candidates(problem, training, [], Limits(predicates=limit), left_out=left_out, memory=memory, heap=False))
        assert {candidate.predicate for candidate in found} == {p for _, p in full[:limit]}
        assert left_out[PREDICATES] == len(full) - limit
        assert 0 < len(chains) < exhaustive
        chains.clear()


def test_candidates_share_liveness_and_trace_values(paper, monkeypatch):
    problem, training, _ = paper
    pair = max(training, key=lambda p: len(p.left.snapshots))
    live_registers, evaluate = search.live_registers, search.evaluate
    calls = Counter()

    def live(party, contract):
        calls[party.label] += 1
        return live_registers(party, contract)

    def evaluated(term, environment, known=None):
        calls[term] += 1
        return evaluate(term, environment, known)

    monkeypatch.setattr(search, "live_registers", live)
    monkeypatch.setattr(search, "evaluate", evaluated)
    found = list(candidates(problem, [pair], [], Limits(predicates=12)))
    assert len(found) > 1
    assert calls["L"] == calls["R"] == 1
    assert calls[var("L.i", 64)] == pair.paths[0].count("q2")


def test_learning_without_data_keeps_loop_counters_and_addresses(paper):
    problem, training, held_out = paper
    best = next(c for c in candidates(problem, training, held_out, Limits(), heap=False) if c.usable)
    node = ("q2", "q2")
    states = states_at_nodes(best.graph, best.explored, ("L", "R"))[node]
    vocabulary = Vocabulary(problem, [*training, *held_out], data=False)
    facts = candidate_facts(problem, vocabulary, best.graph, node, states)
    assert not vocabulary.places(node)
    assert all(f.kind not in {"heap", "memory"} for f in facts)
    relations = {(f.kind, f.text) for f in facts}
    assert ("linear", "R.r = N - L.i") in relations
    assert ("distance", "L.a + 4*L.i = R.a") in relations


def test_learning_without_data_skips_live_vector_lanes():
    abi = replace(TOY, registers={**TOY.registers, "v": 128})
    vector = var("v", 128)
    done = eq(extract(15, 0, vector), bv(3, 16))
    function = toy.function(
        "vector",
        Block("+0", exits=toy.go("+1", v=bv(0, 128))),
        Block("+1", exits=toy.branch(done, "+2", "+1", v=add(vector, bv(1, 128)))),
        Block("+2", exits=toy.go(EXIT, pc=toy.RA)),
    )
    left, right = (Party(label, function, abi, {"B": "a", "N": "nw"}) for label in ("L", "R"))
    problem = Problem(toy.contract(), left, right)
    assert Vocabulary(problem, [], data=True).lanes(("+1", "+1"), 16)
    vocabulary = Vocabulary(problem, [], data=False)
    for at in (*function.blocks, EXIT):
        for width in (8, 16, 32, 64):
            assert not vocabulary.lanes((at, at), width)


def test_every_edge_has_rows_to_show(paper):
    problem, training, held_out = paper
    best = next(c for c in candidates(problem, training, held_out, Limits()) if not c.outcome.startswith("rejected"))
    shown = {edge for _, e in best.explored for edge, _, _ in e.moves}
    assert shown == set(best.graph.edges)


def test_ranking_prefers_moments_that_move_forward_together(paper):
    problem, training, _ = paper
    texts = [p.text for memory in (True, False) for _, p in predicates(problem, training, memory)]
    assert texts.index("L.i = N - R.r and public memory is equal") < texts.index("L.i = R.r")


# ------------------------------------------------------------ graph algorithms


def test_align_links_each_match_to_the_next_ones():
    left, right = tuple("abcd"), tuple("wxyz")
    edges = {(p, q) for _, p, q in align(left, right, [(1, 1), (1, 2), (2, 1), (2, 2)])}
    assert edges == {((0, 0), (1, 1)), ((1, 1), (1, 2)), ((1, 1), (2, 1)), ((1, 2), (2, 2)), ((2, 1), (2, 2)), ((2, 2), (3, 3))}


def test_align_agrees_with_the_definition():
    import itertools
    import random

    draw = random.Random(3)
    for _ in range(50):
        n, m = draw.randrange(1, 7), draw.randrange(1, 7)
        grid = [(i, j) for i in range(n) for j in range(m)]
        points = {(0, 0), (n - 1, m - 1), *draw.sample(grid, draw.randrange(len(grid) + 1))}
        expected = set()
        for p, q in itertools.permutations(points, 2):
            before = p[0] <= q[0] and p[1] <= q[1]
            between = any(r not in (p, q) and p[0] <= r[0] <= q[0] and p[1] <= r[1] <= q[1] for r in points)
            if before and not between:
                expected.add((p, q))
        names = tuple(map(str, range(9)))
        assert {(p, q) for _, p, q in align(names[:n], names[:m], points)} == expected


def test_simplification_joins_paths_and_drops_unseen_joins():
    e = lambda a, b: Edge(tuple(a), tuple(b))  # noqa: E731
    start = [Edge(("entry", "a"), ("entry", "x")), e("ab", "xy"), e("ac", "xy"), Edge(("b", "exit"), ("y", "exit")), Edge(("c", "exit"), ("y", "exit"))]
    seen = [(("entry", "a", "b", "exit"), ("entry", "x", "y", "exit"))]
    result = simplify(start, seen)
    assert result.graph.edges == (Edge(("entry", "a", "b", "exit"), ("entry", "x", "y", "exit")),)
    assert all(step["step"] == "remove node" for step in result.history)


def test_cycles():
    e = lambda a, b: Edge((a, b), (a, b))  # noqa: E731
    assert find_cycle([e("a", "b"), e("b", "c")]) is None
    assert find_cycle([e("a", "b"), e("b", "c"), e("c", "b")]) == [("b", "b"), ("c", "c"), ("b", "b")]
    groups = components([e("a", "b"), e("b", "a"), e("b", "c"), e("c", "c"), e("c", "d")])
    assert [sorted(x.left for x in g) for g in groups] == [[("a", "b"), ("b", "a")], [("c", "c")]]


# ------------------------------------------------------------------------ T08


def test_a_cycle_that_leaves_one_side_standing_is_refused():
    f, g = toy.words(), toy.pairs()
    assert structural_problems(make_graph([ODD, EVEN, LOOP, DONE]), f, g) == []
    stuck = Edge(("+1", "+2", "+1"), ("+2",))
    problems = structural_problems(make_graph([ODD, EVEN, LOOP, DONE, stuck]), f, g)
    assert problems == ["the cycle n1 -> n1 never advances the right function"]


def test_edges_that_are_not_real_runs_are_refused():
    f, g = toy.words(), toy.pairs()
    empty, wrong = Edge(("+1",), ("+2",)), Edge(("+1", "exit"), ("+2", "+4", "exit"))
    problems = structural_problems(make_graph([EVEN, empty, wrong]), f, g)
    assert "e1 takes no step on either side" in problems
    assert "e2: +1 does not lead to exit in the left function" in problems


def test_a_run_that_no_edge_describes_is_noticed():
    problem = toy.problem()
    pair = observe(problem, Sample("odd", HELD_OUT, {"B": 0x100000, "N": 3}, {"buffer": bytes(12)}), 100)
    walk = explore(make_graph([EVEN, LOOP, DONE]), *pair.paths)
    assert not walk.accepted and walk.stuck == (START, (0, 0))
    assert explore(make_graph([ODD, EVEN, LOOP, DONE]), *pair.paths).accepted


@pytest.mark.parametrize(
    ("left", "right", "parents", "expected_pairs"),
    [
        ([None, 0, 1], [None, 0, 1, 1], (None, 0, 1, 1), [(0, 0), (1, 1), (2, 2), (2, 3)]),
        ([None, 0, 1, 1], [None, 0, 1], (None, 0, 1, 1), [(0, 0), (1, 1), (2, 2), (3, 2)]),
        ([None, 0, 0], [None, 0, 0], (None, 0, 0), [(0, 0), (1, 1), (2, 2)]),
        ([None], [None, None], (None, None), [(0, 0), (0, 1)]),
        ([None, 0], [None, 0, None, 2], (None, 0, None, 2), [(0, 0), (1, 1), (0, 2), (1, 3)]),
        ([None], [], (), []),
        ([None, 0], [None], (), []),
        ([None, 0, 0], [None, 0, 0, 0], (), []),
    ],
)
def test_loop_pairs_at_each_depth(monkeypatch, left, right, parents, expected_pairs):
    def tree(shape):
        locations = [{str(n)} for n in range(len(shape))]
        for n, parent in reversed(list(enumerate(shape))):
            if parent is not None:
                locations[parent].update(locations[n])
        return [loops.Loop(frozenset(locations[n]), parent) for n, parent in enumerate(shape)]

    monkeypatch.setattr(loops, "loops", tree)
    pairs = list(loops.loop_by_loop(left, right))
    assert tuple(parent for _, _, parent in pairs) == parents
    assert [(a, b) for a, b, _ in pairs] == [({str(a)}, {str(b)}) for a, b in expected_pairs]


def test_loop_pairing_skips_only_unvisited_loops(monkeypatch):
    nested = [loops.Loop(frozenset({"outer", "inner"}), None), loops.Loop(frozenset({"inner"}), 0)]
    in_a_row = [loops.Loop(frozenset({name}), None) for name in ("first", "second")]
    extra = [loops.Loop(frozenset({"unused"}), None), *in_a_row]
    monkeypatch.setattr(loops, "loops", lambda party: party)
    visited = {"first", "second"}
    assert not list(loops.loop_by_loop(extra, in_a_row))
    assert list(loops.loop_by_loop(extra, in_a_row, visited=(visited, visited))) == list(loops.loop_by_loop(in_a_row, in_a_row))
    assert not list(loops.loop_by_loop(nested, in_a_row, visited=({"outer", "inner"}, visited)))
    assert list(loops.loop_by_loop(nested, in_a_row, visited=({"outer"}, {"second"}))) == [({"outer"}, {"second"}, None)]
    assert list(loops.loop_by_loop(nested, in_a_row, visited=({"inner"}, {"first"}))) == [({"inner"}, {"first"}, None)]


def test_loop_search_uses_training_visits_and_counts_choices():
    def function(extra):
        start = toy.branch(eq(toy.COUNT, bv(0, 32)), "unused", "first", i=bv(0, 64)) if extra else toy.go("first", i=bv(0, 64))
        unused = Block("unused", exits=toy.branch(eq(toy.I, bv(1, 64)), "first", "unused", i=bv(1, 64)))
        return toy.function(
            "loops",
            Block("+0", exits=start),
            *([unused] if extra else []),
            Block("first", exits=toy.branch(eq(toy.I, bv(3, 64)), "second", "first", i=add(toy.I, bv(1, 64)), r=bv(0, 64))),
            Block("second", exits=toy.branch(eq(toy.R, bv(2, 64)), "done", "second", r=add(toy.R, bv(1, 64)))),
            Block("done", exits=toy.go(EXIT, pc=toy.RA)),
        )

    problem = toy.problem(function(True), function(False))
    pair = observe(problem, Sample("loops", TRAINING, {"B": 0x100000, "N": 1}, {"buffer": bytes(4)}), 100)
    limits = Limits(predicates=1, choices=2)
    left_out = Counter()
    found = list(candidates(problem, [pair], [], limits, left_out=left_out, heap=False))
    nested = [c.predicate for c in found if isinstance(c.predicate, LoopByLoop)]
    assert len(nested) == 2
    assert all([ours for ours, _, _ in p.parts] == [{"first"}, {"second"}] for p in nested)
    assert left_out[PREDICATES] == len(predicates(problem, [pair], False)) - limits.predicates + 1
    assert left_out[CHOICES] > 0
