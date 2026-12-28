"""T10 and T11: saved evidence can be checked, and cannot be quietly changed."""

import hashlib
import json
import pathlib
import shutil

import pytest
import toy

from invexalign import bundle
from invexalign.case import from_mapping
from invexalign.cli import main
from invexalign.recheck import recheck
from invexalign.solver import Budget, Solver
from invexalign.verify import DIFFERENT, EQUIVALENT, UNDECIDED, Settings, verify

SIDE = {"binary": "none", "sha256": "0" * 64, "symbol": "f", "isa": "toy", "abi": "toy", "arguments": {"B": "a", "N": "nw"}}
CASE = {
    "schema": 1,
    "name": "toy-bitflip",
    "left": SIDE,
    "right": SIDE,
    "contract": {
        "inputs": {"B": 64, "N": 32},
        "must_admit": {"an odd length": "(= ((_ extract 0 0) N) #b1)"},
        "buffer": {"base": "B", "count": "N", "stride": 4, "align": 4},
    },
}


@pytest.fixture(scope="module")
def make(bitwuzla, tmp_path_factory):
    def run(right, **settings):
        case = from_mapping(CASE, pathlib.Path())
        outcome = verify(case.problem(toy.words(), right), Settings(bitwuzla, plan=case.tests, **settings))
        folder = tmp_path_factory.mktemp("runs") / "one"
        bundle.write(outcome, case, folder)
        return outcome, folder

    return run


@pytest.fixture(scope="module")
def proved(make):
    return make(toy.pairs())


@pytest.fixture(scope="module")
def refuted(make):
    return make(toy.pairs(value_mask=0xFFFFFFFF))


# -------------------------------------------------------------- what is inside


def test_the_bundle_has_every_part(proved, refuted):
    names = {p.relative_to(proved[1]).as_posix() for p in proved[1].rglob("*") if p.is_file()}
    assert {
        "result.json", "case.json", "manifest.json", "alignment.json", "alignment.svg", "invariants.json", "functions/left.json",
        "functions/right.json", "traces/training.jsonl", "traces/held-out.jsonl", "obligations/index.json",
    } <= names  # fmt: skip
    assert (refuted[1] / "counterexample.json").is_file()
    assert not (proved[1] / "counterexample.json").exists()


def test_the_result_keeps_the_two_claims_apart(proved, refuted):
    result = json.loads((proved[1] / "result.json").read_text())
    assert result["verdict"] == EQUIVALENT
    assert [c["status"] for c in result["claims"]] == ["proved", "proved"]
    assert result["seed"] == 20190622 and result["versions"]["bitwuzla"] == "0.11.1"
    assert any("does not wrap" in a for a in result["assumptions"])
    result = json.loads((refuted[1] / "result.json").read_text())
    assert result["verdict"] == DIFFERENT
    assert [c["status"] for c in result["claims"]] == ["refuted", "not proved"]


def test_each_query_is_described_in_the_index(proved):
    index = json.loads((proved[1] / "obligations" / "index.json").read_text())
    assert index["solver"] == {"name": "bitwuzla", "version": "0.11.1", "options": []}
    for entry in index["obligations"]:
        text = (proved[1] / "obligations" / entry["file"]).read_text()
        assert text.count("(check-sat)") == 1 and "(get-value" not in text
        assert hashlib.sha256(text.encode()).hexdigest() == entry["sha256"]
        assert f"(set-logic {entry['logic']})" in text
        assert entry["purpose"] and entry["expected"] == entry["actual"]
    assert len(index["graph checks"]) == 5 and not any(index["graph checks"].values())


def test_every_retained_edge_points_at_trace_rows(proved):
    folder = proved[1]
    alignment = json.loads((folder / "alignment.json").read_text())
    traces = {t["test"]: t for t in map(json.loads, (folder / "traces" / "training.jsonl").read_text().splitlines())}
    for edge in alignment["edges"]:
        assert edge["examples"], edge["name"]
        for example in edge["examples"]:
            for side in ("left", "right"):
                first, last = example[f"{side} rows"]
                assert [r["at"] for r in traces[example["test"]][side]["rows"][first : last + 1]] == edge[side]


