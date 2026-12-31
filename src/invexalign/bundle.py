"""The evidence a run leaves behind, and reading it back.

result.json          verdict, claims, assumptions, versions, counters
case.json            the case as it was read
functions/           what each block does, as lifted, plus the binaries
traces/              every concrete run: training, held-out, blind, and found by the solver
alignment.json       the graph, its predicate, examples, rejected candidates
alignment.svg        a picture of the graph
invariants.json      facts kept and dropped at each node, and the ranks
obligations/         one .smt2 file per query, and index.json
counterexample.json  an input on which the functions leave different results, and who confirms it
unconfirmed-1.json   another input of this kind that nobody has confirmed, and why
fault.json           an input on which a fault stops only one of them, or both with different signals
manifest.json        a SHA-256 for every file above
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import pathlib
import platform
import shutil
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from . import __version__
from .case import Case, from_mapping
from .confirm import SIDES, conflict, replay_to_json, shown, unwatched
from .contract import ASSUMED, HISTORICAL, STRICT, Contract, Fact, Problem
from .graph import END, START, Edge, Graph, Node, explore, make_graph
from .journal import digest, source_digest
from .machine import CONSTANTS_KEY, STACK, Check, Function, Open
from .outcome import DIFFERENT, EQUIVALENT, Attempt, Checked, Counterexample, Outcome, Proof
from .picture import draw
from .rules import EQUIVALENCE, SAFETY, TERMINATION, Invariants, Obligation, Rank, Rules
from .smtlib import Printer, Reader, logic_of, operations
from .solver import peak_memory
from .terms import HeapValue, Term, show, var
from .traces import BLIND, HELD_OUT, Contrast, Mismatch, ending_of, extent, memory_to_json, pair_to_json, public_memory, rule_to_json

SCHEMA = 6
#: Older bundles can be read, too. Those of version 1 may lack the machine code of the functions, the contract's
#: profile, and some of what a counterexample starts from. Those of version 2 do not say whether the search had help.
#: Only since version 4 does a verdict other than EQUIVALENT say which inputs were left in doubt, also if there is none.
#: Only since version 5 does a bundle list the operations without a meaning, and the steps of the search.
SCHEMAS = (1, 2, 3, 4, 5, 6)
FIRST_SCHEMA_WITH_HISTORICAL_CONTRACTS, FIRST_SCHEMA_THAT_ALWAYS_LISTS_CONSTANTS = 2, 6

#: The input that the verdict rests on, if the two functions leave different results, and one that a fault ends on one side only.
COUNTEREXAMPLE, FAULT = "counterexample.json", "fault.json"


def claims(contract: Contract) -> dict[str, str]:
    """The claims that a bundle makes under a contract, by name, and what each of them says."""
    then = f", and these conditions hold at the end: {'; '.join(text for text, _ in contract.ensure)}" if contract.ensure else ""
    found = {
        EQUIVALENCE: f"if either function returns, the other returns too, with the same observable result{then}",
        SAFETY: "both functions access only the memory that the contract names, and nothing faults",
        TERMINATION: "both functions return",
    }
    if contract.profile != HISTORICAL:  # the safety of all accesses is part of the first claim then
        del found[SAFETY]
    return found


def abstract(problem: Problem) -> list[str]:
    """The operations of both functions that have no meaning in a proof. Without any, its semantics are exact."""
    return [operation.name for operation in operations(*(term for party in problem.parties for term in party.function.terms))]


def model(problem: Problem) -> Iterator[str]:
    """What a verdict rests on besides the contract in the case file."""
    events = [e for p in problem.parties for b in p.function.blocks.values() for e in b.events]
    yield "The lifted semantics in functions/ describe what the processor does for these instructions."
    yield "Code is immutable, and the image is loaded at the address recorded in functions/."
    if unseen := sorted(problem.contract.unseen):
        yield f"Neither function gets {' or '.join(unseen)}. The claim is about every value that the contract allows."
    if needed := sorted({name for p in problem.parties for name in p.function.features}):
        yield f"The processor has {' and '.join(needed)}. One without would stop at some instructions, and might take others for something else."
    for party in problem.parties:
        if places := {address + i for first in (party.function.constants, party.function.tables) for address, data in first for i in range(len(data))}:
            yield f"{party.label} reads up to {len(places)} bytes of constants in its own image. They hold what the file says, and nothing writes to them."
    if problem.contract.profile == HISTORICAL:
        yield "No access faults because of where it goes. Whether both functions stay in the named memory is a separate claim."
        if any(isinstance(e, Check) and not e.granted for e in events):
            yield "A misaligned operand or a division without a result stops a function. That has to happen to both or to neither, with the same signal."
        if problem.contract.shared_stack:
            yield "Both functions start with the same stack pointer, and their stack is public memory like any other."
        else:
            yield "The stack frame of each function is an array of its own, apart from public memory, whatever the stack pointer is."
        if not problem.contract.compares_memory:
            yield "Nobody looks at memory afterwards. Only the results in registers are compared."
        if problem.contract.before_return:
            yield "Each function ends just before its return instruction. Where that would go is not part of the claim, and may well be nowhere."
    elif any(isinstance(e, Check) for e in events):
        yield "The named memory and the stacks are ordinary memory: a valid access does not fault, unless its instruction needs an aligned address."
    else:
        yield "The buffer and the stacks are ordinary memory: valid accesses do not fault, at any alignment."
    for party in problem.parties:
        if party.abi.exceptions:
            yield f"{party.label} may change {' and '.join(party.abi.exceptions)}, which its calling convention tells a function to preserve."
    if segments := sorted({"fs", "gs"} & {name for p in problem.parties for name in p.function.used}):
        yield f"The segment of {' and that of '.join(segments)} may start anywhere, but at the same address for both functions."
    if any(isinstance(e, Open) for e in events):
        yield "Where the processor's manual leaves a result open, nothing is known about it, and each time it may be another one."
    if unknown := abstract(problem):
        names = ", ".join(unknown)
        yield f"All that a proof knows about {names} is that equal operands and rounding modes give equal results, and the laws that a query states."
    yield "Nothing else runs: no other thread, signal or device touches the memory or the registers."
    yield "Timing, what memory holds after a fault, and other side channels are not compared."


class BundleError(ValueError):
    """The evidence is missing, altered or not understood."""


# ------------------------------------------------------------------- writing


def write(outcome: Outcome, case: Case, folder: pathlib.Path, versions: Mapping[str, str] | None = None) -> None:
    """Write all the evidence for one run, replacing an earlier bundle."""
    if outcome.verdict == EQUIVALENT and case.memory.mode != "symbolic":
        raise AssertionError("the bounded memory mode cannot prove equivalence")
    if outcome.verdict == EQUIVALENT and (lacking := proof_of(outcome).lacks(EQUIVALENCE)):
        raise AssertionError(f"this is no proof of equivalence: {lacking[0]}")
    if folder.exists() and any(folder.iterdir()) and not (folder / "manifest.json").is_file():
        raise BundleError(f"{folder} is not empty and is not an earlier result, so it is left alone")
    scratch = folder.with_name(folder.name + ".partial")
    shutil.rmtree(scratch, ignore_errors=True)
    scratch.mkdir(parents=True)
    problem = outcome.problem

    _save(scratch / "case.json", case.source)
    for side, party in zip(SIDES, problem.parties, strict=True):
        _save(scratch / "functions" / f"{side}.json", party.function.to_json())
        binary = getattr(case, side).binary
        if binary.is_file():
            shutil.copyfile(binary, scratch / "functions" / f"{side}.bin")
    for split in dict.fromkeys(p.sample.split for p in outcome.pairs):
        path = scratch / "traces" / f"{split.replace(' ', '-')}.jsonl"
        path.parent.mkdir(exist_ok=True)
        lines = (json.dumps(pair_to_json(problem, p)) for p in outcome.pairs if p.sample.split == split)
        path.write_text("\n".join(lines) + "\n")

    attempt = outcome.attempt
    _save(scratch / "alignment.json", _alignment(outcome))
    if attempt is not None:
        (scratch / "alignment.svg").write_text(draw(attempt.graph, problem, attempt.refined.invariants))
        _save(scratch / "invariants.json", _invariants(problem, attempt))
    _obligations(scratch / "obligations", attempt.checked if attempt else outcome.preliminary, outcome)
    faults = {FAULT: outcome.contrast} if outcome.contrast else {}
    for name, example in {**_examples(outcome), **faults}.items():
        _save(scratch / name, _example(name, example, problem, case))
    _save(scratch / "result.json", _result(outcome, case, versions or {}))
    _save(scratch / "manifest.json", manifest(scratch, case))
    if folder.exists():
        shutil.rmtree(folder)
    scratch.rename(folder)


def _save(path: pathlib.Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def manifest(folder: pathlib.Path, case: Case) -> dict:
    """Ties the evidence to the binaries, the contract and the graph."""
    files = sorted(p for p in folder.rglob("*") if p.is_file() and p.name != "manifest.json")
    return {
        "schema": SCHEMA,
        "tool": f"invexalign {__version__}",
        "case": case.name,
        "binaries": {"left": case.left.sha256, "right": case.right.sha256},
        "files": {p.relative_to(folder).as_posix(): digest(p) for p in files},
    }


def _flat(term: Term) -> str:
    return Printer(()).text(term)


def _alignment(outcome: Outcome) -> dict:
    attempt, problem = outcome.attempt, outcome.problem
    tried = [{"predicate": c.text, "score": round(c.score, 4), "outcome": c.outcome} for c in outcome.candidates]
    if attempt is None:
        return {"predicate": None, "nodes": {}, "edges": [], "tried": tried}
    graph = attempt.graph
    examples: dict = {edge: [] for edge in graph.edges}
    for pair, exploration in attempt.candidate.explored:
        for edge, (i, j), (k, l) in exploration.moves:
            examples[edge].append({"test": pair.sample.id, "left rows": [i, k], "right rows": [j, l]})
    edges = []
    for edge in graph.edges:
        guards = [[show(a.term) for a in Rules(problem, graph, {}).follows(r, p)] for r, p in zip(problem.runners, (edge.left, edge.right), strict=True)]
        edges.append(
            {
                "name": graph.edge_name(edge),
                "from": graph.node_name(edge.source),
                "to": graph.node_name(edge.target),
                "left": list(edge.left),
                "right": list(edge.right),
                "conditions": {"left": guards[0], "right": guards[1]},
                "times seen": len(examples[edge]),
                "examples": examples[edge][:4],
            }
        )
    return {
        "predicate": attempt.candidate.text,
        "nodes": {graph.node_name(n): list(n) for n in graph.nodes},
        "edges": edges,
        "walks": _walks(outcome, graph),
        "simplification": attempt.candidate.history,
        "tried": tried,
    }


def _walks(outcome: Outcome, graph: Graph) -> dict[str, dict]:
    """How the graph describes the runs that it was not made from, or that it does not."""
    found: dict[str, dict] = {}
    for pair in outcome.pairs:
        if pair.sample.split in (HELD_OUT, BLIND):
            walk = [graph.edge_name(edge) for edge, _, _ in explore(graph, *pair.paths).walk]
            found.setdefault(pair.sample.split, {})[pair.sample.id] = walk or None
    return found


def _invariants(problem: Problem, attempt: Attempt) -> dict:
    graph = attempt.graph
    refined = attempt.refined
    reached: Counter[Node] = Counter()
    for _, exploration in attempt.candidate.explored:
        reached.update(node for node, _ in exploration.visits)

    def plain(facts: Iterable[Fact]) -> list[dict]:
        return [{"kind": f.kind, "text": f.text, "term": _flat(f.term)} for f in facts]

    nodes = {}
    for node, facts in refined.invariants.items():
        nodes[graph.node_name(node)] = {
            "locations": list(node),
            "learned from": f"{reached[node]} pairs of states in {len(attempt.candidate.explored)} test runs",
            "kept": plain(facts),
            "implied": [{"kind": d.fact.kind, "text": d.fact.text} for d in refined.implied if d.node == node],
            "dropped": [{"kind": d.fact.kind, "text": d.fact.text, "reason": d.reason} for d in refined.dropped if d.node == node],
        }
    ranks = [
        {
            "terms": {graph.node_name(n): {"text": text, "term": _flat(term)} for n, (text, term) in rank.terms.items()},
            "falls": {graph.edge_name(e): amount for e, amount in rank.falls.items()},
            "steady": [graph.edge_name(e) for e in rank.steady],
        }
        for rank in attempt.ranks
    ]
    return {
        "everywhere": plain(problem.everywhere),
        "at entry": plain(problem.at_entry),
        "at exit": plain(problem.at_exit),
        "nodes": nodes,
        "ranks": ranks,
    }


def described(obligation: Obligation, text: str) -> dict:
    """What the index says about a question, apart from its answers. All of it follows from the rules."""
    return {
        "id": obligation.id,
        "file": f"{obligation.id}.smt2",
        "sha256": hashlib.sha256(text.encode()).hexdigest(),
        "logic": logic_of(*(a.term for a in obligation.assertions)),
        "kind": obligation.kind,
        "purpose": obligation.purpose,
        "about": dict(obligation.refs),
        "expected": obligation.expect,
    }


#: What a row of the index can say besides. These are answers, and the checker asks for its own.
ANSWERS = frozenset({"actual", "detail", "seconds", "layout", "second solver"})


def _obligations(folder: pathlib.Path, checked: list[Checked], outcome: Outcome) -> None:
    folder.mkdir()
    settings = outcome.settings
    entries = []
    for item in checked:
        said = described(item.obligation, item.text)
        (folder / said["file"]).write_text(item.text)
        entry = {**said, "actual": item.answer.status, "detail": item.answer.detail, "seconds": round(item.answer.seconds, 4)}
        if item.layout is not None:
            entry["layout"] = item.layout.to_json()
        if item.second is not None:
            entry["second solver"] = {"actual": item.second.status, "seconds": round(item.second.seconds, 4)}
        entries.append(entry)
    solver = settings.solver
    budget = getattr(outcome.attempt, "budget", settings.budget)  # A second run may give the solver more than the settings say.
    index = {
        "solver": {"name": solver.name, "version": solver.version, "options": list(solver.options)},
        "second solver": {"name": settings.second.name, "version": settings.second.version} if settings.second else None,
        "budget": {"timeout_ms": budget.timeout_ms, "memory_mb": budget.memory_mb},
        "graph checks": outcome.attempt.checks if outcome.attempt else {},
        "obligations": entries,
    }
    _save(folder / "index.json", index)


def _examples(outcome: Outcome) -> dict[str, Counterexample]:
    """The files about inputs on which the lifted functions leave different results."""
    first = {COUNTEREXAMPLE: outcome.counterexample} if outcome.counterexample else {}
    return first | {f"unconfirmed-{number}.json": example for number, example in enumerate(outcome.unconfirmed, start=1)}


def _example(name: str, example: Counterexample, problem: Problem, case: Case) -> dict:
    """Everything that it takes to run an input again, and what came out."""
    sample, what = example.pair.sample, example.mismatch
    sides = {}
    for side, party, trace in zip(SIDES, problem.parties, (example.pair.left, example.pair.right), strict=True):
        first = trace.snapshots[0]
        sides[side] = {
            "binary": getattr(case, side).binary.name,
            "sha256": getattr(case, side).sha256,
            "symbol": party.function.symbol,
            "registers at entry": {name: hex(first.registers[name]) for name in party.abi.registers},
            "return address": hex(example.pair.ghosts[str(party.return_address.param)]),  # type: ignore[arg-type]
            "every other stack byte": rule_to_json(first.memory[STACK].background),  # type: ignore[arg-type]
            "output": shown(problem, sample, ending_of(problem, party, trace)),  # type: ignore[arg-type]
        }
    memory = public_memory(problem, sample)
    unseen = {r.name: extent(r, sample.inputs) for r in problem.contract.regions if r.name not in sample.contents}
    return {
        "schema": SCHEMA,
        "test": sample.id,
        "inputs": {name: hex(value) for name, value in sample.inputs.items()},
        **memory_to_json(sample),
        **({"regions not shown": {name: sum_up(memory, place) for name, place in unseen.items()}} if unseen else {}),
        **sides,
        **({"contrast": str(what)} if isinstance(what, Contrast) else {"first difference": difference_to_json(what)}),
        "confirmed": not example.doubt,
        **({"not confirmed because": example.doubt} if example.doubt else {"still open": unwatched(example.replays)}),
        "replayed on": [replay_to_json(problem, sample, r) for r in example.replays],
        "replay": f"aligncheck replay {name}",
    }


def sum_up(memory: HeapValue, place: range) -> dict:
    """Stands for the bytes of a region that is too large to write out. They follow from the rest of the file."""
    return {"bytes": len(place), "sha256": hashlib.sha256(bytes(memory[address % 2**64] for address in place)).hexdigest()}


def difference_to_json(mismatch: Mismatch) -> dict:
    address = hex(mismatch.address) if mismatch.address is not None else None
    return {"what": mismatch.what, "address": address, "left": hex(mismatch.left), "right": hex(mismatch.right)}


def findings(contrast: str, confirmed: bool) -> list[dict]:
    """What a run has shown besides its verdict: how two runs on one input ended differently because of a fault."""
    return [{"kind": "signal contrast", "file": FAULT, "what": contrast, "confirmed": confirmed}]


def aside(test: str, contrast: str, doubt: str) -> str:
    """What to say about an input that is in doubt and that no verdict rests on. ``contrast`` is how a fault ended its runs, if one did."""
    what = f"on the input {test} {contrast}" if contrast else f"the functions differ on the input {test} as well"
    return f"{what}, but {doubt}"


def claimed(verdict: str, proof: Proof, contract: Contract) -> list[dict]:
    """The claims, and what became of each. If the verdict is not EQUIVALENT, nothing is claimed about a part of the proof."""

    def status(name: str) -> str:
        if verdict == EQUIVALENT:
            return "not proved" if proof.lacks(name) else "proved"
        return "refuted" if (verdict, name) == (DIFFERENT, EQUIVALENCE) else "not proved"

    return [{"claim": text, "status": status(name)} for name, text in claims(contract).items()]


def subject(case: Case, problem: Problem) -> dict:
    """What was compared, and what any verdict takes for granted. All of it follows from the case and the two functions."""
    strict = problem.contract.profile != HISTORICAL
    assumed = [a.note for a in (problem.assumptions() if strict else problem.premises())]
    assumed += [fact.text for fact in (*problem.everywhere, *problem.at_entry) if fact.kind == ASSUMED]
    assumed += [f"contract: {text}" for text in problem.contract.left_out]
    further = [a.note for a in problem.assumptions() if a.note not in assumed]
    return {
        "case": case.name,
        "title": case.title,
        "contract profile": problem.contract.profile,
        "assistance": case.assistance,
        "assumptions": [*assumed, *model(problem)],
        "abstract operations": abstract(problem),
        **({"further assumptions of the claims about memory": further} if further else {}),
        "functions": {
            side: {
                "symbol": p.function.symbol,
                "isa": p.function.isa,
                "abi": p.abi.name,
                "sha256": getattr(case, side).sha256,
                "unsupported": list(p.function.unsupported),
                **({"refused": p.function.refused()} if p.function.refusals else {}),
                "notes": list(p.function.notes),
            }
            for side, p in zip(SIDES, problem.parties, strict=True)
        },
        "memory mode": case.memory.mode,
    }


def sizes(proof: Proof, invariants: Invariants) -> dict[str, Any]:
    """The counters that follow from the parts of the proof."""
    return {
        "nodes": len(proof.graph.nodes),
        "edges": len(proof.graph.edges),
        "facts kept": sum(map(len, invariants.values())),
        "obligations": dict(Counter(c.obligation.kind for c in proof.checked)),
        "obligations that hold": sum(c.holds for c in proof.checked),
    }


def proof_of(outcome: Outcome) -> Proof:
    """The attempt that a run ended with. Without one, there are only the questions that need no graph.

    What an attempt has to answer follows from its graph, and not from the list of its answers.
    """
    attempt, profile = outcome.attempt, outcome.problem.contract.profile
    if attempt is None:
        return Proof(Graph(()), [], {}, outcome.preliminary, profile)
    asked = {c.obligation.id for c in attempt.checked}
    needed = {o.id for o in Rules(outcome.problem, attempt.graph, attempt.refined.invariants).all(attempt.ranks)}
    needed |= {f"{c.obligation.id}-layout" for c in attempt.checked if c.layout is not None}
    return Proof(attempt.graph, attempt.ranks, attempt.checks, attempt.checked, profile, unasked=sorted(needed - asked))


def _result(outcome: Outcome, case: Case, versions: Mapping[str, str]) -> dict:
    attempt, settings, problem, proof = outcome.attempt, outcome.settings, outcome.problem, proof_of(outcome)
    unconfirmed = [_unconfirmed(name, example) for name, example in _examples(outcome).items() if example.doubt]
    counters: dict[str, Any] = {
        "tests": dict(Counter(p.sample.split for p in outcome.pairs)),
        **({"tests without an end": outcome.endless} if outcome.endless else {}),
        "training states": sum(len(e.visits) for _, e in attempt.candidate.explored) if attempt else 0,
        "predicates tried": len(outcome.candidates),
        "facts dropped": len(attempt.refined.dropped) if attempt else 0,
        **sizes(proof, attempt.refined.invariants if attempt else {}),
        "solver calls": settings.solver.calls,
        "solver seconds": round(settings.solver.seconds, 3),
    }
    if (journal := settings.solver.journal) is not None:
        counters |= {"questions of the search asked twice": journal.repeated}
        counters |= {"answers from earlier runs": journal.taken_over} if journal.earlier else {}
    return {
        "schema": SCHEMA,
        "verdict": outcome.verdict,
        "kind": outcome.kind,
        "reason": outcome.reason,
        "claims": claimed(outcome.verdict, proof, problem.contract),
        "unconfirmed": unconfirmed,
        **({"findings": findings(str(found.mismatch), not found.doubt)} if (found := outcome.contrast) else {}),
        **subject(case, problem),
        "search": _steps(outcome),
        **({"earlier runs": [run.to_json() for run in journal.earlier]} if journal and journal.earlier else {}),
        **({"bounded listing": outcome.diagnosis} if outcome.diagnosis else {}),
        "seed": settings.plan.seed,
        "versions": {
            "invexalign": __version__,
            "sha256 of its source": source_digest(),
            "python": platform.python_version(),
            settings.solver.name: settings.solver.version,
            **versions,
        },
        "started on": f"{platform.system()} {platform.machine()}",
        "finished": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        "seconds": {phase: round(s, 3) for phase, s in outcome.seconds.items()},
        "peak memory MB": {"verifier": peak_memory(os.getpid()), "largest solver process": settings.solver.peak_mb},
        "counters": counters,
    }


def _steps(outcome: Outcome) -> dict:
    """What the search was allowed in each step, what it did with that, and why it stopped. A test run can make all steps needless."""
    steps = []
    for step in outcome.steps:
        settings, limits = step.settings, step.settings.limits
        steps.append(
            {
                "limits": {
                    "graphs to try": limits.candidates,
                    "predicates of each kind": limits.predicates,
                    "predicates for a single loop": limits.choices,
                    "edges of a graph": limits.edges,
                    "blocks on the path of an edge": limits.path,
                    "rounds of learning": limits.rounds,
                    "seconds for a question of the search": settings.quick.timeout_ms / 1000,
                    "seconds for a question of the proof": settings.budget.timeout_ms / 1000,
                    "MB for a question": settings.budget.memory_mb,
                    "solvers at once": settings.jobs,
                },
                "rounds": step.rounds,
                "graphs": {"proposed": step.proposed, "turned down": step.rejected, "tried": step.tried, "known from an earlier step": step.known},
                **({"kept out by the limits": dict(+step.left_out)} if +step.left_out else {}),
                "seconds": round(step.seconds, 3),
                "ended because": step.ended,
            }
        )
    most = {"steps": outcome.settings.steps, **({"seconds": outcome.settings.seconds} if outcome.settings.seconds is not None else {})}
    return {"at most": most, "steps": steps}


def _unconfirmed(name: str, example: Counterexample) -> dict:
    """An input that is still open. A conflict stays open, even if another input shows the difference."""
    return {"file": name, "test": example.pair.sample.id, "conflict": bool(conflict(example.replays)), "because": example.doubt}


# ------------------------------------------------------------------- reading


@dataclass
class Bundle:
    """A bundle read back into the objects that a proof is made of."""

    folder: pathlib.Path
    result: dict
    case: Case
    problem: Problem
    graph: Graph
    invariants: Invariants
    ranks: list[Rank]
    index: dict

    @property
    def examples(self) -> list[str]:
        """The files about inputs on which the lifted functions differ, the one that the verdict rests on first."""
        return [name for name in (COUNTEREXAMPLE, *_others(self.folder)) if (self.folder / name).is_file()]

    @property
    def inputs(self) -> list[str]:
        """All files about inputs: the same ones, and the one about a fault that stops only one function."""
        return [*self.examples, *([FAULT] if (self.folder / FAULT).is_file() else [])]


def _others(folder: pathlib.Path) -> list[str]:
    return sorted((p.name for p in folder.glob("unconfirmed-*.json")), key=lambda name: (len(name), name))


def load_json(path: pathlib.Path) -> Any:
    """Read one file of a bundle. Two entries with one name are an error, because a reader may see the other one."""
    return read_json(path.read_text(), path.name)


def read_json(text: str, name: str) -> Any:
    """The same for a text that somebody has read already."""

    def table(pairs: list[tuple[str, Any]]) -> dict:
        found = dict(pairs)
        if len(found) < len(pairs):
            twice = next(name for name, times in Counter(name for name, _ in pairs).items() if times > 1)
            raise ValueError(f"{name} has two entries called {twice}")
        return found

    def number(text: str) -> None:
        raise ValueError(f"{name} contains {text}")

    try:
        return json.loads(text, object_pairs_hook=table, parse_constant=number)
    except json.JSONDecodeError as problem:
        raise ValueError(f"{name} is not JSON: {problem}") from problem


def damaged(folder: pathlib.Path) -> list[str]:
    """Files that are missing, changed or not accounted for."""
    try:
        listed = load_json(folder / "manifest.json")["files"]
    except (OSError, ValueError, KeyError) as problem:
        raise BundleError(f"{folder} has no readable manifest.json") from problem
    present = {p.relative_to(folder).as_posix(): p for p in folder.rglob("*") if p.is_file() and p.name != "manifest.json"}
    found = [f"{name} is missing" for name in listed if name not in present]
    found += [f"{name} is not listed in the manifest" for name in present if name not in listed]
    found += [f"{name} was changed" for name, path in present.items() if name in listed and digest(path) != listed[name]]
    return sorted(found)


def read(folder: pathlib.Path) -> Bundle:
    """Rebuild the proof objects from their saved form."""
    try:
        return _read(folder)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as problem:
        raise BundleError(f"cannot read the evidence in {folder}: {type(problem).__name__}: {problem}") from problem


def _read(folder: pathlib.Path) -> Bundle:
    def data(name: str) -> Any:
        return load_json(folder / name)

    case = from_mapping(data("case.json"), folder)
    saved_functions = {s: data(f"functions/{s}.json") for s in SIDES}
    functions = [Function.from_json(saved, getattr(case, s).abi.registers) for s, saved in saved_functions.items()]
    problem = case.problem(*functions)
    result = data("result.json")
    if result["schema"] not in SCHEMAS:
        raise ValueError(f"it has schema {result['schema']}, and this version reads {', '.join(map(str, SCHEMAS[:-1]))} and {SCHEMAS[-1]}")
    if problem.contract.profile == HISTORICAL and result["schema"] < FIRST_SCHEMA_WITH_HISTORICAL_CONTRACTS:
        raise ValueError(f"it has schema {result['schema']}, which had no historical contracts")
    if result["schema"] >= FIRST_SCHEMA_THAT_ALWAYS_LISTS_CONSTANTS and (silent := [s for s, saved in saved_functions.items() if CONSTANTS_KEY not in saved]):
        raise ValueError(f"functions/{silent[0]}.json does not say which constants the function reads")
    if result["schema"] > 1 and (odd := [note for function in functions for note in sorted(function.unexplained_constants)]):
        raise ValueError(f"the notes and the list of constants do not agree: {odd[0]}")
    if result["schema"] > 1 and (bare := [p.function.symbol for p in problem.parties if not p.function.code]):
        raise ValueError(f"there is no machine code for {' and '.join(bare)}")
    if (result.get("contract profile", STRICT) if result["schema"] == 1 else result["contract profile"]) != problem.contract.profile:
        raise ValueError(f"result.json is about another contract profile than the {problem.contract.profile} one in case.json")
    for party in problem.parties:
        granted = (e for b in party.function.blocks.values() for e in b.events if isinstance(e, Check) and e.granted)
        if broken := next((e for e in granted if not problem.contract.grants(e.condition)), None):
            raise ValueError(f"{party.function.symbol} takes for granted what the contract does not promise: {broken.fault} at {broken.at}")
    if result.get("assistance", case.assistance) != case.assistance:
        raise ValueError(f"result.json says that the search had this help: {result['assistance']}. According to case.json it had: {case.assistance}")
    told = data(FAULT) if (folder / FAULT).is_file() else None
    if result.get("findings", []) != (findings(told["contrast"], told["confirmed"]) if told else []):
        raise ValueError(f"the findings in result.json are not what {FAULT} says")
    # A proof leaves no input in doubt. Since version 4, any other verdict has to say whether there is one.
    silent = result["schema"] < 4 or result["verdict"] == EQUIVALENT
    unconfirmed = result.get("unconfirmed", []) if silent else result["unconfirmed"]
    if sorted({row["file"] for row in unconfirmed} - {COUNTEREXAMPLE}) != sorted(_others(folder)):
        raise ValueError("result.json does not list the unconfirmed inputs that are there")
    alignment = data("alignment.json")
    graph = make_graph(Edge(tuple(e["left"]), tuple(e["right"])) for e in alignment["edges"])
    if [e["name"] for e in alignment["edges"]] != [graph.edge_name(e) for e in graph.edges]:
        raise ValueError("the edges in alignment.json are not named in order")
    # The graph is made of the paths of its edges. Whatever else the file says about nodes has to follow from them.
    ends = [(graph.node_name(e.source), graph.node_name(e.target)) for e in graph.edges]
    if alignment["nodes"] != {graph.node_name(n): list(n) for n in graph.nodes} or [(e["from"], e["to"]) for e in alignment["edges"]] != ends:
        raise ValueError("the nodes in alignment.json are not the ones where the paths of its edges begin and end")
    invariants: dict[Node, tuple[Fact, ...]] = {}
    ranks: list[Rank] = []
    if (folder / "invariants.json").is_file():
        saved = data("invariants.json")
        reader = Reader(_symbols(problem))
        names = {graph.node_name(n): n for n in graph.nodes}
        for name, entry in saved["nodes"].items():
            invariants[names[name]] = tuple(Fact(f["kind"], reader.read(f["term"]), f["text"]) for f in entry["kept"])
        if invariants.keys() != set(graph.nodes) - {START, END}:
            raise ValueError("invariants.json does not describe exactly the nodes of the graph")
        ranks = [_rank(graph, names, reader, rank) for rank in saved["ranks"]]
    elif graph.edges:
        raise ValueError("there is a graph, but no invariants.json")
    return Bundle(folder, result, case, problem, graph, invariants, ranks, _index(data("obligations/index.json")))


def _rank(graph: Graph, names: Mapping[str, Node], reader: Reader, saved: Mapping) -> Rank:
    edges = {graph.edge_name(e): e for e in graph.edges}
    terms = {names[n]: (t["text"], reader.read(t["term"])) for n, t in saved["terms"].items()}
    rank = Rank(terms, {edges[e]: amount for e, amount in saved["falls"].items()}, tuple(edges[e] for e in saved["steady"]))
    if any(n not in terms for e in (*rank.falls, *rank.steady) for n in (e.source, e.target)):
        raise ValueError("a rank speaks about edges that leave its loop")
    widths = {term.sort for _, term in terms.values()}
    if len(widths) != 1 or not isinstance(width := widths.pop(), int):
        raise ValueError("a rank is not a number of one width")
    if any(amount is not None and (type(amount) is not int or not 0 < amount < 1 << width) for amount in rank.falls.values()):
        raise ValueError(f"a rank has to fall by a positive number of {width} bits")
    return rank


def _index(index: dict) -> dict:
    """The index, if its rows are what the checker can hold against the rules."""
    for row in index["obligations"]:
        if any(not isinstance(row[key], str) for key in ("id", "file", "expected", "actual")):
            raise ValueError("a row of the index has no name, no file or no answer")
    if any(type(index["budget"][key]) is not int or index["budget"][key] < 1 for key in ("timeout_ms", "memory_mb")):
        raise ValueError("the budget in the index has to consist of positive whole numbers")
    return index


def _symbols(problem: Problem) -> dict[str, Term]:
    """Every name that a fact may mention."""
    found = {i.name: var(i.name, i.bits) for i in problem.contract.inputs}
    for party, runner in zip(problem.parties, problem.runners, strict=True):
        for name in party.abi.registers:
            found[f"{party.label}.{name}"] = party.now(name)
        found |= {str(h.param): h for h in (runner.symbol(name, "Heap") for name in party.function.memories)}
        found |= {str(t.param): t for t in map(party.initially, party.abi.registers)}
        found[str(party.return_address.param)] = party.return_address
    return found
