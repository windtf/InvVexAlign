import ast
import json
import os
import subprocess
import sys
import tomllib
from dataclasses import replace

import acceptance
import judge
import pytest
import release

ROOT = release.ROOT
PUBLIC = "paper_example"
OPTIONAL = "s351-gcc"


@pytest.fixture(scope="module")
def pins():
    return release.load_pins()


def proof(name, programs):
    return {
        "id": name,
        "bundle_case_id": name,
        "evidence_case_id": name,
        **programs,
        "assistance": "automatic",
        "verdict": "EQUIVALENT",
        "transfer_holds": True,
        "obligations": 7,
        "claims": ["equivalence"],
        "verified_checks": {
            name: {
                "accepted": True,
                "verdict": "EQUIVALENT",
                "queries": 7,
                "discharged": 7,
                "open": [],
                "replays": [],
                "held against a case": True,
                "lifted again": name == "from the programs",
                "problems": [],
                "claims": ["equivalence"],
                "obligations": {"equivalence": {"required": 7, "discharged": 7}},
                "lacking": {"equivalence": 0},
            }
            for name in release.CHECKS
        },
    }


@pytest.fixture
def control(pins):
    conditions = {name: replace(row, checks=(f"test::{name}",), missing="") for name, row in pins.conditions.items()}
    tests = {row.checks[0]: "passed" for row in conditions.values()}
    inputs = {
        "pins": replace(pins, conditions=conditions),
        "test_outcomes": tests,
        "known_tests": set(tests),
        "evidence": [proof(name, programs) for name, programs in pins.cases.items()],
        "inventory": {"frozen": True, "gaps": []},
        "discrepancies": [{"id": "D-1", "status": "resolved"}],
        "policy_changes": [],
    }
    decision = release.evaluate(**inputs)
    assert decision.passed and decision.problems == [] and decision.offending_ids == []
    assert all(decision.gates[gate]["status"] == "PASS" for gate in acceptance.GATES)
    assert decision.summary == {
        "proved": 59,
        "required_proved": 58,
        "public_proved": 20,
        "pending_human_reviews": {row.id: row.review for row in pins.conditions.values() if row.review},
    }
    return inputs


def rejected(inputs, name, reason, gates):
    decision = release.evaluate(**inputs)
    assert not decision.passed
    assert name in decision.offending_ids
    assert any(f" {name}:" in line and reason in line for line in decision.problems), decision.problems
    for gate in gates:
        assert decision.gates[gate]["status"] == "FAIL"
    return decision


def case(inputs, name=PUBLIC):
    return next(row for row in inputs["evidence"] if row["id"] == name)


def test_complete_evidence(control):
    assert len(control["pins"].conditions) == 171
    assert control["pins"].optional_unknown == {OPTIONAL}
    assert control["pins"].public <= control["pins"].required


@pytest.mark.parametrize("field", ["verified_checks", "transfer_holds", "obligations"])
def test_bare_verdict(control, field):
    del case(control)[field]
    rejected(control, PUBLIC, "bare verdict", "BC")


@pytest.mark.parametrize("name", release.CHECKS)
def test_both_checks_must_accept(control, name):
    case(control)["verified_checks"][name]["accepted"] = False
    rejected(control, PUBLIC, "bare verdict", "BC")


def test_a_difference_needs_independent_replay(control):
    row = case(control)
    row["verdict"] = "DIFFERENT"
    for check in row["verified_checks"].values():
        check["verdict"] = "DIFFERENT"
    row["verified_checks"]["from the programs"]["replays"] = [{"side": side, "independent": True, "result": "agrees"} for side in ("left", "right")]
    row["independent_replay"] = True
    assert list(release.proof_problems(row)) == []
    row["independent_replay"] = False
    rejected(control, PUBLIC, "no independent replay", "BC")


def test_assisted_result(control):
    case(control)["assistance"] = "assisted"
    rejected(control, PUBLIC, "assisted", "BC")


def test_duplicate_id(control):
    control["evidence"].append(case(control).copy())
    rejected(control, PUBLIC, "duplicate", "BC")


