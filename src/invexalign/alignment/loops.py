"""Loops, for the search: where a function can come back to, and which edges of a graph lie on a cycle.

NetworkX does the work. The checker does not trust what is found here. It decides about cycles
with two short functions of graph.py, which need nothing but Python, and nothing gets a verdict
that they refuse.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from itertools import product
from typing import NamedTuple

import networkx as nx

from ..model.contract import Party
from ..model.graph import Edge


class Loop(NamedTuple):
    """One loop of a function."""

    locations: frozenset[str]
    #: Which loop it lies in, as an index into the list of loops. None if it lies in no other.
    around: int | None


def loops(party: Party) -> list[Loop]:
    """The loops of a function in the order in which one comes to them, each followed by the loops inside it."""
    function = party.function
    order = {at: n for n, at in enumerate(function.blocks)}
    flow = nx.DiGraph((here, there) for here in function.blocks for there in function.successors(here))
    found: list[Loop] = []

    def visit(graph: nx.DiGraph, around: int | None) -> None:
        whole = nx.condensation(graph)
        parts = {n: set(members) for n, members in whole.nodes(data="members")}
        for n in nx.lexicographical_topological_sort(whole, key=lambda n: min(order.get(at, len(order)) for at in parts[n])):
            part = parts[n]
            if len(part) == 1 and not any(graph.has_edge(at, at) for at in part):
                continue
            found.append(Loop(frozenset(part), around))
            # Without the places where one comes in, a loop falls apart, and what still goes round is a loop inside it.
            entrances = {there for here, there in flow.in_edges(part) if here not in part}
            visit(graph.subgraph(part - entrances), len(found) - 1)

    visit(flow, None)
    return found


def loop_locations(party: Party) -> frozenset[str]:
    """Locations that lie on some cycle of the control-flow graph."""
    return frozenset().union(*(loop.locations for loop in loops(party)))


def nesting(party: Party) -> dict[str, int]:
    """How many loops each location lies in, one inside the other. A location in none has no entry."""
    depths: dict[str, int] = {}
    for loop in loops(party):
        for at in loop.locations:
            depths[at] = depths.get(at, 0) + 1
    return depths


def loop_by_loop(left: Party, right: Party) -> Iterator[tuple[frozenset[str], frozenset[str], int | None]]:
    """The loops of both functions in pairs, each with the number of the pair around it.

    There are as many on both sides, and they lie in each other in the same way. Or one side has a single loop, and
    the other one several in a row. Then the single one goes with each of them, as a loop over all words does with
    one over whole vectors and one over the words that are left. In any other case there are no pairs.

    Of each loop, only the locations count that lie in no loop inside it.
    """
    ours, theirs = loops(left), loops(right)
    if [loop.around for loop in ours] == [loop.around for loop in theirs]:
        for n, loop in enumerate(ours):
            yield _alone(ours, n), _alone(theirs, n), loop.around
    elif 1 in (len(ours), len(theirs)) and not any(loop.around is not None for loop in (*ours, *theirs)):
        for one, other in product(ours, theirs):
            yield one.locations, other.locations, None


def _alone(found: Sequence[Loop], n: int) -> frozenset[str]:
    return found[n].locations.difference(*(loop.locations for loop in found if loop.around == n))


def components(edges: Sequence[Edge]) -> list[list[Edge]]:
    """The edges that lie on cycles, grouped by strongly connected component. Several edges may join the same nodes."""
    graph = nx.MultiDiGraph()
    graph.add_edges_from((edge.source, edge.target) for edge in edges)
    parts = sorted(map(sorted, nx.strongly_connected_components(graph)))
    inside = [[edge for edge in edges if edge.source in part and edge.target in part] for part in parts]
    return [part for part in inside if part]


__all__ = ["components", "loop_by_loop", "loop_locations", "loops", "nesting"]
