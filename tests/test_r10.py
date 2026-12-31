"""R10 of the second review: without an alignment there is no proof, whatever a bundle says about itself.

The rules go through the nodes and the edges of a graph. For a graph without edges they ask only what needs no graph,
and every answer is as it should be. The reviewed checker took that for a proof of equivalence and of termination.

``unaligned/`` holds such bundles. The writers of that time wrote them, for real programs, with real answers of the
solver. ``unaligned/make.py`` says how. The case files stand outside the bundles, and most are among the project's
first 40 cases. Each number R10.1 to R10.6 below is a row of the review.
"""

import dataclasses
import functools
import json
import re
import shutil
import subprocess
import sys

import evidence
import pytest
from records import CLEAN, FULL, ROOT, digest, ran, rechecked

from invexalign import bundle
from invexalign.case import load
from invexalign.graph import END, START, Edge, Graph, graph_checks, make_graph
from invexalign.lift import IMAGE_BASES, lift
from invexalign.outcome import EQUIVALENT, Attempt, Outcome, Settings
from invexalign.recheck import recheck
from invexalign.refine import Refined
from invexalign.rules import EQUIVALENCE, SAFETY, TERMINATION, Rules
from invexalign.search import Candidate, explore
from invexalign.solver import SAT, UNSAT, Budget, find_bitwuzla
from invexalign.traces import observe, plan_samples
from invexalign.verify import check

pytest_plugins = ["telling"]
UNALIGNED = "tests/unaligned"
CASES = {
    "one-bit": "cases/mix-one-bit.toml",
    "same": "cases/mix-x86.toml",
    "loops": "cases/bitflip-x86.toml",
    **{f"{name}-historical": f"{UNALIGNED}/cases/{name}-historical.toml" for name in ("one-bit", "same", "loops", "signals", "signals-same")},
    **{name: f"{UNALIGNED}/cases/{name}.toml" for name in ("avx", "avx-same")},
}
#: The two functions of each case, as the full recheck has to lift them again.
FUNCTIONS = {
    "one-bit": ("mix_xor", "mix_one_bit"),
    "same": ("mix_xor", "mix_add"),
    "loops": ("flip_words", "flip_pairs"),
    "signals": ("remainder", "divide_or_zero"),
    "signals-same": ("divide", "divide_wider"),
    "avx": ("one_word_with_avx", "the_next_number_with_avx"),
    "avx-same": ("one_word_with_avx", "one_word"),
}
MODES = pytest.mark.parametrize("mode", [CLEAN, FULL])
#: What a refusal has to say about the missing alignment.
NO_BEGINNING = "the graph has no edge from the start"


def of(name):
    """The case file and the two functions of a stored bundle."""
    case = re.fullmatch(r"(?:first|second|third)-(.*?)-(?:no-graph|whole|no-beginning|path-left-out|open-termination)", name)[1]
    return CASES[case], FUNCTIONS[case.removesuffix("-historical")]


def claims_of(name):
    return {EQUIVALENCE, TERMINATION} | ({SAFETY} if "historical" in name else set())


def shown_by(name):
    """The claims that the whole proof shows. If a signal can stop both functions, they stay safe and return only sometimes."""
    return {EQUIVALENCE} if "signals" in name else claims_of(name)


def read(name, file):
    return json.loads((ROOT / UNALIGNED / name / file).read_text())


def lifted(side, base, contract, image=None):
    return lift(image or side.binary, side.symbol, side.abi, base, contract)


def again(seen):
    """Lifts the program in the bundle again, as ``--regenerate`` does, and notes what it was."""

    def lifter(saved, side):
        image = saved.folder / "functions" / f"{side}.bin"
        function = lifted(getattr(saved.case, side), IMAGE_BASES[side == "right"], saved.case.contract, image)
        seen.append({"side": side, "program": digest(image), "function": function.symbol, "blocks": len(function.blocks)})
        return function

    return lifter


def both_ways(name, mode, solver):
    """The command, and the same check from inside, where one can see what it looked at."""
    case, _ = of(name)
    seen = []
    done = rechecked(f"{UNALIGNED}/{name}", case, mode)
    report = recheck(ROOT / UNALIGNED / name, solver, case=load(ROOT / case), lifter=again(seen) if mode == FULL else None)
    return done, report, seen


