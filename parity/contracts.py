#!/usr/bin/env python3
"""The theorem of each comparison, as typed records read from contracts.toml.

    python3 parity/contracts.py CASE        show a record, and the command for the authors' checker
    python3 parity/contracts.py --check     compare all commands with the authors' own scripts

A contract says what is claimed about two programs. A search says how to look for
the proof. Everything that runs a comparison takes both from here, so that the
two verifiers cannot be asked different questions.
"""

from __future__ import annotations

import argparse
import dataclasses
import functools
import hashlib
import json
import pathlib
import re
import shlex
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass

HERE = pathlib.Path(__file__).resolve().parent
SEED = json.loads((HERE / "benchmarks.json").read_text())
#: What the authors' checker reads, by the folder of the authors' script.
INPUTS = HERE / "checker" / "inputs"
CHECKER = "stoke_debug_verify"

#: Bits that a register name on one of the lists stands for.
WIDTH = {"r": 64, "x": 128}


class ContractError(ValueError):
    """The records in contracts.toml are incomplete or contradict each other."""


@dataclass(frozen=True)
class Program:
    """One function in one image."""

    image: str
    function: str


@dataclass(frozen=True)
class Array:
    """An array: where it starts, how many elements it has, and how wide they are in bytes.

    An array whose place or size is not fixed names the registers that hold them.
    """

    name: str
    address: int | str
    count: int | str
    stride: int


@dataclass(frozen=True)
class Contract:
    """One theorem: for which entry states, which outputs of the two programs agree."""

    id: str
    version: int
    #: The comparison reproduces the authors' claim. Other profiles never count as that.
    profile: str
    left: Program
    right: Program
    isa: str
    abi: str
    signature: str
    #: Bits of the return value in the C source, zero for ``void``.
    returns: int
    #: Registers that are equal on both sides at the entry, and at the exit.
    entry: tuple[str, ...]
    exit: tuple[str, ...]
    #: What holds at the entry: in the notation of the authors' tool, and as SMT-LIB terms by name.
    assume: str
    assume_smt: Mapping[str, str]
    #: Kinds of input that must not be ruled out by accident.
    must_admit: Mapping[str, str]
    #: Flags of the authors' tool. Neither changes what its ddec strategy proves.
    heap_out: bool
    stack_out: bool
    arrays: tuple[Array, ...]
    #: A file of bytes that stay as they are, if the authors' tool gets one.
    rodata: str | None
    #: A result that the function returns and the comparison leaves out.
    unobserved_result: str | None
    #: Rules of the authors' tool that no option names.
    semantics: Mapping[str, str]

    @property
    def compared_result(self) -> int | None:
        """How many bits of the returned value are compared, if any."""
        return next((bits for register, bits in (("rax", 64), ("eax", 32)) if register in self.exit), None)

    @property
    def digest(self) -> str:
        """Identifies the theorem. It changes with every fact above."""
        return hashlib.sha256(json.dumps(self.to_json(), sort_keys=True).encode()).hexdigest()

    def to_json(self) -> dict:
        return dataclasses.asdict(self)


@dataclass(frozen=True)
class Search:
    """How the authors' tool looks for a proof. It cannot make a false claim true, only fail to find a proof."""

    options: tuple[str, ...]
    target_bound: int
    #: ``None`` if the command does not say, and the tool falls back to its own default.
    rewrite_bound: int | None
    tests: str

    def effective(self) -> dict:
        """Every setting with its value, including those that the command leaves out."""
        found = dict(_data()["search"]["defaults"])
        found |= {"target_bound": self.target_bound, "vector_invariants": "--vector_invariants" in self.options}
        if self.rewrite_bound is not None:
            found["rewrite_bound"] = self.rewrite_bound
        for name in ("solver", "alias_strategy", "max_jumps", "training_set_size"):
            if f"--{name}" in self.options:
                value = self.options[self.options.index(f"--{name}") + 1]
                found[name] = int(value) if value.isdigit() else value
        return found


# --------------------------------------------------------------------- reading


@functools.cache
def _data() -> dict:
    data = tomllib.loads((HERE / "contracts.toml").read_text())
    if data["schema"] != 1:
        raise ContractError(f"contracts.toml has schema {data['schema']}, this program reads 1")
    return data


def names() -> list[str]:
    """All 59 comparisons, in the order of benchmarks.json."""
    return [*SEED["examples"], *(f"{kernel}-{target}" for kernel in SEED["kernels"] for target in SEED["targets"])]


def variants() -> list[str]:
    """Comparisons of our own. None of them counts as one of the 59."""
    return list(_data()["variant"])


def parent(name: str) -> str:
    """The comparison that a variant changes, or the comparison itself."""
    return _data()["variant"][name]["of"] if name in _data()["variant"] else name


def expected(name: str) -> str:
    """The verdict that a comparison should get."""
    return _data()["variant"][name]["expected"] if name in _data()["variant"] else "EQUIVALENT"