def test_a_bundle_reads_back_as_the_same_proof(proved):
    outcome, folder = proved
    saved = bundle.read(folder)
    assert saved.graph == outcome.attempt.graph
    assert saved.invariants == outcome.attempt.refined.invariants
    assert saved.ranks == outcome.attempt.ranks


def test_a_folder_that_is_not_a_bundle_is_left_alone(proved, tmp_path):
    (tmp_path / "thesis.txt").write_text("do not delete")
    outcome, _ = proved
    with pytest.raises(bundle.BundleError, match="left alone"):
        bundle.write(outcome, from_mapping(CASE, pathlib.Path()), tmp_path)
    assert (tmp_path / "thesis.txt").read_text() == "do not delete"


# --------------------------------------------------------------------- recheck


def test_an_untouched_bundle_is_accepted(proved, refuted, bitwuzla):
    for outcome, folder in (proved, refuted):
        report = recheck(folder, bitwuzla)
        assert report.accepted, report.problems
        assert report.verdict == outcome.verdict
        assert report.confirmed == report.queries > 0


QUERY = "obligations/preservation-e2-0.smt2"


def edit(name, change):
    def apply(folder):
        path = folder / name
        path.write_text(change(path.read_text()))

    return apply


def edit_json(name, change):
    def apply(folder):
        path = folder / name
        data = json.loads(path.read_text())
        change(data)
        path.write_text(json.dumps(data))

    return apply


def drop_query(folder):
    (folder / QUERY).unlink()
    edit_json("obligations/index.json", lambda d: d.update(obligations=[e for e in d["obligations"] if e["file"] not in QUERY]))(folder)


def add_fact(data):
    data["nodes"]["n1"]["kept"].append({"kind": "range", "text": "N = 4", "term": "(= N #x00000004)"})


def swap_block(data):
    """Pretend that the wide loop flips something else."""
    (store,) = [e for e in data["blocks"]["+3"]["events"] if e["kind"] == "store"]
    store["value"] = "load0"


def reseal(folder):
    """What a careful forger would do: make the manifest fit again."""
    manifest = json.loads((folder / "manifest.json").read_text())
    files = (p for p in folder.rglob("*") if p.is_file() and p.name != "manifest.json")
    manifest["files"] = {p.relative_to(folder).as_posix(): bundle.digest(p) for p in files}
    (folder / "manifest.json").write_text(json.dumps(manifest))


FORGERIES = {
    "a query made trivially true": (edit(QUERY, lambda s: s.replace("; goal", "(assert false)\n; goal")), "is not the query"),
    "a query deleted with its entry": (drop_query, "is missing"),
    "a query that is cut short": (edit(QUERY, lambda s: s[:-20]), "is not a valid query"),
    "a query that uses integers": (edit(QUERY, lambda s: s.replace("(declare-const B (_ BitVec 64))", "(declare-const B Int)")), "is not a valid query"),
    "a query with two checks": (edit(QUERY, lambda s: s.replace("(check-sat)", "(check-sat)\n(check-sat)")), "is not a valid query"),
    "a query that declares another logic": (edit(QUERY, lambda s: s.replace("QF_ABV", "ALL")), "is not a valid query"),
    "an edge deleted": (edit_json("alignment.json", lambda d: d["edges"].pop(1)), "cannot read the evidence"),
    "an invented invariant": (edit_json("invariants.json", add_fact), "is not the query"),
    "other block semantics": (edit_json("functions/right.json", swap_block), "is not the query"),
    "a rank deleted": (edit_json("invariants.json", lambda d: d["ranks"].clear()), "belongs to no rule"),
    "a weaker contract": (edit_json("case.json", lambda d: d["contract"].update(assume={"short": "(bvult N #x00000009)"})), "is not the query"),
    "a wrong answer in the index": (edit_json("obligations/index.json", lambda d: d["obligations"][-1].update(actual="sat")), "but the bundle says sat"),
    "a graph check left out": (edit_json("obligations/index.json", lambda d: d["graph checks"].popitem()), "the graph checks in the index"),
    "a bounded run dressed up as a proof": (edit_json("case.json", lambda d: d.update(memory={"mode": "bounded"})), "bounded memory mode cannot prove"),
}  # fmt: skip


