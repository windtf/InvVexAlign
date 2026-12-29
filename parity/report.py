#!/usr/bin/env python3
"""The state of all 59 comparisons, worked out from recorded evidence.

    python3 parity/report.py              write docs/parity.md and parity/report.json
    python3 parity/report.py --check      change nothing, fail if either is out of date

Nothing runs here, and nothing here decides whether a gate passes. The page and the data come
from the same rows, and the rows from the manifest, the ledger of the authors' checker, the
record of the old tool, and the acceptance matrix. What has not run is called pending. It is
not a failure, and never counts as one.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

import acceptance
import checker
import contracts
import erratum

HERE = pathlib.Path(__file__).resolve().parent
PAGE = HERE.parent / "docs" / "parity.md"
DATA = HERE / "report.json"
NOT_RUN = {"state": "not_run"}
GATES = {
    "A": "existing behaviour",
    "B": "the 20 public comparisons",
    "C": "the 59 comparisons of the paper",
    "D": "everything that the original supports",
    "E": "wider coverage",
    "R": "reliability and maintenance",
}


def _load(name: str) -> dict:
    return json.loads((HERE / name).read_text())


def rows(ledger: dict) -> list[dict]:
    """One record for each comparison. Every table comes from these."""
    manifest, before = _load("manifest.json"), _load("baseline/before.json")
    main = ledger["summary"]["main"]
    found = []
    for name, case in manifest["cases"].items():
        claim = contracts.contract(name)
        attempts = [row for row in ledger["attempts"] if row["case"] == name]
        counted = next((row for row in attempts if name in main and row["attempt"] == main[name]["attempt"]), None)
        old = before["cases"][name]
        found.append(
            {
                "id": name,
                "gates": case["gates"],
                "required": case["required"],
                "contract": {
                    **case["contract"],
                    "profile": claim.profile,
                    "assumption": claim.assume,
                    "registers compared": list(claim.exit),
                    "memory compared": True,
                },
                "programs": {
                    side: {
                        "image sha256": manifest["images"][case[side]["image"]]["sha256"],
                        "function": case[side]["function"],
                        "provenance": manifest["images"][case[side]["image"]]["provenance"],
                    }
                    for side in ("left", "right")
                },
                "paper": case["paper"]["outcome"],
                "archived run": _archived(case.get("archived run")),
                "reference": _measured(counted) if counted else NOT_RUN,
                "reference attempts": [row["attempt"] for row in attempts],
                "before": {key: old[key] for key in ("outcome", "reason", "scope") if key in old},
                # No run of the present tool on these contracts is recorded yet.
                "now": NOT_RUN,
                "now attempts": [],
            }
        )
    return found


def _archived(run: dict | None) -> dict:
    if run is None:
        return {"outcome": "the artifact has no log of this comparison"}
    kept = {key: run.get(key, "not in the log") for key in ("outcome", "checker revision", "started")}
    return {**kept, "comparison of memory": erratum.standing(run["checker revision"])}


def _measured(row: dict) -> dict:
    keys = ("attempt", "state", "answer", "reason", "suspected", "proof", "seed", "wall seconds", "user seconds")
    keys += ("peak resident kB", "peak resident kB, sampled", "peak address space kB, sampled", "limits")
    return {key: row[key] for key in keys if key in row}


def proved(row: dict, column: str) -> bool:
    """Whether a column of a row holds a proof of the theorem of that row. A proof about fewer inputs is not one."""
    before = row["before"]["outcome"] == "EQUIVALENT" and "scope" not in row["before"]
    return {"reference": row["reference"].get("answer") == "equivalent", "before": before, "now": False}[column]


def gates(found: list[dict]) -> dict[str, dict]:
    """What keeps each gate open, as far as these records show it."""
    state = {}
    matrix = acceptance.conditions().values()
    for gate, name in GATES.items():
        mine = [entry for entry in matrix if entry.gate == gate]
        state[gate] = {"name": name, "conditions": len(mine), "without a test": [entry.id for entry in mine if not entry.checks]}
        if members := [row for row in found if gate in row["gates"]]:
            state[gate] |= {"comparisons": len(members), "pending": [row["id"] for row in members if row["now"]["state"] == "not_run"]}
    return state


def data() -> dict:
    ledger = checker.ledger()
    found, counts = rows(ledger), ledger["summary"]
    return {
        "schema": 3,
        "contracts": contracts.contract("s000-gcc").version,
        "now": {"attempted": 0, "proved": 0, "pending": len(found)},
        "before": {
            "proved": [row["id"] for row in found if proved(row, "before")],
            "proved under the old contract": [row["id"] for row in found if "scope" in row["before"]],
        },
        "reference": {"attempted": counts["attempted"], "proved": [row["id"] for row in found if proved(row, "reference")], "pending": counts["pending"]},
        "gates": gates(found),
        "rows": found,
        "launches": [_measured(row) for row in ledger["attempts"]],
    }


# ------------------------------------------------------------------- the page


def _time(seconds: float) -> str:
    return f"{seconds / 60:.0f} min" if seconds >= 60 else f"{seconds:.0f} s"


def _ended(run: dict) -> str:
    """How a run of the authors' checker ended, in a few words."""
    words = {
        "not_run": "not run yet",
        "timed_out": "no answer in time",
        "out_of_memory": "out of memory",
        "crashed": "crashed",
        "interrupted": "cut off",
        "invalid_evidence": "records do not fit",
        "blocked_before_start": "did not start",
    }
    ending = {"equivalent": "proved", "not_proved": "not proved"}.get(run.get("answer", "")) or words[run["state"]]
    if "suspected" in run:
        ending += " close to its memory limit"
    return ending + (f", {_time(run['wall seconds'])}" if "wall seconds" in run else "")


