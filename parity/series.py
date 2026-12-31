#!/usr/bin/env python3
"""What every attempt of a series has to be, written down before the first one.

    python3 parity/series.py                show what this checkout would freeze, in short
    python3 parity/series.py freeze NAME    write series/NAME.json, which must not exist yet
    python3 parity/series.py check          compare the frozen series with the records that they come from

An attempt says what it ran: which comparison, which programs, which tool, which solver, with which
budget and with which command. All of that is only worth something next to a list that was there
before, so judge.py compares each part with the frozen record of the series. The record comes from
contracts.toml, the case files, the images, plan.toml and the source of the tool. It never comes from
an attempt. It also says which comparisons are asked for. So nobody can call a series complete that
lacks one of them, and nobody can choose them after seeing the answers.

plan.toml names the current series. That one has to agree with this checkout in everything: the
source of the tool, the plan, the contracts and the programs. After a change of any of them a new
series begins. The old one stays as it is, as the answers of an earlier version, and counts for
nothing else. The series ``trial`` is never frozen. Its record is whatever holds today, and nothing
reports it. An attempt only goes there if somebody asks for it by name.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import sys
import tomllib
from collections.abc import Iterable, Mapping

import contracts

import cases
from invexalign.bundle import load_json
from invexalign.case import Case, load
from invexalign.contract import STRICT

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


#: Names for several comparisons at once.
GROUPS = {
    "public": lambda: [*contracts.SEED["examples"], *contracts.SEED["public"]],
    "paper": contracts.names,
    "variants": contracts.variants,
    "further": lambda: [*cases.FURTHER],
}


def members(wanted: Iterable[str]) -> list[str]:
    """The comparisons that some names stand for, each one once. A name that nobody has defined is an error."""
    found = [name for one in wanted for name in (GROUPS[one]() if one in GROUPS else [one])]
    if unknown := [name for name in found if name not in {*contracts.names(), *contracts.variants(), *cases.FURTHER}]:
        raise SeriesError(f"there is no comparison {unknown[0]!r}")
    return list(dict.fromkeys(found))


def _program(image: str, path: pathlib.Path, said: Mapping) -> dict:
    """One of the two programs, as it is here. The case names its digest, too, and they have to be the same."""
    if (here := sha256(path.read_bytes())) != said["sha256"]:
        here = f"{here}, and the case says {said['sha256']}"
    return {"image": image, "sha256": here, "symbol": said["symbol"]}


def comparison(name: str) -> dict:
    """What one comparison is about, from the records and not from any run."""
    contract, path = contracts.contract(name), cases.CASES / f"{name}.toml"
    case = tomllib.loads(path.read_text())
    sides = {side: _program(getattr(contract, side).image, path.parent / case[side]["binary"], case[side]) for side in ("left", "right")}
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


def further(name: str) -> dict:
    """What a case of further.toml is about. Its claim is in its own file, and it never counts as one of the 59."""
    row, path = cases.FURTHER[name], cases.path(name)
    case = tomllib.loads(path.read_text())
    sides = {side: {"image": case[side]["binary"], "sha256": case[side]["sha256"], "symbol": case[side]["symbol"]} for side in ("left", "right")}
    return {
        "case": name,
        "variant": None,
        "for": row["for"],
        "profile": case["contract"].get("profile", STRICT),
        "expected": row["verdict"],
        #: What the reason has to say, where an UNKNOWN is the right answer.
        "because": row.get("because", ""),
        "needs": ["equivalence"] if row["verdict"] == "EQUIVALENT" else [],
        "assistance": assistance(case),
        "exceptions": exceptions(load(path)),
        "contract": {"version": None, "sha256": sha256(json.dumps(case["contract"], sort_keys=True).encode())},
        "case file": {"path": path.relative_to(ROOT).as_posix(), "sha256": sha256(path.read_bytes())},
        **sides,
    }


def entries(record: Mapping) -> Mapping[str, dict]:
    """Everything that a series can have attempts of, by name: the comparisons with their variants, and the further cases."""
    return {**record["comparisons"], **record.get("further", {})}


def now(name: str) -> dict:
    """The record that this checkout would freeze for a series of this name."""
    return {
        "schema": 2,
        "series": name,
        "requested": members(PLAN["requested"]),
        "plan": {"version": PLAN["version"], "order": PLAN["order"], "budgets": PLAN["profiles"], "retry": PLAN["retry"]},
        "tool": {
            "source sha256": source_digest(),
            "requirements sha256": sha256((ROOT / "requirements.lock").read_bytes()),
            "packages": locked(),
        },
        "solver": PLAN["solver"],
        "commands": PLAN["commands"],
        "comparisons": {one: comparison(one) for one in (*contracts.names(), *contracts.variants())},
        "further": {one: further(one) for one in cases.FURTHER},
    }


def path_of(name: str) -> pathlib.Path:
    return SERIES / f"{name}.json"


def frozen(name: str) -> dict:
    """The record of a series as it was frozen."""
    try:
        record = load_json(path_of(name))
    except OSError:
        raise SeriesError(f"there is no series {name!r}. Freeze it with series.py freeze {name}") from None
    # The records of the first kind do not say which comparisons were asked for. For these the published inventory does.
    if record["schema"] not in (1, 2) or record["series"] != name:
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


def current(name: str) -> bool:
    """Whether the plan names this series. Only its attempts can speak for the version that is here."""
    return name == PLAN["series"]


def closed(record: Mapping) -> bool:
    """Whether a series is a record of the past. It is if the tool has changed, and also if the plan has gone on to another one that is not the same."""
    name = record["series"]
    return not of_this_tool(record) or (not current(name) and bool(differences(record, now(name))))


def problems(name: str) -> list[str]:
    """Where a frozen series is at odds with this checkout. A record of the past may be."""
    record = frozen(name)
    return [] if closed(record) else [f"{name}: {path}" for path in differences(record, now(name))]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", nargs="?", choices=("show", "freeze", "check"), default="show")
    parser.add_argument("name", nargs="?", default=PLAN["series"])
    options = parser.parse_args()
    if options.action == "check":
        found = [problem for name in names() for problem in problems(name)]
        for name in names():
            record = frozen(name)
            version = "another version of the tool" if not of_this_tool(record) else "an earlier plan" if closed(record) else "this version of the tool"
            print(f"series: {name} has {len(entries(record))} comparisons, for {version}")
        for problem in found:
            print(f"series: differs from the records: {problem}")
        return 1 if found else 0
    record = now(options.name)
    if options.action == "freeze":
        SERIES.mkdir(exist_ok=True)
        try:
            with path_of(options.name).open("x") as out:  # so the file system itself refuses a name that is taken
                out.write(json.dumps(record, indent=1) + "\n")
        except FileExistsError:
            print(f"series: {options.name} is frozen already. Another version of the tool needs another name", file=sys.stderr)
            return 1
    print(f"series: {options.name}, {len(entries(record))} comparisons, source {record['tool']['source sha256'][:12]}, record {digest(record)[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