def told(name, done, report, seen):
    """The facts that every row of the review asks for."""
    return {
        "command": done.command,
        "exit status": done.status,
        "said": done.said.splitlines()[:6],
        "accepted": report.accepted,
        "claims shown": report.shown,
        "problems": report.problems,
        **({"lifted again": seen, "the same semantics": report.regenerated} if seen else {}),
        "evidence": files_of(name),
    }


# ----------------------------------------------------------------------- R10.1


@pytest.fixture(scope="module")
def script(bitwuzla):
    """The reviewer's own script, byte for byte."""
    path = ROOT / UNALIGNED / "check_empty_alignment.py"
    assert digest(path) == "afffdea44cca7e8e470fe61e83e4f7c4fd5c0e83a491cbdc33a6c862493f08d9"
    around = {"PYTHONPATH": str(ROOT / "src"), "INVEXALIGN_BITWUZLA": bitwuzla.path, "PATH": "/usr/bin:/bin"}
    return subprocess.run([sys.executable, "-S", str(path)], cwd=ROOT, env=around, capture_output=True, text=True, check=False)


ROWS = {
    "equal": ("same=True empty=False", True, "mix_xor against itself, with its whole graph"),
    "unequal": ("same=False empty=False", False, "mix_xor against mix_one_bit, with its whole graph"),
    "empty": ("same=False empty=True", False, "mix_xor against mix_one_bit, without a graph"),
}


@pytest.mark.parametrize("row", ROWS)
def test_r10_1_the_reviewers_script(script, tell, row):
    start, accepted, what = ROWS[row]
    [line] = [line for line in script.stdout.splitlines() if line.startswith(start)] or [script.stdout + script.stderr]
    tell(row="R10.1", changed=what, fixed="the saved functions, the case, the rules and the solver", exit_status=script.returncode)
    tell(command=f"PYTHONPATH=src python -S {UNALIGNED}/check_empty_alignment.py", said=[line, *script.stderr.splitlines()[-1:]])
    tell(expected="accepted" if accepted else "refused", control="equal")
    assert f"accepted={accepted} " in line
    if row == "unequal":
        assert "claims=[]" in line and "output-e0-1 needs unsat and got sat" in line
    if row == "empty":
        assert "claims=[]" in line and NO_BEGINNING in line.partition("problems=")[2]
        assert script.returncode == 0 and script.stdout.splitlines()[-1].startswith("PASS.")


# -------------------------------------------------------------- R10.2 and R10.4

NO_GRAPH = {
    "R10.2": ("second-one-bit-no-graph", "second-same-no-graph"),
    "R10.4": (
        "second-one-bit-historical-no-graph",
        "second-same-historical-no-graph",
        "second-loops-no-graph",
        "second-loops-historical-no-graph",
        "first-one-bit-no-graph",
        "first-same-no-graph",
        "first-loops-no-graph",
        "third-one-bit-no-graph",
        "third-same-no-graph",
        "third-loops-no-graph",
        "third-loops-historical-no-graph",
        "third-signals-historical-no-graph",
        "third-signals-same-historical-no-graph",
        "third-avx-no-graph",
        "third-avx-same-no-graph",
    ),
}