def _gate(state: dict) -> str:
    parts = []
    if "pending" in state:
        parts.append(f"{len(state['pending'])} of {state['comparisons']} comparisons have not been run")
    if state["without a test"]:
        parts.append(f"{len(state['without a test'])} of {state['conditions']} conditions have no test yet")
    return ", ".join(parts) or "its tests have to pass on the release"


def page(found: dict) -> str:
    total, reference, now, before = len(found["rows"]), found["reference"], found["now"], found["before"]
    [old] = [row for row in found["rows"] if row["id"] in before["proved under the old contract"]]
    outside = " and ".join(f"{name} = {value if value < 10 else hex(value)}" for name, value in old["before"]["scope"]["leaves out"].items())
    logs = [row["archived run"] for row in found["rows"] if "checker revision" in row["archived run"]]
    positive = [run for run in logs if run["outcome"] == "Equivalent: yes"]
    unknown = sum(run["comparison of memory"] == "uncertain" for run in positive)
    lines = [
        "# Parity with the PLDI 2019 checker",
        "",
        "This page is written by `parity/report.py` from recorded runs. Do not edit it. The same records are in [report.json](../parity/report.json).",
        "",
        f"- **InvVexAlign now:** {now['attempted']} of {total} attempted, {now['pending']} pending.",
        f"- **InvVexAlign before this work:** proved {len(before['proved'])} of these theorems. It proved `{old['id']}` under its old contract,",
        f"  which keeps the buffer away from the image of the program. The theorem has no such condition: {outside} is one of its inputs,",
        f"  and the old proof leaves it out. Its contracts could not state the other {total - 1} at all.",
        f"- **The authors' checker, run here:** {reference['attempted']} of {total} attempted, "
        f"{len(reference['proved'])} proved, {len(reference['pending'])} pending.",
        "",
        "## The six decisions",
        "",
        "Every gate is open. The program that decides them does not exist yet, and this page only says what is missing.",
        "",
        "| Gate | What is missing |",
        "| --- | --- |",
        *(f"| {gate}, {state['name']} | {_gate(state)} |" for gate, state in found["gates"].items()),
        "",
        "The conditions are in [acceptance.toml](../parity/acceptance.toml), each with the tests that show it.",
        "",
        "## Every comparison",
        "",
        "*Paper* is Figure 10. *Authors' checker* is the public version of their tool, run here on one core for up to an hour with at most",
        "12,000,000 KiB of address space. *Close to its memory limit* means that it crashed there without a reason, so the limit is only a guess.",
        "*Before* is InvVexAlign at the start of this work. *Fixed arrays* means that its contracts had no way to speak of several arrays",
        "at fixed addresses, and *reads anywhere* that they only allowed reads from a buffer.",
        "",
        "| Comparison | Paper | Authors' checker | Before | Now |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in found["rows"]:
        name = row["id"] + (" \\*" if "B" in row["gates"] else "")
        lines.append(f"| {name} | {row['paper']} | {_ended(row['reference'])} | {_before(row)} | {_ended(row['now'])} |")
    lines += [
        "",
        "\\* one of the authors' 20 public comparisons.",
        "",
        "## What the archived logs show",
        "",
        f"The authors published the logs of {len(logs)} runs, and {len(positive)} end with *Equivalent: yes*.",
        "They identify the programs, and `parity/manifest.json` compares our binaries with them.",
        "They are weaker evidence for the outcome. In April 2020 the authors fixed a flaw:",
        "with it, the final comparison of memory compared the two *initial* memories.",
        f"The versions that made {unknown} of these logs were never published, and the oldest public version has the flaw.",
        "So nobody can tell whether these runs compared memory. The runs in the table above use the fixed version.",
        "[erratum.py](../parity/erratum.py) shows the difference on a small pair of programs.",
        "",
        "## What the proofs of the authors' checker show",
        "",
        "\"Equivalent: yes\" is only the last line of a log. `parity/success.py` follows the whole log: the alignment that it ends with, whether every",
        "edge leads through the two programs, whether the entry and the exit say what the theorem says, and whether the solver said yes to",
        "every step. The tool goes on without a yes in two cases, after an error of its solver, and when a fact takes the place of a failed one.",
        "*Open* counts these steps. *Seed* is the one that the tool chose, as it was asked to.",
        "",
        "| Launch | Nodes | Edges | Steps | Open | Seed |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
        *(_proof(row) for row in found["launches"] if "proof" in row),
        "",
        "## Every launch of the authors' checker",
        "",
        "Only the series `main` counts. The *early* launches came before the limits were enforced and recorded,",
        "and the *trial* ones tested the recording itself.",
        "",
        "| Launch | How it ended | Peak resident memory |",
        "| --- | --- | ---: |",
    ]
    for row in found["launches"]:
        memory = max(row.get("peak resident kB", 0), row.get("peak resident kB, sampled", 0))
        lines.append(f"| `{row['attempt']}` | {_ended(row)} | {f'{memory / 1024:,.0f} MiB' if memory else ''} |")
    return "\n".join([*lines, ""])


def _proof(row: dict) -> str:
    proof = row["proof"]
    numbers = (proof["nodes"], proof["edges"], proof["steps"], proof["steps"] - proof["shown"], row["seed"]["used"])
    return f"| `{row['attempt']}` | {' | '.join(map(str, numbers))} |"


def _before(row: dict) -> str:
    if row["before"]["outcome"] == "EQUIVALENT":
        return "proved" if proved(row, "before") else "proved under the old contract"
    return "cannot state it: " + ("reads anywhere" if "reads" in row["before"]["reason"] else "fixed arrays")


def texts() -> dict[pathlib.Path, str]:
    found = data()
    return {PAGE: page(found), DATA: json.dumps(found, indent=1) + "\n"}


def stale() -> list[str]:
    """The files that do not say what the records say."""
    return [str(path.relative_to(HERE.parent)) for path, text in texts().items() if not path.exists() or path.read_text() != text]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    if parser.parse_args().check:
        found = stale()
        print(f"report: {'out of date: ' + ', '.join(found) if found else 'up to date'}")
        return 1 if found else 0
    for path, text in texts().items():
        path.write_text(text)
    found = json.loads(DATA.read_text())
    print(f"report: now {found['now']['attempted']} of {len(found['rows'])} attempted, reference {found['reference']['attempted']}, all six gates open")
    return 0


if __name__ == "__main__":
    sys.exit(main())