def test_unknown_id(control):
    control["evidence"].append(proof("unlisted", control["pins"].cases[PUBLIC]))
    rejected(control, "unlisted", "unknown", "C")


@pytest.mark.parametrize("name", [OPTIONAL, PUBLIC])
def test_missing_case_with_58_successes(control, name):
    control["evidence"].remove(case(control, name))
    assert rejected(control, name, "missing", "C").summary["proved"] == 58


@pytest.mark.parametrize("field", ["bundle_case_id", "evidence_case_id", "left_sha256", "right_sha256"])
def test_swapped_ids(control, field):
    one, two = case(control), case(control, "strlen")
    one[field], two[field] = two[field], one[field]
    assert set(rejected(control, PUBLIC, "swapped", "BC").offending_ids) == {PUBLIC, "strlen"}


def test_only_s351_can_be_unknown(control):
    optional = case(control, OPTIONAL)
    optional["verdict"] = "UNKNOWN"
    for check in optional["verified_checks"].values():
        check["verdict"] = "UNKNOWN"
    assert release.evaluate(**control).passed
    optional.update(proof(OPTIONAL, control["pins"].cases[OPTIONAL]))
    case(control)["verdict"] = "UNKNOWN"
    rejected(control, PUBLIC, "expected EQUIVALENT", "BC")


@pytest.mark.parametrize("gate", acceptance.GATES)
def test_incomplete_gate_with_58_required_proofs(control, gate):
    condition = next(row for row in control["pins"].conditions.values() if row.gate == gate)
    del control["test_outcomes"][condition.checks[0]]
    decision = rejected(control, condition.id, "did not run", gate)
    assert decision.summary["required_proved"] == 58


def test_a_missing_note_keeps_a_gate_open(control):
    conditions = control["pins"].conditions
    conditions["N12"] = replace(conditions["N12"], missing="no proof")
    rejected(control, "N12", "no proof", "R")


def test_inventory_gap(control):
    control["inventory"]["gaps"].append("ADD-32")
    rejected(control, "ADD-32", "parity gap", "D")


def test_inventory_freeze_is_required(control):
    control["inventory"]["frozen"] = False
    rejected(control, "10.1.4", "missing inventory freeze", "D")


@pytest.mark.parametrize(
    "defect,reason",
    [
        ({"false_verdict": True}, "false verdict"),
        ({"prior_runs": [{"verdict": "DIFFERENT"}]}, "false verdict"),
        ({"solver_contradiction": True}, "solver contradiction"),
        ({"solver_disagreement": True}, "solver contradiction"),
        ({"omitted_behaviour": True}, "omitted behaviour"),
        ({"unexplained_refusal": True}, "omitted behaviour"),
        ({"dropped_obligation": True}, "omitted behaviour"),
        ({"coverage_complete": False}, "omitted behaviour"),
    ],
)
def test_release_blockers(control, defect, reason):
    case(control).update(defect)
    rejected(control, PUBLIC, reason, "BCR")


def test_solver_reports_disagree(control):
    case(control)["verified_checks"]["from the programs"]["verdict"] = "DIFFERENT"
    rejected(control, PUBLIC, "solver contradiction", "BC")


def test_a_previous_false_verdict_on_an_expected_unknown():
    run = {"verdict": "UNKNOWN"}
    assert not list(release.blockers(run, "UNKNOWN"))
    run["ever recorded"] = ["EQUIVALENT"]
    assert list(release.blockers(run, "UNKNOWN")) == ["false verdict"]


@pytest.mark.parametrize("defect", [{"status": "open"}, {"problem": "invalid ledger entry"}])
def test_open_discrepancy(control, defect):
    control["discrepancies"][0].update(defect)
    rejected(control, "D-1", "open discrepancy", "R")