@MODES
@pytest.mark.parametrize("name", [name for names in NO_GRAPH.values() for name in names])
def test_r10_2_and_4_a_proof_without_a_graph_is_refused(name, mode, bitwuzla, tell):
    [row] = [row for row, names in NO_GRAPH.items() if name in names]
    result, index = read(name, "result.json"), read(name, "obligations/index.json")
    kinds = sorted({q["kind"] for q in index["obligations"]})
    # The bundle is in order but for the one thing. Every question was asked and has the answer that a proof needs.
    assert read(name, "alignment.json")["edges"] == [] and index["graph checks"] == {}
    assert result["verdict"] == EQUIVALENT and {line["status"] for line in result["claims"]} == {"proved"}
    assert all(q["actual"] == q["expected"] for q in index["obligations"])
    assert ("exits" in kinds) == ("loops" in name or name.startswith("third-signals-historical"))
    done, report, seen = both_ways(name, mode, bitwuzla)
    tell(row=row, changed="the graph has no edges, and the index, the counters, the claims and the manifest fit that")
    tell(fixed="both programs, their lifted functions, the case file outside the bundle, the solver", expected="exit status 1, and no claim")
    tell(reached={"edges": 0, "questions": len(index["obligations"]), "kinds": kinds, "schema": result["schema"]}, **told(name, done, report, seen))
    tell(control=f"test_r10_6_an_intact_proof_is_accepted[{control_of(name)}-{mode}]")
    assert done.status == 1, done.said
    assert NO_BEGINNING in done.said and "REJECTED" in done.said
    assert "ACCEPTED" not in done.said and ": proved" not in done.said
    assert not report.accepted and report.shown == []
    assert report.lacking.keys() == claims_of(name) and all(any(NO_BEGINNING in lack for lack in lacks) for lacks in report.lacking.values())
    # What was refused is still there to look at.
    assert bundle.damaged(ROOT / UNALIGNED / name) == []
    if mode == FULL:
        case, functions = load(ROOT / of(name)[0]), of(name)[1]
        assert report.regenerated and [(s["side"], s["function"]) for s in seen] == list(zip(("left", "right"), functions, strict=True))
        assert [s["program"] for s in seen] == [case.left.sha256, case.right.sha256]


@MODES
@pytest.mark.parametrize("name", [name for name in NO_GRAPH["R10.4"] if name.startswith("third-")])
def test_r10_4_the_same_in_the_newest_format(name, mode, bitwuzla, tmp_path, tell):
    """Today's writer refuses such a proof. So a bundle of the version before says that it is one of the newest, and leaves out nothing that this needs."""
    folder = newest(name, tmp_path, bitwuzla)
    case, _ = of(name)
    done = ran("recheck", folder, "--case", ROOT / case, *(["--regenerate"] if mode == FULL else []), clean=mode == CLEAN)
    report = recheck(folder, bitwuzla, case=load(ROOT / case), lifter=again([]) if mode == FULL else None)
    tell(row="R10.4", changed=f"the graph has no edges, and the bundle says that it has format {bundle.SCHEMA}", expected="exit status 1, and no claim")
    tell(fixed="both programs, their lifted functions, the case file outside the bundle, the solver", command=done.command, exit_status=done.status)
    tell(said=done.said.splitlines()[:6], reached={"edges": 0, "schema": bundle.SCHEMA, "problems": report.problems, "claims shown": report.shown})
    tell(evidence=files_of(name), control=f"test_r10_6_an_intact_proof_in_the_newest_format[{control_of(name)}-{mode}]")
    assert done.status == 1 and NO_BEGINNING in done.said and "REJECTED" in done.said, done.said
    assert ": proved" not in done.said and "schema" not in done.said
    assert not report.accepted and report.shown == [] and report.regenerated == (mode == FULL)


#: The evidence for a comparison of the paper, as the reviewed versions of PRs 3 and 4 wrote it. Each of them accepted its own.
PAPER = [("parity/s000-gcc-no-graph", CLEAN), ("parity/s000-gcc-no-graph-third", CLEAN), ("parity/s000-gcc-no-graph-third", FULL)]


@pytest.mark.parametrize(("name", "mode"), PAPER)
def test_r10_4_a_comparison_of_the_paper_without_a_graph(name, mode, tell):
    case, result, index = "parity/cases/s000-gcc.toml", read(name, "result.json"), read(name, "obligations/index.json")
    assert read(name, "alignment.json")["edges"] == [] and result["verdict"] == EQUIVALENT
    done = rechecked(f"{UNALIGNED}/{name}", case, mode)
    changed = f"the graph has no edges, in a bundle of format {result['schema']} about a comparison of the paper"
    tell(row="R10.4", changed=changed, expected="exit status 1, and no claim", control="test_r12_9_a_complete_series_holds_in_a_fresh_checkout[m3b]")
    tell(fixed="both programs, their lifted functions, the case file outside the bundle, the solver", command=done.command, exit_status=done.status)
    tell(said=done.said.splitlines()[:6], reached={"edges": 0, "questions": len(index["obligations"]), "schema": result["schema"]})
    tell(evidence={f"{UNALIGNED}/{name}/manifest.json": digest(ROOT / UNALIGNED / name / "manifest.json"), case: digest(ROOT / case)})
    assert done.status == 1 and NO_BEGINNING in done.said and "REJECTED" in done.said, done.said
    assert "ACCEPTED" not in done.said and ": proved" not in done.said


