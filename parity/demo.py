"""Run six review steps after make setup.

Use parity/release.py run-tests and parity/release.py run-make to collect results.
Pass the reviewed revision with --base. Use --dry-run to inspect the commands.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL_PYTHON = ROOT / ".venv/bin/python"
PYTHON = str(LOCAL_PYTHON) if LOCAL_PYTHON.is_file() else sys.executable
CLI = (PYTHON, "-m", "invexalign.cli")
ISOLATED = (PYTHON, "-I", "-S", "-c", "import sys, runpy; sys.path.insert(0, 'src'); runpy.run_module('invexalign.cli', run_name='__main__')")
PROOF = "cases/bitflip-x86.toml"
MUTANT = "cases/wrong-mask.toml"
GATE_CHECKS = (("parity/inventory.py", "check"), ("parity/beyond.py", "check"), ("parity/discrepancies.py", "--check"))


@dataclass(frozen=True)
class Command:
    args: tuple[str, ...]
    status: int = 0
    verdict: str = ""


def steps(out, junit, make_junit, base):
    proof, wrong = str(out / "proof"), str(out / "wrong")
    checks = [Command((PYTHON, script, option)) for script, option in GATE_CHECKS if (ROOT / script).is_file()]
    results = ("--junit", str(junit), str(make_junit), "--check-policy-against", base)
    return [
        (
            "Check pinned inputs and inventories",
            [
                Command((PYTHON, "parity/frozen.py", "--inventories")),
                Command((PYTHON, "parity/manifest.py", "--check")),
                Command((PYTHON, "parity/acceptance.py", "--check")),
            ],
        ),
        ("Prove the bit-flip case", [Command((*CLI, "verify", PROOF, "--out", proof), 0, "EQUIVALENT")]),
        (
            "Recheck without packages and rebuild from the programs",
            [
                Command((*ISOLATED, "recheck", proof, "--case", PROOF)),
                Command((*CLI, "recheck", proof, "--regenerate", "--case", PROOF)),
            ],
        ),
        (
            "Find the wrong mask and replay both programs independently",
            [
                Command((*CLI, "verify", MUTANT, "--out", wrong), 1, "DIFFERENT"),
                Command((*CLI, "replay", f"{wrong}/counterexample.json")),
            ],
        ),
        ("Check Gate D, E01 and the discrepancy ledger", checks),
        ("Evaluate all six release gates", [Command((PYTHON, "parity/release.py", "evaluate", *results, "--json"))]),
    ]


def inputs():
    yield ROOT / "src/invexalign/cli.py"
    for filename in (PROOF, MUTANT):
        path = ROOT / filename
        yield path
        case = tomllib.loads(path.read_text())
        for side in ("left", "right"):
            yield path.parent / case[side]["binary"]


def run_step(number, title, commands, env, dry_run):
    step = {"step": number, "title": title, "commands": [], "passed": True}
    if number == 5:
        step["unavailable"] = [script for script, _ in GATE_CHECKS if not (ROOT / script).is_file()]
        if not dry_run and step["unavailable"]:
            step["passed"] = False
    for command in commands:
        args = command.args
        if dry_run:
            if args[1].endswith(".py"):
                args = (*args, "--help")
            else:
                prefix = ISOLATED if args[1] == "-I" else CLI
                args = (*prefix, args[len(prefix)], "--help")
        done = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True)
        passed = done.returncode == (0 if dry_run else command.status)
        if not dry_run and command.verdict:
            passed &= any(line.startswith(command.verdict + ":") for line in done.stdout.splitlines())
        result = {"command": command.args, "expected_exit": command.status, "passed": passed}
        if not dry_run or not passed:
            result.update(exit_status=done.returncode, stdout=done.stdout, stderr=done.stderr)
        step["commands"].append(result)
        if not passed:
            step["passed"] = False
            if number != 5:
                break
    return step


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--out", type=Path, default=ROOT / "runs")
    parser.add_argument("--solver-path", type=Path)
    parser.add_argument("--junit", type=Path, default=ROOT / "runs/tests.xml")
    parser.add_argument("--make-junit", type=Path, default=ROOT / "runs/make.xml")
    parser.add_argument("--base", help="the reviewed base revision for the policy check")
    options = parser.parse_args()
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    try:
        if options.solver_path:
            if not options.solver_path.is_file() or not os.access(options.solver_path, os.X_OK):
                raise ValueError(f"cannot run solver {options.solver_path}")
            env["INVEXALIGN_BITWUZLA"] = str(options.solver_path.resolve())
        for path in inputs():
            if not path.is_file():
                raise ValueError(f"missing input {path}")
        out = options.out.resolve()
        if not options.dry_run:
            missing = []
            for path, action in ((options.junit, "run-tests"), (options.make_junit, "run-make")):
                if not path.is_file() or not Path(f"{path}.meta.json").is_file():
                    missing.append(f"Missing {path} or its .meta.json file. Run {PYTHON} parity/release.py {action} --out {path}")
            if not options.base:
                missing.append("Use --base to specify the reviewed revision")
            if missing:
                raise ValueError("\n".join(missing))
            out.mkdir(parents=True, exist_ok=True)
            out = Path(tempfile.mkdtemp(prefix="review-", dir=out))
        results = []
        for number, (title, commands) in enumerate(steps(out, options.junit.resolve(), options.make_junit.resolve(), options.base or "REVIEWED_BASE"), 1):
            result = run_step(number, title, commands, env, options.dry_run)
            results.append(result)
            if not result["passed"] and number < 5 and not options.dry_run:
                break
        passed = all(step["passed"] for step in results)
        report = json.dumps({"dry_run": options.dry_run, "out": str(out), "steps": results, "passed": passed}, indent=2)
        if not options.dry_run:
            (out / "demo.json").write_text(report + "\n")
        print(report)
        return int(not passed)
    except (OSError, ValueError, KeyError) as error:
        print(f"demo: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