def test_evidence_record(tmp_path, pins, monkeypatch, checkout):
    tests = ["tests/test_parity_acceptance.py::test_check" + str(i) for i in range(4)]
    monkeypatch.setattr(acceptance, "collected", lambda: set(tests))
    xml, output = tmp_path / "tests.xml", tmp_path / "evidence.json"
    xml.write_text(
        "<testsuite>"
        + "".join(
            f'<testcase classname="tests.test_parity_acceptance" name="test_check{i}">{status}</testcase>'
            for i, status in enumerate(("", "<failure/>", "<skipped/>"))
        )
        + "</testsuite>"
    )
    revision = release.git("rev-parse", "HEAD", checkout=checkout)
    release.write_junit_metadata(xml, "make test", checkout)
    record = release.build_evidence_record([xml], revision=revision, command="make test", out_path=output, checkout=checkout)
    assert json.loads(output.read_text()) == record
    rows = {row["id"]: row for row in record["conditions"]}
    assert len(rows) == len(record["conditions"]) == 171 and rows.keys() == pins.conditions.keys()
    for name, row in rows.items():
        condition = pins.conditions[name]
        assert row["revision"] == revision and row["command"] == "make test"
        assert row["gate"] == condition.gate and row["due"] == condition.due
        assert row["tests"] == list(condition.checks)
        assert row["inputs"]["junit"] == [str(xml)] and row["inputs"]["pins"]
        assert row["expected"] == release.EXPECTED and row["location"] == str(xml)
        assert row["review"] == condition.review
        assert row["exit_status"] == int(row["seen"]["status"] != "PASS")
    seen = rows["1.1-matrix"]["seen"]
    assert [seen[key] for key in ("passed", "failed", "skipped", "missing")] == [1, 1, 1, 1]
    assert seen["status"] == "FAIL"


def test_negative_checks_exist(pins):
    ids = [f"N{i:02}" for i in range(1, 16)] + [f"P{i:02}" for i in range(2, 7)]
    conditions = {name: pins.conditions[name] for name in ids}
    paths = {test.partition("::")[0] for row in conditions.values() for test in row.checks}
    tests = {
        f"{path}::{node.name}"
        for path in paths
        for node in ast.parse((ROOT / path).read_text()).body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    }
    assert acceptance.dangling(conditions, tests, []) == []


def run(*args):
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    return subprocess.run([sys.executable, *args], cwd=ROOT, env=env, text=True, capture_output=True)


def test_contract_commands():
    targets = "setup solver fixtures check-fixtures appendix lint test test-fast demo report mutants proofs extras exceptions review lock".split()
    parity = "prepare baseline case public paper collect fetch recheck report".split()
    assert {f"make {name}" for name in targets} | {f"make parity-{name}" for name in parity} <= acceptance.targets()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert project["project"]["scripts"]["aligncheck"] == "invexalign.cli:main"
    help_text = run("-m", "invexalign.cli", "--help")
    assert help_text.returncode == 0
    assert all(command in help_text.stdout for command in ("verify", "recheck", "replay", "explain"))
    scripts = "acceptance baseline candidate cases checker contracts demo erratum frozen importer manifest rebuild release"
    scripts += " report series spoil states strict suite transfer wider"
    for name in scripts.split():
        source = (ROOT / "parity" / f"{name}.py").read_text()
        assert 'if __name__ == "__main__":' in source and "main()" in source


@pytest.mark.parametrize(
    "args, message",
    [
        (["-m", "invexalign.cli", "verify", "absent.toml"], "absent.toml"),
        (["-m", "invexalign.cli", "recheck", "absent", "--solver-path", "absent-solver"], "absent-solver"),
        (["parity/release.py", "evaluate", "--junit", "absent.xml"], "absent.xml"),
        (["parity/acceptance.py", "--gate", "absent"], "invalid choice"),
    ],
)
def test_commands_explain_errors(args, message):
    done = run(*args)
    assert done.returncode != 0 and message in done.stderr


def test_pr_traceability(pins):
    prs = json.loads((ROOT / "docs/prs.json").read_text())["prs"]
    assert prs[8]["branch"] == "parity/gate-r-release"
    assert "m5b to m5g" in prs[6]["scope"]
    assert [row["pr"] for row in prs] == [1, 2, 3, 4, 5, 6, 7, 8, 10]
    assert [row["milestone"] for row in prs] == ["M1", "M2", "M3", "M4", "M4", "M5", "M5", "M5", "M6"]
    assert {category for row in prs for category in row["categories"]} == {"import", "infrastructure", "verifier", "results"}
    assert all(row["scope"] and row["categories"] and row["conditions"] for row in prs)
    assert {name for row in prs for name in row["conditions"]} == pins.conditions.keys()