# ----------------------------------------------------------------------- R10.3


def edges(name):
    return {(tuple(e["left"]), tuple(e["right"])) for e in read(name, "alignment.json")["edges"]}


@MODES
@pytest.mark.parametrize("name", ["second-loops-no-beginning", "second-loops-historical-no-beginning", "third-loops-no-beginning"])
def test_r10_3_a_graph_that_no_run_enters_is_refused(name, mode, bitwuzla, tell):
    whole = edges(name.replace("no-beginning", "whole"))
    gone = whole - edges(name)
    assert edges(name) < whole and edges(name) and {(left[0], right[0]) for left, right in gone} == {START}
    index = read(name, "obligations/index.json")
    assert all(q["actual"] == q["expected"] for q in index["obligations"])
    done, report, seen = both_ways(name, mode, bitwuzla)
    tell(row="R10.3", changed=f"the {len(gone)} edges that leave the start are gone", fixed="all other edges, the facts, both programs, the case file")
    tell(reached={"edges": len(edges(name)), "questions": len(index["obligations"])}, expected="exit status 1, for its structure")
    tell(control=f"test_r10_6_an_intact_proof_is_accepted[{name.replace('no-beginning', 'whole')}-{mode}]", **told(name, done, report, seen))
    assert done.status == 1 and NO_BEGINNING in done.said and ": proved" not in done.said
    assert not report.accepted and report.shown == [] and report.regenerated == (mode == FULL)


@MODES
@pytest.mark.parametrize("name", ["second-loops-path-left-out", "second-loops-historical-path-left-out", "third-loops-path-left-out"])
def test_r10_3_a_way_on_that_the_graph_leaves_out_is_found(name, mode, bitwuzla, tell):
    """One edge is missing. The solver finds a state that goes that way, and so does a real run."""
    whole = make_graph(Edge(*e) for e in edges(name.replace("path-left-out", "whole")))
    short = make_graph(Edge(*e) for e in edges(name))
    [gone] = set(whole.edges) - set(short.edges)
    assert set(short.edges) < set(whole.edges) and short.out(START) and gone.source != START and gone.target == END
    [question] = [q for q in read(name, "obligations/index.json")["obligations"] if q["actual"] != q["expected"]]
    assert (question["kind"], question["expected"], question["actual"]) == ("coverage", UNSAT, SAT)
    case = load(ROOT / of(name)[0])
    problem = case.problem(*(lifted(side, base, case.contract) for side, base in zip((case.left, case.right), IMAGE_BASES, strict=True)))
    runs = (observe(problem, sample, 200) for sample in plan_samples(problem, case.tests))
    walks = ((run, [tuple(s.location for s in trace.snapshots) for trace in (run.left, run.right)]) for run in runs if run)
    run = next(run for run, paths in walks if explore(whole, *paths).accepted and not explore(short, *paths).accepted)
    done, report, seen = both_ways(name, mode, bitwuzla)
    tell(row="R10.3", changed={"the edge that is gone": [list(gone.left), list(gone.right)]}, fixed="all other edges, the facts, both programs, the case file")
    tell(
        reached={question["id"]: "sat", "a run that goes this way": run.sample.id, "its inputs": run.sample.inputs}, expected="exit status 1, for its coverage"
    )
    tell(control=f"test_r10_6_an_intact_proof_is_accepted[{name.replace('path-left-out', 'whole')}-{mode}]", **told(name, done, report, seen))
    assert done.status == 1 and f"{question['id']} needs unsat and got sat" in done.said and ": proved" not in done.said
    assert not report.accepted and report.shown == [] and report.regenerated == (mode == FULL)


