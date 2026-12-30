#!/usr/bin/env python3
"""Show that the tests for a finding of the reviews fail on the code that had the fault, and pass on today's.

    .venv/bin/python tools/review.py              compare every finding with docs/review.json
    .venv/bin/python tools/review.py R5           or some of them
    .venv/bin/python tools/review.py R5 --record  write down what comes out

docs/review.toml says for each finding which commits had the fault and which tests are about it. The old source is
unpacked into an empty folder. Then today's version of those tests goes in, with the files that they need and that the
old commit did not have. A control has to pass on both sides. So a failure on the old side is about the finding, not
about a test that cannot run there. Three of these commits need a function of Python 3.13. An older Python gets it from
one file that is added to the unpacked source. No file of a commit is changed.

Later changes can teach a test words that the old code does not know. A finding then names the commit that has the
repair and the tests as they were, and that commit takes the place of today's code.

For each finding, runs/review/NAME.json gets a row for every test and every parameter: what was changed and what was
not, what each side did, what was expected, the control that goes with it, and the commands to repeat it. The tests of
the second review say these things themselves, with the fixture in tests/telling.py.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import io
import json
import os
import pathlib
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import xml.etree.ElementTree as ElementTree
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
PLAN = ROOT / "docs" / "review.toml"
RECORD = ROOT / "docs" / "review.json"
ROWS = ROOT / "runs" / "review"
PASSED = "passed"
#: As much of a failure's message as the record keeps.
WIDTH = 200
#: These commits call ``itertools.batched`` with ``strict``, which only Python 3.13 has. The project promises 3.12, and there
#: their search ends with a TypeError before a test gets to its point. The last one has the repair of some findings, but not this one.
NEED_BATCHED = (
    "fe53001a7e744fb21da99cdc18e7711d003f881523d5bc3bce30f9816c8a05ac",
    "b49470e3f1b737ee591e775efa38e1f14859d17f68ffab46ed2e0ff50e49dd5f",
    "722acaf62d596bc5aea011aec7b0e2652861e7a61f58f4436e0dd102083f1142",
)
#: Python runs a file with this name before anything else.
ADDED = "src/sitecustomize.py"
BATCHED = '''"""tools/review.py added this file. It gives an older Python the itertools.batched of Python 3.13."""

import itertools

plain = itertools.batched


def batched(iterable, n, *, strict=False):
    for batch in plain(iterable, n):
        if strict and len(batch) != n:
            raise ValueError("batched(): incomplete batch")
        yield batch


itertools.batched = batched
'''


@dataclasses.dataclass
class Side:
    """What one revision did with the tests of a finding."""

    commit: str
    command: str
    ends: dict[str, str]
    #: What each test told about itself, and how long it took.
    facts: dict[str, dict]
    seconds: dict[str, float]


def plan() -> dict:
    return tomllib.loads(PLAN.read_text())


def record() -> dict:
    return json.loads(RECORD.read_text()) if RECORD.exists() else {}


def git(*arguments: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *arguments], capture_output=True, check=True, text=True).stdout.strip()


def unpack(commit: str, folder: pathlib.Path) -> None:
    packed = subprocess.run(["git", "-C", str(ROOT), "archive", commit], capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as files:
        files.extractall(folder, filter="data")


def added(commit: str) -> dict[str, str]:
    """What an old commit gets besides the tests, so that it can run at all."""
    return {ADDED: BATCHED} if commit in NEED_BATCHED and sys.version_info < (3, 13) else {}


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


def cases(report: pathlib.Path) -> dict[str, ElementTree.Element]:
    """The tests of a JUnit report, under the names that pytest takes."""
    tests = ElementTree.parse(report).getroot().iter("testcase")
    return {test.get("classname", "").replace(".", "/") + ".py::" + test.get("name", ""): test for test in tests}


def told(case: ElementTree.Element) -> dict:
    return {entry.get("name", ""): json.loads(entry.get("value", "null")) for entry in case.iter("property")}


def solver() -> str:
    return os.environ.get("INVEXALIGN_BITWUZLA", str(ROOT / ".tools" / "bitwuzla" / "bin" / "bitwuzla"))


def run(commit: str, folder: pathlib.Path, tests: list[str], report: pathlib.Path) -> Side:
    around = {**os.environ, "PYTHONPATH": str(folder / "src"), "INVEXALIGN_BITWUZLA": solver(), "PYTHONDONTWRITEBYTECODE": "1"}
    # An unpacked commit has no history. A test that needs one, for the packed files on another branch, finds it here.
    around["INVEXALIGN_HISTORY"] = str(ROOT)
    command = [sys.executable, "-m", "pytest", "-q", "-o", "addopts=", "-p", "no:cacheprovider", f"--junitxml={report}", *tests]
    done = subprocess.run(command, cwd=folder, env=around, capture_output=True, text=True, check=False)
    if done.returncode not in (0, 1):
        raise SystemExit(f"review: pytest did not run in {folder}\n{(done.stdout + done.stderr)[-3000:]}")
    found = cases(report)
    return Side(
        commit,
        " ".join(["python", *command[1:8], *tests]),
        {test: said(case) for test, case in sorted(found.items())},
        {test: told(case) for test, case in found.items()},
        {test: float(case.get("time", 0)) for test, case in found.items()},
    )


def place(commit: str, folder: pathlib.Path) -> pathlib.Path:
    """The source of a commit in an empty folder, with what it needs to run here."""
    unpack(commit, folder)
    for name, text in added(commit).items():
        (folder / name).write_text(text)
    return folder


def sides(finding: dict) -> tuple[list[Side], Side]:
    """How the tests of a finding end on each commit that had the fault, and on the code with the repair. All of them run at the same time."""
    with tempfile.TemporaryDirectory() as scratch:
        new = place(finding["at"], pathlib.Path(scratch) / "new") if "at" in finding else ROOT
        places = {commit: place(commit, pathlib.Path(scratch) / commit[:8]) for commit in (finding["before"], *finding.get("also", []))}
        for old in places.values():
            bring(finding["take"], new, old)
        with ThreadPoolExecutor() as at_once:
            olds = [at_once.submit(run, commit, old, finding["tests"], old.with_suffix(".xml")) for commit, old in places.items()]
            now = at_once.submit(run, finding.get("at") or git("rev-parse", "HEAD"), new, finding["tests"], pathlib.Path(scratch) / "after.xml")
            return [side.result() for side in olds], now.result()


def is_control(finding: dict, test: str) -> bool:
    """A name without brackets stands for all its parameters."""
    return any(test == control or test.startswith(control + "[") for control in finding["control"])


def complaints(finding: dict, before: dict[str, str], after: dict[str, str]) -> list[str]:
    """What keeps these results from being evidence for a repair."""
    wrong = [f"{test} ran on one side only" for test in sorted(before.keys() ^ after.keys())]
    wrong += [f"{test} does not pass with the repair: {end}" for test, end in after.items() if end != PASSED]
    if all(end == PASSED for end in before.values()):
        wrong.append("every test passes on the old code, too")
    for control in finding["control"]:
        same = [test for test in before if is_control({"control": [control]}, test)]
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


def recorded(saved: dict, commit: str) -> dict:
    """The part of the record that is about one of the old commits."""
    return saved if saved.get("before") == commit else {"on the old code": saved.get("also", {}).get(commit, {})}


def digests(finding: dict) -> dict[str, str]:
    """The files with the tests, as they ran on both sides."""

    def content(name: str) -> bytes:
        if "at" not in finding:
            return (ROOT / name).read_bytes()
        return subprocess.run(["git", "-C", str(ROOT), "show", f"{finding['at']}:{name}"], capture_output=True, check=True).stdout

    files = {test.partition("::")[0] for test in finding["tests"]} | {entry for entry in finding["take"] if entry.endswith(".py") and "*" not in entry}
    return {name: hashlib.sha256(content(name)).hexdigest() for name in sorted(files)}


#: What a test tells about itself goes into these parts of its row, and all else stands beside them.
PARTS = {
    "invocation": ("command", "exit status"),
    "trigger": ("changed", "fixed", "reached"),
    "decision": ("expected", "control", "said"),
    "evidence": ("evidence",),
}


def rows(finding: dict, olds: list[Side], now: Side) -> list[dict]:
    """The record of each test and each parameter. It passes only if today's code did what is wanted and the row can show it."""
    found = []
    for test, end in now.ends.items():
        name, _, parameter = test.partition("[")
        facts, control = now.facts[test], is_control(finding, test)
        failed = [old for old in olds if old.ends.get(test, PASSED) != PASSED]
        gaps = [] if end == PASSED else [f"it does not pass today: {end}"]
        gaps += [f"the control does not pass on {old.commit[:8]}" for old in failed if control]
        note = "a control, which passes on both sides" if control else "" if failed else "it passes on the old code as well, so it shows no old failure"
        known = {fact for part in PARTS.values() for fact in part} | {"row"}
        before = {}
        for old in olds:
            then = old.facts.get(test, {})
            before[old.commit] = {
                "ended": old.ends.get(test, "did not run"),
                **{fact: then[fact] for fact in ("command", "exit status", "said", "reached") if fact in then},
                # Whatever else came out in another way there.
                **{fact: value for fact, value in then.items() if fact not in known and value != facts.get(fact)},
            }
        found.append(
            {
                "identity": {"row": facts.get("row", ""), "test": name, "parameter": parameter.removesuffix("]")},
                "invocation": {"test": f"python -m pytest -o addopts= '{test}'", "seconds": round(now.seconds[test], 2)}
                | {fact: facts[fact] for fact in PARTS["invocation"] if fact in facts},
                "trigger": {fact: facts[fact] for fact in PARTS["trigger"] if fact in facts},
                "control and decision": {fact: facts[fact] for fact in ("expected", "control") if fact in facts}
                | {"on the old code": before, "on this code": {"ended": end} | {fact: facts[fact] for fact in ("said",) if fact in facts}}
                | {"status": "OPEN" if gaps else "PASS", "gap": gaps, "note": note},
                "evidence": facts.get("evidence", {}),
                **({"more": more} if (more := {fact: value for fact, value in facts.items() if fact not in known}) else {}),
            }
        )
    return found


