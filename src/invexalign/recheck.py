"""Checking a saved proof again, without the lifter and without trusting it.

Nothing counts that a bundle says about its own proof. From the saved block semantics, contract, graph and
invariants, every obligation is worked out afresh: its question, its kind, and the answer that it needs. The index
has to list exactly these, and to describe each of them in the same way. Then the solver gets every question again,
and what the bundle claims has to follow from the answers that come back now.

What this cannot show is that the block semantics describe the binary. Lifting the binaries again
(``--regenerate``) shows that today's lifter agrees with the saved result, and the obligations are then worked
out from the new block semantics. Neither shows that the lifter is infallible. Nor can a bundle tell
whether it is about the right question. For that, it is held against a case from outside (``--case``).

A saved difference is run again as well, and so is a fault that ended only one of the two
runs. Without an engine that reads the machine code by itself they stay unconfirmed, and the
report says so.

A proof takes the code and its constants for what the file says. Under a historical contract, a function
may still write there, and the proof is about another program then. So the solver has to rule that out for each
store, also if the evidence is from before anybody asked. The tests of the case run again as well.

Evidence of an older version is judged by today's rules. If one of them asks for something
that nobody asked when the evidence was written, the checker asks now, and says so.
"""

from __future__ import annotations

import json
import pathlib
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from itertools import zip_longest

from .aliasing import Layout, split
from .bundle import ANSWERS, COUNTEREXAMPLE, FAULT, Bundle, BundleError, aside, claimed, claims, damaged, described, digest, load_json, read, sizes, subject
from .case import Case, CaseError
from .confirm import SIDES, Replay
from .contract import HISTORICAL
from .graph import graph_checks
from .machine import PUBLIC, UNSUPPORTED, Function, Store
from .outcome import DIFFERENT, EQUIVALENT, UNDECIDED, Checked, Proof
from .replay import rerun
from .rules import EQUIVALENCE, Obligation, Rules, claim_of
from .smtlib import SyntaxProblem, read_script
from .solver import SAT, UNSAT, Answer, Budget, Solver, in_parallel
from .traces import observe, plan_samples


@dataclass
class Report:
    """What a recheck found. Any problem means the bundle is not accepted."""

    verdict: str
    problems: list[str] = field(default_factory=list)
    #: The questions of the bundle. For a proof, these are the obligations that the rules give.
    queries: int = 0
    #: How many got the answer that the bundle reports, and how many got the one that the proof needs. An honest
    #: report of a failed obligation counts for the first number, and never for the second.
    reproduced: int = 0
    discharged: int = 0
    #: What each claim lacks, going by the answers that came back now. A claim that lacks nothing is shown.
    lacking: dict[str, list[str]] = field(default_factory=dict)
    #: Obligations that an older bundle has no question for, or another one, because the rules were others then. They were asked now.
    added: list[str] = field(default_factory=list)
    seconds: float = 0.0
    regenerated: bool = False
    #: Whether the bundle was held against a case from outside.
    pinned: bool = False
    #: Why a difference is not confirmed here, if it is not.
    doubt: str = ""
    #: What evidence is still missing for a difference that is confirmed, and other inputs on which an engine saw something else.
    open: list[str] = field(default_factory=list)
    #: Other inputs on which the functions differ, and that no engine could run. They speak neither for the verdict nor against it.
    unseen: list[str] = field(default_factory=list)
    #: What each engine did with the input of a difference.
    replays: list[Replay] = field(default_factory=list)
    #: How a fault ended the two runs differently, if the bundle has such a finding, and the same three things about it.
    contrast: str = ""
    contrast_doubt: str = ""
    contrast_unseen: bool = False
    contrast_open: list[str] = field(default_factory=list)
    contrast_replays: list[Replay] = field(default_factory=list)
    #: The size of the graph that a proof rests on, and what is wrong with it.
    structure: dict = field(default_factory=dict)
    #: How many obligations each claim has of its own, and how many of them hold.
    tally: dict[str, dict[str, int]] = field(default_factory=dict)

    @property
    def accepted(self) -> bool:
        return not self.problems

    @property
    def shown(self) -> list[str]:
        """The claims that this check bears out."""
        return [claim for claim, lacks in self.lacking.items() if not lacks] if self.accepted and self.verdict == EQUIVALENT else []

    def to_json(self) -> dict:
        """The report for a program that has to decide something with it."""
        return {
            "accepted": self.accepted,
            "verdict": self.verdict,
            "claims": self.shown,
            "problems": self.problems,
            "queries": self.queries,
            "reproduced": self.reproduced,
            "discharged": self.discharged,
            "lacking": self.lacking,
            "structure": self.structure,
            "obligations": self.tally,
            "asked now": self.added,
            "held against a case": self.pinned,
            "lifted again": self.regenerated,
            "doubt": self.doubt,
            "open": self.open,
            "not run": self.unseen,
            "replays": _told(self.replays),
            **({"signal contrast": self._contrast()} if self.contrast else {}),
        }

    def _contrast(self) -> dict:
        said = {"what": self.contrast, "doubt": self.contrast_doubt, "not run": self.contrast_unseen, "open": self.contrast_open}
        return {**said, "replays": _told(self.contrast_replays)}


