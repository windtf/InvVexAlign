#!/usr/bin/env python3
"""The state of all 59 comparisons, worked out from recorded evidence.

    python3 parity/report.py              write docs/parity.md and parity/report.json
    python3 parity/report.py --check      fail if either is out of date
    python3 parity/report.py --release    fail unless every required result is there

Nothing runs here. The columns come from the paper, from our runs of the
authors' checker, from the tool as it was before this work, and from the runs
that ``parity/verify.py`` recorded.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
PAGE = HERE.parent / "docs" / "parity.md"
DATA = HERE / "report.json"
THEIRS = "authors' checker here"


#: What the old tool lacked for a contract, in a table's few words.
SHORT = {
    "the arrays lie at fixed addresses inside the image, but a buffer has to start at an input": "fixed arrays",
    "a contract cannot speak about what is in memory, so it cannot say that the string ends": "no contract for a string",
}


def _load(name: str) -> dict:
    path = HERE / name
    return json.loads(path.read_text()) if path.exists() else {}


def rows() -> list[dict]:
    manifest, checker, before = _load("manifest.json"), _load("baseline/checker.json"), _load("baseline/invexalign.json")
    found = []
    for name, case in manifest["cases"].items():
        old = before["cases"][name]
        result = _load(f"results/{name}.json")
        found.append(
            {
                "id": name,
                "gates": case["gates"],
                "required": case["required"],
                "paper": case["paper"]["outcome"],
                THEIRS: checker["runs"].get(name, {"outcome": "not run"}),
                "before": {"verdict": old["verdict"], "blockers": _blockers(old)},
                "now": result or {"verdict": "not run"},
            }
        )
    return found


def _blockers(old: dict) -> list[str]:
    if old["verdict"] == "EQUIVALENT":
        return []
    refused = [f"`{r['instruction'].partition(' ')[0]}` at {r['offset']} on the {side}" for side, r in old["refused"].items()]
    return refused + ([SHORT[old["contract"].partition(" (")[0]]] if old["contract"] else [])


def gates(found: list[dict]) -> dict[str, dict]:
    """Each gate that rows decide, as passed or open, with what is missing."""
    state = {}
    for gate, wanted in (("B", 20), ("C", 59)):
        members = [row for row in found if gate in row["gates"]]
        missing = [row["id"] for row in members if row["required"] and row["now"]["verdict"] != "EQUIVALENT"]
        attempted = [row["id"] for row in members if row["now"]["verdict"] == "not run"]
        complete = len(members) == wanted and not missing and not attempted
        state[gate] = {"state": "passed" if complete else "open", "rows": len(members), "unproved": missing, "not run": attempted}
    return state


def _checker(run: dict) -> str:
    time = f", {run['wall seconds'] / 60:.0f} min" if run.get("wall seconds", 0) >= 60 else f", {run['wall seconds']:.0f} s" if "wall seconds" in run else ""
    return run["outcome"].partition(":")[0] + time


def page(found: list[dict]) -> str:
    state = gates(found)
    before, proved = (sum(row[when]["verdict"] == "EQUIVALENT" for row in found) for when in ("before", "now"))
    lines = [
        "# Parity with the PLDI 2019 checker",
        "",
        "This page is written by `parity/report.py` from recorded runs. Do not edit it.",
        "",
        f"InvVexAlign proves {proved} of the {len(found)} comparisons. Before this work it proved {before}.",
        "",
        "| Gate | State | What is missing |",
        "| --- | --- | --- |",
    ]
    names = {"B": "B, the authors' 20 public comparisons", "C": "C, all of the paper's comparisons"}
    for gate, entry in state.items():
        missing = f"{len(entry['unproved'])} required proofs" if entry["unproved"] else f"{len(entry['not run'])} runs" if entry["not run"] else ""
        lines.append(f"| {names[gate]} | {entry['state']} | {missing} |")
    lines += [
        "",
        "## Every comparison",
        "",
        "The first column of outcomes is the paper's. The second is the authors' own checker, run here on one core for up to an hour.",
        "The third says what stopped InvVexAlign before this work: the first instruction it refused in each function, and what its",
        "contracts could not say. *Fixed arrays* means that the arrays lie at fixed addresses, where a buffer had to start at an input.",
        "The last column says how it does now.",
        "",
        "| Comparison | In the paper | Authors' checker here | Before | Now |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in found:
        name = row["id"] + (" *" if "B" in row["gates"] else "")
        old = "proved" if row["before"]["verdict"] == "EQUIVALENT" else "; ".join(row["before"]["blockers"]) or row["before"]["verdict"]
        now = {"EQUIVALENT": "proved", "not run": "not run yet"}.get(row["now"]["verdict"], row["now"]["verdict"])
        lines.append(f"| {name} | {row['paper']} | {_checker(row[THEIRS])} | {old} | {now} |")
    lines += ["", "\\* one of the authors' public comparisons, which gate B requires.", ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="change nothing, fail if the page is out of date")
    parser.add_argument("--release", action="store_true", help="fail unless every required result is there")
    options = parser.parse_args()
    found = rows()
    texts = {PAGE: page(found), DATA: json.dumps({"gates": gates(found), "rows": found}, indent=2) + "\n"}
    stale = [path for path, text in texts.items() if not path.exists() or path.read_text() != text]
    if not options.check:
        for path in stale:
            path.write_text(texts[path])
    for gate, entry in gates(found).items():
        print(f"report: gate {gate} is {entry['state']}, {len(entry['unproved'])} required proofs missing, {len(entry['not run'])} rows not run")
    if options.check and stale:
        print(f"report: out of date: {', '.join(str(p.relative_to(HERE.parent)) for p in stale)}")
        return 1
    return int(options.release and any(entry["state"] != "passed" for entry in gates(found).values()))


if __name__ == "__main__":
    sys.exit(main())
