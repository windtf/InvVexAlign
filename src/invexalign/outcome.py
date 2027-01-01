"""How a run of the verifier is set up, and what it comes to.

The search and the lifter are not needed to read a result. So these records have a
module of their own, which the checker can load without either.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, fields, replace
from typing import TYPE_CHECKING

from .aliasing import Layout
from .confirm import Replay
from .contract import Problem
from .graph import NO_BEGINNING, START, STRUCTURE, Graph
from .rules import EQUIVALENCE, SAFETY, TERMINATION, Obligation, Rank, claim_of, loops_without_rank
from .solver import SAT, UNSAT, Answer, Budget, Solver
from .terms import Term
from .traces import Contrast, Mismatch, Pair, TestPlan

if TYPE_CHECKING:
    from .refine import Refined
    from .search import Candidate

EQUIVALENT, DIFFERENT, UNDECIDED = "EQUIVALENT", "DIFFERENT", "UNKNOWN"


#: What the limits of the search can keep out, each with its number.
PREDICATES, CHOICES, GRAPHS = "predicates", "predicates for single loops", "graph or more"
EDGES, PATHS, ANSWERS = "graphs with too many edges", "graphs with too long paths", "graphs with unanswered questions"
ROUNDS = "more round of learning"

#: Every limit of the search is this many times as large in one step as in the step before.
GROWTH = 5


@dataclass(frozen=True)
class Limits:
    """Bounds on one step of the search. They can lose a candidate, never a behaviour."""

    #: Different graphs to attempt a proof for, and predicates to turn into graphs, with and without a claim about memory.
    candidates: int = 8
    predicates: int = 200
    #: How many of the best predicates each loop can choose from, if every loop gets one of its own.
    choices: int = 6
    #: The size of a graph, and the number of blocks on a path of one edge.
    edges: int = 60
    path: int = 400
    #: How often the search starts again after an input that the solver found has shown it something new.
    rounds: int = 4

    def grown(self, times: int) -> Limits:
        return Limits(**{limit.name: getattr(self, limit.name) * times for limit in fields(self)})


@dataclass(frozen=True)
class Given:
    """A condition on a state of each function, from somebody who knows which moments of the two belong together."""

    text: str
    term: Term
    #: Whether public memory has to be equal, too.
    heap: bool = False


@dataclass(frozen=True)
class Settings:
    solver: Solver
    #: Runs every final query again. It can only ever block a verdict.
    second: Solver | None = None
    budget: Budget = field(default_factory=Budget)
    #: For questions asked while searching, where giving up is cheap.
    quick: Budget = field(default_factory=lambda: Budget(timeout_ms=20_000))
    jobs: int = 4
    plan: TestPlan = field(default_factory=TestPlan)
    limits: Limits = field(default_factory=Limits)
    #: The only alignment predicate to try, if there is one. A proof that needs it has had help.
    given: Given | None = None
    #: Use inputs found by the solver as new training runs.
    learn_from_failures: bool = True
    #: The search begins with these limits. If they kept something from being tried, it goes on with larger ones, so many times in all.
    steps: int = 2
    #: No proof attempt begins after so many seconds, if there is a limit.
    seconds: float | None = None

    def step(self, number: int) -> Settings:
        """The settings for one step of the search, counted from 0."""
        times = GROWTH**number
        return replace(self, limits=self.limits.grown(times), quick=self.quick.grown(times), budget=self.budget.grown(times))


@dataclass
class Step:
    """One step of the search: the limits it had, and what became of the graphs that it looked at."""

    settings: Settings
    #: How often it started from new runs.
    rounds: int = 0
    proposed: int = 0
    rejected: int = 0
    tried: int = 0
    #: Graphs that an earlier step has tried, and for which more time would change nothing.
    known: int = 0
    #: What the limits have kept from being tried in the last round, and how many of each.
    left_out: Counter[str] = field(default_factory=Counter)
    seconds: float = 0.0
    ended: str = ""


@dataclass
class Checked:
    """An obligation and the answers it got."""

    obligation: Obligation
    text: str
    answer: Answer
    second: Answer | None = None
    #: Where the addresses lie, if the question is written for that.
    layout: Layout | None = None

    @property
    def conflict(self) -> bool:
        """The two solvers contradict each other."""
        return self.second is not None and {self.answer.status, self.second.status} == {SAT, UNSAT}

    @property
    def holds(self) -> bool:
        return self.answer.status == self.obligation.expect and not self.conflict

    def __str__(self) -> str:
        name, answer = self.obligation.id, self.answer
        if self.conflict:
            assert self.second is not None
            return f"{name} has two answers, {answer.status} and {self.second.status}"
        return f"{name} needs {self.obligation.expect} and got {answer.status}{f' ({answer.detail})' if answer.detail else ''}"


@dataclass
class Proof:
    """A graph and how its obligations were answered. What it shows follows from this and from nothing else."""

    graph: Graph
    ranks: list[Rank]
    #: Each check of the graph itself, and the problems it found.
    checks: dict[str, list[str]]
    checked: list[Checked]
    profile: str
    #: Obligations of this graph that nobody has asked about. Whoever puts a proof together from saved parts has to fill this in.
    unasked: list[str] = field(default_factory=list, kw_only=True)

    @property
    def structure(self) -> list[str]:
        """What is wrong with the graph itself. All claims rest on it.

        Without an edge from the start there is no question about any run. So this looks at the graph and does not
        wait for somebody to check it. And a check that nobody has made is no better than one that failed.
        """
        if not self.graph.edges:
            return [f"there is no alignment: {NO_BEGINNING}"]
        found = [] if self.graph.out(START) else [NO_BEGINNING]
        found += [problem for problems in self.checks.values() for problem in problems]
        found += [f"nobody has checked that {check}" for check in STRUCTURE if check not in self.checks]
        return list(dict.fromkeys(found))

    def open(self, claim: str) -> list[Checked]:
        """The obligations of a claim that are refuted or have no answer."""
        return [c for c in self.checked if not c.holds and claim_of(c.obligation.kind, self.profile) == claim]

    def lacks(self, claim: str) -> list[str]:
        """What is missing for a claim, or nothing if it is shown. The other two rest on the one about equivalence."""
        found = [*self.structure, *(f"nobody has asked {name}" for name in self.unasked), *map(str, self.open(EQUIVALENCE))]
        if claim != EQUIVALENCE:
            found += map(str, self.open(claim))
        if claim == TERMINATION:
            # A fault that both functions may have keeps them from returning.
            found += [str(c) for c in self.open(SAFETY) if c.obligation.kind == "trap"]
            loops = loops_without_rank(self.graph, self.ranks)
            found += [f"no number falls along {', '.join(self.graph.edge_name(edge) for edge in loop)}" for loop in loops]
        return found

    @property
    def failures(self) -> list[Checked]:
        """What the equivalence claim still lacks."""
        return self.open(EQUIVALENCE)

    @property
    def proved(self) -> bool:
        return not self.lacks(EQUIVALENCE)

    @property
    def safe(self) -> bool:
        """Both functions stay inside the memory they are given, and nothing faults."""
        return not self.lacks(SAFETY)

    @property
    def terminates(self) -> bool:
        return not self.lacks(TERMINATION)


@dataclass
class Attempt(Proof):
    """One graph, what was learned about it, and how its proof went."""

    candidate: Candidate
    refined: Refined
    #: What each question of the proof was allowed to use.
    budget: Budget = field(default_factory=Budget)

    @property
    def hurried(self) -> bool:
        """Whether the solver gave up on some question. With more time, the attempt might go another way."""
        return any(c.answer.status not in (SAT, UNSAT) for c in self.checked) or any(d.unanswered for d in self.refined.dropped)


@dataclass
class Counterexample:
    """An input on which the lifted functions end differently, and what other engines make of it."""

    pair: Pair
    mismatch: Mismatch | Contrast
    replays: list[Replay]
    #: Why it is not confirmed, if it is not.
    doubt: str = ""


@dataclass
class Outcome:
    verdict: str
    reason: str
    kind: str
    problem: Problem
    settings: Settings
    pairs: list[Pair] = field(default_factory=list)
    #: Tests in which neither function came to an end in time, by name. They say nothing, one way or the other.
    endless: list[str] = field(default_factory=list)
    #: The steps of the search, and the graphs of the last one, or of its last round.
    steps: list[Step] = field(default_factory=list)
    candidates: list[Candidate] = field(default_factory=list)
    attempt: Attempt | None = None
    #: Two different results on one input. Only this can refute anything.
    counterexample: Counterexample | None = None
    #: A fault that stops only one of the functions, or two with different signals. A finding of its own, whatever the verdict.
    contrast: Counterexample | None = None
    #: Other inputs on which the lifted functions differ, and what speaks against each. None of them is confirmed.
    unconfirmed: list[Counterexample] = field(default_factory=list)
    #: Obligations that do not depend on a graph, when nothing later was reached.
    preliminary: list[Checked] = field(default_factory=list)
    #: What the bounded memory mode listed, if that is what ran.
    diagnosis: list[dict] = field(default_factory=list)
    seconds: dict[str, float] = field(default_factory=dict)


__all__ = ["DIFFERENT", "EQUIVALENT", "GROWTH", "UNDECIDED", "Attempt", "Checked", "Counterexample", "Limits", "Outcome", "Proof", "Settings", "Step"]
