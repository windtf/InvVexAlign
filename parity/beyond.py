from __future__ import annotations

import argparse
import re
from pathlib import Path

import capstone
import inventory

from invexalign import image, instructions

HERE = Path(__file__).resolve().parent
CASES = HERE / "beyond"
BINARY = HERE.parent / "fixtures/build/x86_64/beyond.so"
NAME = "beyond-lzcnt"
TARGET = "clz64_lzcnt"
SCALAR = "clz64_scalar"
FORM = "r64, r64 [f3 0fbd]"


def case(name, right):
    digest = inventory.sha(BINARY)
    lines = ["schema = 2", f'name = "{name}"']
    for side, symbol in (("left", TARGET), ("right", right)):
        lines.extend(
            [
                "",
                f"[{side}]",
                'binary = "../../fixtures/build/x86_64/beyond.so"',
                f'sha256 = "{digest}"',
                f'symbol = "{symbol}"',
                'isa = "x86_64"',
                'abi = "sysv"',
                'arguments = { X = "rdi" }',
            ]
        )
    lines.extend(["", "[contract]", "inputs = { X = 64 }", "returns = 64", "", "[tests]", "samples = 8", "values = { X = [0, 1, 2, 255, 65536, 4294967296] }"])
    return "\n".join(lines) + "\n"


def cases(write=False):
    for suffix, right in (("", SCALAR), ("-wrong", "clz64_wrong")):
        name = NAME + suffix
        path = CASES / f"{name}.toml"
        wanted = case(name, right)
        if write:
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(wanted)
        else:
            inventory.require(path.read_text() == wanted, f"{name} differs from the generated case")


def programs():
    binary = image.load(BINARY.read_bytes())
    cs = inventory.decoder()
    target = binary.code(binary.symbol(TARGET))
    first, ret = cs.disasm(target, 0)
    inventory.require(first.mnemonic == "lzcnt" and instructions.form("x86_64", first) == FORM and ret.mnemonic == "ret", "missing 64-bit lzcnt")
    cs.syntax = capstone.CS_OPT_SYNTAX_ATT
    result = {}
    for name in (TARGET, SCALAR):
        code = binary.code(binary.symbol(name))
        decoded = list(cs.disasm(code, 0))
        inventory.require(sum(i.size for i in decoded) == len(code) and decoded[-1].mnemonic == "retq", "incomplete disassembly")
        lines = [re.sub(r"\$(\d+)\b", lambda m: f"${int(m[1]):#x}", f"{i.mnemonic} {i.op_str}".strip()) for i in decoded[:-1]]
        result[name] = inventory.comparison(name, lines, inputs="{ %rdi }")
    return result


def verify(reference, probes):
    inventory.require(reference["binary_sha256"] == inventory.sha(BINARY) and reference["probes"] == probes, "reference uses different code")
    inventory.require(reference["stoke_bin_sha256"] == inventory.pinned_checker_sha256(), "wrong STOKE checker digest")
    inventory.require(set(reference["results"]) == {TARGET, SCALAR}, "missing working control or target")
    inventory.validate_answer(reference["results"][SCALAR], "yes")
    inventory.validate_answer(reference["results"][TARGET], "unsupported", "lzcntq")


def probe_reference(binary):
    digest = inventory.checker_digest(binary)
    probes = programs()
    results = {name: inventory.reference_run(binary, probe) for name, probe in probes.items()}
    reference = dict(stoke_bin_sha256=digest, binary_sha256=inventory.sha(BINARY), probes=probes, results=results)
    verify(reference, probes)
    inventory.save(CASES / "reference.json", reference)


def check():
    cases()
    path = CASES / "reference.json"
    verify(inventory.read(path), programs())
    pins = inventory.read(inventory.PINS)
    if "inventory" in pins:
        inventory.require(pins["inventory"].get("beyond/reference.json") == inventory.sha(path), "wrong beyond reference pin")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("probe-reference").add_argument("--stoke-bin", type=Path, required=True)
    commands.add_parser("check")
    args = parser.parse_args()
    if args.command == "probe-reference":
        probe_reference(args.stoke_bin)
    elif args.command == "check":
        check()
    else:
        cases(write=not args.check)


if __name__ == "__main__":
    main()
