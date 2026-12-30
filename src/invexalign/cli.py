"""The ``aligncheck`` command.

Exit status of ``verify``: 0 for EQUIVALENT, 1 for DIFFERENT, 2 for UNKNOWN, and
3 if there is no verdict at all because the case or the setup is wrong.

Exit status of ``recheck`` and ``replay``: 0 if the saved result holds, 1 if it does
not, 2 for a difference that nothing here can confirm, and 3 if there was nothing to check.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import traceback
from collections import Counter
from collections.abc import Sequence
from itertools import zip_longest

from . import __version__
from .bundle import FAULT, Bundle, BundleError, aside, claims, damaged, digest, read, write
from .case import CaseError, load
from .confirm import AGREES, DISAGREES, shown, unwatched
from .contract import Party
from .engines import ENGINES
from .graph import START
from .journal import JournalError
from .outcome import DIFFERENT, EQUIVALENT
from .recheck import recheck
from .replay import replay
from .rules import TERMINATION
from .solver import Solver, SolverMissing, find_bitwuzla, find_z3
from .traces import Contrast

STATUS = {EQUIVALENT: 0, DIFFERENT: 1}
UNDECIDED_STATUS, ERROR_STATUS = 2, 3


def main(arguments: Sequence[str] | None = None) -> int:
    options = _parser().parse_args(arguments)
    try:
        return options.run(options)
    except (CaseError, BundleError, JournalError, SolverMissing, LiftMissing) as problem:
        print(f"aligncheck: {problem}", file=sys.stderr)
        return ERROR_STATUS
    except BrokenPipeError:  # whoever read the output has seen enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return ERROR_STATUS
    except Exception:  # Python would end with status 1, and that means DIFFERENT
        traceback.print_exc()
        print("aligncheck: this is a fault in the tool or in a library, and no verdict", file=sys.stderr)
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
    one.add_argument("--timeout", type=float, metavar="SECONDS", help="time limit per proof query in the first step of the search, instead of the case's own")
    one.add_argument("--steps", type=int, metavar="N", help="how often the search may go on with larger limits, counting the first time (default: 2)")
    one.add_argument("--within", type=float, metavar="SECONDS", help="begin no further proof attempt after this time")
    one.add_argument(
        "--journal", type=pathlib.Path, metavar="FILE", help="write down every answer of the solver, and go on from the file if an earlier run was stopped"
    )
    one.add_argument("--native", action="store_true", help="also replay a difference on this processor (only for binaries you trust)")
    one.add_argument("--quiet", action="store_true", help="print only the verdict")
    one.set_defaults(run=_verify)

    two = commands.add_parser("recheck", parents=[solving], help="check a saved result again, without angr")
    two.add_argument("folder", type=pathlib.Path)
    two.add_argument("--case", type=pathlib.Path, metavar="FILE", help="the case that the bundle has to be about, because a bundle can only name its own")
    two.add_argument("--regenerate", action="store_true", help="also lift the binaries again and run a difference again (needs angr and unicorn)")
    two.add_argument("--native", action="store_true", help="also run a difference on this processor (only for binaries you trust)")
    two.add_argument("--report", type=pathlib.Path, metavar="FILE", help="also write what the check found as JSON")
    two.set_defaults(run=_recheck)

    three = commands.add_parser("replay", help="run a saved input again")
    three.add_argument("file", type=pathlib.Path, help="a counterexample.json, or a fault.json")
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
        from .lift import versions
        from .run import run
    except ImportError as missing:
        raise LiftMissing(f"reading binaries needs angr ({missing}). Run `make setup`, or install invexalign[lift].") from missing
    outcome = run(
        case,
        solver,
        second=second,
        jobs=options.jobs,
        timeout_ms=None if options.timeout is None else max(1, round(options.timeout * 1000)),
        steps=None if options.steps is None else max(1, options.steps),
        seconds=options.within,
        journal=options.journal,
        engines=_engines(options),
        note=(lambda _: None) if options.quiet else (lambda text: print(f"  {text}", file=sys.stderr)),
    )
    folder = options.out or pathlib.Path("runs") / case.name
    write(outcome, case, folder, versions())
    print(f"{outcome.verdict}: {outcome.reason}")
    if outcome.verdict == DIFFERENT:
        for line in unwatched(outcome.counterexample.replays):
            print(f"still open: {line}")
    for example in outcome.unconfirmed:
        contrast = str(example.mismatch) if isinstance(example.mismatch, Contrast) else ""
        print(f"still open: {aside(example.pair.sample.id, contrast, example.doubt)}")
    if not options.quiet:
        if outcome.attempt and outcome.verdict == EQUIVALENT:
            print(f"termination: {'proved' if outcome.attempt.terminates else 'not proved'}")
        if outcome.contrast:
            print(f"finding: {outcome.contrast.mismatch}, see {FAULT}")
            for line in [] if outcome.contrast.doubt else unwatched(outcome.contrast.replays):
                print(f"  still open: {line}")
        print(f"evidence: {folder} ({sum(outcome.seconds.values()):.1f} s)")
    return STATUS.get(outcome.verdict, UNDECIDED_STATUS)


# ------------------------------------------------------------------- recheck


def _recheck(options: argparse.Namespace) -> int:
    solver, second = _solvers(options)
    lifter = None
    if options.regenerate:
        try:
            from .lift import IMAGE_BASES, lift
        except ImportError as problem:
            raise LiftMissing(f"--regenerate needs angr ({problem})") from problem

        def lifter(bundle, side):  # type: ignore[no-untyped-def]
            entry, base = getattr(bundle.case, side), IMAGE_BASES[side == "right"]
            # Another version may have begun more blocks than this one would. That does not change what the function does.
            saved = bundle.problem.parties[side == "right"].function
            return lift(bundle.folder / "functions" / f"{side}.bin", entry.symbol, entry.abi, base, bundle.case.contract, saved.beginnings())

    engines = _engines(options) if options.regenerate or options.native else ["lifted"]
    asked = load(options.case) if options.case else None
    report = recheck(options.folder, solver, case=asked, second=second, jobs=options.jobs, lifter=lifter, engines=engines)
    if options.report:
        manifest = options.folder / "manifest.json"
        about = {
            "bundle sha256": digest(manifest) if manifest.is_file() else None,
            "case sha256": digest(options.case) if options.case else None,
            "solver": {"name": solver.name, "version": solver.version, "sha256": digest(pathlib.Path(solver.path))},
        }
        options.report.write_text(json.dumps({**about, **report.to_json()}, indent=1) + "\n")
    for problem in report.problems:
        print(f"  {problem}")
    if not report.accepted:
        print(f"REJECTED: {options.folder} does not support its verdict")
        return 1
    print(f"ACCEPTED: {report.verdict}")
    print(f"  {report.reproduced} of {report.queries} questions got the recorded answer from {solver.name} {solver.version}")
    if report.verdict == EQUIVALENT:
        print(f"  {report.discharged} of {report.queries} obligations hold. All were worked out again from the block semantics, the graph and the invariants")
        for claim, lacks in report.lacking.items():
            print(f"  {claim}: {'proved' if not lacks else f'not proved, because {lacks[0]}'}")
    for name in report.added:
        print(f"  {name} was not asked when this bundle was written, and holds")
    print(f"  the question is {f'the one of {options.case}' if report.pinned else 'the one that the bundle names (use --case to name it yourself)'}")
    print(f"  the binaries were {'lifted again and gave the same semantics' if report.regenerated else 'not lifted again (use --regenerate for that)'}")
    if report.contrast:
        print(f"  on the input in {FAULT} {report.contrast}. {f'UNCONFIRMED: {report.contrast_doubt}' if report.contrast_doubt else 'Confirmed on both sides'}")
        for line in report.contrast_open:
            print(f"  STILL OPEN about it: {line}")
    for line in report.open:
        print(f"  STILL OPEN: {line}")
    for line in report.unseen:
        print(f"  NOT RUN: {line}")
    if report.doubt:
        print(f"  UNCONFIRMED: the lifted functions differ as recorded, but {report.doubt}")
        return UNDECIDED_STATUS
    if report.verdict == DIFFERENT:
        print("  the difference was run again and confirmed on both sides")
    return 0


# -------------------------------------------------------------------- replay


def _replay(options: argparse.Namespace) -> int:
    if not options.file.is_file():
        raise BundleError(f"cannot read {options.file}")
    bundle, again = replay(options.file, _engines(options))
    saved = again.saved
    print("inputs: " + ", ".join(f"{name} = {value}" for name, value in saved["inputs"].items()))
    contents = saved["contents"] if isinstance(saved["contents"], dict) else {"buffer": saved["contents"]}
    for name, data in contents.items():
        if data:
            print(f"{name}: {data}")
    for line in again.replays:
        output = shown(bundle.problem, again.sample, line.output) if line.output and not line.conflict else None
        mark = "" if output is None else "  as recorded" if output == saved[line.side]["output"] else "  NOT AS RECORDED"
        result = {AGREES: json.dumps(output), DISAGREES: line.conflict}.get(line.result, f"skipped: {line.detail}")
        print(f"  {line.side:5} on {line.engine:8} {result}{mark}")
    for problem in again.problems:
        print(f"  {problem}")
    if difference := saved.get("first difference"):
        what = f"{difference['what']} is {difference['left']} on the left and {difference['right']} on the right"
    else:
        what = saved["contrast"]
    if again.problems:
        print(f"REJECTED: {options.file} does not show this {'difference' if difference else 'finding'}")
        return 1
    if again.doubt:
        print(f"not confirmed: {what} when lifted, but {again.doubt}")
        return UNDECIDED_STATUS
    print(f"reproduced: {what}")
    for line in again.open:
        print(f"still open: {line}")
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
    print("(this shows what the bundle says, and `aligncheck recheck` finds out whether it is right)")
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
            _show_edge(entry, traces, bundle.problem.parties if options.edge else ())
    if options.edge:
        _show_questions(bundle, options.edge)
    if not options.edge and {"claim": claims(bundle.problem.contract)[TERMINATION], "status": "proved"} in bundle.result["claims"]:
        print("\nboth functions return, because every loop runs out:")
        for rank in bundle.ranks:
            for edge, amount in rank.falls.items():
                print(f"  along {bundle.graph.edge_name(edge)}, {rank.terms[edge.source][0]} falls{f' by {amount}' if amount else ''}")
    if not options.edge and bundle.result.get("assumptions"):
        print("\nall of this takes for granted:")
        for text in bundle.result["assumptions"]:
            print(f"  {text}")
    return 0


def _show_edge(entry: dict, traces: dict, parties: Sequence[Party]) -> None:
    """The way of both functions along an edge. With the parties, it also says which instructions run on it."""
    print(f"\n{entry['name']}, {entry['from']} to {entry['to']}, seen {entry['times seen']} times in training")
    for side, label, party in zip_longest(("left", "right"), "LR", parties):
        path = entry[side]
        print(f"  {label} takes {len(path) - 1} {'block' if len(path) == 2 else 'blocks'}: {' '.join(path)}")
        for condition in entry["conditions"][side]:
            print(f"    when {condition}")
        # The block at the end of the path runs along the next edge.
        for place, times in Counter(path[:-1]).items() if party else ():
            block = party.function.blocks.get(place)
            for number, (at, text) in enumerate(block.instructions if block else ()):
                again = f" ({times} times)" if times > 1 and not number else ""
                print(f"    {at:8} {text}{again}")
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


def _show_questions(bundle: Bundle, edge: str) -> None:
    """What the proof had to show about an edge, and what the solver said to each of these questions."""
    rows = [row for row in bundle.index["obligations"] if row["about"].get("edge") == edge]
    if rows:
        print(f"  the proof asks {len(rows)} questions about it, in {bundle.folder / 'obligations'}:")
    width = max((len(row["file"]) for row in rows), default=0)
    for row in rows:
        print(f"    {row['file']:{width}} needs {row['expected']}, got {row['actual']}: {row['purpose']}")


if __name__ == "__main__":
    sys.exit(main())