@pytest.mark.parametrize(
    "path",
    [
        "parity/acceptance.toml",
        "parity/frozen.json",
        "requirements.lock",
        ".github/workflows/ci.yml",
        "parity/release.py",
        "parity/judge.py",
        "parity/candidate.py",
        "parity/acceptance.py",
    ],
)
def test_protected_policy(control, path):
    control["policy_changes"] = [path]
    rejected(control, path, "without external review", "R")


def checkout_at(checkout):
    (checkout / "parity").mkdir(parents=True)
    release.git("init", "-q", checkout=checkout)
    release.git("config", "user.name", "Test", checkout=checkout)
    release.git("config", "user.email", "test@example.com", checkout=checkout)
    release.git("config", "commit.gpgsign", "false", checkout=checkout)
    (checkout / "parity/judge.py").write_text("before")
    (checkout / "requirements.lock").write_text("before")
    (checkout / "Makefile").write_text("check-fixtures:\n\t@true\nextras:\n\t@false\n")
    release.git("add", ".", checkout=checkout)
    release.git("commit", "-qm", "base", checkout=checkout)
    return checkout


@pytest.fixture
def checkout(tmp_path):
    return checkout_at(tmp_path / "candidate")


def test_policy_diff_and_external_review(tmp_path, checkout):
    path = checkout / "requirements.lock"
    base = release.git("rev-parse", "HEAD", checkout=checkout)
    assert release.check_policy(base, checkout=checkout) == []
    path.write_text("after")
    assert release.check_policy(base, checkout=checkout) == ["requirements.lock"]
    review = tmp_path / "review.json"
    review.write_text(json.dumps({"base": base, "reviewer": "Reviewer", "files": {path.name: release.digest(path.read_bytes())}}))
    assert release.check_policy(base, review, checkout) == []
    with pytest.raises(ValueError, match="outside"):
        release.check_policy(base, checkout / "review.json", checkout)
    path.write_text("another change")
    assert release.check_policy(base, review, checkout) == ["requirements.lock"]


def test_policy_uses_candidate_checkout(tmp_path, checkout):
    other = checkout_at(tmp_path / "trusted")
    assert release.check_policy("HEAD", checkout=other) == []
    assert release.check_policy("HEAD", checkout=checkout) == []
    (checkout / "parity/judge.py").write_text("different")
    done = run("parity/release.py", "policy", "--checkout", str(checkout), "--base", "HEAD")
    assert done.returncode == 1 and "parity/judge.py" in done.stdout
    assert release.check_policy("HEAD", checkout=other) == []


def test_every_rule_is_protected():
    assert {f"parity/{name}" for name in judge.RULES} <= release.PROTECTED
    for path in ("src/invexalign/recheck.py", "parity/cases.py", "parity/cases/sample.toml", "parity/transfer.py", "parity/discrepancies.toml"):
        assert release.protected(path)


def test_unchecked_policy(control):
    del control["policy_changes"]
    rejected(control, "12.2-policy", "policy not checked", "R")


def test_empty_ledger(control):
    control["discrepancies"] = []
    rejected(control, "4.3-discrepancies", "missing ledger", "R")


@pytest.mark.parametrize("field", ["accepted", "verdict", "queries", "discharged", "replays", "open", "lifted again", "held against a case"])
def test_missing_check_field(control, field):
    del case(control)["verified_checks"]["from the programs"][field]
    rejected(control, PUBLIC, "bare verdict", "BC")


