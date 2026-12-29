"""Checking a saved proof again, without the lifter and without trusting it.

The saved queries alone would only show that some formulas are unsatisfiable.
So every query is generated afresh from the saved block semantics, contract,
graph and invariants, and compared with its file, before the solver sees it.
The graph checks are redone, and the verdict is worked out again from scratch.

What this cannot show is that the block semantics describe the binary. Lifting
the binaries again and comparing (``--regenerate``) shows that today's lifter
agrees with the saved result. Neither shows that the lifter is infallible.

A saved difference is run again as well. Without an engine that reads the machine code
by itself it stays unconfirmed, and the report says so.
"""

from __future__ import annotations

import pathlib
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from itertools import zip_longest

from .aliasing import Layout, split
from .bundle import CLAIMS, Bundle, BundleError, damaged, digest, read
from .case import CaseError
from .confirm import SIDES
from .graph import graph_checks
from .machine import Function
from .outcome import DIFFERENT, EQUIVALENT
from .replay import rerun
from .rules import EQUIVALENCE, TERMINATION, Obligation, Rules, claim_of, loops_without_rank
from .smtlib import SyntaxProblem, read_script
from .solver import SAT, UNSAT, Budget, Solver, in_parallel


@dataclass
class Report:
    """What a recheck found. Any problem means the bundle is not accepted."""

    verdict: str
    problems: list[str] = field(default_factory=list)
    queries: int = 0
    confirmed: int = 0
    seconds: float = 0.0
    regenerated: bool = False
    #: Why a difference is not confirmed here, if it is not.
    doubt: str = ""

    @property
    def accepted(self) -> bool:
        return not self.problems


#: Lifts one side of the case again: ``"left"`` or ``"right"``.
Lifter = Callable[[Bundle, str], Function]