def _told(replays: Sequence[Replay]) -> list[dict]:
    return [{"engine": r.engine, "side": r.side, "result": r.result, "independent": r.independent, "detail": r.detail, "conflict": r.conflict} for r in replays]


#: Lifts one side of the case again: ``"left"`` or ``"right"``.
Lifter = Callable[[Bundle, str], Function]


FIRST_SCHEMA_THAT_ASKS_ABOUT_OWN_CODE = 6


def newer(schema: int, obligation: Obligation, profile: str) -> bool:
    """Whether the rules asked this otherwise, or not at all, when evidence of some version was written."""
    if schema == 1 and obligation.id == "entry-output":
        return True
    if schema < FIRST_SCHEMA_THAT_ASKS_ABOUT_OWN_CODE and obligation.kind == "code":
        return True
    # Since version 3, a historical contract allows a fault if it stops both functions alike. That nothing faults is another question.
    return schema < 3 and profile == HISTORICAL and obligation.kind in ("fault", "trap")


def recheck(
    folder: pathlib.Path,
    solver: Solver,
    *,
    case: Case | None = None,
    second: Solver | None = None,
    budget: Budget | None = None,
    jobs: int = 4,
    lifter: Lifter | None = None,
    engines: Sequence[str] = ("lifted",),
) -> Report:
    """Check a bundle from its files alone, or also from its binaries if there is a lifter."""
    if problems := damaged(folder):
        return Report("none", problems)
    try:
        bundle = read(folder)
    except (BundleError, CaseError, SyntaxProblem) as problem:
        return Report("none", [str(problem)])
    report = Report(bundle.result["verdict"])
    if report.verdict not in (EQUIVALENT, DIFFERENT, UNDECIDED):
        report.problems.append(f"{report.verdict!r} is not a verdict")
    report.problems += _identity(bundle)
    report.problems += _misfiled(bundle)
    if case is not None:
        report.pinned = True
        if parts := case.differs(bundle.case):
            report.problems.append(f"the bundle answers another question than the case {case.name}. What differs: {', '.join(parts)}")
            return report
    if report.problems:
        return report
    if lifter is not None:
        bundle = _regenerate(bundle, lifter, report)
    saved = bundle.index["budget"]
    ask = _Questions(solver, second, budget or Budget(saved["timeout_ms"], saved["memory_mb"]), jobs, report)
    if bundle.case.memory.mode == "symbolic":
        _proof(bundle, ask, report)
    else:
        _listing(bundle, ask, report)
    if report.verdict == EQUIVALENT and not report.problems:
        report.problems += _overwritten(bundle, case or bundle.case, pinned=case is not None)
    if report.verdict == DIFFERENT and COUNTEREXAMPLE not in bundle.examples:
        report.problems.append("the verdict is DIFFERENT, but there is no counterexample")
    for name in bundle.examples:
        _example(bundle, name, engines, report)
    if FAULT in bundle.inputs:
        _contrast(bundle, engines, report)
    return report


