"""The proof rules: what has to be shown for a graph and its invariants.

Every rule yields :class:`Obligation` objects, each of which becomes one solver
query. Together with :func:`invexalign.graph.graph_checks` they make up the
whole argument:

* **entry**: the contract can be met, allows the inputs it says it allows, and leaves
  something to compare.
* **exits**: the exits of each block cover every case, so no successor is lost.
* **safety**: every access on every path stays inside its region. Each access is
  checked knowing only what was decided before it, and never using the fact that
  the other function also got this far.
* **fault**: no operand that has to be aligned is misaligned and no division lacks
  a result, on any path. This is checked in the same way. Under a historical contract,
  a fault may stop one function if one with the same signal stops the other, too.
* **coverage**: any pair of runs that no edge describes is impossible.
* **preservation**: after an edge, the invariant of its target holds.
* **frame**: an edge changes no public byte outside the writable buffer.
* **output**: when both have returned, the contract's exit conditions hold.
* **stack**: an access that is modelled in a function's private stack really
  lies in its frame.
* **code**: no store changes the code of its own function, or a constant that this function
  reads. The proof takes both from the file.
* **rank**: a number falls on every loop, so both functions stop.

Under a strict contract, all of these but the last prove that if one function
returns, the other returns with the same observable result. Under the historical
contract, **safety** and **frame** are a claim of their own, because they need
assumptions that the PLDI 2019 checker does not make. **stack** is only needed
there: strict safety says more. So is **code**, which takes for granted that the named memory
and the stacks lie apart from the image. Otherwise a caller could hand over the address of the
code. If both functions can fault there, a **trap** says
that neither does, which belongs to that other claim. **rank** is always a separate claim.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from itertools import chain, combinations, pairwise

from . import floats
from .contract import HISTORICAL, MEMORY, Fact, Party, Problem
from .graph import END, START, Edge, Graph, Node, compatible, components, is_prefix
from .machine import PUBLIC, STACK, Path, Runner
from .smtlib import Assertion, script
from .solver import SAT, UNSAT
from .terms import FALSE, TRUE, Term, and_, bv, eq, not_, or_, postorder, substitute, ule, ult
from .traces import left_out

Invariants = Mapping[Node, tuple[Fact, ...]]

#: The three things that a proof can claim. The second is only a claim of its
#: own under the historical contract. A strict one makes it part of the first.
EQUIVALENCE, SAFETY, TERMINATION = "equivalence", "safety", "termination"


def claim_of(kind: str, profile: str) -> str:
    """Which claim an obligation of some kind belongs to."""
    if kind == "rank":
        return TERMINATION
    return SAFETY if profile == HISTORICAL and kind in ("safety", "frame", "trap") else EQUIVALENCE


@dataclass(frozen=True)
class Obligation:
    """One query, what it establishes, and the answer it needs."""

    id: str
    kind: str
    purpose: str
    #: The contract and the invariant that the question takes for granted.
    known: tuple[Assertion, ...]
    #: The runs it asks about.
    run: tuple[Assertion, ...]
    #: What should be impossible after them. Without it, the runs themselves should be.
    goal: Assertion | None = None
    expect: str = UNSAT
    refs: Mapping[str, object] = field(default_factory=dict)
    #: The node whose state the terms are about, if there is one.
    node: Node | None = None

    @property
    def situation(self) -> tuple[Assertion, ...]:
        """The runs and what happens after them."""
        return (*self.run, self.goal) if self.goal else self.run

    @property
    def assertions(self) -> tuple[Assertion, ...]:
        return (*self.known, *self.situation)

    def text(self) -> str:
        comments = [self.id, self.purpose, f"expected: {self.expect}"]
        return script(self.assertions, comments=comments)


@dataclass(frozen=True)
class Rank:
    """A number for each node of a loop that shows it cannot run for ever.

    It drops along every edge in ``falls`` and does not rise along the edges in
    ``steady``. Together these must be all the edges of the loop, so the falling
    ones can only be taken finitely often. A nested loop needs one rank for the
    outer loop and another for what is left once those edges are gone.
    """

    terms: Mapping[Node, tuple[str, Term]]
    #: Each falling edge, with the amount it drops by if that is always the same.
    falls: Mapping[Edge, int | None]
    steady: tuple[Edge, ...] = ()


class Rules:
    """Generates the obligations for one graph and one set of invariants."""

    def __init__(self, problem: Problem, graph: Graph, invariants: Invariants):
        self.problem = problem
        self.graph = graph
        self.invariants = {**invariants, START: problem.at_entry}
        self.historical = problem.contract.profile == HISTORICAL
        always = [Assertion(f.term, f"always: {f.text}") for f in problem.everywhere]
        self._always = [*problem.domain(), *always]
        #: What the safety claim takes for granted.
        self._environment = [*problem.assumptions(), *always]
        self._away_from_code = [*problem.away_from_code(), *always]
        self._shared: dict[Node, bool] = {}

    # .............................................................. ingredients

    def known(self, node: Node, *, safety: bool = False) -> list[Assertion]:
        """All that is assumed at a node: the contract and the node's invariant."""
        return self._with_invariant(self._environment if safety else self._always, node)

    def known_about_code(self, node: Node) -> list[Assertion]:
        """The same for the question whether a function writes over its own code."""
        return self._with_invariant(self._away_from_code, node)

    def _with_invariant(self, always: Sequence[Assertion], node: Node) -> list[Assertion]:
        where = "at entry" if node == START else f"invariant of {self.graph.node_name(node)}"
        return [*always, *(Assertion(f.term, f"{where}: {f.text}") for f in self.invariants[node])]

    def follows(self, runner: Runner, path: Path) -> list[Assertion]:
        """The branch conditions for one side to follow a path."""
        guards, _ = runner.after(path)
        notes = (f"{runner.label} goes from {a} to {b}" for a, b in pairwise(path))
        return [Assertion(g, note) for g, note in zip(guards, notes, strict=True) if g is not TRUE]

    def after(self, edge: Edge) -> dict[str, Term]:
        """What every state variable becomes when both sides follow an edge."""
        left, right = self.problem.runners
        return {
            **left.environment(left.after(edge.left)[1]),
            **right.environment(right.after(edge.right)[1]),
        }

    def along(self, edge: Edge) -> list[Assertion]:
        """The branch conditions for both sides to follow an edge."""
        return self._both(edge.source, edge.left, edge.right)

    def _both(self, node: Node, left: Path, right: Path) -> list[Assertion]:
        """What it takes for both sides to follow a path. If a fault may stop them, it has not done so."""
        paths = tuple(zip(self.problem.runners, (left, right), strict=True))
        found = [a for runner, path in paths for a in self.follows(runner, path)]
        if self._share_faults(node):
            for runner, path in paths:
                hazards = (h for n in range(1, len(path)) for h in runner.visit(path[:n]).hazards)
                found += [Assertion(not_(h.condition), f"{runner.label} does not fault at {h.at}") for h in hazards]
        return found

    def _prefixes(self, node: Node, side: int) -> list[Path]:
        """Every part of a path that leaves a node, on one side, up to a block that runs."""
        paths = {(e.left, e.right)[side] for e in self.graph.out(node)}
        return sorted({p[:n] for p in paths for n in range(1, len(p))}, key=lambda p: (len(p), p))

    def _stops(self, node: Node, side: int, signal: int) -> Term:
        """When a fault with this signal is the first one that a side has on its way from a node to the next."""
        runner, found = self.problem.runners[side], []
        for prefix in self._prefixes(node, side):
            before = [h for n in range(1, len(prefix)) for h in runner.visit(prefix[:n]).hazards]
            for hazard in runner.visit(prefix).hazards:
                if hazard.signal == signal:
                    others = (not_(h.condition) for h in before if h.signal != signal)
                    found.append(and_(*runner.after(prefix)[0], *others, hazard.condition))
                before.append(hazard)
        return or_(*found)

    def _share_faults(self, node: Node) -> bool:
        """Whether both sides may be stopped alike on the way from a node. A strict contract does not allow it."""
        if not self.historical:
            return False
        if node not in self._shared:
            left, right = ({h.signal for p in self._prefixes(node, side) for h in runner.visit(p).hazards} for side, runner in enumerate(self.problem.runners))
            self._shared[node] = bool(left & right)
        return self._shared[node]

    def goals(self, edge: Edge) -> tuple[Fact, ...]:
        """What must hold after an edge."""
        return self.problem.at_exit if edge.target == END else self.invariants[edge.target]

    # .................................................................... rules

    def all(self, ranks: Sequence[Rank] = ()) -> Iterator[Obligation]:
        yield from map(with_laws, self._all(ranks))

    def first(self) -> Iterator[Obligation]:
        """What can be asked before there is a graph."""
        yield from map(with_laws, (*self.entry(), *self.exits()))

    def _all(self, ranks: Sequence[Rank]) -> Iterator[Obligation]:
        yield from self.entry()
        yield from self.exits()
        for node in self.graph.nodes:
            if node != END:
                yield from self.safety(node)
                yield from self.coverage(node)
        for edge in self.graph.edges:
            yield from self.preservation(edge)
            yield from self.frame(edge)
        yield from self.termination(ranks)

    def entry(self) -> Iterator[Obligation]:
        known = tuple(self.known(START, safety=True))
        yield Obligation("entry-contract", "entry", "some input satisfies the contract", known, (), expect=SAT, node=START)
        if (compared := self.problem.contract.compared) is not TRUE:
            other = ", or two ends that break a condition" if self.problem.contract.ensure else ""
            wanted = Assertion(compared, f"the contract must allow this: a byte that a function may write and the caller sees{other}")
            yield Obligation("entry-output", "entry", "some input leaves something to compare", known, (), wanted, SAT, node=START)
        for index, (text, term) in enumerate(self.problem.contract.must_admit):
            wanted = Assertion(substitute(term, {MEMORY: self.problem.heaps[0]}), f"the contract must allow this: {text}")
            yield Obligation(f"entry-admits-{index}", "entry", f"the contract allows inputs with {text}", known, (), wanted, SAT, node=START)

    def exits(self) -> Iterator[Obligation]:
        for party in self.problem.parties:
            for location, block in party.function.blocks.items():
                if len(block.exits) == 1 and block.exits[0].guard is TRUE:
                    continue
                none = Assertion(not_(or_(*(leave.guard for leave in block.exits))), "goal: no exit is enabled")
                yield Obligation(
                    f"exits-{party.label}{_file(location)}",
                    "exits",
                    f"{party.label}'s block {location} always takes an exit that is known",
                    (),
                    (),
                    none,
                    refs={"side": party.label, "location": location},
                )

    def safety(self, node: Node) -> Iterator[Obligation]:
        for index, (party, runner) in enumerate(zip(self.problem.parties, self.problem.runners, strict=True)):
            for number, prefix in enumerate(self._prefixes(node, index)):
                yield from self._safe(node, party, runner, prefix, number)

    def _safe(self, node: Node, party: Party, runner: Runner, prefix: Path, number: int) -> Iterator[Obligation]:
        visit = runner.visit(prefix)
        if not visit.accesses and not visit.hazards:
            return
        name, run = self.graph.node_name(node), tuple(self.follows(runner, prefix))
        about = {"node": name, "side": party.label, "path": list(prefix), "block": prefix[-1]}
        side = self.problem.runners.index(runner)
        for position, hazard in enumerate(visit.hazards):
            text = f"{party.label} does not fault at {hazard.at}, where {hazard.fault}, on the way from {name}"
            also = FALSE if not self._share_faults(node) else self._stops(node, 1 - side, hazard.signal)
            alone = Obligation(
                f"fault-{name}-{party.label}{number}-{position}",
                "fault",
                text,
                tuple(self.known(node)),
                run,
                Assertion(hazard.condition, f"goal: {party.label} faults at {hazard.at}"),
                refs={**about, "instruction": hazard.at, "event": hazard.event},
                node=node,
            )
            if also is FALSE:
                yield alone
                continue
            other = self.problem.parties[1 - side].label
            earlier = [h for n in range(1, len(prefix)) for h in runner.visit(prefix[:n]).hazards] + list(visit.hazards[:position])
            goal = and_(hazard.condition, *(not_(h.condition) for h in earlier), not_(also))
            yield replace(alone, purpose=f"{text}, unless {other} does, too", goal=Assertion(goal, f"goal: only {party.label} faults, at {hazard.at}"))
            trap = {"id": f"trap-{name}-{party.label}{number}-{position}", "kind": "trap", "known": tuple(self.known(node, safety=True))}
            yield replace(alone, purpose=f"{text}, whatever {other} does", **trap)
        if self.historical:
            yield from self._framed(node, party, runner, prefix, number)
            yield from self._intact(node, party, runner, prefix, number)
        known = tuple(self.known(node, safety=True))
        for position, access in enumerate(visit.accesses):
            text = f"{party.label}'s {access.size}-byte {access.kind} at {access.at} stays in the {access.region} region"
            goal = and_(access.condition, not_(self.problem.permits(party, access)))
            yield Obligation(
                f"safety-{name}-{party.label}{number}-{position}",
                "safety",
                f"{text} on the way from {name}",
                known,
                run,
                Assertion(goal, f"goal: not so: {text}"),
                refs={**about, "instruction": access.at, "event": access.event},
                node=node,
            )

    def _framed(self, node: Node, party: Party, runner: Runner, prefix: Path, number: int) -> Iterator[Obligation]:
        name = self.graph.node_name(node)
        for position, access in enumerate(runner.visit(prefix).accesses):
            if access.region != STACK:
                continue
            text = f"{party.label}'s {access.size}-byte {access.kind} at {access.at} lies in its own stack frame"
            goal = and_(access.condition, not_(self.problem.in_frame(party, access)))
            yield Obligation(
                f"stack-{name}-{party.label}{number}-{position}",
                "stack",
                f"{text} on the way from {name}",
                tuple(self.known(node)),
                tuple(self.follows(runner, prefix)),
                Assertion(goal, f"goal: not so: {text}"),
                refs={"node": name, "side": party.label, "path": list(prefix), "block": prefix[-1], "instruction": access.at, "event": access.event},
                node=node,
            )

    def _intact(self, node: Node, party: Party, runner: Runner, prefix: Path, number: int) -> Iterator[Obligation]:
        """That the stores of a block leave the function's own code and constants as they are."""
        name = self.graph.node_name(node)
        for position, access in enumerate(runner.visit(prefix).accesses):
            if access.kind != "store" or access.region != PUBLIC:
                continue
            text = f"{party.label}'s {access.size}-byte store at {access.at} leaves its own code and constants as they are"
            goal = and_(access.condition, self.problem.overwrites(party, access))
            yield Obligation(
                f"code-{name}-{party.label}{number}-{position}",
                "code",
                f"{text} on the way from {name}",
                tuple(self.known_about_code(node)),
                tuple(self.follows(runner, prefix)),
                Assertion(goal, f"goal: not so: {text}"),
                refs={"node": name, "side": party.label, "path": list(prefix), "block": prefix[-1], "instruction": access.at, "event": access.event},
                node=node,
            )

    def coverage(self, node: Node) -> Iterator[Obligation]:
        name = self.graph.node_name(node)
        for number, (u, v) in enumerate(uncovered(self.problem, self.graph, node)):
            yield Obligation(
                f"coverage-{name}-{number}",
                "coverage",
                f"no state at {name} makes L take {_arrow(u)} while R takes {_arrow(v)}",
                tuple(self.known(node)),
                tuple(self._both(node, u, v)),
                refs={"node": name, "left": list(u), "right": list(v)},
                node=node,
            )

    def preservation(self, edge: Edge) -> Iterator[Obligation]:
        for number, fact in enumerate(self.goals(edge)):
            yield self.preserves(edge, fact, number)

    def preserves(self, edge: Edge, fact: Fact, number: int = 0) -> Obligation:
        """That one fact holds after an edge."""
        name, target = self.graph.edge_name(edge), self.graph.node_name(edge.target)
        kind = "output" if edge.target == END else "preservation"
        return Obligation(
            f"{kind}-{name}-{number}",
            kind,
            f"after {name}, at {target}: {fact.text}",
            tuple(self.known(edge.source)),
            tuple(self.along(edge)),
            Assertion(substitute(fact.violation, self.after(edge)), f"goal: afterwards it is not true that {fact.text}"),
            refs={"edge": name, "node": target, "fact": fact.text, "about": fact.kind},
            node=edge.source,
        )

    def frame(self, edge: Edge) -> Iterator[Obligation]:
        name = self.graph.edge_name(edge)
        for index, (party, runner) in enumerate(zip(self.problem.parties, self.problem.runners, strict=True)):
            path = (edge.left, edge.right)[index]
            before, after = runner.symbol(PUBLIC, "Heap"), runner.after(path)[1].memory[PUBLIC]
            if after is before:
                continue
            where = "the regions" if any(r.name != "buffer" for r in self.problem.contract.regions) else "the buffer"
            goal = Assertion(self.problem.outside_changed(before, after), f"goal: a byte outside {where} changed")
            yield Obligation(
                f"frame-{name}-{party.label}",
                "frame",
                f"along {name}, {party.label} changes no public byte outside {where}",
                tuple(self.known(edge.source, safety=True)),
                tuple(self.follows(runner, path)),
                goal,
                refs={"edge": name, "side": party.label},
                node=edge.source,
            )

    def termination(self, ranks: Sequence[Rank]) -> Iterator[Obligation]:
        for number, rank in enumerate(ranks):
            for edge in self.graph.edges:
                if edge in rank.falls or edge in rank.steady:
                    yield from self._falls(edge, rank, number)

    def _falls(self, edge: Edge, rank: Rank, number: int) -> Iterator[Obligation]:
        name = self.graph.edge_name(edge)
        (text, before), (_, target) = rank.terms[edge.source], rank.terms[edge.target]
        after = substitute(target, self.after(edge))
        amount = rank.falls.get(edge)
        questions = []
        if edge not in rank.falls:
            questions.append(("steady", f"along {name}, {text} does not rise", ult(before, after), "goal: the rank rises"))
        else:
            if amount is not None:
                least = bv(amount, before.sort)  # type: ignore[arg-type]
                questions.append(("floor", f"before {name}, {text} is at least {amount}", ult(before, least), f"goal: the rank is below {amount}"))
            questions.append(("falls", f"along {name}, {text} falls", ule(before, after), "goal: the rank does not fall"))
        for ending, purpose, goal, note in questions:
            yield Obligation(
                f"rank{number}-{name}-{ending}",
                "rank",
                purpose,
                tuple(self.known(edge.source)),
                tuple(self.along(edge)),
                Assertion(goal, note),
                refs={"edge": name, "rank": text},
                node=edge.source,
            )


