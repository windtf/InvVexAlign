#!/usr/bin/env python3
"""The state of every condition in acceptance.toml, worked out from the results of a test run.

    python3 parity/acceptance.py --check             fail if the matrix names a test that does not exist
    python3 parity/acceptance.py [RESULTS...]        show which conditions hold and which are open
    python3 parity/acceptance.py --gate B [...]      the same for one gate, with the reasons

RESULTS are files that pytest wrote with ``--junitxml``. A condition holds only if each of its
checks ran and passed in one of them. A test that is missing, skipped, expected to fail or failed
leaves it open, and so does an empty list of checks. Without RESULTS everything is open.
"""

from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
import tomllib
import xml.etree.ElementTree as ElementTree
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

HERE = pathlib.Path(__file__).resolve().parent
MATRIX = HERE / "acceptance.toml"
GATES = ("A", "B", "C", "D", "E", "R")
MILESTONES = ("M1", "M2", "M3", "M4", "M5", "M6")


class MatrixError(ValueError):
    """acceptance.toml does not say what it has to say."""


@dataclass(frozen=True)
class Condition:
    id: str
    gate: str
    due: str
    needs: str
    checks: tuple[str, ...]
    #: What the checks do not show yet. It keeps the condition open.
    missing: str = ""
    #: What a person has to judge.
    review: str = ""


def conditions(text: str | None = None) -> dict[str, Condition]:
    """The matrix. TOML itself refuses an ID that is there twice."""
    data = tomllib.loads(MATRIX.read_text() if text is None else text)
    if data.get("schema") != 1:
        raise MatrixError(f"acceptance.toml has schema {data.get('schema')}, this program reads 1")
    found = {}
    for name, row in data["conditions"].items():
        if unknown := row.keys() - {"gate", "due", "needs", "checks", "missing", "review"}:
            raise MatrixError(f"{name}: unknown field {', '.join(sorted(unknown))}")
        entry = Condition(name, row["gate"], row["due"], row["needs"], tuple(row["checks"]), row.get("missing", ""), row.get("review", ""))
        if entry.gate not in GATES or entry.due not in MILESTONES or not entry.needs:
            raise MatrixError(f"{name}: needs a gate, a milestone and a text")
        found[name] = entry
    return found


# --------------------------------------------------------------------- results


def _test(name: str) -> str:
    """The function that a test belongs to, without its parameters."""
    return name.partition("[")[0]


def results(files: Iterable[pathlib.Path]) -> dict[str, str]:
    """The outcome of each test by its ID, from pytest's own files. The worse of two outcomes counts."""
    order = ("passed", "skipped", "failed")
    found: dict[str, str] = {}
    for file in files:
        # The files come from our own test run. The standard parser is good enough for them.
        for case in ElementTree.parse(file).iter("testcase"):
            module, _, name = case.get("classname", ""), None, case.get("name", "")
            outcome = "passed"
            for child in case:
                if child.tag in ("failure", "error"):
                    outcome = "failed"
                elif child.tag == "skipped":
                    outcome = "skipped"  # pytest reports an expected failure like this, too
            test = f"{module.replace('.', '/')}.py::{name}"
            found[test] = max(found.get(test, "passed"), outcome, key=order.index)
    return found


def problem(check: str, outcomes: Mapping[str, str]) -> str:
    """Why a check does not show anything, or an empty text if it passed as a whole."""
    chosen = [outcome for test, outcome in outcomes.items() if check in (test, _test(test), test.partition("::")[0])]
    if not chosen:
        return f"{check} did not run"
    bad = [outcome for outcome in chosen if outcome != "passed"]
    return f"{check}: {len(bad)} of {len(chosen)} {max(bad)}" if bad else ""


def open_because(condition: Condition, outcomes: Mapping[str, str]) -> list[str]:
    """What keeps a condition open. An empty list means that it holds."""
    if not condition.checks:
        return ["nothing checks it yet"]
    reasons = [text for check in condition.checks if (text := problem(check, outcomes))]
    return reasons + ([f"not shown yet: {condition.missing}"] if condition.missing else [])


# ---------------------------------------------------------------------- checking


def collected() -> set[str]:
    """Every test that pytest finds, by its ID."""
    command = [sys.executable, "-m", "pytest", "--collect-only", "-q", "-o", "addopts="]
    done = subprocess.run(command, cwd=HERE.parent, capture_output=True, text=True)
    if done.returncode:
        raise MatrixError(f"pytest cannot collect the tests: {done.stdout[-2000:]}{done.stderr[-2000:]}")
    return {row for row in done.stdout.splitlines() if "::" in row}


def targets() -> set[str]:
    """The commands of the Makefile."""
    rows = (HERE.parent / "Makefile").read_text().splitlines()
    return {f"make {row.partition(':')[0]}" for row in rows if row[:1].isalpha() and ":" in row and "=" not in row.partition(":")[0]}


def dangling(matrix: Mapping[str, Condition], tests: Iterable[str], commands: Iterable[str]) -> list[str]:
    """Checks that do not exist. Each would look like evidence and never be any."""
    known = {name for test in tests for name in (test, _test(test), test.partition("::")[0])} | set(commands)
    return [f"{entry.id} names {check}, which does not exist" for entry in matrix.values() for check in entry.checks if check not in known]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("results", nargs="*", type=pathlib.Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--gate", choices=GATES)
    options = parser.parse_args()
    matrix = conditions()
    if options.check:
        found = dangling(matrix, collected(), targets())
        for line in found:
            print(f"acceptance: {line}")
        checked = sum(bool(entry.checks) for entry in matrix.values())
        print(f"acceptance: {len(matrix)} conditions, {checked} with checks, {len(found)} checks that do not exist")
        return 1 if found else 0
    outcomes = results(options.results)
    by_gate = defaultdict(list)
    for entry in matrix.values():
        by_gate[entry.gate].append((entry, open_because(entry, outcomes)))
    for gate in GATES if options.gate is None else (options.gate,):
        rows = by_gate[gate]
        if options.gate:
            for entry, reasons in rows:
                print(f"acceptance: {entry.id:20} {'open, ' + '; '.join(reasons) if reasons else 'holds'}")
        print(f"acceptance: gate {gate}: {sum(not reasons for _, reasons in rows)} of {len(rows)} conditions hold")
    return 1 if any(reasons for rows in by_gate.values() for _, reasons in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
