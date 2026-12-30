#!/usr/bin/env python3
"""Run InvVexAlign as it was before this work on all 59 comparisons.

    .venv/bin/python parity/baseline.py                  print what comes out
    .venv/bin/python parity/baseline.py --record         and write baseline/before.json
    .venv/bin/python parity/baseline.py --check [CASE…]  and compare it with baseline/before.json

The source comes from revision 3c0375c in the repository's history, so the answers stay the
same after the tool has moved on. The theorem comes from contracts.toml. The old case files
can state it for one comparison only. For each other one this program offers the old tool the
closest statement of the exact theorem, records how it is turned down, and reports
``contract_unrepresentable``.

The one that they can state, paper_example, they do not state in full. The old tool keeps every
buffer away from the image of the program, and the authors' theorem has no such condition. So its
proof holds under the old contract, and the record names an input that it leaves out.

A second run on a contract that the old tool does accept shows the first instruction that stops
it. That is a diagnosis. It says nothing about the theorem, and its verdict never counts.

The old tool gives up a question after 20 seconds. On a machine with much else to do that happens
to questions that it can answer. So ``--check`` runs a comparison again, twice at the most, if that is
all that is different from the record. Every other difference is one at once.
"""

from __future__ import annotations

import argparse
import io
import json
import logging
import pathlib
import re
import subprocess
import sys
import tarfile
import tempfile
import time

import contracts
import rebuild

HERE = pathlib.Path(__file__).resolve().parent
REVISION = json.loads((HERE / "frozen.json").read_text())["revisions"]["before"]["id"]
RESULTS = HERE / "baseline" / "before.json"
SECONDS_PER_QUERY = 20
#: How often ``--check`` runs a comparison at the most, as long as a question runs out of time that had an answer before.
TRIES = 3
UNREPRESENTABLE = "contract_unrepresentable"

#: Names of the parameters in the old case files, and the registers that hold them.
PARAMETERS = {"paper_example": {"B": "rdi", "N": "rsi"}, "strlen": {"S": "rdi"}, "aplas17": {"N": "edi"}, "tsvc": {"N": "rdi"}}
FIXED = "The old contracts have one buffer, and it starts at an input. The theorem is about several arrays at fixed addresses."
ANYWHERE = "The old contracts allow reads from a declared buffer only. The theorem allows them anywhere."


#: An input of paper_example that the theorem is about: four bytes in the writable data of the program.
IN_THE_DATA = {"B": 0x601038, "N": 1}


