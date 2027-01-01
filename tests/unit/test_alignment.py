"""T03 and T08: finding the alignment, and refusing graphs that miss something."""

from dataclasses import replace

import pytest
import toy
from toy import DONE, EVEN, LOOP, ODD

from invexalign.alignment import loops
from invexalign.alignment.learn import Value, Vocabulary, candidate_facts, states_at_nodes
from invexalign.alignment.search import Predicate, candidates, matches, predicates
from invexalign.model.case import Limits
from invexalign.model.contract import Party, Problem
from invexalign.model.graph import END, START, Edge, align, components, explore, find_cycle, make_graph, simplify, structural_problems
from invexalign.model.isa import TOY
from invexalign.model.machine import EXIT, Block, Path
from invexalign.model.traces import HELD_OUT, TRAINING, Sample, TestPlan, observe, plan_samples
from invexalign.smt.terms import add, bv, eq, extract, shl, var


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
    ranking = memory[False, None]
    assert first and all(not c.predicate.heap for c in first)
    assert (True, None) not in memory

    second = list(candidates(problem, training, held_out, limits, memory=memory))
    assert any(c.predicate.heap for c in second)
    assert memory[False, None] is ranking
    repeated = {c.predicate: c for c in second if not c.predicate.heap}
    assert all(repeated[c.predicate] is c for c in first)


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
