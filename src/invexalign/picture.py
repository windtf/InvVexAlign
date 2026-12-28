"""A picture of an alignment graph, as one self-contained SVG file.

Nodes run from top to bottom, each with the facts proved there. Edges carry a
short name, and the table underneath gives the two paths behind each name.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from xml.sax.saxutils import escape

from .contract import Problem
from .graph import Edge, Graph, Node
from .machine import Path
from .rules import Invariants

WIDTH, MARGIN, CARD, LINE, ROW = 960, 32, 420, 18, 26
FACTS = 12

STYLE = """
  .page { fill: #ffffff } .card { fill: #ffffff; stroke: #c2c2c2 } .rule { stroke: #e7e7e7 }
  text { font: 12px system-ui, -apple-system, "Segoe UI", sans-serif; fill: #191919 }
  .head { font-size: 15px; font-weight: 600 } .name { font-weight: 600 } .quiet { fill: #666666 }
  .code { font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace; font-size: 11.5px }
  .edge { fill: none; stroke: #666666; stroke-width: 1.5 } .tip { fill: #666666 }
  .edge.loop { stroke: #257de0; stroke-width: 2 } .tip.loop { fill: #257de0 }
  .tag { fill: #ffffff; stroke: #666666 } .tag.loop { stroke: #257de0; stroke-width: 1.5 }
  @media (prefers-color-scheme: dark) {
    .page { fill: #191919 } .card { fill: #191919; stroke: #474747 } .rule { stroke: #303030 }
    text { fill: #efefef } .quiet { fill: #9c9c9c }
    .edge { stroke: #9c9c9c } .tip { fill: #9c9c9c } .edge.loop { stroke: #338ced } .tip.loop { fill: #338ced }
    .tag { fill: #191919; stroke: #9c9c9c } .tag.loop { stroke: #338ced }
  }
"""


@dataclass(frozen=True)
class _Card:
    x: float
    y: float
    height: float
    lines: tuple[tuple[str, str], ...]

    @property
    def middle(self) -> float:
        return self.y + self.height / 2


def draw(graph: Graph, problem: Problem, invariants: Invariants) -> str:
    layers = _layers(graph)
    cards = _place(graph, problem, invariants, layers)
    bottom = max((c.y + c.height for c in cards.values()), default=80)
    body = [_line(graph, e, cards, layers) for e in graph.edges]
    body += [_card(cards[n]) for n in graph.nodes]
    body += [_tag(graph, e, cards, layers) for e in graph.edges]
    table, height = _table(graph, problem, bottom + 48)
    names = " and ".join(p.function.symbol for p in problem.parties)
    left, right = problem.parties
    title = f"How {left.function.symbol} ({left.label}, {left.function.isa}) lines up with {right.function.symbol} ({right.label}, {right.function.isa})"
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height:.0f}" width="{WIDTH}" height="{height:.0f}" role="img">',
        f"<title>Alignment of {escape(names)}</title><style>{STYLE}</style>",
        f'<rect class="page" width="{WIDTH}" height="{height:.0f}"/>',
        f'<text class="head" x="{MARGIN}" y="{MARGIN + 6}">{escape(title)}</text>',
        *body,
        table,
        "</svg>",
    ]
    return "\n".join(parts) + "\n"


# -------------------------------------------------------------------- layout


def _layers(graph: Graph) -> dict[Node, int]:
    """Give each node a row, below everything that leads to it for the first time."""
    order: list[Node] = []
    state: dict[Node, int] = {}
    backwards: set[Edge] = set()
    for root in graph.nodes:
        if root in state:
            continue
        stack = [(root, iter(graph.out(root)))]
        state[root] = 1
        while stack:
            node, edges = stack[-1]
            for edge in edges:
                if state.get(edge.target) == 1:
                    backwards.add(edge)
                elif edge.target not in state:
                    state[edge.target] = 1
                    stack.append((edge.target, iter(graph.out(edge.target))))
                    break
            else:
                state[node] = 2
                order.append(node)
                stack.pop()
    layers = dict.fromkeys(graph.nodes, 0)
    for node in reversed(order):
        for edge in graph.out(node):
            if edge not in backwards:
                layers[edge.target] = max(layers[edge.target], layers[node] + 1)
    return layers


def _place(graph: Graph, problem: Problem, invariants: Invariants, layers: dict[Node, int]) -> dict[Node, _Card]:
    cards: dict[Node, _Card] = {}
    y = MARGIN + 34.0
    for row in range(max(layers.values(), default=0) + 1):
        nodes = [n for n in graph.nodes if layers[n] == row]
        texts = {n: _lines(graph, problem, invariants, n) for n in nodes}
        height = max(28 + LINE * len(t) for t in texts.values())
        width = len(nodes) * CARD + (len(nodes) - 1) * 24
        x = max(120.0, (WIDTH - width) / 2)
        for n in nodes:
            cards[n] = _Card(x, y, 28 + LINE * len(texts[n]), texts[n])
            x += CARD + 24
        y += height + 84
    return cards


def _lines(graph: Graph, problem: Problem, invariants: Invariants, node: Node) -> tuple[tuple[str, str], ...]:
    name = graph.node_name(node)
    place = f"{problem.parties[0].label} at {node[0]}, {problem.parties[1].label} at {node[1]}"
    lines = [("name", f"{name}: {place}")]
    if name == "start":
        facts = [f.text for f in problem.at_entry]
    elif name == "end":
        facts = [f.text for f in problem.at_exit]
    else:
        facts = [f.text for f in invariants.get(node, ())]
    lines += [("code", _clip(text, 56)) for text in facts[:FACTS]]
    if len(facts) > FACTS:
        lines.append(("quiet", f"and {len(facts) - FACTS} more in invariants.json"))
    return tuple(lines)


def _clip(text: str, length: int) -> str:
    return text if len(text) <= length else text[: length - 1] + "…"


# ------------------------------------------------------------------- drawing


def _route(graph: Graph, edge: Edge, cards: dict[Node, _Card], layers: dict[Node, int]) -> tuple[str, tuple[float, float], str]:
    """The curve of an edge, where its name goes, and the arrow head."""
    source, target = cards[edge.source], cards[edge.target]
    if edge.source == edge.target:
        index = [e for e in graph.out(edge.source) if e.target == edge.source].index(edge)
        x, reach = source.x + CARD, 70 + 40 * index
        spread = min(24 + 10 * index, source.height / 2 - 6)
        top, end = source.middle - spread, source.middle + spread
        curve = f"M{x} {top} C{x + reach} {top - 14} {x + reach} {end + 14} {x + 7} {end}"
        return curve, (x + reach * 0.75, source.middle), f"M{x} {end} l9 -5 v10 z"
    if layers[edge.target] == layers[edge.source] + 1:
        together = [e for e in graph.edges if (e.source, e.target) == (edge.source, edge.target)]
        shift = (together.index(edge) - (len(together) - 1) / 2) * min(110, (CARD - 60) / len(together))
        x1, y1 = source.x + CARD / 2 + shift, source.y + source.height
        x2, y2 = target.x + CARD / 2 + shift, target.y
        curve = f"M{x1} {y1} C{x1} {y1 + 34} {x2} {y2 - 38} {x2} {y2 - 7}"
        return curve, ((x1 + x2) / 2, (y1 + y2) / 2), f"M{x2} {y2} l-5 -9 h10 z"
    side = [e for e in graph.edges if e.source != e.target and layers[e.target] != layers[e.source] + 1]
    index = side.index(edge)
    x1, x2 = source.x, target.x
    out = min(x1, x2) - 52 - 34 * index
    y1, y2 = source.middle + 7 * index, target.middle - 7 * index
    curve = f"M{x1} {y1} C{out} {y1} {out} {y1 + (y2 - y1) * 0.2:.1f} {out} {(y1 + y2) / 2} S{out} {y2} {x2 - 7} {y2}"
    return curve, (out, (y1 + y2) / 2), f"M{x2} {y2} l-9 -5 v10 z"


def _kind(edge: Edge) -> str:
    return " loop" if edge.source == edge.target else ""


def _line(graph: Graph, edge: Edge, cards: dict[Node, _Card], layers: dict[Node, int]) -> str:
    curve, _, tip = _route(graph, edge, cards, layers)
    return f'<path class="edge{_kind(edge)}" d="{curve}"/><path class="tip{_kind(edge)}" d="{tip}"/>'


def _tag(graph: Graph, edge: Edge, cards: dict[Node, _Card], layers: dict[Node, int]) -> str:
    _, (x, y), _ = _route(graph, edge, cards, layers)
    name = graph.edge_name(edge)
    wide = 14 + 7 * len(name)
    box = f'<rect class="tag{_kind(edge)}" x="{x - wide / 2:.1f}" y="{y - 10:.1f}" width="{wide}" height="20" rx="10"/>'
    return f'{box}<text class="name" x="{x:.1f}" y="{y + 4:.1f}" text-anchor="middle">{name}</text>'


def _card(card: _Card) -> str:
    parts = [f'<rect class="card" x="{card.x}" y="{card.y}" width="{CARD}" height="{card.height}" rx="6"/>']
    for number, (style, text) in enumerate(card.lines):
        parts.append(f'<text class="{style}" x="{card.x + 16}" y="{card.y + 24 + LINE * number}">{escape(text)}</text>')
    return "".join(parts)


def _table(graph: Graph, problem: Problem, y: float) -> tuple[str, float]:
    left, right = (f"{p.label}, {p.function.symbol}, takes" for p in problem.parties)
    columns = (MARGIN, MARGIN + 44, MARGIN + 150, MARGIN + 540)
    parts = [f'<text class="quiet" x="{x}" y="{y}">{escape(t)}</text>' for x, t in zip(columns, ("edge", "goes", left, right), strict=True)]
    for edge in graph.edges:
        parts.append(f'<path class="rule" d="M{MARGIN} {y + 8} H{WIDTH - MARGIN}"/>')
        y += ROW
        goes = f"{graph.node_name(edge.source)} to {graph.node_name(edge.target)}"
        cells = (graph.edge_name(edge), goes, _clip(_steps(edge.left), 52), _clip(_steps(edge.right), 48))
        for x, text, style in zip(columns, cells, ("name", "", "code", "code"), strict=True):
            parts.append(f'<text class="{style}" x="{x}" y="{y}">{escape(text)}</text>')
    return "\n".join(parts), y + MARGIN


def _steps(path: Path) -> str:
    """A path in words, with runs of repeated blocks folded."""
    if len(path) == 1:
        return "no step"
    folded = _fold(list(path[:-1]))
    return f"{' '.join(folded)} → {path[-1]}"


def _fold(items: Sequence[str]) -> list[str]:
    """Write ``a b a b a b`` as ``(a b)×3``."""
    result: list[str] = []
    i = 0
    while i < len(items):
        best = (1, 1)
        for size in range(1, (len(items) - i) // 2 + 1):
            unit = items[i : i + size]
            times = 1
            while items[i + times * size : i + (times + 1) * size] == unit:
                times += 1
            if times > 1 and times * size > best[0] * best[1]:
                best = (size, times)
        size, times = best
        text = " ".join(items[i : i + size])
        result.append(text if times == 1 else f"{f'({text})' if size > 1 else text}×{times}")
        i += size * times
    return result