def _overwritten(bundle: Bundle, case: Case, pinned: bool) -> Iterator[str]:
    """The first test in which a function writes over its own code or constants, if there is one.

    A strict contract keeps every store away from there, and the proof shows it. A historical one says nothing about it.
    So the tests of the case run again, one after another, until each store of the two functions has had its turn.
    """
    if case.contract.profile != HISTORICAL:
        return
    problem = bundle.problem
    waiting = {(p.label, e.at) for p in problem.parties for b in p.function.blocks.values() for e in b.events if isinstance(e, Store) and e.region == PUBLIC}
    # Some cases take entry states from a file. Whoever has only the bundle does not have that file.
    plan = case.tests if pinned else replace(case.tests, states=None)
    for sample in plan_samples(problem, plan) if waiting else ():
        if not waiting:
            return
        if (pair := observe(problem, sample, plan.limit)) is None:
            continue
        for party, trace in zip(problem.parties, (pair.left, pair.right), strict=True):
            if trace.status == UNSUPPORTED:
                yield f"the proof is about the code in the file, and in the test {sample.id} {party.function.symbol} runs into a {trace.detail}"
                return
            waiting -= {(party.label, touch.at) for touch in trace.touches if touch.writes}


def _example(bundle: Bundle, name: str, engines: Sequence[str], report: Report) -> None:
    """Run an input again on which the lifted functions differ. The verdict rests on one at most, and the others stay on record."""
    decides = (report.verdict, name) == (DIFFERENT, COUNTEREXAMPLE)
    try:
        again = rerun(bundle, engines, name)
    except BundleError as problem:
        report.problems.append(f"the verdict is DIFFERENT, but {problem}" if decides else str(problem))
        return
    report.problems += again.problems if decides else [f"{name}: {problem}" for problem in again.problems]
    if decides:
        report.doubt, report.replays = again.doubt, again.replays
        report.open = [*again.open, *report.open]
    else:
        doubt = again.doubt or "nobody had confirmed it then"
        (report.unseen if again.unseen else report.open).append(f"{aside(again.saved['test'], again.saved.get('contrast', ''), doubt)} ({name})")


def _contrast(bundle: Bundle, engines: Sequence[str], report: Report) -> None:
    """Run the input again on which a fault stops only one function. No verdict rests on it."""
    try:
        again = rerun(bundle, engines, FAULT)
    except BundleError as problem:
        report.problems.append(str(problem))
        return
    report.problems += (f"{FAULT}: {problem}" for problem in again.problems)
    report.contrast, report.contrast_doubt, report.contrast_unseen = again.saved["contrast"], again.doubt, again.unseen
    report.contrast_open, report.contrast_replays = again.open, again.replays


def _identity(bundle: Bundle) -> Iterator[str]:
    """What the files say about the comparison, where it is not what case.json says."""
    manifest = load_json(bundle.folder / "manifest.json")
    named = {side: getattr(bundle.case, side).sha256 for side in SIDES}
    if (manifest.get("case"), manifest.get("binaries")) != (bundle.case.name, named):
        yield "manifest.json is about another case than case.json"
    for side in SIDES:
        binary = bundle.folder / "functions" / f"{side}.bin"
        if binary.is_file() and digest(binary) != named[side]:
            yield f"functions/{side}.bin is not the binary that case.json names"
    if bundle.result["verdict"] == EQUIVALENT:
        yield from (f"the verdict is EQUIVALENT, but there is a {name}" for name in bundle.inputs)


