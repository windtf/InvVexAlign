"""What a complete proof looks like in a log of the authors' checker.

"Equivalent: yes" is only the last line. Before it, their tool prints every question that it asked its solver, with
the answer, and in the end the alignment that all of this was about. So a log can be held against itself: each edge
of that alignment needs an answer for each fact at its far end. It can also be held against the comparison: the edges
have to lead through the two programs, and the facts at the entry and at the exit are the theorem, as the tool had
read it from its command line.

Their tool goes on without an answer in two cases (`src/validator/ddec.cc`). In its first round it takes no notice of
an error of the solver, and it asks nothing again that nothing else has changed. And when a fact fails, the facts that
followed from it take its place, but only the edges that leave the node are asked again, never those that lead to it.
Such steps are what their tool calls a proof, so they do not spoil a log. They are counted, because nobody has shown them.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

#: A way from one node to another: the blocks that each program goes through.
Edge = tuple[str, str, tuple[str, ...], tuple[str, ...]]

DONE = " ===== PROOF COMPLETE ===== "
#: The node for paths that only one of the two programs takes. Its only fact is that nobody gets there.
FAIL, NEVER = "FAIL", "false"
SAME_MEMORY = "(t/r agree on memory)"
NO_SIGNALS = "no signals"


class Incomplete(ValueError):
    """The log says "Equivalent: yes", but does not show why."""


@dataclass
class Proof:
    """The alignment that a log ends with, and every question that was answered with yes."""

    facts: dict[str, list[str]] = field(default_factory=dict)
    edges: list[Edge] = field(default_factory=list)
    #: The last answer to each question: "yes", "no" or "error".
    answers: dict[tuple[Edge, str], str] = field(default_factory=dict)
    #: Facts that took the place of a failed one, with their node.
    instead: set[tuple[str, str]] = field(default_factory=set)
    entry: str = ""

    def loops(self) -> list[str]:
        """The nodes from which one gets back to them."""
        return [node for node in self.facts if node in self._after(node)]

    def _after(self, node: str) -> set[str]:
        found: set[str] = set()
        waiting = [node]
        while waiting:
            here = waiting.pop()
            for source, target, _, _ in self.ways:
                if source == here and target not in found:
                    found.add(target)
                    waiting.append(target)
        return found

    @property
    def ways(self) -> list[Edge]:
        """The edges that something can go along. What starts at a node that nobody reaches needs no answer."""
        return [edge for edge in self.edges if self.facts[edge[0]] != [NEVER]]

    def exits(self) -> list[str]:
        sources = {edge[0] for edge in self.edges}
        return [node for node, facts in self.facts.items() if node not in sources and facts != [NEVER]]

    def questions(self) -> list[tuple[Edge, str]]:
        """What has to be true of the alignment: each edge leads to the facts at its far end."""
        return [(edge, fact) for edge in self.ways for fact in self.facts[edge[1]]]

    def open(self) -> dict[str, list[tuple[Edge, str]]]:
        """The questions without a yes, by the reason why their tool goes on all the same."""
        found: dict[str, list[tuple[Edge, str]]] = {"error": [], "taken over": [], "": []}
        for edge, fact in self.questions():
            answer = self.answers.get((edge, fact))
            if answer != "yes":
                why = "error" if answer == "error" else "taken over" if (edge[1], fact) in self.instead else ""
                found[why].append((edge, fact))
        return found


_REMOVED = re.compile(r"\[verify_(?:paa|dual)\] removing conjunct(?: \d+: (.*)|s from state (.*))")
_INSTEAD = re.compile(r"\[verify_(?:paa|dual)\]     replacing with (.*)")
#: The archived runs are from an earlier revision, which had another name for the alignment.
_CALLBACK = re.compile(r"\[verify_(?:paa|dual)\] received callback edge=(.*?) -> (.*?) ;(.*?);(.*)")
_CONJUNCT = re.compile(r"\s+conjunct \d+: (.*)")
_ANSWER = re.compile(r"\s+verified= (\d) error=(\d) ceg=(\d)\s*")
_WAY = re.compile(r"    to (\(\d+, \d+\)|FAIL) via target:(.*?)rewrite:(.*)")


def read(log: Iterable[str]) -> Proof:
    """The last alignment of a log, and the questions about it. Memory is the only fact that can take more than one line."""
    proof, node, edge, fact, shown = Proof(), "", None, None, False
    here, gone, less = "", "", False
    for row in log:
        row = row.rstrip("\n")
        if row.startswith("[test_alignment_predicate]"):  # another attempt: what came before is about another alignment
            proof, node, shown = Proof(), "", False
        elif match := _CALLBACK.match(row):
            edge, fact = (match[1], match[2], tuple(match[3].split()), tuple(match[4].split())), None
        elif edge and (match := _CONJUNCT.match(row)):
            fact = match[1].rstrip()
        elif edge and fact is not None and (match := _ANSWER.fullmatch(row)):
            proof.answers[edge, fact] = {("1", "0", "0"): "yes", ("0", "1", "0"): "error"}.get(match.groups(), "no")
            edge = fact = None
        elif match := _REMOVED.match(row):
            if match[2]:
                here, gone, less = match[2].strip(), "", False
                continue
            gone = match[1].rstrip()
            if not less:  # less is known at this node from now on, so what followed from it has to be asked again
                proof.answers = {asked: answer for asked, answer in proof.answers.items() if asked[0][0] != here}
                less = True
        elif gone and (match := _INSTEAD.match(row)):
            proof.instead.add((here, match[1].rstrip()))
        elif row == DONE:
            proof.facts, proof.edges, node, shown = {}, [], "", True
        elif not shown:
            continue
        elif row.startswith("STATE "):
            node = row.removeprefix("STATE ").strip()
            proof.facts[node] = []  # the exit is printed twice
            proof.entry = proof.entry or node
        elif match := _WAY.fullmatch(row):
            way = (node, match[1], tuple(match[2].split()), tuple(match[3].split()))
            if way not in proof.edges:
                proof.edges.append(way)
        elif row.startswith("    ") and node:
            proof.facts[node].append(row.strip().removesuffix("^").rstrip())
        else:
            node = ""
    if not shown:
        raise Incomplete("it shows no finished proof")
    return proof


def check(proof: Proof) -> None:
    """Make sure that nothing is missing from a proof."""
    if not proof.edges:
        raise Incomplete("its proof has no edges")
    if lost := sorted({node for edge in proof.edges for node in edge[:2]} - proof.facts.keys()):
        raise Incomplete(f"its proof does not say what holds at {lost[0]}")
    if bare := [node for node, facts in proof.facts.items() if not facts]:
        raise Incomplete(f"its proof has no facts at {bare[0]}")
    if proof.facts[proof.entry] == [NEVER] or proof.facts.get(FAIL, [NEVER]) != [NEVER]:
        raise Incomplete("its proof has the wrong facts at the entry, or where a path of only one program ends")
    if len(proof.exits()) != 1:
        raise Incomplete(f"its proof has {len(proof.exits())} exits")
    if lost := sorted(node for node, facts in proof.facts.items() if facts != [NEVER] and node not in proof._after(proof.entry) | {proof.entry}):
        raise Incomplete(f"no way leads to {lost[0]} in its proof")
    if open_ := proof.open()[""]:
        (source, target, _, _), fact = open_[0]
        raise Incomplete(f"nothing shows that {source} leads to {target} with {fact!r}, and {len(open_) - 1} more steps are open")


# ------------------------------------------------------ against the comparison


def flow(listing: Sequence[str]) -> list[set[int]]:
    """Where control can go from each block of a listing, with the numbers that their tool gives to the blocks.

    Block 0 is empty and the last one is the exit. A label begins a block, and a jump or a return ends one.
    """
    labels = [at for at, row in enumerate(listing) if row.endswith(":")]
    leaves = [at + 1 for at, row in enumerate(listing) if re.match(r"j\w+ |retq?\b", row)]
    starts = sorted({0, len(listing), *labels, *leaves})
    block = {listing[at].removesuffix(":"): starts.index(at) + 1 for at in labels}
    after: list[set[int]] = [{1}]
    for number, end in enumerate(starts[1:], start=1):
        name, _, target = listing[end - 1].partition(" ")
        if name.startswith("ret"):
            after.append({len(starts)})
        elif name.startswith("jmp"):
            after.append({block.get(target.strip(), len(starts))})
        elif name.startswith("j"):
            after.append({number + 1, block.get(target.strip(), len(starts))})
        else:
            after.append({number + 1})
    return [*after, set()]


def has_loop(blocks: Sequence[set[int]]) -> bool:
    """Whether control can come back to a block. Then a jump goes back, because blocks are in the order of the code."""
    return any(target <= source for source, targets in enumerate(blocks) for target in targets)


def through(proof: Proof, left: Sequence[str], right: Sequence[str]) -> None:
    """Make sure that every edge of a proof leads through the two programs, from the block of one node to the block of the next."""
    for side, listing in enumerate((left, right)):
        blocks = flow(listing)
        for source, target, *ways in proof.edges:
            start, end = (int(re.findall(r"\d+", node)[side]) if node != FAIL else None for node in (source, target))
            way = [int(block) for block in ways[side]]
            # A way lists the blocks that run. The block of the far node comes next, and is not among them.
            whole = [*way, end] if end is not None else way
            if whole[:1] != [start] or any(there not in blocks[here] for here, there in itertools.pairwise(whole)):
                raise Incomplete(f"no way through the {('left', 'right')[side]} program leads from {source} to {target} along {' '.join(ways[side])}")
    if all(has_loop(flow(listing)) for listing in (left, right)) and not proof.loops():
        raise Incomplete("both programs have a loop, and its proof has none")


_AGREE = re.compile(r"\(t/r agree on \{(.*)\}\)")
#: The rounding mode, which their tool adds to every list of inputs.
ROUNDING = "%mxcsr::rc[0]"


def about(proof: Proof, settings: Mapping[str, object]) -> None:
    """Make sure that a proof starts from what a command allows, and ends with what it asks for."""
    [end] = proof.exits()
    wanted = settings.get("--assume")
    for node, option, added in ((proof.entry, "--def_in", {ROUNDING}), (end, "--live_out", set())):
        facts = list(proof.facts[node])
        registers = [set(match[1].split()) for fact in facts if (match := _AGREE.fullmatch(fact))]
        if registers != [set(settings[option]) | added]:  # type: ignore[call-overload]
            raise Incomplete(f"at {node} its proof has other registers than {option}")
        rest = [fact for fact in facts if not _AGREE.fullmatch(fact)]
        if node == proof.entry and wanted:
            if _bare(str(wanted)) not in map(_bare, rest):
                raise Incomplete(f"its proof does not start from the assumption {wanted}")
            rest = [fact for fact in rest if _bare(fact) != _bare(str(wanted))]
        if sorted(rest) != sorted((SAME_MEMORY, NO_SIGNALS)):
            raise Incomplete(f"at {node} its proof has other facts than the command asks for: {'; '.join(rest)}")


def _bare(formula: str) -> str:
    """A formula without the parentheses that their tool prints around each part, whether the command had them or not."""
    return re.sub(r"[\s()]", "", formula)


def counts(proof: Proof) -> dict[str, int]:
    """The size of a proof, and how many of its steps their tool never had a yes for."""
    open_ = proof.open()
    steps = len(proof.questions())
    return {
        "nodes": len(proof.facts),
        "edges": len(proof.edges),
        "nodes on a loop": len(proof.loops()),
        "steps": steps,
        "shown": steps - sum(map(len, open_.values())),
        "solver error, ignored": len(open_["error"]),
        "taken over from a failed fact": len(open_["taken over"]),
    }
