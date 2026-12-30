#!/usr/bin/env python3
"""Make something wrong on purpose, to see that the right check notices it and says why.

    python3 parity/spoil.py constant TO           another constant in the archived listing of s000-gcc
    python3 parity/spoil.py return TO             the same listing without its last instruction
    python3 parity/spoil.py stale TO              another constant in the program, next to a listing that still shows the old one
    python3 parity/spoil.py edge FROM TO [EDGE]   a proof whose graph lacks an edge, the first one if none is named
    python3 parity/spoil.py contract FROM TO      a proof that says it is about fewer inputs
    python3 parity/spoil.py engine FROM TO        a difference without the runs of an independent engine

The first three copy this folder to TO, without the records of runs. ``python3 TO/manifest.py --check`` then compares the
copy. The others copy the evidence in FROM. Nothing here is clumsy: every query, number and digest is made to fit the
change, as a careful forger would do it, so that no check turns the copy down for a reason that has nothing to do with it.

This file is for demonstrations and tests. Nothing that gives credit reads what it writes.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import pathlib
import shutil
import sys
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "src")]

from invexalign import bundle, image  # noqa: E402
from invexalign.graph import graph_checks, make_graph  # noqa: E402
from invexalign.rules import Rules  # noqa: E402

#: What the checks of the import do not read. Without it a copy is small.
UNUSED = {"__pycache__", "attempts", "baseline", "inventory", "published", "release", "reviewed", "validated"}
#: The comparison whose left side is changed, its program, and the instruction in the words of the archive and in bytes.
CASE, PROGRAM, FUNCTION = "s000-gcc", "tsvc-gcc-O1", "s000"
OLD, NEW = "movl $0x0, %eax", "movl $0x100, %eax"
OLD_CODE, NEW_CODE = bytes.fromhex("b800000000"), bytes.fromhex("b800010000")


class CannotSpoil(SystemExit):
    """What should be changed is not there."""


def need(condition: object, words: str) -> None:
    if not condition:
        raise CannotSpoil(f"spoil: {words}")


# ------------------------------------------------------------ the import


def copied(to: pathlib.Path) -> pathlib.Path:
    """This folder without the records of runs."""
    need(not to.exists(), f"{to} is there already")
    shutil.copytree(HERE, to, ignore=lambda place, names: UNUSED & set(names) if pathlib.Path(place) == HERE else {"__pycache__"} & set(names))
    return to


def listing(to: pathlib.Path, old: str, new: str | None) -> str:
    """Change or remove a row of the left function in the archived listing of ``CASE``. Its first row with that text, or the last one to remove."""
    path = copied(to) / "archive" / f"{CASE}.lst"
    lines = path.read_text().splitlines(keepends=True)
    # The left function comes first, and each function starts with its name.
    starts = [n for n, line in enumerate(lines) if line.startswith(f".{FUNCTION}:")]
    need(len(starts) == 2, f"{path.name} does not have the function {FUNCTION} twice")
    places = [n for n in range(*starts) if lines[n].strip().split("  #")[0].strip() == old]
    need(places, f"{path.name} has no row '{old}'")
    at = places[0] if new else places[-1]
    lines[at : at + 1] = [lines[at].replace(old, new)] if new else []
    path.write_text("".join(lines))
    return f"{path}, line {at + 1}: '{old}' is now {repr(new) if new else 'gone'}"


def stale(to: pathlib.Path) -> str:
    """Change the program itself. The listing next to it keeps showing the old code."""
    path = copied(to) / "binaries" / PROGRAM
    data = bytearray(path.read_bytes())
    found = image.load(bytes(data))
    symbol = found.symbol(FUNCTION)
    code = found.code(symbol)
    need(OLD_CODE in code, f"{FUNCTION} in {path.name} does not have {OLD_CODE.hex(' ')}")
    address = symbol.address + code.index(OLD_CODE)
    segment = found.segment(address)
    at = segment.offset + address - segment.address
    data[at : at + len(OLD_CODE)] = NEW_CODE
    path.write_bytes(data)
    text = path.with_name(f"{PROGRAM}.dis").read_text()
    [shown] = [" ".join(line.split()) for line in text.splitlines() if line.startswith(f"{address:x}:")]
    return f"{path}, address {address:#x}: {OLD_CODE.hex(' ')} is now {NEW_CODE.hex(' ')}. {path.name}.dis still says '{shown}'"


# ----------------------------------------------------------- saved evidence


def reseal(folder: pathlib.Path) -> None:
    """Let the manifest name the files as they are now."""
    path = folder / "manifest.json"
    manifest = json.loads(path.read_text())
    files = (p for p in folder.rglob("*") if p.is_file() and p != path)
    manifest["files"] = {p.relative_to(folder).as_posix(): bundle.digest(p) for p in files}
    path.write_text(json.dumps(manifest))


def edit(path: pathlib.Path, change) -> None:
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def without_edge(folder: pathlib.Path, name: str | None) -> None:
    """The best that a forger can do: a smaller graph, with every query, number and digest made to fit it. Without a name nothing goes."""
    whole = bundle.read(folder)
    graph = make_graph(e for e in whole.graph.edges if whole.graph.edge_name(e) != name)
    alignment = json.loads((folder / "alignment.json").read_text())
    kept = {(tuple(e["left"]), tuple(e["right"])): e for e in alignment["edges"]}
    alignment["edges"] = [
        {**kept[e.left, e.right], "name": graph.edge_name(e), "from": graph.node_name(e.source), "to": graph.node_name(e.target)} for e in graph.edges
    ]
    alignment["nodes"] = {graph.node_name(n): list(n) for n in graph.nodes}
    (folder / "alignment.json").write_text(json.dumps(alignment))
    invariants = json.loads((folder / "invariants.json").read_text())
    invariants["nodes"] = {name: node for name, node in invariants["nodes"].items() if name in alignment["nodes"]}
    renamed = {whole.graph.edge_name(e): graph.edge_name(e) for e in graph.edges}
    for rank in invariants["ranks"]:
        rank["falls"] = {renamed[e]: amount for e, amount in rank["falls"].items() if e in renamed}
        rank["steady"] = [renamed[e] for e in rank["steady"] if e in renamed]
    (folder / "invariants.json").write_text(json.dumps(invariants))
    ranks = [
        dataclasses.replace(r, falls={e: n for e, n in r.falls.items() if e in graph.edges}, steady=tuple(e for e in r.steady if e in graph.edges))
        for r in whole.ranks
    ]
    entries, queries = [], folder / "obligations"
    for path in queries.glob("*.smt2"):
        path.unlink()
    for o in Rules(whole.problem, graph, whole.invariants).all(ranks):
        (queries / f"{o.id}.smt2").write_text(o.text())
        entries.append({**bundle.described(o, o.text()), "actual": o.expect})
    checks = graph_checks(graph, *(p.function for p in whole.problem.parties))
    (queries / "index.json").write_text(json.dumps({**whole.index, "graph checks": checks, "obligations": entries}))
    result = json.loads((folder / "result.json").read_text())
    result["counters"] |= {
        "nodes": len(graph.nodes),
        "edges": len(graph.edges),
        "facts kept": sum(len(node["kept"]) for node in invariants["nodes"].values()),
        "obligations": Counter(entry["kind"] for entry in entries),
        "obligations that hold": len(entries),
    }
    (folder / "result.json").write_text(json.dumps(result))
    reseal(folder)


def narrower(folder: pathlib.Path) -> str:
    """Let a proof be about fewer inputs. It is a right proof then, of a claim that nobody asked about."""
    words, condition, needed = "count is at most 3", "(bvule Rdi #x0000000000000003)", "a count of 15"

    def change(case: dict) -> None:
        contract = case["contract"]
        need("count is at most 15" in contract["assume"] and needed in contract["must_admit"], f"{folder} is not about {CASE}")
        contract["assume"] = {words: condition}
        del contract["must_admit"][needed]

    edit(folder / "case.json", change)
    without_edge(folder, None)
    found = bundle.read(folder)
    edit(folder / "result.json", lambda result: result.update(bundle.subject(found.case, found.problem)))
    reseal(folder)
    return f"the contract says '{words}' instead of 'count is at most 15'. All questions, answers, numbers and digests fit that"


def unwitnessed(folder: pathlib.Path) -> str:
    """Take the runs of every independent engine out of a saved difference. The word that it is confirmed stays."""
    gone: list[str] = []

    def change(witness: dict) -> None:
        need(witness["confirmed"] is True, f"{folder} is not a confirmed difference")
        rows = witness["replayed on"]
        gone.extend(f"{row['side']} in {row['engine']}" for row in rows if row["independent"])
        witness["replayed on"] = [row for row in rows if not row["independent"]]

    edit(folder / "counterexample.json", change)
    reseal(folder)
    need(gone, f"{folder} has no run of an independent engine")
    return f"these runs are gone: {', '.join(gone)}. The file still says that the difference is confirmed"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("change", choices=("constant", "return", "stale", "edge", "contract", "engine"))
    parser.add_argument("folders", nargs="+", type=pathlib.Path, metavar="FOLDER")
    options = parser.parse_args()
    if options.change in ("constant", "return", "stale"):
        need(len(options.folders) == 1, "say where the copy goes, and nothing else")
        [to] = options.folders
        said = stale(to) if options.change == "stale" else listing(to, OLD, NEW) if options.change == "constant" else listing(to, "retq", None)
    else:
        need(len(options.folders) == 2 or (options.change == "edge" and len(options.folders) == 3), "say which evidence, and where the copy goes")
        source, to, *more = options.folders
        need(not to.exists(), f"{to} is there already")
        shutil.copytree(source, to)
        if options.change == "edge":
            whole = bundle.read(to)
            edges = {whole.graph.edge_name(edge) for edge in whole.graph.edges}
            name = str(more[0]) if more else min(edges)
            need(name in edges, f"the edges are {', '.join(sorted(edges))}")
            seen = next(edge["times seen"] for edge in json.loads((source / "alignment.json").read_text())["edges"] if edge["name"] == name)
            without_edge(to, name)
            said = f"the edge {name} is gone, which {seen} test runs took. All questions, numbers and digests fit the smaller graph"
        else:
            said = narrower(to) if options.change == "contract" else unwitnessed(to)
    print(f"spoil: {said}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