#: Blocks of flip_words and flip_pairs. The paths are in the control flow, and none of these graphs says how a run begins.
def test_r10_3_a_name_a_target_or_an_island_is_no_beginning(tell):
    functions = [party.function for party in bundle.read(ROOT / UNALIGNED / "second-loops-whole").problem.parties]
    whole = make_graph(Edge(*e) for e in edges("second-loops-whole"))
    inside = [e for e in whole.edges if e.source != START]
    [loop, *_] = [e for e in inside if e.source == e.target]
    back = Edge((*loop.left[:1], START[0]), (*loop.right[:1], START[1]))
    graphs = {"the start is only a target": make_graph([*inside, back]), "nothing else but a loop": make_graph([loop]), "no edges at all": Graph(())}
    said = {name: graph_checks(graph, *functions)["the graph has an edge from the start"] for name, graph in graphs.items()}
    tell(
        row="R10.3",
        changed="three graphs that no edge enters from the start",
        fixed="both functions",
        reached=said,
        expected="all three are told apart from a graph with a beginning",
    )
    assert START in graphs["the start is only a target"].nodes
    assert said == {name: [NO_BEGINNING] for name in graphs}
    assert not any(graph_checks(whole, *functions).values())


# ----------------------------------------------------------------------- R10.5


@functools.cache
def attempts(name):
    """A finished proof, and four attempts that somebody might take for one."""
    whole = bundle.read(ROOT / UNALIGNED / name)
    problem, graph = whole.problem, whole.graph
    settings = Settings(find_bitwuzla(), budget=Budget(20_000), plan=whole.case.tests, jobs=2)
    rules = Rules(problem, graph, whole.invariants)
    checked = check(list(rules.all(whole.ranks)), settings)
    begun = [c for c in checked if c.obligation.kind == "entry"]
    finished = Attempt(
        candidate=Candidate(None, 0.0, graph),
        graph=graph,
        refined=Refined(dict(whole.invariants)),
        ranks=list(whole.ranks),
        checks=graph_checks(graph, *(p.function for p in problem.parties)),
        checked=checked,
        profile=problem.contract.profile,
    )
    assert begun and all(c.holds or c.obligation.kind == "trap" for c in checked)

    def outcome(attempt=None, preliminary=()):
        return Outcome(EQUIVALENT, "every obligation holds", "proof", problem, settings, attempt=attempt, preliminary=list(preliminary))

    return whole.case, {
        "a finished proof": outcome(finished),
        "no graph": outcome(None, begun),
        "a graph, and only the questions about the entry": outcome(dataclasses.replace(finished, checked=begun)),
        "a graph that nobody has checked": outcome(dataclasses.replace(finished, checks={})),
        "a graph without a beginning": outcome(dataclasses.replace(finished, graph=make_graph(e for e in graph.edges if e.source != START))),
    }


SHAPES = ("a finished proof", "no graph", "a graph, and only the questions about the entry", "a graph that nobody has checked", "a graph without a beginning")


WHOLE = ("second-same-whole", "second-loops-whole", "second-loops-historical-whole", "third-signals-same-historical-whole", "third-avx-same-whole")
WRITTEN = [(name, shape) for name in WHOLE for shape in SHAPES]
for straight in ("second-same-whole", "third-signals-same-historical-whole", "third-avx-same-whole"):
    WRITTEN.remove((straight, "a graph without a beginning"))  # its only edge leaves the start, so this would be the case without a graph again