def test_demo_dry_run(tmp_path):
    out = tmp_path / "demo"
    xml, make = tmp_path / "pytest.xml", tmp_path / "make.xml"
    done = run("parity/demo.py", "--dry-run", "--out", str(out), "--junit", str(xml), "--make-junit", str(make), "--base", "reviewed")
    assert done.returncode == 0, done.stdout + done.stderr
    report = json.loads(done.stdout)
    assert report["dry_run"] and report["passed"] and not out.exists()
    assert [step["step"] for step in report["steps"]] == list(range(1, 7))
    commands = [row["command"] for step in report["steps"] for row in step["commands"]]
    assert any(cmd[1:3] == ["-I", "-S"] and "recheck" in cmd for cmd in commands)
    assert any("--regenerate" in cmd and "--case" in cmd for cmd in commands)
    assert any("replay" in cmd for cmd in commands)
    assert commands[-1][1:3] == ["parity/release.py", "evaluate"]
    assert commands[-1][3:8] == ["--junit", str(xml.resolve()), str(make.resolve()), "--check-policy-against", "reviewed"]


def test_release_command_names_the_wrong_case(control, monkeypatch, capsys, checkout):
    monkeypatch.setattr(sys, "argv", ["parity/release.py", "evaluate", "--json", "--checkout", str(checkout)])
    monkeypatch.setattr(release, "load_pins", lambda path: control["pins"])
    monkeypatch.setattr(release, "test_results", lambda *args: (control["test_outcomes"], control["known_tests"], []))
    monkeypatch.setattr(release, "comparisons", lambda *args: (control["evidence"], []))
    monkeypatch.setattr(release, "ledger", lambda *args: control["discrepancies"])
    monkeypatch.setattr(release, "inventory_results", lambda *args: control["inventory"])
    monkeypatch.setattr(release, "prior_problems", lambda *args: [])
    assert release.main() == 1
    assert json.loads(capsys.readouterr().out)["offending_ids"] == ["12.2-policy"]
    sys.argv.extend(["--check-policy-against", "HEAD"])
    assert release.main() == 0
    assert json.loads(capsys.readouterr().out)["passed"]
    del case(control)["verified_checks"]
    assert release.main() == 1
    result = json.loads(capsys.readouterr().out)
    assert result["offending_ids"] == [PUBLIC]
    assert any(PUBLIC in line and "bare verdict" in line for line in result["problems"])


def test_the_saved_report_cannot_grant_a_release(tmp_path):
    inventory = tmp_path / "inventory"
    inventory.mkdir()
    (inventory / "report.json").write_text(json.dumps({"parity_gaps": ["ADD-32"]}))
    done = run("parity/release.py", "evaluate", "--no-recheck", "--json", "--inventory-dir", str(inventory), "--discrepancies", str(tmp_path / "missing.toml"))
    assert done.returncode == 1, done.stderr
    decision = json.loads(done.stdout)
    assert not decision["passed"]
    assert {"ADD-32", "10.1.4", "4.3-discrepancies"} <= set(decision["offending_ids"])
    assert any("no fresh recheck" in problem for problem in decision["problems"])


def test_external_pins_cannot_be_replaced_by_the_report(tmp_path, pins):
    path = tmp_path / "pins.json"
    data = {"benchmarks": release.read(ROOT / "parity/benchmarks.json"), "frozen": pins.frozen, "acceptance": acceptance.MATRIX.read_text()}
    path.write_text(json.dumps(data))
    assert release.load_pins(path).cases == pins.cases
    data["benchmarks"]["public"][0] = "s351-gcc"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match=r"benchmarks\.json"):
        release.load_pins(path)


def test_only_the_complete_set_of_tests_counts(control):
    tests = control["test_outcomes"]
    test = control["pins"].conditions["N12"].checks[0]
    del tests[test]
    tests.update({test + "[1]": "passed", test + "[2]": "passed"})
    control["known_tests"] = set(tests)
    assert release.evaluate(**control).passed
    del tests[test + "[2]"]
    rejected(control, "N12", "1 of 2 did not run", "R")


def test_demo_explains_a_missing_solver(tmp_path):
    missing = tmp_path / "no-solver"
    done = run("parity/demo.py", "--dry-run", "--solver-path", str(missing))
    assert done.returncode == 1 and str(missing) in done.stderr


def test_recheck_must_cover_every_equivalence_obligation(control):
    check = case(control)["verified_checks"]["from the programs"]
    counts = {"required": 7, "discharged": 7}
    check["obligations"] = {"equivalence": counts}
    assert release.evaluate(**control).passed
    counts["discharged"] -= 1
    rejected(control, PUBLIC, "omitted behaviour", "BC")