def old_source(folder: pathlib.Path) -> None:
    """Unpack the tool as it was, and make it the one that gets imported."""
    packed = subprocess.run(["git", "-C", str(HERE.parent), "archive", REVISION, "src"], capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as files:
        files.extractall(folder, filter="data")
    sys.path.insert(0, str(folder / "src"))


def _assumptions(case: contracts.Contract, parameters: dict[str, str]) -> dict[str, str]:
    """The assumption of the theorem, about the parameters instead of the registers that hold them."""
    names = {register: name for name, register in parameters.items()}
    return {what: " ".join(_renamed(formula, names)) for what, formula in case.assume_smt.items() if "rsp" not in formula}


def _renamed(formula: str, names: dict[str, str]) -> list[str]:
    return ["".join(names.get(part, part) for part in _split(word)) for word in formula.split()]


def _split(word: str) -> list[str]:
    closing = len(word) - len(word.rstrip(")"))
    return [word[: len(word) - closing], ")" * closing]


def statements(case: contracts.Contract) -> tuple[dict, str, dict | None]:
    """For the old tool: the theorem as closely as its files can state it, what is lost, and a contract to diagnose with."""
    family = contracts.family(case.id)
    assume = _assumptions(case, PARAMETERS[family])
    if family == "paper_example":
        return {"inputs": {"B": 64, "N": 64}, "assume": assume, "buffer": {"base": "B", "count": "N", "stride": 4}}, "", None
    if family == "strlen":
        near = {"inputs": {"S": 64}, "returns": 64, "buffer": {"base": "S", "count": 4096, "stride": 1, "access": "read-only"}}
        return {"inputs": {"S": 64}, "returns": 64, "buffer": {"base": 0, "count": 1 << 64, "stride": 1, "access": "read-only"}}, ANYWHERE, near
    first = min(case.arrays, key=lambda array: array.address)
    buffer = {"base": first.address, "count": first.count, "stride": first.stride}
    # Without a buffer the old tool insists on a result, so the diagnosis compares eax, which the theorem does not.
    if family == "aplas17":
        return {"inputs": {"N": 32}, "buffer": buffer}, FIXED, {"inputs": {"N": 32}, "returns": 32}
    return {"inputs": {"N": 64}, "assume": assume, "buffer": buffer}, FIXED, {"inputs": {"N": 64}, "returns": 32, "assume": assume}


def left_out(problem, values: dict[str, int]) -> list[str]:
    """The conditions of an old contract that some values of its inputs do not meet."""
    from invexalign.terms import evaluate, variables

    about = [condition for condition in problem.assumptions() if variables(condition.term).keys() <= values.keys()]
    return [condition.note for condition in about if not evaluate(condition.term, values)]


def first_refusal(project, function) -> dict | None:
    """The first instruction that the old tool would not take, with its bytes and its VEX operations."""
    if not function.unsupported:
        return None
    reason, _, offset = function.unsupported[0].partition(" at +")
    address = function.address + int(offset, 16)
    line = next(project.arch.capstone.disasm(project.loader.memory.load(address, 16), address, 1))
    irsb = project.factory.block(address, size=line.size, opt_level=0).vex
    statements_ = {type(s).__name__ for s in irsb.statements} - {"IMark", "AbiHint", "NoOp"}
    return {
        "reason": reason,
        "address": hex(address),
        "offset": f"+{offset}",
        "bytes": line.bytes.hex(),
        "instruction": f"{line.mnemonic} {line.op_str}".strip(),
        "vex": sorted({*irsb.operations, *statements_}),
    }


def run(names: list[str]) -> tuple[dict, dict]:
    """What the old tool says about some comparisons, and the versions of what it used."""
    from invexalign.case import CaseError, from_mapping
    from invexalign.lift import lift_symbol, open_binary, versions
    from invexalign.run import run as verify
    from invexalign.solver import find_bitwuzla

    solver = find_bitwuzla(str(HERE.parent / ".tools" / "bitwuzla" / "bin" / "bitwuzla"))
    rows = {}
    for name in names:
        case = contracts.contract(name)
        whole = {"schema": 1, "name": name.replace("_", "-"), "solver": {"timeout_ms": 1000 * SECONDS_PER_QUERY}}
        for which, program in (("left", case.left), ("right", case.right)):
            path = f"binaries/{program.image}"
            side = {"binary": path, "sha256": rebuild.sha256(HERE / path), "symbol": program.function, "isa": case.isa, "abi": case.abi}
            whole[which] = side | {"arguments": PARAMETERS[contracts.family(name)]}

        def attempt(contract: dict, whole: dict = whole) -> tuple[dict, dict, object]:
            started = time.perf_counter()
            found = from_mapping({**whole, "contract": contract}, HERE)
            stops, functions = {}, []
            for which in ("left", "right"):
                here = getattr(found, which)
                project = open_binary(here.binary, here.abi, 0x400000)
                functions.append(lift_symbol(project, here.symbol, here.abi))
                if refusal := first_refusal(project, functions[-1]):
                    stops[which] = refusal
            outcome = verify(found, solver)
            answer = {"verdict": outcome.verdict, "reason": outcome.reason, "seconds": round(time.perf_counter() - started, 1)}
            return answer, stops, found.problem(*functions)

        exact, lost, near = statements(case)
        row: dict = {"contract": {"version": case.version, "sha256": case.digest}}
        try:
            answer, stops, problem = attempt(exact)
            row |= {"outcome": answer["verdict"], **{key: answer[key] for key in ("reason", "seconds")}}
            row["scope"] = {"contract": "the old one", "leaves out": IN_THE_DATA, "because": left_out(problem, IN_THE_DATA)}
        except CaseError as problem:
            if near is None:
                raise
            diagnosis, stops, _ = attempt(near)
            row |= {"outcome": UNREPRESENTABLE, "reason": lost, "the old tool says": str(problem)}
            row["diagnosis on another contract"] = {"contract": near, **diagnosis}
        row["first unsupported instruction"] = stops
        rows[name] = row
        print(f"baseline: {name:14} {row['outcome']:26} {row['reason'][:100]}", flush=True)
    return rows, versions() | {"bitwuzla": solver.version}


def essence(said):
    """What the old tool says, without the time it took and without the number of obligations.

    A busy machine can cost the old tool a fact that it wanted to use. Then it proves the same theorem in another way.
    """
    if isinstance(said, dict):
        return {key: essence(value) for key, value in said.items() if key != "seconds"}
    return re.sub(r"^all \d+ obligations hold$", "all obligations hold", said) if isinstance(said, str) else said


def late(row: dict, saved: dict) -> bool:
    """Whether a run differs from the record because a question got no answer in time."""
    reasons = [row["reason"], row.get("diagnosis on another contract", {}).get("reason", "")]
    return essence(row) != essence(saved) and any("(time limit of " in reason for reason in reasons)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("names", nargs="*", metavar="CASE")
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    if options.record and options.names:
        parser.error("the record is about all comparisons")
    logging.disable(logging.ERROR)
    with tempfile.TemporaryDirectory() as scratch:
        old_source(pathlib.Path(scratch))
        rows, tools = run(options.names or contracts.names())
        saved = json.loads(RESULTS.read_text())["cases"] if options.check else {}
        for _ in range(TRIES - 1):
            if not (again := [name for name in saved if name in rows and late(rows[name], saved[name])]):
                break
            print(f"baseline: a question ran out of time in {', '.join(again)}, so this is run again")
            rows |= run(again)[0]
    if options.record:
        found = {"schema": 3, "revision": REVISION, "versions": tools, "seconds per query": SECONDS_PER_QUERY, "cases": rows}
        RESULTS.write_text(json.dumps(found, indent=1) + "\n")
    if other := [name for name in rows if options.check and essence(rows[name]) != essence(saved[name])]:
        print(f"baseline: other than recorded: {', '.join(other)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