@pytest.mark.parametrize("name", FORGERIES)
def test_a_forged_bundle_is_rejected_even_with_a_matching_manifest(proved, bitwuzla, tmp_path, name):
    forge, reason = FORGERIES[name]
    folder = tmp_path / "copy"
    shutil.copytree(proved[1], folder)
    forge(folder)
    assert not recheck(folder, bitwuzla).accepted
    reseal(folder)
    report = recheck(folder, bitwuzla)
    assert not report.accepted
    assert any(reason in p for p in report.problems), report.problems


@pytest.mark.parametrize("change", ["missing", "extra", "changed", "no manifest"])
def test_the_manifest_covers_every_file(proved, bitwuzla, tmp_path, change):
    folder = tmp_path / "copy"
    shutil.copytree(proved[1], folder)
    if change == "missing":
        (folder / "alignment.svg").unlink()
    elif change == "extra":
        (folder / "note.txt").write_text("hello")
    elif change == "changed":
        (folder / "traces" / "training.jsonl").write_text("{}\n")
    else:
        (folder / "manifest.json").unlink()
    if change == "no manifest":
        with pytest.raises(bundle.BundleError):
            recheck(folder, bitwuzla)
    else:
        assert recheck(folder, bitwuzla).verdict == "none"


def test_a_timeout_during_recheck_is_not_a_confirmation(proved, bitwuzla):
    report = recheck(proved[1], bitwuzla, budget=Budget(timeout_ms=100))
    assert not report.accepted
    assert any("time limit" in p for p in report.problems)


def test_a_contradicting_second_solver_blocks_acceptance(proved, bitwuzla, tmp_path):
    liar = tmp_path / "liar"
    liar.write_text("#!/bin/sh\necho sat\n")
    liar.chmod(0o755)
    report = recheck(proved[1], bitwuzla, second=Solver("liar", str(liar), "1"))
    assert not report.accepted
    assert all(p.startswith("second solver") for p in report.problems)


# ---------------------------------------------------------------- command line


def test_recheck_on_the_command_line(proved, tmp_path, capsys):
    assert main(["recheck", str(proved[1])]) == 0
    assert "ACCEPTED: EQUIVALENT" in capsys.readouterr().out
    folder = tmp_path / "copy"
    shutil.copytree(proved[1], folder)
    (folder / QUERY).unlink()
    assert main(["recheck", str(folder)]) == 1
    assert "REJECTED" in capsys.readouterr().out


def test_replay_on_the_command_line(refuted, capsys):
    assert main(["replay", str(refuted[1] / "counterexample.json")]) == 0
    shown = capsys.readouterr().out
    assert "as recorded" in shown and "reproduced: byte 4 of buffer" in shown


def test_replay_notices_a_difference_that_does_not_come_back(refuted, tmp_path, capsys):
    folder = tmp_path / "copy"
    shutil.copytree(refuted[1], folder)
    edit_json("counterexample.json", lambda d: d["right"]["output"].update(buffer="00" * 8))(folder)
    assert main(["replay", str(folder / "counterexample.json")]) == 3  # the manifest no longer fits
    reseal(folder)
    assert main(["replay", str(folder / "counterexample.json")]) == 1
    assert "NOT AS RECORDED" in capsys.readouterr().out


def test_explain_shows_the_loop_with_its_rows(proved, capsys):
    assert main(["explain", str(proved[1]), "--edge", "e2"]) == 0
    shown = capsys.readouterr().out
    assert "L takes 4 blocks: +1 +2 +1 +2 +1" in shown and "R takes 2 blocks: +2 +3 +2" in shown
    assert main(["explain", str(proved[1]), "--edge", "e9"]) == 3
    assert "no edge e9" in capsys.readouterr().err


def test_a_missing_solver_is_an_error_and_not_a_verdict(proved, monkeypatch, capsys):
    monkeypatch.setenv("INVEXALIGN_BITWUZLA", "/nonexistent/bitwuzla")
    assert main(["recheck", str(proved[1])]) == 3
    shown = capsys.readouterr()
    assert "bitwuzla" in shown.err.lower() and not shown.out


def test_an_undecided_run_leaves_evidence_too(make, bitwuzla):
    outcome, folder = make(toy.lost_successor())
    assert outcome.verdict == UNDECIDED
    result = json.loads((folder / "result.json").read_text())
    assert (result["verdict"], result["kind"]) == (UNDECIDED, "successor")
    assert recheck(folder, bitwuzla).accepted
