"""The checker's own graph functions against NetworkX, which the search uses."""

import pathlib
import random
import subprocess
import sys
from itertools import pairwise

import networkx as nx
import pytest
import toy

from invexalign import loops
from invexalign.graph import END, START, Edge, components, find_cycle, make_graph
from invexalign.rules import Rank, loops_without_rank
from invexalign.terms import bv


def edge(source, target, extra=0):
    """An edge between two numbered nodes. Edges with the same ends differ in the steps of the left side."""
    return Edge((f"l{source}", *["m"] * extra, f"l{target}"), (f"r{source}", f"r{target}"))


def by_definition(edges):
    """The groups of edges on cycles, worked out slowly: e belongs to f if each can be reached from the other."""
    after = {e: {f for f in edges if f.source == e.target} for e in edges}
    while (more := {e: here.union(*(after[f] for f in here)) for e, here in after.items()}) != after:
        after = more
    return {frozenset(f for f in edges if f in after[e] and e in after[f]) for e in edges if e in after[e]}


SHAPES = {
    "nothing": [],
    "a line": [edge(0, 1), edge(1, 2)],
    "a self-loop": [edge(0, 1), edge(1, 1), edge(1, 2)],
    "parallel edges without a cycle": [edge(0, 1), edge(0, 1, 1)],
    "parallel self-loops": [edge(1, 1), edge(1, 1, 1)],
    "nested loops": [edge(0, 1), edge(1, 2), edge(2, 2), edge(2, 1), edge(1, 3)],
    "two loops in a row": [edge(0, 0), edge(0, 1), edge(1, 1)],
    "two loops that share a node": [edge(0, 1), edge(1, 0), edge(0, 2), edge(2, 0)],
    "several exits": [edge(0, 1), edge(1, 0), edge(0, 3), edge(1, 3), edge(1, 4)],
}


def same(edges):
    ours, theirs = components(edges), loops.components(edges)
    assert ours == theirs
    assert {frozenset(part) for part in ours} == by_definition(edges)
    cycle = find_cycle(edges)
    plain = nx.MultiDiGraph([(e.source, e.target) for e in edges])
    assert (cycle is None) == nx.is_directed_acyclic_graph(plain) == (not ours)
    if cycle is not None:
        assert cycle[0] == cycle[-1] and len(cycle) >= 2
        assert all(plain.has_edge(a, b) for a, b in pairwise(cycle))


@pytest.mark.parametrize("shape", SHAPES)
def test_both_find_the_same_loops(shape):
    same(SHAPES[shape])


def test_both_find_the_same_loops_in_random_graphs():
    draw = random.Random(1)
    for _ in range(400):
        nodes, count = draw.randrange(1, 9), draw.randrange(0, 16)
        same(sorted({edge(draw.randrange(nodes), draw.randrange(nodes), draw.randrange(3)) for _ in range(count)}))


def test_a_side_that_stands_still_does_not_hide_a_loop():
    waits = Edge(("a", "b", "a"), ("x",))
    assert components([waits]) == loops.components([waits]) == [[waits]]
    assert find_cycle([waits]) == [("a", "x"), ("a", "x")]


def test_loops_of_a_function():
    problem = toy.problem()
    for party in problem.parties:
        found, function = loops.loop_locations(party), party.function
        for at in function.blocks:
            seen, queue = set(), [at]
            while queue:
                new = {*function.successors(queue.pop())} - seen
                seen |= new
                queue += new
            assert (at in found) == (at in seen)
        assert found and START[0] not in found and END[0] not in found


def test_a_rank_only_counts_for_a_loop_that_it_covers():
    inner, back, out = edge(1, 1), edge(2, 1), edge(1, 2)
    graph = make_graph([edge(0, 1), inner, out, back])
    terms = {node: ("x", bv(0, 64)) for node in graph.nodes}
    partial = Rank(terms, {inner: 1}, ())
    whole = Rank(terms, {back: 1}, (inner, out))
    for how in (components, loops.components):
        assert loops_without_rank(graph, [], how) == loops_without_rank(graph, [partial], how) == [[inner, out, back]]
        assert loops_without_rank(graph, [whole], how) == [[inner]]
        assert loops_without_rank(graph, [whole, partial], how) == []


def test_the_checker_loads_neither_the_search_nor_any_package():
    """What a clean recheck has to trust is this list, Python and Bitwuzla."""
    show = "import sys; sys.path.insert(0, sys.argv[1]); import invexalign.cli; print(*sorted(m for m in sys.modules if m.startswith('invexalign.')))"
    sources = str(pathlib.Path(loops.__file__).parent.parent)
    done = subprocess.run([sys.executable, "-I", "-S", "-c", show, sources], capture_output=True, text=True, check=True)
    assert {name.removeprefix("invexalign.") for name in done.stdout.split()} == {
        *"aliasing bundle case cli confirm contract engines floats graph isa journal machine native outcome picture recheck".split(),
        *"registers replay rules smtlib solver terms traces".split(),
    }
