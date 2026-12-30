"""Loops, for the search: where a function can come back to, and which edges of a graph lie on a cycle.

NetworkX does the work. The checker does not trust what is found here. It decides about cycles
with two short functions of graph.py, which need nothing but Python, and nothing gets a verdict
that they refuse.
"""

from __future__ import annotations

from collections.abc import Sequence

import networkx as nx

from .contract import Party
from .graph import Edge


def loop_locations(party: Party) -> frozenset[str]:
    """Locations that lie on some cycle of the control-flow graph."""
    function = party.function
    flow = nx.DiGraph((here, there) for here in function.blocks for there in function.successors(here))
    return frozenset(at for part in nx.strongly_connected_components(flow) for at in part if len(part) > 1 or flow.has_edge(at, at))


def components(edges: Sequence[Edge]) -> list[list[Edge]]:
    """The edges that lie on cycles, grouped by strongly connected component. Several edges may join the same nodes."""
    graph = nx.MultiDiGraph()
    graph.add_edges_from((edge.source, edge.target) for edge in edges)
    parts = sorted(map(sorted, nx.strongly_connected_components(graph)))
    inside = [[edge for edge in edges if edge.source in part and edge.target in part] for part in parts]
    return [part for part in inside if part]


__all__ = ["components", "loop_locations"]