#: Operations that a solver takes apart into single bits.
_DIVISIONS = ("bvudiv", "bvurem", "bvsdiv", "bvsrem")
#: How many divisions of one kind in a question get a law for each two of them.
_FEW = 12


def with_laws(obligation: Obligation) -> Obligation:
    """Add what is true of the operations that a question mentions."""
    laws = laws_for(a.term for a in obligation.assertions)
    return replace(obligation, known=(*obligation.known, *laws)) if laws else obligation


def laws_for(terms: Iterable[Term]) -> tuple[Assertion, ...]:
    """What is true of the operations that some terms mention."""
    terms = list(terms)
    return tuple(Assertion(term, f"law: {text}") for text, term in chain(floats.laws(terms), _equal_divisions(terms)))


def _equal_divisions(terms: Iterable[Term]) -> Iterator[tuple[str, Term]]:
    """That equal operands give equal results. A solver could find out by itself, but only bit by bit, which can take minutes."""
    found: dict[tuple, list[Term]] = {}
    for term in postorder(*terms):
        if term.op in _DIVISIONS:
            found.setdefault((term.op, term.sort), []).append(term)
    for (operation, _), here in found.items():
        for one, other in combinations(here[:_FEW], 2):
            differ = (not_(eq(a, b)) for a, b in zip(one.args, other.args, strict=True))
            if (law := or_(*differ, eq(one, other))) is not TRUE:
                yield f"{operation} of equal operands gives equal results", law