def test_make_runs_record_success_and_failure(checkout, tmp_path, monkeypatch):
    assert set(release.make_targets()) == {"parity-prepare", "check-fixtures", "extras", "mutants"}
    out = tmp_path / "make.xml"
    assert release.run_make(["check-fixtures", "extras"], out, checkout) == 1
    metadata = release.read(release.metadata_path(out))
    assert metadata["command"] == "make check-fixtures\nmake extras"
    assert metadata["revision"] == release.git("rev-parse", "HEAD", checkout=checkout)
    assert metadata["dirty"] is False
    assert metadata["junit_sha256"] == release.digest(out.read_bytes())
    monkeypatch.setattr(acceptance, "collected", set)
    outcomes, _, _ = release.test_results([out], checkout)
    assert outcomes == {"make check-fixtures": "passed", "make extras": "failed"}


def test_record_uses_the_run_that_supplied_each_check(checkout, tmp_path, monkeypatch):
    xml, make, output = (tmp_path / name for name in ("tests.xml", "make.xml", "evidence.json"))
    xml.write_text('<testsuite><testcase classname="tests.test_parity_acceptance" name="test_ok"/></testsuite>')
    make.write_text('<testsuite><testcase classname="make" name="parity-prepare"/></testsuite>')
    release.write_junit_metadata(xml, "python -m pytest", checkout)
    release.write_junit_metadata(make, "make parity-prepare", checkout)
    monkeypatch.setattr(acceptance, "collected", lambda: {"tests/test_parity_acceptance.py::test_ok"})
    args = ["parity/release.py", "record", "--checkout", str(checkout), "--junit", str(xml), str(make), "--out", str(output)]
    monkeypatch.setattr(sys, "argv", args)
    assert release.main() == 0
    rows = {row["id"]: row for row in release.read(output)["conditions"]}
    for name, path, command in (("1.1-matrix", xml, "python -m pytest"), ("5.3-prepare", make, "make parity-prepare")):
        row = rows[name]
        assert row["exit_status"] == 0 and row["location"] == str(path)
        assert row["command"] == command and row["revision"] == release.git("rev-parse", "HEAD", checkout=checkout)


def test_invalid_run_metadata_blocks_record_and_evaluate(checkout, tmp_path, monkeypatch, capsys):
    xml = tmp_path / "tests.xml"
    xml.write_text('<testsuite><testcase classname="tests.test_parity_acceptance" name="test_ok"/></testsuite>')
    metadata = release.write_junit_metadata(xml, "make test", checkout)
    marker = release.metadata_path(xml)
    monkeypatch.setattr(acceptance, "collected", set)
    assert release.test_results([xml], checkout)[0] == {"tests/test_parity_acceptance.py::test_ok": "passed"}
    output = tmp_path / "result.json"
    for defect, message in [
        ({"revision": "old"}, "stale"),
        ({"dirty": True}, "dirty"),
        ({"junit_sha256": "wrong"}, "SHA-256"),
        ({"junit_file": "other.xml"}, "JUnit file"),
        ({"command": ""}, "no test command"),
        (None, "missing"),
    ]:
        if defect is None:
            marker.unlink()
        else:
            marker.write_text(json.dumps(metadata | defect))
        for action in (["record", "--out", str(output)], ["evaluate"]):
            monkeypatch.setattr(sys, "argv", ["parity/release.py", *action, "--checkout", str(checkout), "--junit", str(xml)])
            assert release.main() == 1
            assert message in capsys.readouterr().err
            assert not output.exists()


def test_a_dirty_run_cannot_pass_after_cleanup(checkout, tmp_path):
    xml = tmp_path / "tests.xml"
    xml.write_text("<testsuite/>")
    file = checkout / "requirements.lock"
    file.write_text("changed")
    assert release.write_junit_metadata(xml, "make test", checkout)["dirty"]
    file.write_text("before")
    with pytest.raises(ValueError, match="dirty"):
        release.test_results([xml], checkout)


