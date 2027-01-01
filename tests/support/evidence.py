"""Evidence that claims a proof where there is none, to see whether the checker notices.

The tool itself would not write any of it. Every file is there, the manifest fits, and each answer is the
one that the solver gave. So only a check of the proof itself can turn such a bundle down.
"""

import dataclasses
import functools
import json
import pathlib
from collections import Counter

import toy

from invexalign.alignment.refine import Refined
from invexalign.alignment.search import Candidate
from invexalign.alignment.verify import check
from invexalign.model.contract import HISTORICAL
from invexalign.model.graph import graph_checks, make_graph
from invexalign.model.machine import CONSTANTS_KEY
from invexalign.proof import bundle
from invexalign.proof.aliasing import split
from invexalign.proof.outcome import EQUIVALENT, UNDECIDED, Attempt, Checked, Outcome, Settings
from invexalign.proof.rules import EQUIVALENCE, Rules
from invexalign.smt.solver import Answer, Budget

#: What each claim says, by its name. A contract with conditions at the end would say more.
CLAIMS = bundle.claims(dataclasses.replace(toy.problem().contract, profile=HISTORICAL))


def claim(folder, case, functions, edges, solver, *, invariants=None, ranks=(), answers=None):
    """Write a bundle that calls a graph a proof of equivalence, whatever its obligations say.

    ``answers`` turns the list of obligations into checked ones. Without it, the solver is asked.
    """
    problem, graph = case.problem(*functions), make_graph(edges)
    invariants = dict(invariants or {})
    settings = Settings(solver, budget=Budget(20_000), plan=case.tests, jobs=2)
    checked = (answers or check)(list(Rules(problem, graph, invariants).all(ranks)), settings)
    attempt = Attempt(
        candidate=Candidate(None, 0.0, graph),
        graph=graph,
        refined=Refined(invariants),
        ranks=list(ranks),
        checks=graph_checks(graph, *functions),
        checked=checked,
        profile=problem.contract.profile,
    )
    bundle.write(Outcome(UNDECIDED, "an honest run", "output", problem, settings, attempt=attempt), case, folder)
    edit("result.json", lambda data: data.update(verdict=EQUIVALENT, kind="proof", reason="someone says so"))(folder)
    edit("result.json", status(EQUIVALENCE, "proved"))(folder)
    reseal(folder)
    return checked


def retold(folder, case, functions, attempt, solver, checked):
    """The same for a graph that the verifier went through, with other answers."""
    claim(folder, case, functions, attempt.graph.edges, solver, invariants=attempt.refined.invariants, ranks=attempt.ranks, answers=lambda *_: checked)


def divided(name, layout):
    """Ask the solver everything, but one question in the two parts that a layout makes of it."""

    def parts(obligation):
        return zip(split(obligation, layout), (None, layout), strict=True) if obligation.id == name else [(obligation, None)]

    def answers(obligations, settings):
        asked = [part for obligation in obligations for part in parts(obligation)]
        return [Checked(o, o.text(), settings.solver.run_text(o.text(), settings.budget), layout=held) for o, held in asked]

    return answers


@dataclasses.dataclass
class Memory:
    """A solver that gives the answers it once got from a real one, and leaves some questions open. It asks about anything new."""

    real: object
    answers: dict
    #: The obligations that it has no answer for, by ID.
    open: frozenset = frozenset()
    status: str = "unknown"

    def __getattr__(self, name):
        return getattr(self.real, name)

    def run_text(self, text, budget):
        if text.partition("\n")[0].removeprefix("; ") in self.open:
            return Answer(self.status, 0.0, "reached its time limit")
        if text not in self.answers:
            self.answers[text] = self.real.run_text(text, budget)
        return self.answers[text]


def list_constants(folder):
    """Say of each function that it reads no constants, if an older format has left that out."""
    for side in ("left", "right"):
        edit(f"functions/{side}.json", lambda function: function.setdefault(CONSTANTS_KEY, []))(folder)


def ask_what_is_missing(folder, solver):
    """Put the questions of today that an older proof lacks into its evidence, each with the solver's own answer."""
    saved = bundle.read(folder)
    there = {row["id"] for row in saved.index["obligations"]}
    for obligation in Rules(saved.problem, saved.graph, saved.invariants).all(saved.ranks):
        if {obligation.id, f"{obligation.id}-layout"} & there:
            continue
        text = obligation.text()
        row = bundle.described(obligation, text)
        (folder / "obligations" / row["file"]).write_text(text)
        row["actual"] = solver.run_text(text, Budget()).status
        edit("obligations/index.json", lambda index, row=row: index["obligations"].append(row))(folder)
        edit("result.json", functools.partial(_count, row))(folder)


def _count(row, result):
    counters = result["counters"]
    counters["obligations"][row["kind"]] = counters["obligations"].get(row["kind"], 0) + 1
    counters["obligations that hold"] += row["actual"] == row["expected"]


# ------------------------------------------------------------------ changing it


def edit(name, change):
    """Change one JSON file of a bundle in place."""

    def apply(folder):
        path = pathlib.Path(folder) / name
        data = json.loads(path.read_text())
        change(data)
        path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")

    return apply


def rows(change, wanted):
    """Change the rows of the index that a test picks."""
    return edit("obligations/index.json", lambda data: [change(row) for row in data["obligations"] if wanted(row)])


def status(claim, word):
    """Say something else about one of the claims."""

    def change(data):
        [line] = [line for line in data["claims"] if line["claim"] == CLAIMS[claim]]
        line["status"] = word

    return change


def reseal(folder):
    """What a careful forger would do: make the manifest fit again."""
    path = folder / "manifest.json"
    manifest = json.loads(path.read_text())
    files = (p for p in folder.rglob("*") if p.is_file() and p != path)
    manifest["files"] = {p.relative_to(folder).as_posix(): bundle.digest(p) for p in files}
    path.write_text(json.dumps(manifest))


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