def loops_without_rank(graph: Graph, ranks: Sequence[Rank], components: Callable[[Sequence[Edge]], list[list[Edge]]] = components) -> list[list[Edge]]:
    """The loops that the given ranks do not bound. Termination needs none left."""
    remaining = list(graph.edges)
    for rank in ranks:
        answered = {*rank.falls, *rank.steady}
        for loop in components(remaining):
            if answered.issuperset(loop):
                remaining = [e for e in remaining if e not in loop or e not in rank.falls]
    return components(remaining)


def uncovered(problem: Problem, graph: Graph, node: Node) -> list[tuple[Path, Path]]:
    """Pairs of runs from a node that follow no edge, cut as short as possible.

    Any two runs from ``node`` either follow some edge or begin with one of the
    returned pairs, unless the contract says nothing about them. Both runs are extended
    only as far as an edge asks for, by every successor in the control-flow graph.
    """
    edges = graph.out(node)
    left, right = (party.function for party in problem.parties)
    found = []
    queue: list[tuple[Path, Path]] = [((node[0],), (node[1],))]
    for u, v in queue:
        if left_out(problem, left, u) or left_out(problem, right, v):
            continue
        if any(is_prefix(e.left, u) and is_prefix(e.right, v) for e in edges):
            continue
        ahead = next((e for e in edges if compatible(e.left, u) and compatible(e.right, v)), None)
        if ahead is None:
            found.append((u, v))
        elif len(ahead.left) > len(u):
            queue += [((*u, s), v) for s in left.successors(u[-1])]
        else:
            queue += [(u, (*v, s)) for s in right.successors(v[-1])]
    return found


def _arrow(path: Path) -> str:
    return " -> ".join(path) if len(path) > 1 else "no step"


def _file(location: str) -> str:
    return location.replace("+", "-")
