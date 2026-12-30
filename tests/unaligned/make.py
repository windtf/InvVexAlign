"""Wrote the bundles next to this file. It needs a tree whose code had fault R10, because today's writer refuses them.

    git worktree add --detach /tmp/before b49470e3f1b737ee591e775efa38e1f14859d17f68ffab46ed2e0ff50e49dd5f
    cp -r tests/unaligned /tmp/before/tests/
    cd /tmp/before && PYTHONPATH=src:tests python tests/unaligned/make.py second

The same with 3c0375c129e2c1b26c59370b9be8ffba927670d3afd52e1197de93f0f39c2ae8 and ``first`` writes the ones in the
first format, and with 61b8c05b7389708ff181c810e3cf0fa1b4a3ae16c1f586068714f11055ddfb56 and ``parity`` the one about a
comparison of the paper, which the tests of the benchmark runner put into an attempt. With
68883db19e65218577cbbeac79a3f44f4a478938fa10809b9dfcca751291bd65 and ``third`` come the ones in the third format. That
version of the tool also knows signals and AVX, so some of them are about functions that only it can compare. With the
same commit, ``parity third`` writes the one about a comparison of the paper in that format.

The solver has given every answer in them, and the old writer has written every file. In ``no-beginning`` and
``path-left-out``, and in the first format, somebody who wants to be believed has changed the verdict or the claims
afterwards and made the manifest fit again. In all the others nothing was changed.

    whole              a finished proof, as the tool found it
    no-graph           only the questions that need no graph, and the verdict of a proof
    no-beginning       the finished proof without the edges that leave the start
    path-left-out      the finished proof without one of the ways on from a loop
    open-termination   the finished proof without the number that falls, and without the claim that both functions return
"""

import dataclasses
import json
import pathlib
import shutil
import sys

from invexalign import bundle
from invexalign.case import load
from invexalign.graph import END, START, Graph, graph_checks, make_graph
from invexalign.lift import versions
from invexalign.rules import Rules
from invexalign.run import run
from invexalign.solver import find_bitwuzla
from invexalign.verify import EQUIVALENT, Outcome, check

HERE = pathlib.Path(__file__).resolve().parent
CASES = HERE.parents[1] / "cases"
#: The case files stand outside the bundles. The strict ones are among the project's first 40 cases.
STRICT = {"one-bit": CASES / "mix-one-bit.toml", "same": CASES / "mix-x86.toml", "loops": CASES / "bitflip-x86.toml"}
HISTORICAL = {f"{name}-historical": HERE / "cases" / f"{name}-historical.toml" for name in STRICT}
PARITY = {"s000-gcc": HERE.parents[1] / "parity" / "cases" / "s000-gcc.toml"}
LATER = {name: HERE / "cases" / f"{name}.toml" for name in ("loops-historical", "signals-historical", "signals-same-historical", "avx", "avx-same")}
ERAS = {"first": STRICT, "second": STRICT | HISTORICAL, "third": STRICT | LATER}


def write(folder, case, outcome):
    shutil.rmtree(folder, ignore_errors=True)
    bundle.write(outcome, case, folder, versions())
    print(folder.name, outcome.verdict, len(list((folder / "obligations").glob("*.smt2"))), "questions")


def believed(folder):
    """The first writer gave such a run the verdict of a proof, but no claims. Say that all of them were proved."""
    result = json.loads((folder / "result.json").read_text())
    for line in result["claims"]:
        line["status"] = "proved"
    (folder / "result.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    manifest = json.loads((folder / "manifest.json").read_text())
    manifest["files"]["result.json"] = bundle.digest(folder / "result.json")
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n")


def without_a_graph(case, found, solver):
    """What a run knows before it has a graph, with the verdict of a finished proof."""
    rules = Rules(found.problem, Graph(()), {})
    checked = check(list(rules.all()), found.settings)
    assert all(c.holds for c in checked)
    return Outcome(EQUIVALENT, "every obligation holds", "proof", found.problem, found.settings, preliminary=checked)


def lessened(folder, case, found, solver, edges):
    """The proof that was found, without some of the edges of its graph. All other questions are asked again."""
    import evidence

    attempt = found.attempt
    graph = make_graph(edges)
    kept = {node: facts for node, facts in attempt.refined.invariants.items() if node in graph.nodes}
    ranks = [dataclasses.replace(rank, falls={e: by for e, by in rank.falls.items() if e in edges}) for rank in attempt.ranks]
    functions = [party.function for party in found.problem.parties]
    shutil.rmtree(folder, ignore_errors=True)
    checked = evidence.claim(folder, case, functions, edges, solver, invariants=kept, ranks=ranks)
    print(folder.name, [str(c) for c in checked if not c.holds], graph_checks(graph, *functions))


def main(era, ending=""):
    solver = find_bitwuzla()
    if era == "parity":
        for name, path in PARITY.items():
            case = load(path)
            write(HERE / "parity" / "-".join((name, "no-graph", *([ending] if ending else []))), case, without_a_graph(case, run(case, solver, jobs=3), solver))
        return
    for name, path in ERAS[era].items():
        case = load(path)
        found = run(case, solver, jobs=3)
        write(HERE / f"{era}-{name}-no-graph", case, without_a_graph(case, found, solver))
        if era == "first":
            believed(HERE / f"{era}-{name}-no-graph")
        if found.verdict != EQUIVALENT or era == "first":
            continue
        write(HERE / f"{era}-{name}-whole", case, found)
        if not name.startswith("loops") or (era, name) == ("third", "loops-historical"):
            continue
        attempt = found.attempt
        lessened(HERE / f"{era}-{name}-no-beginning", case, found, solver, [e for e in attempt.graph.edges if e.source != START])
        # The way on that a run takes when there is nothing left to do.
        [last] = [e for e in attempt.graph.edges if e.source != START and e.target == END and e.source != e.target][:1]
        lessened(HERE / f"{era}-{name}-path-left-out", case, found, solver, [e for e in attempt.graph.edges if e != last])
        endless = dataclasses.replace(attempt, ranks=[], checked=[c for c in attempt.checked if c.obligation.kind != "rank"])
        if (era, name) == ("second", "loops"):
            write(HERE / f"{era}-{name}-open-termination", case, dataclasses.replace(found, attempt=endless))


if __name__ == "__main__":
    main(*sys.argv[1:])