def around() -> dict:
    """What the tests ran on."""
    program = pathlib.Path(solver())
    return {
        "python": platform.python_version(),
        "system": f"{platform.system()} {platform.release()} {platform.machine()}",
        "solver": hashlib.sha256(program.read_bytes()).hexdigest() if program.is_file() else "",
        "requirements.lock": hashlib.sha256((ROOT / "requirements.lock").read_bytes()).hexdigest(),
        "environment of the tests": {"PYTHONPATH": "src of the folder that is tested", "INVEXALIGN_BITWUZLA": "the solver above"},
    }


def write_rows(name: str, finding: dict, olds: list[Side], now: Side) -> pathlib.Path:
    path = ROWS / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    whole = {
        "finding": name,
        "title": finding["title"],
        "commits with the fault": [old.commit for old in olds],
        "commits with the repair": finding["repaired"],
        "tested commit": now.commit,
        "changed files in the checkout": [] if "at" in finding else git("status", "--porcelain").splitlines(),
        "files of the tests": digests(finding),
        "taken along to the old commits": finding["take"],
        "added to the old commits": {
            side.commit: {name: hashlib.sha256(text.encode()).hexdigest() for name, text in added(side.commit).items()}
            for side in (*olds, *([now] if "at" in finding else []))
        },
        "ran on": around(),
        "folder": "the root of a checkout",
        "command": f"make review FINDING={name}",
        "command on each side": now.command,
        "tests": rows(finding, olds, now),
    }
    path.write_text(json.dumps(whole, indent=1, ensure_ascii=False) + "\n")
    return path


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
        olds, now = sides(finding)
        write_rows(name, finding, olds, now)
        where = f"On {finding['at'][:8]}" if "at" in finding else "Today"
        for old in olds:
            wrong = complaints(finding, old.ends, now.ends)
            if not options.record:
                wrong += differences(old.ends, recorded(saved.get(name, {}), old.commit))
            failed = sum(end != PASSED for end in old.ends.values())
            print(f"review: {name:5} on {old.commit[:8]} {failed} of {len(old.ends)} tests fail." + ("" if wrong else f" {where} all pass."))
            print("".join(f"    {line}\n" for line in wrong), end="")
            status |= bool(wrong)
        saved[name] = {"before": olds[0].commit, "on the old code": olds[0].ends}
        if olds[1:]:
            saved[name]["also"] = {old.commit: old.ends for old in olds[1:]}
    if options.record and not status:
        # Findings can run side by side. So this writes only the ones that ran here, and leaves the others as they are by now.
        saved = {**record(), **{name: saved[name] for name in options.names or findings}}
        RECORD.write_text(json.dumps({name: saved[name] for name in findings if name in saved}, indent=1) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main())
