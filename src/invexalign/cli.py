"""The ``aligncheck`` command.

Exit status of ``verify``: 0 for EQUIVALENT, 1 for DIFFERENT, 2 for UNKNOWN, and
3 if there is no verdict at all because the case or the setup is wrong.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import time
from collections.abc import Sequence

from . import __version__
from .bundle import BundleError, damaged, read, write
from .case import CaseError, load
from .engines import ENGINES, replay_on
from .graph import START
from .recheck import recheck
from .replay import replay
from .solver import Solver, SolverMissing, find_bitwuzla, find_z3
from .verify import DIFFERENT, EQUIVALENT, Settings, verify

STATUS = {EQUIVALENT: 0, DIFFERENT: 1}
UNDECIDED_STATUS, ERROR_STATUS = 2, 3


def main(arguments: Sequence[str] | None = None) -> int:
    options = _parser().parse_args(arguments)
    try:
        return options.run(options)
    except (CaseError, BundleError, SolverMissing, LiftMissing) as problem:
        print(f"aligncheck: {problem}", file=sys.stderr)
        return ERROR_STATUS


class LiftMissing(RuntimeError):
    """The part of the tool that reads binaries is not installed."""


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="aligncheck", description="Prove that two compiled functions behave the same.")
    parser.add_argument("--version", action="version", version=f"aligncheck {__version__}")
    commands = parser.add_subparsers(required=True, metavar="command")

    solving = argparse.ArgumentParser(add_help=False)
    solving.add_argument("--solver", choices=["bitwuzla"], default="bitwuzla", help="the solver whose answers count")
    solving.add_argument("--solver-path", metavar="FILE", help="use this Bitwuzla program")
    solving.add_argument("--any-solver-version", action="store_true", help="accept a Bitwuzla other than the pinned release")
    solving.add_argument("--second-solver", choices=["z3"], help="ask every final query again; a contradiction blocks the verdict")
    solving.add_argument("--jobs", type=int, default=os.cpu_count() or 1, help="solver processes to run at once")

    one = commands.add_parser("verify", parents=[solving], help="compare the two functions of a case")
    one.add_argument("case", type=pathlib.Path, help="a case file, such as cases/bitflip-x86.toml")
    one.add_argument("--out", type=pathlib.Path, help="folder for the evidence (default: runs/<case name>)")
    one.add_argument("--timeout", type=float, metavar="SECONDS", help="time limit per proof query, instead of the case's own")
    one.add_argument("--native", action="store_true", help="also replay a difference on this processor (only for binaries you trust)")
    one.add_argument("--quiet", action="store_true", help="print only the verdict")
    one.set_defaults(run=_verify)

    two = commands.add_parser("recheck", parents=[solving], help="check a saved result again, without angr")
    two.add_argument("folder", type=pathlib.Path)
    two.add_argument("--regenerate", action="store_true", help="also lift the binaries again and compare (needs angr)")
    two.set_defaults(run=_recheck)

    three = commands.add_parser("replay", help="run a saved counterexample again")
    three.add_argument("file", type=pathlib.Path, help="a counterexample.json")
    three.add_argument("--native", action="store_true", help="also run it on this processor (only for binaries you trust)")
    three.set_defaults(run=_replay)

    four = commands.add_parser("explain", help="show an alignment next to the trace rows it came from")
    four.add_argument("folder", type=pathlib.Path)
    four.add_argument("--edge", help="only this edge, such as e2")
    four.set_defaults(run=_explain)
    return parser


def _solvers(options: argparse.Namespace) -> tuple[Solver, Solver | None]:
    first = find_bitwuzla(options.solver_path, any_version=options.any_solver_version)
    return first, find_z3() if options.second_solver else None


def _engines(options: argparse.Namespace) -> list[str]:
    return [name for name in ENGINES if name != "native" or options.native]


# -------------------------------------------------------------------- verify


def _verify(options: argparse.Namespace) -> int:
    case = load(options.case)
    solver, second = _solvers(options)
    try:
        from .lift import IMAGE_BASES, lift, versions
    except ImportError as problem:
        raise LiftMissing(f"reading binaries needs angr ({problem}). Run `make setup`, or install invexalign[lift].") from problem
    started = time.perf_counter()
    functions = []
    for side, base in zip((case.left, case.right), IMAGE_BASES, strict=True):
        side.check_binary()
        functions.append(lift(side.binary, side.symbol, side.abi, base))
    budget = case.solver.budget
    if options.timeout is not None:
        budget = type(budget)(max(1, round(options.timeout * 1000)), budget.memory_mb)
    settings = Settings(
        solver=solver,
        second=second,
        budget=budget,
        quick=case.solver.quick,
        jobs=options.jobs,
        plan=case.tests,
        limits=case.search.limits,
        learn_from_failures=case.search.learn_from_failures,
        rounds=case.search.rounds,
    )
    lifted = time.perf_counter() - started
    note = (lambda _: None) if options.quiet else (lambda text: print(f"  {text}", file=sys.stderr))
    replayer = replay_on(_engines(options), (case.left.binary, case.right.binary))
    outcome = verify(case.problem(*functions), settings, replayer, note)
    outcome.seconds = {"lifting": lifted, **outcome.seconds}
    folder = options.out or pathlib.Path("runs") / case.name
    write(outcome, case, folder, versions())
    print(f"{outcome.verdict}: {outcome.reason}")
    if not options.quiet:
        if outcome.attempt and outcome.verdict == EQUIVALENT:
            print(f"termination: {'proved' if outcome.attempt.terminates else 'not proved'}")
        print(f"evidence: {folder} ({sum(outcome.seconds.values()):.1f} s)")
    return STATUS.get(outcome.verdict, UNDECIDED_STATUS)


# ------------------------------------------------------------------- recheck


def _recheck(options: argparse.Namespace) -> int:
    solver, second = _solvers(options)
    lifter = None
    if options.regenerate:
        try:
            from .lift import lift
        except ImportError as problem:
            raise LiftMissing(f"--regenerate needs angr ({problem})") from problem

        def lifter(bundle, side):  # type: ignore[no-untyped-def]
            entry = getattr(bundle.case, side)
            base = bundle.problem.parties[side == "right"].function.image[0]
            return lift(bundle.folder / "functions" / f"{side}.bin", entry.symbol, entry.abi, base)

    report = recheck(options.folder, solver, second=second, jobs=options.jobs, lifter=lifter)
    for problem in report.problems:
        print(f"  {problem}")
    if not report.accepted:
        print(f"REJECTED: {options.folder} does not support its verdict")
        return 1
    print(f"ACCEPTED: {report.verdict}, {report.confirmed} of {report.queries} saved queries gave the recorded answer under {solver.name} {solver.version}")
    if report.verdict == EQUIVALENT:
        print("  every query was regenerated from the saved semantics, graph and invariants, and the graph checks were redone")
    print(f"  the binaries were {'lifted again and gave the same semantics' if report.regenerated else 'not lifted again (use --regenerate for that)'}")
    return 0


# -------------------------------------------------------------------- replay


def _replay(options: argparse.Namespace) -> int:
    if not options.file.is_file():
        raise BundleError(f"cannot read {options.file}")
    saved, lines = replay(options.file, _engines(options))
    print("inputs: " + ", ".join(f"{name} = {value}" for name, value in saved["inputs"].items()))
    if saved["contents"]:
        print(f"buffer: {saved['contents']}")
    for line in lines:
        mark = {True: "as recorded", False: "NOT AS RECORDED", None: ""}[line.matches]
        print(f"  {line.side:5} on {line.engine:8} {line.outcome}  {mark}".rstrip())
    difference = saved["first difference"]
    if any(line.matches is False for line in lines):
        print("the recorded difference was not reproduced")
        return 1
    print(f"reproduced: {difference['what']} is {difference['left']} on the left and {difference['right']} on the right")
    return 0


# ------------------------------------------------------------------- explain


def _explain(options: argparse.Namespace) -> int:
    if problems := damaged(options.folder):
        raise BundleError(problems[0])
    bundle = read(options.folder)
    alignment = json.loads((options.folder / "alignment.json").read_text())
    traces = {}
    for path in sorted((options.folder / "traces").glob("*.jsonl")):
        traces |= {t["test"]: t for t in map(json.loads, path.read_text().splitlines())}
    left, right = (p.function.symbol for p in bundle.problem.parties)
    print(f"{bundle.result['verdict']}: {bundle.result['reason']}")
    print(f"L is {left}, R is {right}")
    print(f"aligned where {alignment['predicate']}")
    names = [e["name"] for e in alignment["edges"]]
    if options.edge and options.edge not in names:
        raise BundleError(f"no edge {options.edge}, choose from {', '.join(names)}")
    for node in bundle.graph.nodes:
        name = bundle.graph.node_name(node)
        facts = bundle.problem.at_entry if node == START else bundle.invariants.get(node, ())
        if facts and not options.edge:
            print(f"\nat {name}, L at {node[0]} and R at {node[1]}:")
            for fact in facts:
                print(f"  {fact.text}")
    for entry in alignment["edges"]:
        if options.edge in (None, entry["name"]):
            _show_edge(entry, traces)
    return 0


def _show_edge(entry: dict, traces: dict) -> None:
    steps = [len(entry[s]) - 1 for s in ("left", "right")]
    print(f"\n{entry['name']}, {entry['from']} to {entry['to']}, seen {entry['times seen']} times in training")
    for side, label, count in zip(("left", "right"), "LR", steps, strict=True):
        blocks = "block" if count == 1 else "blocks"
        print(f"  {label} takes {count} {blocks}: {' '.join(entry[side])}")
        for condition in entry["conditions"][side]:
            print(f"    when {condition}")
    if not entry["examples"]:
        return
    example = entry["examples"][-1]
    test = traces[example["test"]]
    print(f"  for example in {example['test']}:")
    for side, label in (("left", "L"), ("right", "R")):
        first, last = example[f"{side} rows"]
        for row in test[side]["rows"][first : last + 1]:
            changed = {**row["registers"], **{k: f"{len(v)} bytes" for k, v in row.items() if k.endswith(" writes")}}
            text = ", ".join(f"{name}={value}" for name, value in changed.items()) if row["row"] else "entry state"
            print(f"    {label} row {row['row']:<3} {row['at']:8} {text}".rstrip())


if __name__ == "__main__":
    sys.exit(main())