def family(name: str) -> str:
    return parent(name) if parent(name) in SEED["examples"] else "tsvc"


def _programs(name: str) -> tuple[Program, Program]:
    data = _data()
    if name in data["comparison"]:
        sides = data["comparison"][name]
        return Program(*sides["left"]), Program(*sides["right"])
    kernel, _, target = name.rpartition("-")
    return Program(data["targets"]["baseline"], kernel), Program(data["targets"][target], kernel)


def contract(name: str) -> Contract:
    """The record of one comparison, or of a variant."""
    if name in _data()["variant"]:
        changed = _data()["variant"][name]
        sides = {side: Program(*changed[side]) for side in ("left", "right") if side in changed}
        return dataclasses.replace(contract(changed["of"]), id=name, exit=tuple(changed.get("exit", contract(changed["of"]).exit)), **sides)
    if name not in names():
        raise ContractError(f"there is no comparison {name!r}")
    data = _data()
    facts = dict(data["family"][family(name)])
    kernel = name.rpartition("-")[0] if family(name) == "tsvc" else name
    facts |= data["kernel"].get(kernel, {})
    unknown = {*facts["entry"], *facts["exit"]} - _registers()
    if unknown:
        raise ContractError(f"{name}: no register {', '.join(sorted(unknown))}")
    left, right = _programs(name)
    return Contract(
        id=name,
        version=data["version"],
        profile="historical",
        left=left,
        right=right,
        isa="x86_64",
        abi="sysv",
        signature=facts["signature"].replace("KERNEL", kernel),
        returns=facts["returns"],
        entry=tuple(facts["entry"]),
        exit=tuple(facts["exit"]),
        assume=facts["assume"],
        assume_smt=facts["assume_smt"],
        must_admit=facts["must_admit"],
        heap_out=facts["heap_out"],
        stack_out=facts["stack_out"],
        arrays=tuple(Array(n, *place) for n, place in facts["arrays"].items()),
        rodata=data["rodata"]["file"] if family(name) == "tsvc" and kernel in data["rodata"]["kernels"] else None,
        unobserved_result=facts.get("unobserved_result"),
        semantics=data["semantics"],
    )


def earlier(name: str) -> dict[int, Contract]:
    """The same record as earlier versions of contracts.toml had it. Only words about the authors' tool were different."""
    today = contract(name)
    return {
        int(version): dataclasses.replace(today, version=int(version), semantics={**today.semantics, **then["semantics"]})
        for version, then in _data().get("earlier", {}).items()
    }


def recorded(name: str, identity: Mapping) -> Contract | None:
    """The record that a run names by its version and its digest, if there is or was one like that."""
    known = {**earlier(name), contract(name).version: contract(name)}
    found = known.get(identity["version"])
    return found if found is not None and found.digest == identity["sha256"] else None


def why(version: int) -> str:
    """What was wrong with an earlier version."""
    return _data()["earlier"][str(version)]["why"]


def reworded(one: Contract, other: Contract) -> list[str]:
    """The rules about the authors' tool that two versions of a record put into other words. Anything else has to be the same."""
    first, second = (dataclasses.asdict(dataclasses.replace(c, version=0, semantics={})) for c in (one, other))
    if first != second:
        raise ContractError(f"{one.id}: versions {one.version} and {other.version} are about two theorems")
    return sorted(rule for rule in {*one.semantics, *other.semantics} if one.semantics.get(rule) != other.semantics.get(rule))


def inputs(contract: Contract) -> tuple[str, ...]:
    """The argument registers among those that are equal at the entry."""
    return tuple(r for r in contract.entry if r in ("rdi", "rsi", "rdx", "rcx", "r8", "r9"))


def search(name: str) -> Search:
    """The settings of the authors' own run of one comparison."""
    found = dict(_data()["search"][family(name)]) | _data()["search"].get(name.rpartition("-")[0], {})
    return Search(tuple(found["options"]), found["target_bound"], found.get("rewrite_bound"), found["tests"])


def tests(name: str) -> dict:
    """What InvVexAlign runs both programs on before it looks for a proof."""
    return _data()["tests"][family(name)]


def regions(name: str) -> tuple[Array, ...]:
    """The public memory that our own claims about safety speak of."""
    return (*contract(name).arrays, *(Array(n, *place) for n, place in tests(name).get("regions", {}).items()))


def _registers() -> set[str]:
    old = ("rax", "rbx", "rcx", "rdx", "rsi", "rdi", "rsp", "rbp")
    return {*old, *(f"r{n}" for n in range(8, 16)), *(f"xmm{n}" for n in range(16))}


# ---------------------------------------------------- the authors' checker


