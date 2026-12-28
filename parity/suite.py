#!/usr/bin/env python3
"""The project's own 40 cases, before and after this work.

    python3 parity/suite.py --record     save the outcomes in runs/ as the point of comparison
    python3 parity/suite.py              compare the outcomes in runs/ with the saved ones

``make report`` fills runs/. The saved outcomes are those of revision 3c0375c.
A verdict, its kind, a termination claim or a replay that has changed is a
regression, whatever the reason. Times and counts may change.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
RECORD = ROOT / "parity" / "baseline" / "suite.json"


def outcome(folder: pathlib.Path) -> dict:
    """What one run claims."""
    if not (folder / "result.json").exists():
        return {"verdict": "refused"}
    result = json.loads((folder / "result.json").read_text())
    found = {"verdict": result["verdict"], "kind": result["kind"], "claims": {c["claim"]: c["status"] for c in result["claims"]}}
    if (folder / "counterexample.json").exists():
        example = json.loads((folder / "counterexample.json").read_text())
        found["difference"] = example["first difference"]["what"]
        found["replayed on"] = sorted({f"{r['engine']}: {r['result']}" for r in example["replayed on"]})
    return found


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
    changed = [name for name in saved if outcome(ROOT / "runs" / name) != saved[name]]
    for name in changed:
        print(f"suite: {name} was {saved[name]}, now {outcome(ROOT / 'runs' / name)}")
    print(f"suite: {len(saved) - len(changed)} of {len(saved)} cases give the outcome that they gave before")
    return 1 if changed else 0


if __name__ == "__main__":
    sys.exit(main())