def recheck(
    folder: pathlib.Path,
    solver: Solver,
    *,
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
    for side in SIDES:
        binary, named = folder / "functions" / f"{side}.bin", getattr(bundle.case, side).sha256
        if binary.is_file() and digest(binary) != named:
            report.problems.append(f"functions/{side}.bin is not the binary that case.json names")
    if lost := _misfiled(bundle):
        report.problems += lost
        return report
    if lifter is not None:
        _regenerate(bundle, lifter, report)
    saved = bundle.index["budget"]
    _queries(bundle, solver, second, budget or Budget(saved["timeout_ms"], saved["memory_mb"]), jobs, report)
    if report.verdict == EQUIVALENT:
        _proof(bundle, report)
    elif report.verdict == DIFFERENT:
        try:
            again = rerun(bundle, engines)
        except BundleError as problem:
            report.problems.append(f"the verdict is DIFFERENT, but {problem}")
        else:
            report.problems += again.problems
            report.doubt = again.doubt
    return report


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


def _regenerate(bundle: Bundle, lifter: Lifter, report: Report) -> None:
    """Lift both binaries again. Everything has to come out the same, also in which memory each access is modelled."""
    for side, party in zip(SIDES, bundle.problem.parties, strict=True):
        fresh, saved = lifter(bundle, side), party.function
        if bundle.result["schema"] == 1:  # it need not say these things
            fresh = replace(fresh, code=fresh.code if saved.code else b"", constants=(), refusals=(), features=())
            saved = replace(saved, refusals=())
        if where := _changed(saved, fresh):
            report.problems.append(f"lifting the {side} binary again gives different block semantics: {where}")
    report.regenerated = True


def _changed(saved: Function, fresh: Function) -> str:
    """The first thing that differs. An event goes by its block and its place in it, because two can have one address."""
    ours, theirs = saved.to_json(), fresh.to_json()
    if ours == theirs:
        return ""
    if parts := [name for name in dict.fromkeys((*ours, *theirs)) if name != "blocks" and ours.get(name) != theirs.get(name)]:
        return f"another {parts[0]}"
    if gone := sorted(ours["blocks"].keys() ^ theirs["blocks"].keys()):
        return f"the block {gone[0]} is only in one of the two"
    name = next(name for name, block in ours["blocks"].items() if block != theirs["blocks"][name])
    one, other = (function["blocks"][name] for function in (ours, theirs))
    for index, (event, again) in enumerate(zip_longest(one["events"], other["events"])):
        if event != again:
            place = (event or again)["at"]
            return f"block {name}, event {index}, which is at {place}"
    return f"block {name}"


def _queries(bundle: Bundle, solver: Solver, second: Solver | None, budget: Budget, jobs: int, report: Report) -> None:
    """Run every saved query again and compare with what the bundle says."""
    entries = bundle.index["obligations"]
    texts = []
    for entry in entries:
        text = (bundle.folder / "obligations" / entry["file"]).read_text()
        try:
            logic = read_script(text).logic
        except SyntaxProblem as problem:
            report.problems.append(f"{entry['id']} is not a valid query: {problem}")
        else:
            if logic != entry["logic"]:
                report.problems.append(f"{entry['id']} declares {logic}, but the index says {entry['logic']}")
        texts.append(text)
    if report.problems:
        return
    for name, engine in (("", solver), ("second solver: ", second)):
        if engine is None:
            continue
        answers = in_parallel(jobs, lambda text, engine=engine: engine.run_text(text, budget), texts)
        for entry, answer in zip(entries, answers, strict=True):
            report.seconds += answer.seconds
            settled = answer.status in (SAT, UNSAT)
            if settled and entry["actual"] in (SAT, UNSAT) and answer.status != entry["actual"]:
                report.problems.append(f"{name}{entry['id']} is {answer.status}, but the bundle says {entry['actual']}")
            elif not name and report.verdict == EQUIVALENT and answer.status != entry["expected"] and entry["actual"] == entry["expected"]:
                report.problems.append(f"{entry['id']} needs {entry['expected']} and got {answer.status} ({answer.detail or 'no detail'})")
            elif not name:
                report.confirmed += answer.status == entry["actual"]
    report.queries = len(entries)


def _proof(bundle: Bundle, report: Report) -> None:
    """Check that these queries are exactly the ones an equivalence proof needs."""
    problem, graph = bundle.problem, bundle.graph
    checks = graph_checks(graph, *(p.function for p in problem.parties))
    if wrong := [found for problems in checks.values() for found in problems]:
        report.problems += wrong
        return
    if bundle.index.get("graph checks") != checks:
        report.problems.append("the graph checks in the index are not the ones that this graph passes")
    if bundle.case.memory.mode != "symbolic":
        report.problems.append("the bounded memory mode cannot prove equivalence")
    entries = {entry["id"]: entry for entry in bundle.index["obligations"]}
    try:
        needed = {o.id: o for o in _needed(bundle, entries)}
    except (ValueError, KeyError, TypeError) as wrong:
        report.problems.append(f"a saved layout does not fit its query: {wrong}")
        return
    report.problems += [f"the obligation {name} is missing" for name in needed.keys() - entries.keys()]
    report.problems += [f"the obligation {name} belongs to no rule" for name in entries.keys() - needed.keys()]
    for name in needed.keys() & entries.keys():
        saved = (bundle.folder / "obligations" / entries[name]["file"]).read_text()
        if saved != needed[name].text() or entries[name]["expected"] != needed[name].expect:
            report.problems.append(f"{name} is not the query that the graph and invariants call for")
    _claims(bundle, entries, report)


def _needed(bundle: Bundle, entries: Mapping[str, Mapping]) -> Iterator[Obligation]:
    """Every obligation of the proof, in two parts where the bundle says that it was asked like that."""
    for obligation in Rules(bundle.problem, bundle.graph, bundle.invariants).all(bundle.ranks):
        layout = entries.get(obligation.id, {}).get("layout")
        yield from split(obligation, Layout.from_json(layout)) if layout else (obligation,)


def _claims(bundle: Bundle, entries: Mapping[str, Mapping], report: Report) -> None:
    """Check that each claim marked as proved has all of its obligations behind it."""
    profile = bundle.problem.contract.profile
    said = {name for name, text in CLAIMS.items() if {"claim": text, "status": "proved"} in bundle.result["claims"]}
    if EQUIVALENCE not in said:
        report.problems.append("the verdict is EQUIVALENT, but the claim is not marked as proved")
    for name in said | {EQUIVALENCE}:
        belongs = [e for e in entries.values() if claim_of(e["kind"], profile) == name]
        report.problems += [f"{e['id']} is open, but {name} is claimed" for e in belongs if e["actual"] != e["expected"]]
    if TERMINATION in said and loops_without_rank(bundle.graph, bundle.ranks):
        report.problems.append("termination is claimed, but a loop has no falling rank")