def reference_files(name: str) -> dict[str, str]:
    """The files that the command names, by role, as paths inside the authors' folders."""
    case = contract(name)
    if family(name) == "tsvc":
        kernel, _, target = name.rpartition("-")
        left, right = f"baseline/{kernel}.s", f"{target}/{kernel}.s"
    else:
        level = {"aplas17": ("opt0", "opt1")}.get(name, ("opt1", "opt1"))
        left, right = (f"{folder}/{p.function}.s" for folder, p in zip(level, (case.left, case.right), strict=True))
    files = {"target": left, "rewrite": right, "testcases": search(name).tests.partition("/")[2]}
    if case.rodata:
        files["rodata"] = case.rodata.partition("/")[2]
    return files


def reference_command(name: str) -> list[str]:
    """What the authors would type for a comparison, in their folder for it."""
    case, how, files = contract(name), search(name), reference_files(name)

    def registers(chosen: tuple[str, ...]) -> str:
        return " ".join(["{", *(f"%{r}" for r in chosen), "}"])

    command = [CHECKER, "--strategy", "ddec", "--target", files["target"], "--rewrite", files["rewrite"], "--testcases", files["testcases"]]
    command += how.options
    command += ["--heap_out"] * case.heap_out + ["--stack_out"] * case.stack_out
    command += ["--live_out", registers(case.exit), "--def_in", registers(case.entry), "--target_bound", str(how.target_bound)]
    if how.rewrite_bound is not None:
        command += ["--rewrite_bound", str(how.rewrite_bound)]
    if case.assume:
        command += ["--assume", case.assume]
    if case.rodata:
        command += ["--rodata", files["rodata"]]
    return command


def settings(command: list[str]) -> dict[str, object]:
    """What a command asks for, whatever the order of its options and of the registers on a list."""
    found: dict[str, object] = {}
    rest = command[1:]
    while rest:
        name = rest.pop(0)
        if not name.startswith("--"):
            raise ContractError(f"unexpected argument {name!r}")
        value: object = rest.pop(0) if rest and not rest[0].startswith("--") else True
        if isinstance(value, str) and value.startswith("{"):
            value = frozenset(value.strip("{} ").split())
        if name in found:
            raise ContractError(f"{name} is given twice")
        found[name] = value
    return found


def their_command(name: str) -> list[str]:
    """The command that the authors' own script runs for a comparison, found by running the script.

    The script runs in a copy of its folder where the checker is a program that
    writes down its arguments. Needs bash, and ruby for the TSVC kernels.
    """
    folder = {"tsvc": "TSVC"}.get(family(name), name)
    with tempfile.TemporaryDirectory() as scratch:
        place = pathlib.Path(scratch)
        for path in (HERE / "sources" / folder).iterdir():
            text = path.read_text(errors="surrogateescape")
            # The scripts name the time command by its full path. The stand-in for the checker needs no timing.
            (place / path.name).write_text(re.sub(r"/usr/bin/time (-v )?-o \S+( -v)?", "", text), errors="surrogateescape")
        stand_in = place / "bin" / CHECKER
        stand_in.parent.mkdir()
        stand_in.write_text(f'#!/bin/bash\nprintf "%s\\0" {CHECKER} "$@" > "{place}/arguments"\n')
        stand_in.chmod(0o755)
        # The scripts look for these files, so they have to exist. The list does not come from our records.
        there = [path.relative_to(INPUTS / folder).as_posix().removesuffix(".xz") for path in (INPUTS / folder).rglob("*") if path.is_file()]
        for file in (*there, "testcases.good", *(() if folder == "TSVC" else ("testcases",))):
            (place / file).parent.mkdir(parents=True, exist_ok=True)
            (place / file).touch()
        script = ["bash", "demo.sh"]
        if folder == "TSVC":
            kernel, _, target = name.rpartition("-")
            script = ["ruby", "demo.rb", "verify", "baseline", target, kernel]
        environment = {"PATH": f"{stand_in.parent}:/usr/local/bin:/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        done = subprocess.run(script, cwd=place, env=environment, capture_output=True, text=True)
        arguments = place / "arguments"
        if not arguments.exists():
            raise ContractError(f"{name}: the authors' script did not start their checker: {done.stdout}{done.stderr}")
        return arguments.read_text().split("\0")[:-1]


def disagreements(name: str) -> list[str]:
    """Settings that differ between our command for a comparison and the authors' own."""
    ours, theirs = settings(reference_command(name)), settings(their_command(name))
    return [
        f"{name}: {key} is {ours.get(key)!r} here and {theirs.get(key)!r} in the authors' script"
        for key in sorted(ours.keys() | theirs.keys())
        if ours.get(key) != theirs.get(key)
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("names", nargs="*", metavar="CASE")
    parser.add_argument("--check", action="store_true", help="compare our commands with the ones that the authors' scripts run")
    options = parser.parse_args()
    for name in options.names:
        print(json.dumps({**contract(name).to_json(), "digest": contract(name).digest, "search": search(name).effective()}, indent=2))
        print(shlex.join(reference_command(name)))
    if options.check:
        found = [line for name in names() for line in disagreements(name)]
        for line in found:
            print(f"contracts: {line}")
        print(f"contracts: {len(names())} commands compared with the authors' scripts, {len(found)} differences")
        return 1 if found else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