@pytest.mark.parametrize(("name", "shape"), WRITTEN)
def test_r10_5_the_writer_turns_down_what_is_no_proof(name, shape, bitwuzla, tmp_path, tell):
    case, outcomes = attempts(name)
    outcome, folder = outcomes[shape], tmp_path / "claimed"
    claims = {line["claim"]: line["status"] for line in bundle.claimed(EQUIVALENT, bundle.proof_of(outcome), outcome.problem.contract)}
    refusal = ""
    try:
        bundle.write(outcome, case, folder)
    except AssertionError as problem:
        refusal = str(problem)
    good = shape == "a finished proof"
    answered = len(outcome.attempt.checked if outcome.attempt else outcome.preliminary)
    tell(
        row="R10.5",
        changed=shape,
        fixed="the problem, the solver's answers, the verdict that is claimed",
        reached={"questions answered": answered, "claims": claims},
    )
    tell(expected="written" if good else "no claim, and nothing written", said=[refusal or "written"], control=f"[{name}-a finished proof]")
    words = bundle.claims(outcome.problem.contract)
    assert {text for text, status in claims.items() if status == "proved"} == ({words[claim] for claim in shown_by(name)} if good else set())
    assert folder.exists() == good and refusal.startswith("this is no proof of equivalence: ") != good
    if good:
        assert recheck(folder, bitwuzla, case=case).accepted


# ----------------------------------------------------------------------- R10.6

#: The intact proof that goes with each case. The first pair is unequal, so another one with the same first function stands in.
CONTROLS = {
    CASES["one-bit"]: "second-same-whole",
    CASES["same"]: "second-same-whole",
    CASES["loops"]: "second-loops-whole",
    CASES["one-bit-historical"]: "second-same-historical-whole",
    CASES["same-historical"]: "second-same-historical-whole",
    CASES["loops-historical"]: "second-loops-historical-whole",
}
#: The same for the third format.
THIRD = {
    CASES["one-bit"]: "third-same-whole",
    CASES["same"]: "third-same-whole",
    CASES["loops"]: "third-loops-whole",
    CASES["loops-historical"]: "third-loops-historical-whole",
    CASES["signals-historical"]: "third-signals-same-historical-whole",
    CASES["signals-same-historical"]: "third-signals-same-historical-whole",
    CASES["avx"]: "third-avx-same-whole",
    CASES["avx-same"]: "third-avx-same-whole",
}
INTACT = sorted({*CONTROLS.values(), *THIRD.values()})


def control_of(name):
    return (THIRD if name.startswith("third-") else CONTROLS)[of(name)[0]]


def files_of(name):
    return {f"{UNALIGNED}/{name}/manifest.json": digest(ROOT / UNALIGNED / name / "manifest.json"), of(name)[0]: digest(ROOT / of(name)[0])}


def newest(name, folder, solver):
    """A copy that says that it has the newest format, with what that has to say about these functions and to ask about them, and a manifest that fits."""
    made = folder / name
    shutil.copytree(ROOT / UNALIGNED / name, made)
    added = {"schema": bundle.SCHEMA, "unconfirmed": [], "abstract operations": []}
    evidence.edit("result.json", lambda result: result.update(added))(made)
    evidence.list_constants(made)
    evidence.ask_what_is_missing(made, solver)
    evidence.reseal(made)
    return made


def proved_in(said):
    return {claim for claim in (EQUIVALENCE, SAFETY, TERMINATION) if f"  {claim}: proved" in said}


@MODES
@pytest.mark.parametrize("name", INTACT)
def test_r10_6_an_intact_proof_is_accepted(name, mode, bitwuzla, tell):
    done, report, seen = both_ways(name, mode, bitwuzla)
    tell(row="R10.6", changed="nothing", expected=f"exit status 0, with these claims: {', '.join(sorted(shown_by(name)))}")
    tell(reached={"edges": len(edges(name)), "questions": report.queries}, **told(name, done, report, seen))
    assert done.status == 0 and done.said.startswith("ACCEPTED: EQUIVALENT")
    assert proved_in(done.said) == shown_by(name)
    assert all(f"  {claim}: not proved, because " in done.said for claim in claims_of(name) - shown_by(name))
    assert report.accepted and set(report.shown) == shown_by(name) and report.regenerated == (mode == FULL)


@MODES
@pytest.mark.parametrize("name", sorted(set(THIRD.values())))
def test_r10_6_an_intact_proof_in_the_newest_format(name, mode, bitwuzla, tmp_path, tell):
    folder = newest(name, tmp_path, bitwuzla)
    done = ran("recheck", folder, "--case", ROOT / of(name)[0], *(["--regenerate"] if mode == FULL else []), clean=mode == CLEAN)
    tell(row="R10.6", changed=f"the bundle says that it has format {bundle.SCHEMA}")
    tell(command=done.command, exit_status=done.status, said=done.said.splitlines()[:6])
    tell(expected=f"exit status 0, with these claims: {', '.join(sorted(shown_by(name)))}", evidence=files_of(name))
    assert done.status == 0 and done.said.startswith("ACCEPTED: EQUIVALENT") and proved_in(done.said) == shown_by(name)


