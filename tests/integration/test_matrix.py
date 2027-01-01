"""T01 to T11 on the built binaries, for both pairings of instruction sets.

matrix.toml says what every case has to give. Each case runs once per session,
and its evidence is written, checked again and replayed.
"""

import dataclasses
import json
import os
import pathlib
import platform
import subprocess
import sys
import tomllib

import pytest

from invexalign.alignment import verify as verify_module
from invexalign.alignment.refine import Refined
from invexalign.alignment.verify import check, verify
from invexalign.cli import main
from invexalign.execution.confirm import AGREES
from invexalign.model.case import CaseError, load
from invexalign.model.contract import Fact, Problem
from invexalign.model.graph import START, Edge, make_graph, structural_problems
from invexalign.model.machine import PUBLIC
from invexalign.proof.bundle import write
from invexalign.proof.outcome import DIFFERENT, EQUIVALENT, UNDECIDED, Settings
from invexalign.proof.recheck import recheck
from invexalign.proof.rules import Rules, loops_without_rank
from invexalign.run import run
from invexalign.smt.solver import SAT
from invexalign.smt.terms import bv, low, ne, sub, var

ROOT = pathlib.Path(__file__).resolve().parents[2]
CASES = ROOT / "cases"
MATRIX = tomllib.loads((ROOT / "tests" / "matrix.toml").read_text())
BITFLIPS = ["bitflip-x86", "bitflip-cross"]


def expecting(verdict: str) -> list[str]:
    return [name for name, row in MATRIX.items() if row["verdict"] == verdict]


@pytest.fixture(scope="session")
def results(bitwuzla, tmp_path_factory):
    """Runs a case when a test first asks for it, and keeps the outcome and the evidence."""
    folder = tmp_path_factory.mktemp("runs")
    done = {}

    def result(name: str):
        if name not in done:
            case = load(CASES / f"{name}.toml")
            outcome = run(case, bitwuzla, steps=1 if name == "too-little-time" else None)
            write(outcome, case, folder / name)
            done[name] = outcome, folder / name
        return done[name]

    return result


def test_every_case_has_a_row():
    assert MATRIX.keys() == {path.stem for path in CASES.glob("*.toml")}


def test_both_pairings_get_the_same_cases():
    pairings = {}
    for name in MATRIX.keys() - {"invalid"}:
        case = load(CASES / f"{name}.toml")
        pairings[name] = case.left.abi.isa, case.right.abi.isa
    about_data = {name for name in pairings if MATRIX[name]["serves"] in ("T01", "T04", "T06", "T07", "T08")} - {"minimal"}
    for name in about_data:
        stem = name.removesuffix("-cross").removesuffix("-x86")
        here = [n for n in (stem, f"{stem}-x86") if n in MATRIX]
        assert len(here) == 1 and f"{stem}-cross" in MATRIX, name
        assert (pairings[here[0]], pairings[f"{stem}-cross"]) == (("x86_64", "x86_64"), ("x86_64", "aarch64"))
        expected = [{k: v for k, v in MATRIX[n].items() if k != "reason"} for n in (here[0], f"{stem}-cross")]
        assert expected[0] == expected[1]


@pytest.mark.parametrize("name", [n for n in MATRIX if MATRIX[n]["verdict"] != "refused"])
def test_the_verdict_and_its_reason(results, name):
    outcome, _ = results(name)
    row = MATRIX[name]
    assert outcome.verdict == row["verdict"], outcome.reason
    assert row.get("kind", outcome.kind) == outcome.kind
    assert row.get("reason", "") in outcome.reason
    if "inputs" in row:
        found = outcome.counterexample.pair.sample.inputs
        assert {key: found[key] for key in row["inputs"]} == row["inputs"]


def test_a_misspelt_case_is_refused(capsys):
    with pytest.raises(CaseError, match=MATRIX["invalid"]["reason"]):
        load(CASES / "invalid.toml")
    assert main(["verify", str(CASES / "invalid.toml")]) == 3
    captured = capsys.readouterr()
    assert captured.out == "" and MATRIX["invalid"]["reason"] in captured.err


# ----------------------------------------------------------- T06, complete proofs