def _misfiled(bundle: Bundle) -> list[str]:
    """Entries of the index and files with queries, unless there is exactly one of each for the other."""
    entries = bundle.index["obligations"]
    names, files = Counter(e["id"] for e in entries), Counter(e["file"] for e in entries)
    there = {p.name for p in (bundle.folder / "obligations").glob("*.smt2")}
    return [
        *(f"the index lists {name} {times} times" for found in (names, files) for name, times in found.items() if times > 1),
        *(f"the query of {e['id']} is not there" for e in entries if e["file"] not in there),
        *(f"obligations/{name} is not in the index" for name in sorted(there - files.keys())),
    ]


# --------------------------------------------------------------- lifting again


def _regenerate(bundle: Bundle, lifter: Lifter, report: Report) -> Bundle:
    """Lift both binaries again. Everything has to come out the same, also in which memory each access is modelled.

    The proof is then about the new functions. That matters for a bundle of version 1, which does not say all of this.
    """
    functions = []
    for side, party in zip(SIDES, bundle.problem.parties, strict=True):
        try:
            fresh, saved = lifter(bundle, side), party.function
        except CaseError as problem:  # The binary belongs to the evidence, and it has gone, or it has no such function.
            report.problems.append(f"nobody can lift the {side} binary again: {problem}")
            return bundle
        if bundle.result["schema"] == 1:
            saved = replace(saved, code=saved.code or fresh.code, constants=fresh.constants, refusals=fresh.refusals, features=fresh.features)
        if where := _changed(saved, fresh):
            report.problems.append(f"lifting the {side} binary again gives different block semantics: {where}")
        functions.append(fresh)
    report.regenerated = True
    return bundle if report.problems else replace(bundle, problem=bundle.case.problem(*functions))


def _changed(saved: Function, fresh: Function) -> str:
    """The first thing that differs. An event goes by its block and its place in it, because two can have one address."""
    ours, theirs = saved.to_json(), fresh.to_json()
    if ours == theirs:
        return ""
    # What is refused comes first, because then the other parts differ as well.
    if parts := [name for name in dict.fromkeys(("refused", *ours, *theirs)) if name != "blocks" and ours.get(name) != theirs.get(name)]:
        return f"another {'list of refused instructions' if parts[0] == 'refused' else parts[0]}"
    if gone := sorted(ours["blocks"].keys() ^ theirs["blocks"].keys()):
        return f"the block {gone[0]} is only in one of the two"
    name = next(name for name, block in ours["blocks"].items() if block != theirs["blocks"][name])
    one, other = (function["blocks"][name] for function in (ours, theirs))
    for index, (event, again) in enumerate(zip_longest(one["events"], other["events"])):
        if event != again:
            place = (event or again)["at"]
            return f"block {name}, event {index}, which is at {place}"
    return f"block {name}"


# ------------------------------------------------------------------ questions


@dataclass
class _Questions:
    """Asks the solver, and the second one if there is one, and holds the answers against the ones in the bundle."""

    solver: Solver
    second: Solver | None
    budget: Budget
    jobs: int
    report: Report

    def __call__(self, texts: Mapping[str, str], reported: Mapping[str, Mapping]) -> dict[str, tuple[Answer, Answer | None]]:
        """The answers by the ID of their question. ``reported`` has the rows of the index."""
        answers: list[list[Answer]] = []
        for name, solver in (("", self.solver), ("second solver: ", self.second)):
            if solver is None:
                continue
            answers.append(in_parallel(self.jobs, lambda text, solver=solver: solver.run_text(text, self.budget), texts.values()))
            for question, answer in zip(texts, answers[-1], strict=True):
                self.report.seconds += answer.seconds
                said = reported[question]["actual"] if question in reported else None
                if {answer.status, said} == {SAT, UNSAT}:
                    self.report.problems.append(f"{name}{question} is {answer.status}, but the bundle says {said}")
                if not name:
                    self.report.reproduced += answer.status == said
        self.report.queries = len(texts)
        found = zip(*answers, strict=True)
        return {question: (first[0], first[1] if self.second else None) for question, first in zip(texts, found, strict=True)}


