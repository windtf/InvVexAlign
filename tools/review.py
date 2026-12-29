#!/usr/bin/env python3
"""Show that the tests for a finding of the review fail on the code that had the fault, and pass on today's.

    .venv/bin/python tools/review.py              compare every finding with docs/review.json
    .venv/bin/python tools/review.py R5           or some of them
    .venv/bin/python tools/review.py R5 --record  write down what comes out

docs/review.toml says for each finding which commit had the fault and which tests are about it. The old source is
unpacked into an empty folder. Then today's version of those tests goes in, with the files that they need and that the
old commit did not have. A control has to pass on both sides. So a failure on the old side is about the finding, not
about a test that cannot run there.

Later changes can teach a test words that the old code does not know. A finding then names the commit that has the
repair and the tests as they were, and that commit takes the place of today's code.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import xml.etree.ElementTree as ElementTree

ROOT = pathlib.Path(__file__).resolve().parents[1]
PLAN = ROOT / "docs" / "review.toml"
RECORD = ROOT / "docs" / "review.json"
PASSED = "passed"
#: As much of a failure's message as the record keeps.
WIDTH = 200


def plan() -> dict:
    return tomllib.loads(PLAN.read_text())


def record() -> dict:
    return json.loads(RECORD.read_text()) if RECORD.exists() else {}


def unpack(commit: str, folder: pathlib.Path) -> None:
    packed = subprocess.run(["git", "-C", str(ROOT), "archive", commit], capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as files:
        files.extractall(folder, filter="data")


def bring(files: list[str], tree: pathlib.Path, folder: pathlib.Path) -> None:
    """Copy some files and folders of the tree with the repair over the old source."""
    for pattern in files:
        found = sorted(tree.glob(pattern))
        if not found:
            raise SystemExit(f"review: there is no {pattern}")
        for source in found:
            target = folder / source.relative_to(tree)
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copyfile(source, target)


def said(case: ElementTree.Element) -> str:
    """How a test ended, and the first words of its complaint."""
    for child in case:
        if child.tag in ("failure", "error", "skipped"):
            words = " ".join((child.get("message") or "").split())
            return f"{child.tag}: {words}"[:WIDTH]
    return PASSED


def results(report: pathlib.Path) -> dict[str, str]:
    """What a JUnit report says about each test, under the name that pytest takes."""
    found = {}
    for case in ElementTree.parse(report).getroot().iter("testcase"):
        found[case.get("classname", "").replace(".", "/") + ".py::" + case.get("name", "")] = said(case)
    return found


def run(folder: pathlib.Path, tests: list[str], report: pathlib.Path) -> dict[str, str]:
    solver = os.environ.get("INVEXALIGN_BITWUZLA", str(ROOT / ".tools" / "bitwuzla" / "bin" / "bitwuzla"))
    around = {**os.environ, "PYTHONPATH": str(folder / "src"), "INVEXALIGN_BITWUZLA": solver, "PYTHONDONTWRITEBYTECODE": "1"}
    command = [sys.executable, "-m", "pytest", "-q", "-o", "addopts=", "-p", "no:cacheprovider", f"--junitxml={report}", *tests]
    done = subprocess.run(command, cwd=folder, env=around, capture_output=True, text=True, check=False)
    if done.returncode not in (0, 1):
        raise SystemExit(f"review: pytest did not run in {folder}\n{(done.stdout + done.stderr)[-3000:]}")
    return results(report)


def outcome(finding: dict) -> tuple[dict[str, str], dict[str, str]]:
    """How each test of a finding ends on the old code, and on the code with the repair."""
    with tempfile.TemporaryDirectory() as scratch:
        old, new = pathlib.Path(scratch) / "old", ROOT
        unpack(finding["before"], old)
        if "at" in finding:
            new = pathlib.Path(scratch) / "new"
            unpack(finding["at"], new)
        bring(finding["take"], new, old)
        before = run(old, finding["tests"], pathlib.Path(scratch) / "before.xml")
        after = run(new, finding["tests"], pathlib.Path(scratch) / "after.xml")
    return dict(sorted(before.items())), after


def complaints(finding: dict, before: dict[str, str], after: dict[str, str]) -> list[str]:
    """What keeps these results from being evidence for a repair."""
    wrong = [f"{test} ran on one side only" for test in sorted(before.keys() ^ after.keys())]
    wrong += [f"{test} does not pass with the repair: {end}" for test, end in after.items() if end != PASSED]
    if all(end == PASSED for end in before.values()):
        wrong.append("every test passes on the old code, too")
    for control in finding["control"]:
        # A name without brackets stands for all its parameters.
        same = [test for test in before if test == control or test.startswith(control + "[")]
        if not same:
            wrong.append(f"the control {control} did not run")
        wrong += [f"the control {test} fails on the old code: {before[test]}" for test in same if before[test] != PASSED]
    return wrong


def differences(before: dict[str, str], saved: dict) -> list[str]:
    """Tests that end in another way than recorded. The words of a failure may hold paths and times, so only the end counts."""
    then = saved.get("on the old code", {})
    return [
        f"{test} ends in another way than recorded"
        for test in sorted({*before, *then})
        if (before.get(test) == PASSED, test in before) != (then.get(test) == PASSED, test in then)
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("names", nargs="*", metavar="FINDING")
    parser.add_argument("--record", action="store_true")
    options = parser.parse_args()
    findings, saved, status = plan(), record(), 0
    if unknown := set(options.names) - set(findings):
        parser.error(f"no such finding: {', '.join(sorted(unknown))}")
    for name in options.names or findings:
        finding = findings[name]
        before, after = outcome(finding)
        wrong = complaints(finding, before, after)
        if not options.record:
            wrong += differences(before, saved.get(name, {}))
        failed = sum(end != PASSED for end in before.values())
        where = f"On {finding['at'][:8]}" if "at" in finding else "Today"
        print(f"review: {name:5} on {finding['before'][:8]} {failed} of {len(before)} tests fail." + ("" if wrong else f" {where} all pass."))
        print("".join(f"    {line}\n" for line in wrong), end="")
        status |= bool(wrong)
        saved[name] = {"before": finding["before"], "on the old code": before}
    if options.record and not status:
        RECORD.write_text(json.dumps({name: saved[name] for name in findings if name in saved}, indent=1) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main())
