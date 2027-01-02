"""Loops, for the search: where a function can come back to, and which edges of a graph lie on a cycle.

NetworkX does the work. The checker does not trust what is found here. It decides about cycles
with two short functions of graph.py, which need nothing but Python, and nothing gets a verdict
that they refuse.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator, Sequence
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


def _parts(found: Sequence[Loop], visited: Collection[str] | None) -> list[Loop]:
    kept = []
    parents: dict[int | None, int | None] = {None: None}
    for n, loop in enumerate(found):
        around = parents[loop.around]
        own = _alone(found, n)
        if visited is not None and own.isdisjoint(visited):
            parents[n] = around
        else:
            parents[n] = len(kept)
            kept.append(Loop(own, around))
    return kept


def loop_by_loop(
    left: Party, right: Party, visited: tuple[Collection[str], Collection[str]] | None = None
) -> Iterator[tuple[frozenset[str], frozenset[str], int | None]]:
    """The loops of both functions in pairs, each with the number of the pair around it.

    At each depth, pair siblings in order. A single loop on one side can also pair with
    several on the other. If any group fails to match, discard all pairs.

    Of each loop, only the locations count that lie in no loop inside it.
    """
    ours = _parts(loops(left), visited[0] if visited is not None else None)
    theirs = _parts(loops(right), visited[1] if visited is not None else None)
    found: list[tuple[frozenset[str], frozenset[str], int | None]] = []

    def pair(mine: int | None, yours: int | None, around: int | None) -> bool:
        inner = [[n for n, loop in enumerate(side) if loop.around == at] for side, at in ((ours, mine), (theirs, yours))]
        if len(inner[0]) == len(inner[1]):
            siblings = zip(*inner, strict=True)
        elif 1 in map(len, inner) and 0 not in map(len, inner):
            siblings = product(*inner)
        else:
            return False
        for a, b in siblings:
            found.append((ours[a].locations, theirs[b].locations, around))
            if not pair(a, b, len(found) - 1):
                return False
        return True

    if pair(None, None, None):
        yield from found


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