@pytest.mark.parametrize("name", expecting(EQUIVALENT))
def test_a_proof_is_complete_and_stands_on_its_own(results, bitwuzla, name):
    outcome, folder = results(name)
    attempt = outcome.attempt
    assert attempt.structure == [] and attempt.failures == []
    assert all(c.holds for c in attempt.checked)
    assert attempt.terminates and loops_without_rank(attempt.graph, attempt.ranks) == []
    report = recheck(folder, bitwuzla)
    assert report.problems == []
    assert report.reproduced == report.discharged == report.queries == len(attempt.checked)


@pytest.mark.parametrize("name", BITFLIPS)
def test_nothing_about_the_loop_was_given_by_hand(name):
    text = (CASES / f"{name}.toml").read_text()
    table = tomllib.loads(text)
    assert table.keys() <= {"schema", "name", "title", "left", "right", "contract", "tests", "solver"}
    assert not any(register in text for register in ("rcx", "x9", "+0x"))
    # The contract says nothing about how large N may be.
    assert "assume" not in table["contract"]


# ------------------------------------------------- T03, the loop in the binaries


@pytest.mark.parametrize("name", BITFLIPS)
def test_the_loop_pairs_two_short_steps_with_one_long_step(results, name):
    attempt = results(name)[0].attempt
    (loop,) = [e for e in attempt.graph.edges if e.source == e.target]
    header, wide = loop.source
    assert (loop.left.count(header), loop.right.count(wide)) == (3, 2)  # both ends included
    seen = 0
    for pair, exploration in attempt.candidate.explored:
        for edge, (i, j), (k, l) in exploration.moves:
            if edge == loop:
                # Flipping a word changes each of its bytes, so the changes show the progress.
                changed = [
                    trace.snapshots[to].memory[PUBLIC].differences(trace.snapshots[since].memory[PUBLIC])
                    for trace, since, to in ((pair.left, i, k), (pair.right, j, l))
                ]
                assert changed[0] == changed[1] == list(range(changed[0][0], changed[0][0] + 8))
                seen += 1
    assert seen > 20


@pytest.mark.parametrize("name", BITFLIPS)
def test_odd_and_even_lengths_enter_the_loop_on_their_own_edges(results, name):
    ways = entries(results(name)[0].attempt)
    assert all(len(parities) == 1 for parities in ways.values())
    assert {parity for parities in ways.values() for parity in parities} == {0, 1}


def entries(attempt) -> dict[Edge, set[int]]:
    """The edges out of the start, and the parities of the lengths that took them."""
    found: dict[Edge, set[int]] = {}
    for pair, exploration in attempt.candidate.explored:
        for edge, _, _ in exploration.moves:
            if edge.source == START:
                found.setdefault(edge, set()).add(pair.sample.inputs["N"] % 2)
    return found


# ------------------------------------------------------------- T07, differences


@pytest.mark.parametrize("name", expecting(DIFFERENT))
def test_a_difference_is_replayed_from_function_entry(results, name, capsys):
    outcome, folder = results(name)
    replays = outcome.counterexample.replays
    assert {(r.engine, r.side) for r in replays} == {(e, s) for e in ("lifted", "unicorn") for s in ("left", "right")}
    assert {r.result for r in replays} == {AGREES}
    native = ["--native"] if platform.machine() == "x86_64" and platform.system() == "Linux" else []
    assert main(["replay", str(folder / "counterexample.json"), *native]) == 0
    text = capsys.readouterr().out
    assert "reproduced: " in text and "NOT AS RECORDED" not in text
    assert not native or "left  on native" in text


# ----------------------------------------------------------- T08, broken graphs


@pytest.mark.parametrize("name", BITFLIPS)
def test_a_graph_without_the_odd_entry_is_rejected_and_the_whole_one_passes(results, bitwuzla, name):
    outcome, _ = results(name)
    attempt, settings = outcome.attempt, Settings(bitwuzla)
    odd = [edge for edge, parities in entries(attempt).items() if parities == {1}]
    broken = make_graph(e for e in attempt.graph.edges if e not in odd)
    asked = check(list(Rules(outcome.problem, broken, attempt.refined.invariants).coverage(START)), settings)
    assert SAT in {c.answer.status for c in asked}
    repaired = make_graph([*broken.edges, *odd])
    assert repaired == attempt.graph
    assert all(c.holds for c in check(list(Rules(outcome.problem, repaired, attempt.refined.invariants).all(attempt.ranks)), settings))