def _listing(bundle: Bundle, ask: _Questions, report: Report) -> None:
    """The bounded memory mode asks about the paths that angr has found. Nothing here says that these are all, so it proves nothing."""
    if report.verdict == EQUIVALENT:
        report.problems.append("the bounded memory mode cannot prove equivalence")
    rows = {row["id"]: row for row in bundle.index["obligations"]}
    texts = {name: (bundle.folder / "obligations" / row["file"]).read_text() for name, row in rows.items()}
    report.problems += filter(None, (_invalid(name, text) for name, text in texts.items()))
    nothing = Proof(bundle.graph, [], {}, [], bundle.problem.contract.profile)
    if report.verdict != EQUIVALENT and bundle.result["claims"] != claimed(report.verdict, nothing, bundle.problem.contract):
        report.problems.append("a run in the bounded memory mode cannot prove any claim")
    if not report.problems:
        ask(texts, rows)


def _invalid(name: str, text: str) -> str:
    try:
        read_script(text)
    except SyntaxProblem as problem:
        return f"{name} is not a valid query: {problem}"
    return ""


def _proof(bundle: Bundle, ask: _Questions, report: Report) -> None:
    """Work the obligations out afresh, hold the bundle against them, and see what the answers show."""
    problem, graph = bundle.problem, bundle.graph
    rows = {row["id"]: row for row in bundle.index["obligations"]}
    checks = graph_checks(graph, *(p.function for p in problem.parties))
    # A run can end without a graph: it found a difference first, or nothing that fits. Then nobody had anything to check.
    if bundle.index.get("graph checks") != (checks if graph.edges else {}):
        report.problems.append("the graph checks in the index are not the ones that this graph passes")
    # But a proof needs a graph that leads from the start through both functions, whatever the index says about it.
    if report.verdict == EQUIVALENT:
        faults = Proof(graph, bundle.ranks, checks, [], problem.contract.profile).structure
        report.structure = {"nodes": len(graph.nodes), "edges": len(graph.edges), "faults": faults}
        if faults:
            report.problems += faults
            report.lacking = {name: faults for name in claims(problem.contract)}
            return
    try:
        needed = list(_needed(bundle, rows))
    except (ValueError, KeyError, TypeError) as wrong:
        report.problems.append(f"the proof cannot be put together: {wrong}")
        return
    if twice := [name for name, times in Counter(o.id for o, _ in needed).items() if times > 1]:
        report.problems.append(f"two obligations are called {twice[0]}")
        return
    texts = {o.id: o.text() for o, _ in needed}
    others = (o.id for o, _ in needed if newer(bundle.result["schema"], o, problem.contract.profile))
    report.added = [name for name in others if name not in rows or _query(bundle, rows[name]) != texts[name]]
    same = {name: row for name, row in rows.items() if name not in report.added}
    report.problems += _index(bundle, needed, texts, same, report.added)

    def proof(answers: Mapping[str, tuple[Answer, Answer | None]]) -> Proof:
        checked = [Checked(o, texts[o.id], *answers[o.id], layout) for o, layout in needed if o.id in answers]
        return Proof(graph, bundle.ranks, checks, checked, problem.contract.profile)

    fresh = proof(ask(texts, same))
    reported = proof({name: _reported(row) for name, row in rows.items() if name in texts})
    report.discharged = sum(c.holds for c in fresh.checked)
    report.lacking = {name: fresh.lacks(name) for name in claims(problem.contract)}
    for one in fresh.checked:
        tally = report.tally.setdefault(claim_of(one.obligation.kind, problem.contract.profile), {"required": 0, "discharged": 0})
        tally["required"] += 1
        tally["discharged"] += one.holds
    report.problems += _result(bundle, reported, report)


