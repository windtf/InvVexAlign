#!/usr/bin/env python3
"""The case files for InvVexAlign, written from the records in contracts.toml.

    python3 parity/cases.py            write cases/
    python3 parity/cases.py --check    compare instead, and change nothing

There is one file for each of the 59 comparisons and one for each variant of our own. An
input has the name of the register that carries it, so a condition reads the same here and
in the records. Two differences remain, and both make our claim the stronger one:

* The authors also assume that both functions start with the same stack pointer, the same
  callee-saved registers and the same vector registers. Our cases do not. The proof has to
  work for any two stacks, and each function has to give back what it was given.
* Where the authors assume something about the stack pointer, our case says nothing.

transfer.py proves that these claims imply the authors'.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import pathlib
import re
import sys
import tomllib

import contracts

HERE = pathlib.Path(__file__).resolve().parent
CASES = HERE / "cases"
#: Cases besides the 59 and their variants. None of them counts as one of the 59.
FURTHER = {name: row for name, row in tomllib.loads((HERE / "further.toml").read_text()).items() if name != "schema"}


def path(name: str) -> pathlib.Path:
    """The case file of a comparison, a variant or a further case."""
    return HERE / FURTHER[name]["file"] if name in FURTHER else CASES / f"{name}.toml"


def needs(name: str) -> str:
    """The verdict that a case should get."""
    return FURTHER[name]["verdict"] if name in FURTHER else contracts.expected(name)


@functools.cache
def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def conditions(contract: contracts.Contract, named: dict[str, str]) -> dict[str, str]:
    """Conditions on the registers that are inputs, in the names of the case."""
    known = contracts.inputs(contract)
    found = {}
    for text, term in named.items():
        registers = set(re.findall(r"\br(?:[a-z]{2}|\d+)\b", term))
        if registers <= {*known}:
            found[text] = re.sub(r"\br(?:[a-z]{2}|\d+)\b", lambda m: m[0].capitalize(), term)
    return found


def case(name: str) -> str:
    """The case file of a comparison."""
    contract = contracts.contract(name)
    inputs = contracts.inputs(contract)
    lines = [
        "# Written by parity/cases.py from contracts.toml. Change that file, not this one.",
        "schema = 2",
        f'name = "{name}"',
        f'title = "{title(name)}"',
        "",
    ]
    arguments = ", ".join(f'{r.capitalize()} = "{r}"' for r in inputs)
    for side in ("left", "right"):
        program = getattr(contract, side)
        lines += [
            f"[{side}]",
            f'binary = "../binaries/{program.image}"',
            f'sha256 = "{sha256(HERE / "binaries" / program.image)}"',
            f'symbol = "{program.function}"',
            f'isa = "{contract.isa}"',
            f'abi = "{contract.abi}"',
            f"arguments = {{ {arguments} }}",
            "",
        ]
    lines += ["[contract]", f'profile = "{contract.profile}"', f"inputs = {{ {', '.join(f'{r.capitalize()} = 64' for r in inputs)} }}"]
    if contract.compared_result:
        lines.append(f"returns = {contract.compared_result}")
    for table, named in ("assume", contract.assume_smt), ("must_admit", contract.must_admit):
        if found := conditions(contract, dict(named)):
            lines += ["", f"[contract.{table}]", *(f"{json.dumps(text)} = {json.dumps(term)}" for text, term in found.items())]
    for region in contracts.regions(name):
        where = f"address = {region.address:#x}" if isinstance(region.address, int) else f'base = "{region.address.capitalize()}"'
        count = region.count if isinstance(region.count, int) else f'"{region.count.capitalize()}"'
        align = region.stride if isinstance(region.address, int) else 1
        lines += ["", "[[contract.regions]]", f'name = "{region.name}"', where, f"count = {count}", f"stride = {region.stride}", f"align = {align}"]
    lines += tests(name)
    return "\n".join(lines) + "\n"


def title(name: str) -> str:
    contract = contracts.contract(name)
    return f"{contract.left.function} in {contract.left.image} and {contract.right.function} in {contract.right.image}"


def tests(name: str) -> list[str]:
    plan = contracts.tests(name)
    lines = ["", "[tests]"]
    states = HERE / "states" / f"{contracts.family(name)}.json"
    if states.exists():
        lines.append(f'states = {{ file = "../states/{states.name}", sha256 = "{sha256(states)}" }}')
    if "samples" in plan:
        lines.append(f"samples = {plan['samples']}")
    if "values" in plan:
        pools = ", ".join(f"{register} = {json.dumps(pool)}" for register, pool in plan["values"].items())
        lines.append(f"values = {{ {pools} }}")
    return lines if len(lines) > 2 else []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="change nothing, fail if a file would change")
    check = parser.parse_args().check
    wanted = {CASES / f"{name}.toml": case(name) for name in (*contracts.names(), *contracts.variants())}
    there = {*CASES.glob("*.toml")}
    changed = [path for path, text in wanted.items() if path not in there or path.read_text() != text]
    if not check:
        CASES.mkdir(exist_ok=True)
        for path in changed:
            path.write_text(wanted[path])
    problems = [f"{path.name} differs" for path in changed if check] + [f"{path.name} belongs to no record" for path in sorted(there - wanted.keys())]
    print(f"cases: {len(wanted)} files, {len(changed)} {'differ' if check else 'new or changed'}")
    for problem in problems:
        print(f"cases: {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