@pytest.mark.parametrize("name", BITFLIPS)
@pytest.mark.parametrize("still", ["left", "right"])
def test_a_loop_that_leaves_one_function_standing_is_rejected(results, name, still):
    outcome, _ = results(name)
    graph, functions = outcome.attempt.graph, [p.function for p in outcome.problem.parties]
    (loop,) = [e for e in graph.edges if e.source == e.target]
    one = {"left": Edge(loop.left[:1], loop.right), "right": Edge(loop.left, loop.right[:1])}[still]
    assert structural_problems(graph, *functions) == []
    wrong = structural_problems(make_graph([*graph.edges, one]), *functions)
    assert len(wrong) == 1 and wrong[0].endswith(f"never advances the {still} function")


# ------------------------------------------------------ T09 and T10, honest doubt


@pytest.mark.parametrize("name", BITFLIPS)
def test_a_lost_successor_blocks_the_claim(results, bitwuzla, name):
    problem = results(name)[0].problem
    left, right = problem.parties
    place, block = next((n, b) for n, b in right.function.blocks.items() if len(b.exits) > 1)
    lost = {**right.function.blocks, place: dataclasses.replace(block, exits=block.exits[:1])}
    party = dataclasses.replace(right, function=dataclasses.replace(right.function, blocks=lost))
    outcome = verify(Problem(problem.contract, left, party), Settings(bitwuzla))
    assert (outcome.verdict, outcome.kind) == (UNDECIDED, "successor")
    assert f"R's block {place} always takes an exit that is known" in outcome.reason


@pytest.mark.parametrize("name", BITFLIPS)
def test_a_fact_that_only_breaks_where_no_run_goes_is_no_difference(results, bitwuzla, monkeypatch, name):
    """What is left to do is always even in the loop. Without that fact, 7 is followed by 5."""
    outcome, _ = results(name)
    lucky = Fact("range", ne(sub(var("N", 32), low(var("L.rcx", 64), 32)), bv(5, 32)), "N - L.rcx is not 5")
    facts = {
        node: (*(f for f in kept if "is even" not in f.text and "(mod 2)" not in f.text), lucky)
        for node, kept in outcome.attempt.refined.invariants.items()
    }  # fmt: skip
    monkeypatch.setattr(verify_module, "refine", lambda *_: Refined(dict(facts)))
    monkeypatch.setattr(verify_module, "minimise", lambda *_: None)
    again = verify(outcome.problem, Settings(bitwuzla, jobs=3, steps=1))
    broken = [c.obligation.refs.get("fact") for c in again.attempt.failures if c.answer.status == SAT]
    assert lucky.text in broken
    assert again.verdict == UNDECIDED and again.counterexample is None


# --------------------------------------------------- T11, checking without angr


@pytest.mark.parametrize("name", BITFLIPS)
def test_the_evidence_is_enough_without_angr_or_z3(results, name, tmp_path):
    folder = results(name)[1]
    script = (
        "import importlib.util, runpy, sys\n"
        f"sys.path.insert(0, {str(ROOT / 'src')!r})\n"
        "assert not any(map(importlib.util.find_spec, ('angr', 'claripy', 'pyvex', 'z3', 'unicorn')))\n"
        f"sys.argv = ['aligncheck', 'recheck', {str(folder)!r}]\n"
        "runpy.run_module('invexalign.cli', run_name='__main__')\n"
    )
    # -S leaves out site-packages, and -I the user's own packages and settings.
    done = subprocess.run([sys.executable, "-I", "-S", "-c", script], capture_output=True, text=True, cwd=tmp_path, env={"PATH": os.environ["PATH"]})
    assert done.returncode == 0, done.stdout + done.stderr
    assert "ACCEPTED: EQUIVALENT" in done.stdout


@pytest.mark.parametrize("name", BITFLIPS)
def test_the_result_says_what_it_rests_on(results, name):
    folder = results(name)[1]
    result = json.loads((folder / "result.json").read_text())
    assert [c["status"] for c in result["claims"]] == ["proved", "proved"]
    assert result["memory mode"] == "symbolic"
    assert any("aligned" in a for a in result["assumptions"]) and any("wrap" in a for a in result["assumptions"])
    index = json.loads((folder / "obligations" / "index.json").read_text())
    assert index["solver"]["name"] == "bitwuzla" and {o["logic"] for o in index["obligations"]} <= {"QF_BV", "QF_ABV"}