def test_demo_identifies_missing_test_runs_before_verification(tmp_path):
    done = run("parity/demo.py", "--base", "HEAD", "--junit", str(tmp_path / "missing.xml"), "--make-junit", str(tmp_path / "missing-make.xml"))
    assert done.returncode == 1
    assert "run-tests" in done.stderr and "run-make" in done.stderr
    assert "missing.xml" in done.stderr and "missing-make.xml" in done.stderr


def test_demo_requires_every_gate_script_for_a_real_run(monkeypatch, tmp_path):
    from parity import demo

    monkeypatch.setattr(demo, "ROOT", tmp_path)
    assert demo.run_step(5, "Check gates", [], {}, True)["passed"]
    assert not demo.run_step(5, "Check gates", [], {}, False)["passed"]


def test_run_make_mutants_leaves_checkout_clean_and_valid(checkout):
    (checkout / ".gitignore").write_text("runs/\n")
    (checkout / "docs").mkdir()
    (checkout / "docs/mutants.md").write_text("committed\n")
    (checkout / "Makefile").write_text("mutants:\n\tmkdir -p $$(dirname $(or $(OUT),docs/mutants.md))\n\techo 'elapsed' > $(or $(OUT),docs/mutants.md)\n")
    release.git("add", ".gitignore", "docs/mutants.md", "Makefile", checkout=checkout)
    release.git("commit", "-m", "add mutants target", checkout=checkout)
    xml = checkout / "runs/make.xml"
    assert release.run_make(["mutants"], xml, checkout) == 0
    assert not release.run_state(checkout)[1]
    assert (checkout / "docs/mutants.md").read_text() == "committed\n"
    assert (checkout / "runs/mutants.md").read_text() == "elapsed\n"
    assert release.test_results([xml], checkout)[0] == {"make mutants": "passed"}


def test_check_scripts_are_protected():
    for path in (
        "tools/mutants.py",
        "tools/extras.py",
        "tools/bind_cases.py",
        "tools/get_bitwuzla.py",
        "fixtures/build.py",
        "parity/importer.py",
        "parity/manifest.py",
        "parity/rebuild.py",
        "parity/states.py",
        "parity/erratum.py",
        "parity/report.py",
    ):
        assert release.protected(path), path


def test_mutants_cli_accepts_relative_out_path(tmp_path, monkeypatch, capsys):
    from tools import mutants

    class DummyPool:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def imap(self, fn, items):
            return []

    class DummyCtx:
        def Pool(self, *args, **kwargs):
            return DummyPool()

    monkeypatch.setattr(mutants, "ROOT", tmp_path)
    monkeypatch.setattr(mutants, "CASES", ())
    monkeypatch.setattr(mutants, "report", lambda results, elapsed: "ok\n")
    monkeypatch.setattr(mutants.multiprocessing, "get_context", lambda name: DummyCtx())
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["mutants.py", "--out", "runs/mutants.md"])
    assert mutants.main() == 0
    assert (tmp_path / "runs/mutants.md").read_text() == "ok\n"
    assert "wrote runs/mutants.md" in capsys.readouterr().out


def test_dirty_checkout_after_clean_run_blocks_release(checkout, monkeypatch):
    import types

    (checkout / "notes.txt").write_text("clean\n")
    release.git("add", "notes.txt", checkout=checkout)
    release.git("commit", "-m", "add notes", checkout=checkout)
    (checkout / "notes.txt").write_text("modified after test run\n")
    pins = release.load_pins()
    monkeypatch.setattr(release, "comparisons", lambda *a, **kw: ([], []))
    monkeypatch.setattr(release, "prior_problems", lambda *a, **kw: [])
    monkeypatch.setattr(release, "ledger", lambda *a, **kw: [{"id": "D01", "status": "resolved"}])
    monkeypatch.setattr(release, "inventory_results", lambda *a, **kw: {"parity_gaps": [], "frozen": True})
    opts = types.SimpleNamespace(
        check_policy_against="HEAD",
        review=None,
        series=None,
        no_recheck=False,
        discrepancies=None,
        inventory_dir=None,
    )
    decision = release.evaluate_checkout(opts, pins, {}, set(), checkout)
    assert not decision.passed
    assert any("uncommitted changes" in p for p in decision.problems)
