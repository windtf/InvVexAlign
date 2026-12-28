#!/usr/bin/env python3
"""Run InvVexAlign as it was before this work on all 59 cases.

    .venv/bin/python parity/baseline.py

This takes the source of revision 3c0375c out of the repository's history, so it
keeps giving the same answers after the tool has moved on. For each case it
records the first instruction that the tool refuses in each function, what
stands in the way of writing the reference's contract as a case file, and the
verdict on the nearest contract that such a file can express.
"""

from __future__ import annotations

import io
import json
import logging
import pathlib
import subprocess
import sys
import tarfile
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
REVISION = "3c0375c129e2c1b26c59370b9be8ffba927670d3afd52e1197de93f0f39c2ae8"
RESULTS = HERE / "baseline" / "invexalign.json"
SECONDS_PER_QUERY = 20

FIXED = {"base": 0x601080, "count": 128, "stride": 4}
FIXED_MESSAGE = "the arrays lie at fixed addresses inside the image, but a buffer has to start at an input"


def old_source(folder: pathlib.Path) -> None:
    """Unpack the tool as it was, and make it the one that gets imported."""
    packed = subprocess.run(["git", "-C", str(HERE.parent), "archive", REVISION, "src"], capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as files:
        files.extractall(folder, filter="data")
    sys.path.insert(0, str(folder / "src"))


def side(case: dict, which: str, arguments: dict[str, str]) -> dict:
    here = case[which]
    return {"binary": here["binary"], "sha256": here["sha256"], "symbol": here["function"], "isa": "x86_64", "abi": "sysv", "arguments": arguments}


def contracts(name: str) -> tuple[dict, str, dict | None]:
    """The reference's contract, what the old tool lacks for it, and the nearest one that it can read.

    Only the running example fits as it is.
    """
    if name == "paper_example":
        assume = {
            "N is below 268435455": "(bvult N #x000000000fffffff)",
            "B is below 1152921504606846975": "(bvult B #x0fffffffffffffff)",
        }
        return {"inputs": {"B": 64, "N": 64}, "assume": assume, "buffer": {"base": "B", "count": "N", "stride": 4}}, "", None
    if name == "strlen":
        text = {"base": "S", "count": 4096, "stride": 1, "access": "read-only"}
        ends = {"the string ends": "(= (select Heap S) #x00)"}
        near = {"inputs": {"S": 64}, "returns": 64, "buffer": text}
        return {**near, "assume": ends}, "a contract cannot speak about what is in memory, so it cannot say that the string ends", near
    if name == "aplas17":
        near = {"inputs": {"N": 32}, "returns": 32}
        return {"inputs": {"N": 32}, "assume": {"N is at most 144": "(bvule N #x00000090)"}, "buffer": FIXED}, FIXED_MESSAGE, near
    few = {"N is at most 15": "(bvule N #x000000000000000f)"}
    near = {"inputs": {"N": 64}, "returns": 32, "assume": few}
    return {**near, "buffer": FIXED}, FIXED_MESSAGE, near


ARGUMENTS = {"paper_example": {"B": "rdi", "N": "rsi"}, "strlen": {"S": "rdi"}, "aplas17": {"N": "edi"}}


def first_refusal(project, function, case: dict, which: str) -> dict | None:
    """The first instruction that the tool would not take, with its bytes and its VEX operations."""
    if not function.unsupported:
        return None
    reason, _, offset = function.unsupported[0].partition(" at +")
    address = function.address + int(offset, 16)
    line = next(project.arch.capstone.disasm(project.loader.memory.load(address, 16), address, 1))
    irsb = project.factory.block(address, size=line.size, opt_level=0).vex
    statements = {type(s).__name__ for s in irsb.statements} - {"IMark", "AbiHint", "NoOp"}
    return {
        "reason": reason,
        "address": hex(address),
        "offset": f"+{offset}",
        "bytes": line.bytes.hex(),
        "instruction": f"{line.mnemonic} {line.op_str}".strip(),
        "vex": sorted({*irsb.operations, *statements}),
    }


def main() -> int:
    logging.disable(logging.ERROR)
    cases = json.loads((HERE / "manifest.json").read_text())["cases"]
    rows = {}
    with tempfile.TemporaryDirectory() as scratch:
        old_source(pathlib.Path(scratch))
        from invexalign.case import CaseError, from_mapping
        from invexalign.lift import lift_symbol, open_binary, versions
        from invexalign.run import run
        from invexalign.solver import find_bitwuzla

        solver = find_bitwuzla(str(HERE.parent / ".tools" / "bitwuzla" / "bin" / "bitwuzla"))
        for name, case in cases.items():
            started = time.perf_counter()
            row: dict = {"refused": {}, "contract": ""}
            exact, missing, near = contracts(name)
            arguments = ARGUMENTS.get(name, {"N": "rdi"})
            whole = {"schema": 1, "name": name.replace("_", "-"), "solver": {"timeout_ms": 1000 * SECONDS_PER_QUERY}}
            whole |= {which: side(case, which, arguments) for which in ("left", "right")}
            try:
                found = from_mapping({**whole, "contract": exact}, HERE)
            except CaseError as problem:
                row["contract"] = f"{missing} ({problem})"
                found = from_mapping({**whole, "contract": near}, HERE)
            for which in ("left", "right"):
                here = getattr(found, which)
                project = open_binary(here.binary, here.abi, 0x400000)
                function = lift_symbol(project, here.symbol, here.abi)
                if refusal := first_refusal(project, function, case, which):
                    row["refused"][which] = refusal
            outcome = run(found, solver)
            row |= {"verdict": outcome.verdict, "reason": outcome.reason, "on the reference's contract": not row["contract"]}
            row["seconds"] = round(time.perf_counter() - started, 1)
            rows[name] = row
            print(f"baseline: {name:14} {row['verdict']:10} {row['reason'][:110]}", flush=True)
        tools = versions() | {"bitwuzla": solver.version}
    RESULTS.parent.mkdir(exist_ok=True)
    text = json.dumps({"revision": REVISION, "versions": tools, "seconds per query": SECONDS_PER_QUERY, "cases": rows}, indent=2)
    RESULTS.write_text(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
