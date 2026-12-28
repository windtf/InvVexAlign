#!/usr/bin/env python3
"""The project's own 40 cases, before and after this work.

    python3 parity/suite.py              compare the outcomes in runs/ with the saved ones
    python3 parity/suite.py --record     save the outcomes in runs/ as the point of comparison

``make report`` fills runs/. The saved outcomes are those of revision 3c0375c, and recording
them again is never part of a build or a test. A verdict, its kind, a termination claim or a
replay that has changed is a regression, whatever the reason. Times and counts may change.

A case that the tool refused leaves ``refused.json`` behind. A folder with neither that nor a
result is a run that is missing, which is not an outcome.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
RECORD = ROOT / "parity" / "baseline" / "suite.json"


class MissingRun(ValueError):
    """There is no trace of a run, so nothing can be said about its outcome."""


def outcome(folder: pathlib.Path) -> dict:
    """What one run claims."""
    result, refusal = folder / "result.json", folder / "refused.json"
    if result.exists() == refusal.exists():
        what = "both a result and a refusal" if result.exists() else "neither a result nor a refusal"
        raise MissingRun(f"{folder.name}: {what} in {folder}")
    if refusal.exists():
        if not json.loads(refusal.read_text()).get("reason"):
            raise MissingRun(f"{folder.name}: the refusal gives no reason")
        return {"verdict": "refused"}
    found = json.loads(result.read_text())
    record = {"verdict": found["verdict"], "kind": found["kind"], "claims": {c["claim"]: c["status"] for c in found["claims"]}}
    if (folder / "counterexample.json").exists():
        example = json.loads((folder / "counterexample.json").read_text())
        record["difference"] = example["first difference"]["what"]
        record["replayed on"] = sorted({f"{r['engine']}: {r['result']}" for r in example["replayed on"]})
    return record


def compare(saved: dict[str, dict], runs: pathlib.Path) -> list[str]:
    """What is not as it was. A run that is missing counts too."""
    problems = []
    for name, before in saved.items():
        try:
            now = outcome(runs / name)
        except (MissingRun, KeyError, ValueError) as problem:
            problems.append(f"{name} is missing: {problem}")
            continue
        if now != before:
            problems.append(f"{name} was {before}, now {now}")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--record", action="store_true")
    record = parser.parse_args().record
    names = sorted(path.stem for path in (ROOT / "cases").glob("*.toml"))
    if record:
        found = {name: outcome(ROOT / "runs" / name) for name in names}
        RECORD.write_text(json.dumps(found, indent=1) + "\n")
        print(f"suite: recorded {len(found)} outcomes")
        return 0
    saved = json.loads(RECORD.read_text())
    problems = compare(saved, ROOT / "runs")
    for problem in problems:
        print(f"suite: {problem}")
    print(f"suite: {len(saved) - len(problems)} of {len(saved)} cases give the outcome that they gave before")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
