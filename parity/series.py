#!/usr/bin/env python3
"""What every attempt of a series has to be, written down before the first one.

    python3 parity/series.py                show what this checkout would freeze, in short
    python3 parity/series.py freeze NAME    write series/NAME.json, which must not exist yet
    python3 parity/series.py check          compare the frozen series with the records that they come from

An attempt says what it ran: which comparison, which programs, which tool, which solver, with which
budget and with which command. All of that is only worth something next to a list that was there
before, so judge.py compares each part with the frozen record of the series. The record comes from
contracts.toml, the case files, the images, plan.toml and the source of the tool. It never comes from
an attempt.

A series belongs to one version of the tool. After a change of the source a new series begins, and
the old attempts stay where they are, as answers of the old version. The series ``trial`` is never
frozen. Its record is whatever holds today, and nothing reports it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import sys
import tomllib
from collections.abc import Mapping

import contracts

import cases
from invexalign.case import Case, load

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
SOURCES = ROOT / "src"
SERIES = HERE / "series"
PLAN = tomllib.loads((HERE / "plan.toml").read_text())

AUTOMATIC, ASSISTED = "automatic", "assisted"
TRIAL = "trial"
#: The packages that decide what a function means. The tool writes their versions into its evidence.
LIFTING = ("angr", "pyvex", "archinfo", "cle", "capstone")


class SeriesError(ValueError):
    """There is no such series, or it was frozen for something else."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest(record: Mapping) -> str:
    """Identifies a frozen record, whatever the layout of its file."""
    return sha256(json.dumps(record, sort_keys=True).encode())


def source_digest(sources: pathlib.Path = SOURCES) -> str:
    """Identifies the verifier: every file of the package, whatever else is in the repository."""
    files = sorted(p for p in (sources / "invexalign").rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    return sha256("".join(f"{sha256(p.read_bytes())}  {p.relative_to(sources).as_posix()}\n" for p in files).encode())


def locked(names: tuple[str, ...] = LIFTING) -> dict[str, str]:
    """The versions of some packages in requirements.lock."""
    found = dict(re.findall(r"^([a-z0-9._-]+)==([^\s;\\]+)", (ROOT / "requirements.lock").read_text(), re.MULTILINE))
    return {name: found[name] for name in names}


def assistance(case: Mapping) -> str:
    """Whether a case leaves the search to the tool. It may say how long to look, which is always a number, and nothing about where."""
    return AUTOMATIC if all(type(value) is int for value in case.get("search", {}).values()) else ASSISTED


def exceptions(case: Case) -> dict[str, list[str]]:
    """What a case lets its functions change, although their calling convention tells them to preserve it."""
    return {side: found for side in ("left", "right") if (found := getattr(case, side).abi.exceptions)}


def comparison(name: str) -> dict:
    """What one comparison is about, from the records and not from any run."""
    contract, path = contracts.contract(name), cases.CASES / f"{name}.toml"
    case = tomllib.loads(path.read_text())
    sides = {side: {"image": getattr(contract, side).image, "sha256": case[side]["sha256"], "symbol": case[side]["symbol"]} for side in ("left", "right")}
    parent = contracts.parent(name)
    return {
        "case": parent,
        "variant": None if name == parent else name.removeprefix(f"{parent}-"),
        "profile": contract.profile,
        "expected": contracts.expected(name),
        #: What a proof has to show. Everything else that it shows is reported and not needed.
        "needs": ["equivalence"] if contracts.expected(name) == "EQUIVALENT" else [],
        "assistance": assistance(case),
        #: A comparison with one of these gets no credit. The authors' claims never needed any.
        "exceptions": exceptions(load(path)),
        "contract": {"version": contract.version, "sha256": contract.digest},
        "case file": {"path": path.relative_to(ROOT).as_posix(), "sha256": sha256(path.read_bytes())},
        **sides,
    }


def now(name: str) -> dict:
    """The record that this checkout would freeze for a series of this name."""
    return {
        "schema": 1,
        "series": name,
        "plan": {"version": PLAN["version"], "order": PLAN["order"], "budgets": PLAN["profiles"], "retry": PLAN["retry"]},
        "tool": {
            "source sha256": source_digest(),
            "requirements sha256": sha256((ROOT / "requirements.lock").read_bytes()),
            "packages": locked(),
        },
        "solver": PLAN["solver"],
        "commands": PLAN["commands"],
        "comparisons": {one: comparison(one) for one in (*contracts.names(), *contracts.variants())},
    }


def path_of(name: str) -> pathlib.Path:
    return SERIES / f"{name}.json"


def frozen(name: str) -> dict:
    """The record of a series as it was frozen."""
    try:
        record = json.loads(path_of(name).read_text())
    except OSError:
        raise SeriesError(f"there is no series {name!r}. Freeze it with series.py freeze {name}") from None
    if record["schema"] != 1 or record["series"] != name:
        raise SeriesError(f"series/{name}.json is not the record of the series {name}")
    return record


def differences(one: Mapping, two: Mapping, where: str = "") -> list[str]:
    """The entries that differ between two records, by their path."""
    found = []
    for key in sorted({*one, *two}):
        a, b, path = one.get(key), two.get(key), f"{where}{key}"
        if isinstance(a, Mapping) and isinstance(b, Mapping):
            found += differences(a, b, f"{path} / ")
        elif a != b:
            found.append(path)
    return found


def names() -> list[str]:
    return sorted(p.stem for p in SERIES.glob("*.json"))


def of_this_tool(record: Mapping) -> bool:
    """Whether a series was frozen for the version of the tool that is here."""
    return record["tool"]["source sha256"] == source_digest()


def problems(name: str) -> list[str]:
    """Where a frozen series is at odds with this checkout. One for another version of the tool is a record of the past."""
    record = frozen(name)
    return [f"{name}: {path}" for path in differences(record, now(name))] if of_this_tool(record) else []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", nargs="?", choices=("show", "freeze", "check"), default="show")
    parser.add_argument("name", nargs="?", default=PLAN["series"])
    options = parser.parse_args()
    if options.action == "check":
        found = [problem for name in names() for problem in problems(name)]
        for name in names():
            record = frozen(name)
            print(f"series: {name} has {len(record['comparisons'])} comparisons, for {'this' if of_this_tool(record) else 'another'} version of the tool")
        for problem in found:
            print(f"series: differs from the records: {problem}")
        return 1 if found else 0
    record = now(options.name)
    if options.action == "freeze":
        path = path_of(options.name)
        if path.exists():
            print(f"series: {options.name} is frozen already. Another version of the tool needs another name", file=sys.stderr)
            return 1
        SERIES.mkdir(exist_ok=True)
        path.write_text(json.dumps(record, indent=1) + "\n")
    print(f"series: {options.name}, {len(record['comparisons'])} comparisons, source {record['tool']['source sha256'][:12]}, record {digest(record)[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
