"""Checking a saved proof again, without the lifter and without trusting it.

The saved queries alone would only show that some formulas are unsatisfiable.
So every query is generated afresh from the saved block semantics, contract,
graph and invariants, and compared with its file, before the solver sees it.
The graph checks are redone, and the verdict is worked out again from scratch.

What this cannot show is that the block semantics describe the binary. Lifting
the binaries again and comparing (``--regenerate``) shows that today's lifter
agrees with the saved result. Neither shows that the lifter is infallible.
"""

from __future__ import annotations

import pathlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from .bundle import CLAIMS, Bundle, BundleError, damaged, digest, read
from .case import CaseError
from .graph import graph_checks
from .machine import Function
from .rules import EQUIVALENCE, TERMINATION, Rules, claim_of, loops_without_rank
from .smtlib import SyntaxProblem, read_script
from .solver import SAT, UNSAT, Budget, Solver, in_parallel
from .verify import DIFFERENT, EQUIVALENT


@dataclass
class Report:
    """What a recheck found. Any problem means the bundle is not accepted."""

    verdict: str
    problems: list[str] = field(default_factory=list)
    queries: int = 0
    confirmed: int = 0
    seconds: float = 0.0
    regenerated: bool = False

    @property
    def accepted(self) -> bool:
        return not self.problems


#: Lifts one side of the case again: ``"left"`` or ``"right"``.
Lifter = Callable[[Bundle, str], Function]


def recheck(
    folder: pathlib.Path, solver: Solver, *, second: Solver | None = None, budget: Budget | None = None, jobs: int = 4, lifter: Lifter | None = None
) -> Report:
    """Check a bundle from its files alone."""
    if problems := damaged(folder):
        return Report("none", problems)
    try:
        bundle = read(folder)
    except (BundleError, CaseError, SyntaxProblem) as problem:
        return Report("none", [str(problem)])
    report = Report(bundle.result["verdict"])
    for side in ("left", "right"):
        binary, named = folder / "functions" / f"{side}.bin", getattr(bundle.case, side).sha256
        if binary.is_file() and digest(binary) != named:
            report.problems.append(f"functions/{side}.bin is not the binary that case.json names")
    if lifter is not None:
        _regenerate(bundle, lifter, report)
    saved = bundle.index["budget"]
    _queries(bundle, solver, second, budget or Budget(saved["timeout_ms"], saved["memory_mb"]), jobs, report)
    if report.verdict == EQUIVALENT:
        _proof(bundle, report)
    elif report.verdict == DIFFERENT and not (folder / "counterexample.json").is_file():
        report.problems.append("the verdict is DIFFERENT but there is no counterexample")
    return report


def _regenerate(bundle: Bundle, lifter: Lifter, report: Report) -> None:
    for side, party in zip(("left", "right"), bundle.problem.parties, strict=True):
        fresh = lifter(bundle, side)
        regions = {e.at: e.region for b in party.function.blocks.values() for e in b.events}
        if fresh.with_regions(regions).to_json() != party.function.to_json():
            report.problems.append(f"lifting the {side} binary again gives different block semantics")
    report.regenerated = True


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
    needed = {o.id: o for o in Rules(problem, graph, bundle.invariants).all(bundle.ranks)}
    entries = {entry["id"]: entry for entry in bundle.index["obligations"]}
    report.problems += [f"the obligation {name} is missing" for name in needed.keys() - entries.keys()]
    report.problems += [f"the obligation {name} belongs to no rule" for name in entries.keys() - needed.keys()]
    for name in needed.keys() & entries.keys():
        saved = (bundle.folder / "obligations" / entries[name]["file"]).read_text()
        if saved != needed[name].text() or entries[name]["expected"] != needed[name].expect:
            report.problems.append(f"{name} is not the query that the graph and invariants call for")
    _claims(bundle, entries, report)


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
