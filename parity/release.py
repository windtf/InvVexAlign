"""Decide whether a release has evidence for every case and condition.

Use --pins with a trusted directory containing benchmarks.json, frozen.json and
acceptance.toml, or a JSON object with benchmarks, frozen and acceptance (TOML text).
Use run-tests and run-make to write JUnit results and their .meta.json files.
Use --checkout to select the candidate. Keep the evaluator and pins in a trusted checkout.
For a policy review, run the trusted evaluator with --base and a review file outside
the checkout. The file names the full base commit, reviewer and files (path to new
SHA-256, or null for a deletion). Only the reviewer supplies this file.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import shlex
import subprocess
import sys
import tomllib
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import acceptance
import frozen
import judge

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PROTECTED = frozenset(
    {
        "parity/acceptance.toml",
        "parity/frozen.json",
        "parity/benchmarks.json",
        "parity/plan.toml",
        "requirements.lock",
        ".github/workflows/ci.yml",
        "parity/release.py",
        *((Path("parity") / name).as_posix() for name in judge.RULES),
        "parity/cases.py",
        "parity/discrepancies.toml",
        "parity/acceptance.py",
        "parity/frozen.py",
        "parity/inventory.py",
        "parity/inventory/frozen.json",
        "parity/discrepancies.py",
        "parity/beyond.py",
        "parity/beyond/reference.json",
        "parity/further.toml",
        "parity/importer.py",
        "parity/manifest.py",
        "parity/rebuild.py",
        "parity/states.py",
        "parity/erratum.py",
        "parity/report.py",
        "fixtures/build.py",
        "tools/bind_cases.py",
        "tools/get_bitwuzla.py",
        "tools/mutants.py",
        "tools/extras.py",
        "pyproject.toml",
        "Makefile",
    }
)
CHECKS = judge.CHECKS
EXPECTED = "all checks pass, no missing/skipped/failed, no missing note"


@dataclass(frozen=True)
class Pins:
    cases: dict[str, dict]
    public: frozenset[str]
    required: frozenset[str]
    optional_unknown: frozenset[str]
    conditions: dict[str, acceptance.Condition]
    frozen: dict
    inputs: tuple[str, ...]
    protected_paths: frozenset[str] = PROTECTED


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read(path: Path) -> dict:
    try:
        return json.loads(path.read_bytes())
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def load_pins(path: Path = HERE) -> Pins:
    if path.is_dir():
        files = [path / name for name in ("benchmarks.json", "frozen.json", "acceptance.toml")]
        benchmarks, hashes, matrix = read(files[0]), read(files[1]), files[2].read_text()
        if digest(files[0].read_bytes()) != hashes["files"]["parity/benchmarks.json"]:
            raise ValueError(f"{files[0]} differs from the reviewed benchmarks")
    else:
        files = [path]
        data = read(path)
        benchmarks, hashes, matrix = data["benchmarks"], data["frozen"], data["acceptance"]
    original = frozen.kept()
    for name, expected in hashes["files"].items():
        if name not in original or digest(original[name]) != expected:
            raise ValueError(f"{name} differs from the reviewed copy")
    if benchmarks != json.loads(original["parity/benchmarks.json"]):
        raise ValueError("benchmarks.json differs from the reviewed benchmarks")
    manifest = json.loads(original["parity/manifest.json"])["cases"]
    examples = benchmarks["examples"]
    names = [*examples, *(f"{kernel}-{target}" for kernel in benchmarks["kernels"] for target in benchmarks["targets"])]
    public = frozenset([*examples, *benchmarks["public"]])
    optional = frozenset(benchmarks["paper_timeout"])
    if len(names) != 59 or set(names) != manifest.keys() or len(public) != 20 or not public <= manifest.keys() or optional != {"s351-gcc"}:
        raise ValueError("benchmarks.json must identify the 59 reviewed cases, 20 public cases and s351-gcc")
    cases = {name: {f"{side}_sha256": manifest[name][side]["sha256"] for side in ("left", "right")} for name in names}
    return Pins(cases, public, frozenset(names) - optional, optional, acceptance.conditions(matrix), hashes, tuple(map(str, files)))


@dataclass
class ReleaseDecision:
    passed: bool
    gates: dict[str, dict]
    problems: list[str]
    offending_ids: list[str]
    summary: dict

    def block(self, gates, name, reason):
        message = f"Gate {'/'.join(gates)} {name}: {reason}"
        self.passed = False
        self.problems.append(message)
        if name not in self.offending_ids:
            self.offending_ids.append(name)
        for gate in gates:
            self.gates[gate]["status"] = "FAIL"
            self.gates[gate]["problems"].append(message)


def condition_results(conditions, outcomes, known):
    selected = defaultdict(set)
    for test in set(known) | outcomes.keys():
        for key in (test, test.partition("[")[0], test.partition("::")[0]):
            selected[key].add(test)
    for condition in conditions.values():
        tests = set().union(*(selected[key] or {key} for key in condition.checks))
        ran = {test: outcomes[test] for test in tests if test in outcomes}
        reasons = acceptance.open_because(condition, ran, tests)
        counts = Counter(outcomes.get(test, "missing") for test in tests)
        seen = {key: counts[key] for key in ("passed", "failed", "skipped", "missing")}
        yield condition, {**seen, "status": "FAIL" if reasons else "PASS", "reasons": reasons}


def metadata_path(junit_path):
    return junit_path.with_name(junit_path.name + ".meta.json")


def run_state(checkout):
    return git("rev-parse", "HEAD", checkout=checkout), bool(git("status", "--porcelain", checkout=checkout))


def write_junit_metadata(junit_path: Path, command: str, checkout: Path = ROOT, *, started=None):
    revision, dirty = run_state(checkout)
    if started is not None:
        dirty |= started != (revision, False)
    metadata = {
        "revision": revision,
        "dirty": dirty,
        "command": command,
        "junit_sha256": digest(junit_path.read_bytes()),
        "junit_file": junit_path.name,
    }
    metadata_path(junit_path).write_text(json.dumps(metadata, indent=2) + "\n")
    return metadata


def verified_metadata(path, data, revision):
    sidecar = metadata_path(path)
    if not sidecar.is_file():
        raise ValueError(f"missing {sidecar}. Use run-tests or run-make to create fresh evidence")
    metadata = read(sidecar)
    if metadata.get("junit_file") != path.name or metadata.get("junit_sha256") != digest(data):
        raise ValueError(f"{path} does not match the JUnit file and SHA-256 in {sidecar}")
    if metadata.get("revision") != revision:
        raise ValueError(f"{path} is stale. Expected revision {revision}, got {metadata.get('revision')}")
    if metadata.get("dirty") is not False:
        raise ValueError(f"{path} came from a dirty or unverified checkout")
    if not isinstance(metadata.get("command"), str) or not metadata["command"].strip():
        raise ValueError(f"{sidecar} has no test command")
    return metadata


@dataclass(frozen=True)
class TestRun:
    path: Path
    revision: str
    command: str
    checks: set[str]


def test_results(paths, checkout=ROOT):
    if not paths:
        return {}, set(), []
    revision = git("rev-parse", "HEAD", checkout=checkout)
    runs, outcomes = [], {}
    order = ("passed", "skipped", "failed")
    for path in paths:
        data = path.read_bytes()
        metadata = verified_metadata(path, data, revision)
        checks = set()
        for test, outcome in acceptance.results([io.BytesIO(data)]).items():
            if test.startswith("make.py::"):
                test = "make " + test.removeprefix("make.py::")
            outcomes[test] = max(outcomes.get(test, "passed"), outcome, key=order.index)
            checks.update((test, test.partition("[")[0], test.partition("::")[0]))
        runs.append(TestRun(path, revision, metadata["command"], checks))
    return outcomes, acceptance.collected(), runs


def write_record(pins, outcomes, known, runs, out_path):
    if not runs:
        raise ValueError("recording evidence requires --junit")
    inputs = {"junit": [str(run.path) for run in runs], "pins": list(pins.inputs)}
    rows = []
    for condition, seen in condition_results(pins.conditions, outcomes, known):
        sources = [run for run in runs if run.checks.intersection(condition.checks)] or runs
        rows.append(
            {
                "id": condition.id,
                "gate": condition.gate,
                "due": condition.due,
                "review": condition.review,
                "revision": sources[0].revision,
                "tests": list(condition.checks),
                "command": "\n".join(dict.fromkeys(run.command for run in sources)),
                "inputs": inputs,
                "expected": EXPECTED,
                "seen": seen,
                "exit_status": int(seen["status"] != "PASS"),
                "location": ", ".join(str(run.path) for run in sources),
            }
        )
    record = {"conditions": rows}
    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(record, indent=2) + "\n")
    return record


def build_evidence_record(junit_paths, *, revision=None, command=None, out_path=None, checkout=ROOT) -> dict:
    outcomes, known, runs = test_results(list(map(Path, junit_paths)), checkout)
    for run in runs:
        if (revision is not None and revision != run.revision) or (command is not None and command != run.command):
            raise ValueError(f"{run.path} has a different revision or test command")
    return write_record(load_pins(), outcomes, known, runs, Path(out_path) if out_path else None)


def make_targets():
    return sorted({check.removeprefix("make ") for row in acceptance.conditions().values() for check in row.checks if check.startswith("make ")})


def run_make(targets, out, checkout=ROOT):
    targets = targets or make_targets()
    if any(target.startswith("-") or not target.replace("-", "_").isidentifier() for target in targets):
        raise ValueError("supply make target names without flags")
    started = run_state(checkout)
    suite = ET.Element("testsuite", name="make", tests=str(len(targets)))
    commands = []
    failures = 0
    for target in targets:
        args = ["make", target, "OUT=runs/mutants.md"] if target == "mutants" else ["make", target]
        commands.append(shlex.join(args))
        status = subprocess.run(args, cwd=checkout).returncode
        case = ET.SubElement(suite, "testcase", classname="make", name=target)
        if status:
            failures += 1
            ET.SubElement(case, "failure", message=f"make {target} exited with status {status}")
    suite.set("failures", str(failures))
    out.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(suite).write(out, encoding="utf-8", xml_declaration=True)
    write_junit_metadata(out, "\n".join(commands), checkout, started=started)
    return int(bool(failures))


def run_tests(out, checkout=ROOT):
    started = run_state(checkout)
    out.parent.mkdir(parents=True, exist_ok=True)
    before = out.stat().st_mtime_ns if out.exists() else None
    args = [sys.executable, "-m", "pytest", "-n", "auto", "--dist", "loadgroup", f"--junitxml={out.resolve()}"]
    status = subprocess.run(args, cwd=checkout).returncode
    if not out.is_file() or out.stat().st_mtime_ns == before:
        raise ValueError(f"pytest did not write a new report to {out}")
    write_junit_metadata(out, shlex.join(args), checkout, started=started)
    return status


def blockers(row, expected):
    verdicts = {row.get("verdict"), row.get("reported"), row.get("once recorded"), *row.get("ever recorded", ())}
    definite = verdicts & {"EQUIVALENT", "DIFFERENT"}
    if row.get("false_verdict") or definite - {expected}:
        yield "false verdict"
    conflict = "solvers contradict each other" in row.get("reason", "")
    if conflict or row.get("solver_contradiction") or row.get("solver_disagreement") or len(definite) > 1:
        yield "solver contradiction"
    omissions = ("omitted_behaviour", "unexplained_refusal", "dropped_obligation", "dropped_obligations", "incomplete_coverage")
    if any(row.get(key) for key in omissions) or row.get("coverage_complete", True) is not True:
        yield "omitted behaviour"


def complete_equivalence(check, obligations):
    claims = check["obligations"]
    if not isinstance(check["claims"], list) or not isinstance(check["lacking"], dict):
        return False
    if not isinstance(claims, dict) or "equivalence" not in claims or check["lacking"].get("equivalence") != 0:
        return False
    for counts in claims.values():
        if not isinstance(counts, dict):
            return False
        required, discharged = counts.get("required"), counts.get("discharged")
        if type(required) is not int or type(discharged) is not int or not 0 <= discharged <= required:
            return False
    equivalence = claims["equivalence"]
    return (
        "equivalence" in check["claims"]
        and equivalence["discharged"] == equivalence["required"] > 0
        and sum(item["required"] for item in claims.values()) == check["queries"] == obligations
        and sum(item["discharged"] for item in claims.values()) == check["discharged"]
    )


def proof_problems(row):
    verdict = row.get("verdict")
    if row.get("assistance") != "automatic":
        yield "assisted or unspecified search"
    checks = row.get("verified_checks") or {}
    fields = {"accepted", "verdict", "queries", "discharged", "open", "replays", "problems", "held against a case", "lifted again"}
    if verdict == "EQUIVALENT":
        fields.update(("claims", "lacking", "obligations"))
    for name in CHECKS:
        check = checks.get(name) if isinstance(checks, Mapping) else None
        if not isinstance(check, Mapping) or not fields <= check.keys() or check["accepted"] is not True or check["problems"] != []:
            yield f"bare verdict, no accepted check {name}"
            continue
        if (
            check["held against a case"] is not True
            or (name == "from the programs" and check["lifted again"] is not True)
            or not isinstance(check["replays"], list)
            or check["open"] != []
            or type(check["queries"]) is not int
            or type(check["discharged"]) is not int
            or not 0 <= check["discharged"] <= check["queries"]
        ):
            yield f"bare verdict, incomplete check {name}"
            continue
        if check.get("solver_contradiction") or check.get("solver_disagreement") or check["verdict"] != verdict:
            yield f"solver contradiction in check {name}"
        if verdict == "EQUIVALENT" and not complete_equivalence(check, row.get("obligations")):
            yield f"omitted behaviour in check {name}"
        if verdict == "DIFFERENT" and name == "from the programs":
            confirmed = {item["side"] for item in check["replays"] if item.get("independent") is True and item.get("result") == "agrees"}
            if row.get("independent_replay") is not True or confirmed != {"left", "right"}:
                yield "bare verdict, no independent replay"
    if verdict != "UNKNOWN" and row.get("transfer_holds") is not True:
        yield "bare verdict, no proof that the historical claim follows"
    if verdict == "EQUIVALENT" and (row.get("open", {}).get("equivalence") or "equivalence" not in row.get("claims", [])):
        yield "omitted behaviour, the equivalence claim is open"
    if verdict == "EQUIVALENT" and (type(row.get("obligations")) is not int or row["obligations"] <= 0):
        yield "bare verdict, no proof obligations"


def protected(path, paths=PROTECTED):
    return path in paths or path.startswith(("tests/", "parity/series/", "parity/cases/", "src/invexalign/", ".github/workflows/"))


def evaluate(pins: Pins, evidence, *, test_outcomes=None, known_tests=None, discrepancies=None, inventory=None, policy_changes=None) -> ReleaseDecision:
    totals = Counter(condition.gate for condition in pins.conditions.values())
    reports = {gate: {"status": "PASS", "conditions": totals[gate], "problems": []} for gate in acceptance.GATES}
    decision = ReleaseDecision(True, reports, [], [], {})
    fail = decision.block
    for gate in reports:
        if not totals[gate]:
            fail(gate, gate, "missing gate conditions")
    for condition, seen in condition_results(pins.conditions, test_outcomes or {}, known_tests or ()):
        if seen["reasons"]:
            fail(condition.gate, condition.id, ", ".join(seen["reasons"]))
    decision.summary = check_comparisons(pins, evidence, decision)
    decision.summary["pending_human_reviews"] = {row.id: row.review for row in pins.conditions.values() if row.review}
    check_inventory(inventory, decision)
    check_discrepancies(discrepancies, decision)
    if policy_changes is None:
        fail("R", "12.2-policy", "policy not checked (supply --check-policy-against)")
    for path in policy_changes or ():
        if protected(path, pins.protected_paths):
            fail("R", path, "protected policy changed without external review")
    return decision


def check_comparisons(pins, evidence, decision):
    fail = decision.block
    seen_ids, proved = set(), set()
    for row in evidence:
        name = row.get("id") or "<missing ID>"
        gates = "BC" if name in pins.public else "C"
        for run in (row, *row.get("prior_runs", ())):
            for reason in blockers(run, "EQUIVALENT"):
                fail(gates + "R", name, reason if run is row else f"prior run: {reason}")
        if name in seen_ids:
            fail(gates, name, "duplicate comparison")
            proved.discard(name)
            continue
        seen_ids.add(name)
        if name not in pins.cases:
            fail("C", name, "unknown comparison")
            continue
        for field in ("bundle_case_id", "evidence_case_id"):
            if field in row and row[field] != name:
                fail(gates, name, f"swapped ID in {field} ({row[field]})")
        if not (row.get("bundle_case_id") or row.get("evidence_case_id")):
            fail(gates, name, "bare verdict, missing bundle identity")
        for field, sha in pins.cases[name].items():
            if row.get(field) != sha:
                fail(gates, name, f"swapped or missing program {field}")
        for reason in proof_problems(row):
            fail(gates, name, reason)
        verdict = row.get("verdict")
        if verdict == "EQUIVALENT" and name not in decision.offending_ids:
            proved.add(name)
        elif verdict != "EQUIVALENT" and not (name in pins.optional_unknown and verdict == "UNKNOWN"):
            fail(gates, name, f"expected EQUIVALENT, saw {verdict}")
    for name in sorted(pins.cases.keys() - seen_ids):
        fail("BC" if name in pins.public else "C", name, "missing case")
    return {"proved": len(proved), "required_proved": len(proved & pins.required), "public_proved": len(proved & pins.public)}


def check_inventory(inventory, decision):
    fail = decision.block
    if not inventory or inventory.get("frozen") is not True:
        fail("D", "10.1.4", "missing inventory freeze")
    inventory = inventory or {}
    gaps = inventory.get("parity_gaps", inventory.get("gaps"))
    if not isinstance(gaps, list):
        fail("D", "10.1.5", "missing inventory report")
        gaps = []
    if inventory.get("problem"):
        fail("D", "10.1.5", inventory["problem"])
    for gap in gaps:
        fail("D", gap["id"] if isinstance(gap, dict) else gap, "reference-supported form has a parity gap")


def check_discrepancies(discrepancies, decision):
    fail = decision.block
    if not discrepancies:
        fail("R", "4.3-discrepancies", "open discrepancy, missing ledger")
    seen_discrepancies = set()
    for entry in discrepancies or ():
        name = entry.get("id") or entry.get("discrepancy_id")
        if not isinstance(name, str) or not name.strip():
            fail("R", "4.3-discrepancies", "open discrepancy, missing ID")
            continue
        if name in seen_discrepancies and not entry.get("problem"):
            fail("R", name, "open discrepancy, duplicate ID")
        seen_discrepancies.add(name)
        if entry.get("status") != "resolved" or entry.get("problem"):
            fail("R", name, f"open discrepancy {entry.get('problem', '')}".rstrip())


def git(*args, checkout: Path = ROOT):
    done = subprocess.run(["git", *args], cwd=checkout, capture_output=True, text=True)
    if done.returncode:
        raise ValueError(done.stderr.strip() or f"git {args[0]} failed")
    return done.stdout.strip()


def check_policy(base: str, review: Path | None = None, checkout: Path = ROOT) -> list[str]:
    checkout = checkout.resolve()
    revision = git("rev-parse", "--verify", "--end-of-options", base + "^{commit}", checkout=checkout)
    changed = git("diff", "--no-renames", "--name-only", "-z", revision, "--", checkout=checkout).split("\0")
    untracked = git("ls-files", "-z", "--others", "--exclude-standard", checkout=checkout).split("\0")
    paths = {path for path in changed + untracked if protected(path)}
    if review:
        if review.resolve().is_relative_to(checkout):
            raise ValueError("the policy review must come from outside this checkout")
        approved = read(review)
        if approved.get("base") != revision or not approved.get("reviewer", "").strip():
            raise ValueError("the policy review must name the reviewer and the full base revision")
        for path, sha in approved["files"].items():
            file = checkout / path
            if path in paths and not file.is_symlink() and (digest(file.read_bytes()) if file.exists() else None) == sha:
                paths.remove(path)
    return sorted(paths)


def ledger(path, checkout: Path = ROOT):
    if not path.is_file():
        return [{"id": "4.3-discrepancies", "problem": f"missing {path}"}]
    try:
        import discrepancies

        data = tomllib.loads(path.read_text())
        entries = data.get("discrepancies")
        if (
            type(data.get("schema")) is not int
            or data["schema"] != 1
            or not isinstance(entries, list)
            or not entries
            or not all(isinstance(e, dict) for e in entries)
        ):
            raise ValueError("expected schema 1 and a list of discrepancies")
        errors = discrepancies.problems(entries, root=checkout)
        for problem in errors:
            name = next((entry["id"] for entry in entries if isinstance(entry.get("id"), str) and problem.startswith(entry["id"] + " ")), "4.3-discrepancies")
            entries.append({"id": name, "problem": problem})
        return entries
    except (ImportError, OSError, ValueError, KeyError, TypeError) as error:
        return [{"id": "4.3-discrepancies", "problem": f"{path}: {error}"}]


def inventory_results(folder, pins):
    freeze, report = folder / "frozen.json", folder / "report.json"
    result = {"frozen": False}
    try:
        if report.is_file():
            result["parity_gaps"] = read(report).get("parity_gaps")
        if not freeze.is_file():
            return result
        expected = pins.frozen.get("inventory", {}).get("inventory/frozen.json")
        if digest(freeze.read_bytes()) != expected:
            raise ValueError(f"{freeze} has no matching external pin")
        result["frozen"] = True
        if report.is_file():
            import inventory

            inventory.check(folder)
    except (ImportError, OSError, KeyError, ValueError, TypeError) as error:
        result["problem"] = f"inventory check failed: {error}"
    return result


def prior_problems(pins, checkout: Path = ROOT):
    here = checkout / "parity"
    attempts = here / "attempts" / "published.json"
    if not attempts.is_file() or digest(attempts.read_bytes()) != pins.frozen["attempts"]:
        yield "3.4.7", f"{attempts} does not match its pin"
    for series, sha in pins.frozen["published"].items():
        publication = here / "published" / f"{series}.json"
        if not publication.is_file() or digest(publication.read_bytes()) != sha:
            yield series, f"{publication} does not match its pin"
            continue
        published = read(publication)
        source = here / "series" / f"{series}.json"
        if digest(source.read_bytes()) != published["record"]["sha256"]:
            yield series, f"{source} does not match its pin"
            continue
        record = read(source)
        expected = record["comparisons"] | record.get("further", {})
        runs = list(published["attempts"].values())
        ledger = here / "attempts" / "candidate" / f"{series}.json"
        if digest(ledger.read_bytes()) != published["ledger"]["sha256"]:
            yield series, f"{ledger} does not match its pin"
        runs.extend(read(ledger)["attempts"])
        for path in (here / "validated").glob(f"{series}-*.json"):
            for row in read(path)["attempts"].values():
                runs.append({"comparison": row["comparison"], **row["answer"]})
        for row in runs:
            name = row["comparison"]
            if name not in expected:
                yield name, f"unknown comparison in {series}"
                continue
            for reason in blockers(row, expected[name]["expected"]):
                yield name, f"{reason} in {series}"


def comparisons(pins, series_name, recheck, checkout: Path = ROOT):
    import candidate
    import history
    import series

    here = checkout / "parity"
    places = history.Places(
        work=checkout / ".tools/parity/candidate",
        ledgers=here / "attempts/candidate",
        published=here / "published",
        validated=here / "validated",
        pins=here / "frozen.json",
        clone=checkout,
    )
    name = series_name or series.PLAN["series"]
    if name not in series.names():
        raise ValueError(f"unknown series {name}")
    record = series.frozen(name)
    entries = series.entries(record)
    validated = candidate.record_of(name, record, places)
    issues = []
    if record != read(here / "series" / f"{name}.json") or series.source_digest(checkout / "src") != record["tool"]["source sha256"]:
        issues.append((name, "the candidate differs from the frozen series"))
    if name not in pins.frozen["published"]:
        issues.append((name, "missing external publication pin"))
    if not series.current(name) or not series.of_this_tool(record):
        issues.append((name, "this series belongs to a different plan or tool"))
    if recheck:
        standing = candidate.standing(name, places)
        issues.extend((name, reason) for reason in standing["problems"])
        selected = {}
        for case, choice in standing["decisions"].items():
            if choice["counts"]:
                selected[case] = choice["counts"]
            if choice.get("disputed"):
                issues.append((case, ", ".join(choice["disputed"])))
            if not choice["counts"] and case in pins.cases and case not in pins.optional_unknown:
                issues.append((case, choice["why"]))
        runs = standing["attempts"]
    else:
        report = read(here / "report.json")
        if report["now"]["series"] != name:
            raise ValueError(f"report.json does not cover series {name}")
        issues.append((name, "no fresh recheck, the saved report alone cannot authorize release"))
        runs = report["runs"]
        selected = {row["comparison"]: row["attempt"] for row in runs if row["counts"]}
    for run in runs:
        case = run["comparison"]
        if case in pins.optional_unknown and run.get("verdict") == "UNKNOWN" and run["state"] == judge.FINISHED:
            selected.setdefault(case, run["attempt"])
    rows = []
    for run in runs:
        case, attempt = run["comparison"], run["attempt"]
        if case not in entries:
            issues.append((case, f"unknown comparison in {attempt}"))
            continue
        entry = entries[case]
        for reason in blockers(run, entry["expected"]):
            issues.append((case, f"{reason} in {attempt}"))
        if case not in pins.cases:
            continue
        if selected.get(case) != attempt:
            continue
        saved = validated.rows.get(attempt, {})
        answer = saved.get("answer", {})
        checks = saved.get("checks", {})
        if run.get("state") != judge.FINISHED or run.get("verdict") != answer.get("verdict") or not run.get("checked"):
            issues.append((case, f"{attempt} has no matching checked result"))
            continue
        if run.get("pack", {}).get("sha256") != saved.get("pack sha256"):
            issues.append((case, f"{attempt} has a different evidence archive"))
            continue
        replay = checks.get("from the programs", {}).get("replays", [])
        confirmed = {item["side"] for item in replay if item["independent"] and item["result"] == "agrees"}
        rows.append(
            {
                **answer,
                "independent_replay": confirmed == {"left", "right"},
                "id": case,
                "bundle_case_id": judge.name_of(Path(attempt)),
                "evidence_case_id": saved["comparison"],
                "left_sha256": entry["left"]["sha256"],
                "right_sha256": entry["right"]["sha256"],
                "transfer_holds": answer.get(judge.CLAIM) == judge.FOLLOWS,
                "verified_checks": checks,
            }
        )
    return rows, issues


def evaluate_checkout(options, pins, outcomes, known, checkout: Path = ROOT):
    here = checkout / "parity"
    changes = check_policy(options.check_policy_against, options.review, checkout) if options.check_policy_against else None
    if options.review and not options.check_policy_against:
        raise ValueError("--review requires --check-policy-against")
    rows, issues = comparisons(pins, options.series, not options.no_recheck, checkout)
    decision = evaluate(
        pins,
        rows,
        test_outcomes=outcomes,
        known_tests=known,
        discrepancies=ledger(options.discrepancies or here / "discrepancies.toml", checkout),
        inventory=inventory_results(options.inventory_dir or here / "inventory", pins),
        policy_changes=changes,
    )
    if run_state(checkout)[1]:
        decision.block("R", "12.2-policy", "checkout has uncommitted changes")
    for name, reason in dict.fromkeys([*issues, *prior_problems(pins, checkout)]):
        decision.block("R", name, reason)
    return decision


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    gate = commands.add_parser("evaluate")
    gate.add_argument("--junit", nargs="+", type=Path, default=[])
    gate.add_argument("--pins", type=Path, default=HERE)
    gate.add_argument("--series")
    gate.add_argument("--no-recheck", action="store_true", help="diagnose saved results without granting release")
    gate.add_argument("--discrepancies", type=Path)
    gate.add_argument("--inventory-dir", type=Path)
    gate.add_argument("--record", type=Path)
    gate.add_argument("--check-policy-against")
    gate.add_argument("--review", type=Path)
    gate.add_argument("--json", action="store_true")
    record = commands.add_parser("record")
    record.add_argument("--junit", nargs="+", type=Path, required=True)
    record.add_argument("--out", type=Path, required=True, dest="record")
    policy = commands.add_parser("policy")
    policy.add_argument("--base", required=True)
    policy.add_argument("--review", type=Path)
    make = commands.add_parser("run-make", help="run the make checks and save JUnit evidence")
    make.add_argument("targets", nargs="*")
    make.add_argument("--out", type=Path)
    tests = commands.add_parser("run-tests", help="run pytest and save JUnit evidence")
    tests.add_argument("--out", type=Path)
    for subcommand in (gate, policy, record, make, tests):
        subcommand.add_argument("--checkout", type=Path, default=ROOT)
    options = parser.parse_args()
    checkout = options.checkout.resolve()
    try:
        if options.action == "run-make":
            return run_make(options.targets, options.out or checkout / "runs/make.xml", checkout)
        if options.action == "run-tests":
            return run_tests(options.out or checkout / "runs/tests.xml", checkout)
        if options.action == "policy":
            changes = check_policy(options.base, options.review, checkout)
            for path in changes:
                print(f"{path}: protected policy changed without external review")
            return int(bool(changes))
        pins = load_pins(getattr(options, "pins", HERE))
        outcomes, known, runs = test_results(options.junit, checkout)
        if options.record:
            write_record(pins, outcomes, known, runs, options.record)
        if options.action == "record":
            print(f"Wrote {len(pins.conditions)} conditions to {options.record}")
            return 0
        decision = evaluate_checkout(options, pins, outcomes, known, checkout)
    except (OSError, ImportError, ValueError, KeyError, TypeError, AttributeError, ET.ParseError) as error:
        message = f"release: cannot {options.action}: {error}"
        if getattr(options, "json", False):
            print(json.dumps({"passed": False, "problems": [message]}))
        else:
            print(message, file=sys.stderr)
        return 1
    if options.json:
        print(json.dumps(asdict(decision), indent=2))
    else:
        for name, result in decision.gates.items():
            print(f"Gate {name} {result['status']}")
        for problem in decision.problems:
            print(problem)
    return int(not decision.passed)


if __name__ == "__main__":
    sys.exit(main())