#: An obligation, or one half of it. The second half comes with the layout that it is written for.
Part = tuple[Obligation, Layout | None]


def _needed(bundle: Bundle, rows: Mapping[str, Mapping]) -> Iterator[Part]:
    """Every obligation of the proof, in two parts where the bundle says that it was asked like that."""
    for obligation in Rules(bundle.problem, bundle.graph, bundle.invariants).all(bundle.ranks):
        saved = rows.get(obligation.id, {}).get("layout")
        if saved is None:
            yield obligation, None
        else:
            layout = Layout.from_json(saved)
            yield from zip(split(obligation, layout), (None, layout), strict=True)


def _query(bundle: Bundle, row: Mapping) -> str:
    return (bundle.folder / "obligations" / row["file"]).read_text()


def _reported(row: Mapping) -> tuple[Answer, Answer | None]:
    """The answers that the index gives for a question."""
    other = row.get("second solver")
    return Answer(row["actual"], 0.0, row.get("detail", "")), Answer(other["actual"], 0.0) if other else None


def _index(bundle: Bundle, needed: Sequence[Part], texts: Mapping[str, str], rows: Mapping[str, Mapping], added: Sequence[str]) -> Iterator[str]:
    """Where the index and the queries are not the ones that the graph and the invariants call for."""
    yield from (f"the obligation {name} is missing" for name in texts if name not in rows and name not in added)
    yield from (f"the obligation {name} belongs to no rule" for name in rows if name not in texts)
    for obligation, layout in needed:
        if (row := rows.get(obligation.id)) is None:
            continue
        if _query(bundle, row) != texts[obligation.id]:
            yield f"{obligation.id} is not the query that the graph and invariants call for"
        wanted = json.loads(json.dumps(described(obligation, texts[obligation.id]) | ({"layout": layout.to_json()} if layout else {})))
        if bundle.result["schema"] == 1:  # it says less about where a question comes from
            wanted["about"] = {key: value for key, value in wanted["about"].items() if key in row["about"]}
        for key, value in wanted.items():
            if row.get(key) != value:
                yield f"{obligation.id} has {value!r} for its {key}, but the index says {row.get(key)!r}"
        if strange := sorted(row.keys() - wanted.keys() - (ANSWERS - {"layout"})):
            yield f"{obligation.id} has something in the index that it cannot have: {', '.join(strange)}"


def _result(bundle: Bundle, reported: Proof, report: Report) -> Iterator[str]:
    """Where result.json says more than the proof shows, or something else."""
    result, contract = bundle.result, bundle.problem.contract
    for name, text in claims(contract).items():
        if {"claim": text, "status": "proved"} in result["claims"] or (report.verdict, name) == (EQUIVALENT, EQUIVALENCE):
            yield from (f"{lack}, so there is no proof of {name}" for lack in report.lacking[name])
    if result["claims"] != claimed(report.verdict, reported, contract):
        yield "the claims in result.json are not the ones that follow from the answers in the index"
    if result["schema"] == 1:  # its words for the same things were different
        return
    said = json.loads(json.dumps(subject(bundle.case, bundle.problem)))
    keys = dict.fromkeys((*said, "further assumptions of the claims about memory"))
    if result["schema"] < 5:  # there, only a sentence among the assumptions says it
        del keys["abstract operations"]
    if result["schema"] == 2:  # the same goes for its assumptions, and it says nothing about help
        keys = {key: None for key in keys if "assumptions" not in key and key != "assistance"}
    for key in keys:
        if result.get(key) != said.get(key):
            yield f"result.json has something else for its {key} than what follows from the case and the functions"
    for key, value in json.loads(json.dumps(sizes(reported, bundle.invariants))).items():
        if result["counters"].get(key) != value:
            yield f"result.json counts {result['counters'].get(key)!r} {key}, and there are {value!r}"