@MODES
@pytest.mark.parametrize("name", ["bitflip-x86", "bitflip-cross"])
def test_r10_6_the_first_two_proofs_still_hold(name, mode, tell):
    done = rechecked(f"proofs/{name}", f"cases/{name}.toml", mode)
    tell(
        row="R10.6",
        changed="nothing",
        command=done.command,
        exit_status=done.status,
        said=done.said.splitlines()[:6],
        expected="exit status 0, with both claims",
    )
    assert done.status == 0 and done.said.startswith("ACCEPTED: EQUIVALENT")
    assert f"  {EQUIVALENCE}: proved" in done.said and f"  {TERMINATION}: proved" in done.said


@MODES
def test_r10_6_an_open_claim_about_termination_stays_open(mode, bitwuzla, tell):
    name = "second-loops-open-termination"
    done, report, seen = both_ways(name, mode, bitwuzla)
    tell(
        row="R10.6", changed="the proof has no number that falls, and says so", expected="exit status 0, and only equivalence", **told(name, done, report, seen)
    )
    assert done.status == 0 and f"  {EQUIVALENCE}: proved" in done.said and f"  {TERMINATION}: not proved, because no number falls" in done.said
    assert report.accepted and report.shown == [EQUIVALENCE]


#: Runs that end without a graph: the case, the verdict, the exit status of ``verify``, and that of the two rechecks.
GRAPHLESS = {
    "empty-contract": ("UNKNOWN", 2, {CLEAN: 0, FULL: 0}),
    "past-the-end": ("UNKNOWN", 2, {CLEAN: 0, FULL: 0}),
    # A clean Python has no engine that could run the programs again, so it leaves the difference open.
    "mix-one-bit": ("DIFFERENT", 1, {CLEAN: 2, FULL: 0}),
}


@pytest.fixture(scope="module", params=GRAPHLESS)
def graphless(request, tmp_path_factory):
    folder = tmp_path_factory.mktemp("graphless") / request.param
    done = ran("verify", ROOT / "cases" / f"{request.param}.toml", "--out", folder)
    return request.param, folder, done


@MODES
def test_r10_6_a_run_without_a_graph_keeps_its_verdict(graphless, mode, tell):
    name, folder, done = graphless
    verdict, status, rechecks = GRAPHLESS[name]
    result = json.loads((folder / "result.json").read_text())
    said = ran("recheck", folder, "--case", ROOT / "cases" / f"{name}.toml", *(["--regenerate"] if mode == FULL else []), clean=mode == CLEAN)
    tell(row="R10.6", changed="nothing", command=said.command, exit_status=said.status, said=[done.first, *said.said.splitlines()[:6]])
    tell(
        reached={"edges": result["counters"]["edges"], "kind": result["kind"], "claims": result["claims"]},
        expected=f"{verdict}, and exit status {rechecks[mode]}",
    )
    assert done.status == status and result["verdict"] == verdict and result["counters"]["edges"] == 0
    assert "proved" not in {line["status"] for line in result["claims"]}
    assert said.status == rechecks[mode] and said.said.startswith(f"ACCEPTED: {verdict}") and ": proved" not in said.said
    if verdict == "DIFFERENT":
        assert ("run again and confirmed on both sides" if mode == FULL else "UNCONFIRMED") in said.said


def test_the_stored_bundles_are_all_used():
    stored = {p.parent.name for p in (ROOT / UNALIGNED).glob("*/manifest.json")}
    graphs = {name for names in NO_GRAPH.values() for name in names}
    others = {f"{loops}-{g}" for loops in ("second-loops", "second-loops-historical", "third-loops") for g in ("no-beginning", "path-left-out")}
    assert stored == graphs | others | set(INTACT) | {"second-loops-open-termination"}
