#!/usr/bin/env python3
"""The state that was reviewed, kept as it was.

    python3 parity/frozen.py             check every pinned file (needs the repository's history)
    python3 parity/frozen.py --inventories
                                         only the inventories of the published series
    python3 parity/frozen.py --write     make reviewed/pull-request.tar.xz again from the history

Two revisions matter. ``before`` is the tool as it was before this work: its source, its 40
cases, their expected outcomes and its reports. ``reviewed`` is the import that the contract
in contracts.toml was written against. The history identifies both by hash. A copy of the
reviewed import lies in reviewed/, so that it survives when a branch goes away.

The pins under ``published`` are the digests of the inventories of all published series, and the one
under ``attempts`` belongs to the inventory of the launches of the authors' checker. With them
history.py and checker.py notice an attempt that is gone from a ledger.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import lzma
import pathlib
import subprocess
import sys
import tarfile

HERE = pathlib.Path(__file__).resolve().parent
PINS = json.loads((HERE / "frozen.json").read_text())
COPY = HERE / "reviewed" / "pull-request.tar.xz"


def history(revision: str, *paths: str) -> dict[str, bytes]:
    """Files of one revision, from the repository's history."""
    command = ["git", "-C", str(HERE.parent), "archive", "--format=tar", revision, *paths]
    done = subprocess.run(command, capture_output=True)
    if done.returncode:
        raise LookupError(f"the history has no revision {revision[:12]}: {done.stderr.decode().strip()}")
    return _files(done.stdout)


def _files(data: bytes) -> dict[str, bytes]:
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        return {member.name: tar.extractfile(member).read() for member in tar if member.isfile()}  # type: ignore[union-attr]


def kept() -> dict[str, bytes]:
    """The reviewed import, from the copy next to this script."""
    return _files(lzma.decompress(COPY.read_bytes()))


def problems() -> list[str]:
    found = []
    copy = kept()
    for path, digest in PINS["files"].items():
        if path not in copy:
            found.append(f"the copy has no {path}")
        elif hashlib.sha256(copy[path]).hexdigest() != digest:
            found.append(f"{path} in the copy is not the reviewed file")
    for name, paths in PINS["revisions"].items():
        try:
            files = history(paths["id"], *paths["paths"])
        except LookupError as problem:
            found.append(str(problem))
            continue
        if len(files) != paths["files"]:
            found.append(f"revision {name} has {len(files)} files, expected {paths['files']}")
        if name == "reviewed" and files != copy:
            found.append("the copy differs from the history")
        if name == "before":
            cases = [path for path in files if path.startswith("cases/")]
            if len(cases) != 40:
                found.append(f"revision {name} has {len(cases)} cases instead of 40")
    return found


def inventories() -> list[str]:
    """What is wrong with the inventories: each file has a pin, and each pin has its file."""
    there = {path.stem: hashlib.sha256(path.read_bytes()).hexdigest() for path in (HERE / "published").glob("*.json")}
    pinned = PINS.get("published", {})
    found = [f"published/{name}.json is not the pinned file" for name in sorted({*there, *pinned}) if there.get(name) != pinned.get(name)]
    launches = HERE / "attempts" / "published.json"
    if (hashlib.sha256(launches.read_bytes()).hexdigest() if launches.is_file() else None) != PINS.get("attempts"):
        found.append("attempts/published.json is not the pinned file")
    if "inventory" in PINS:
        pinned = PINS["inventory"]
        for name in sorted({"inventory/frozen.json", "beyond/reference.json", *pinned}):
            path = HERE / name
            if (
                name not in ("inventory/frozen.json", "beyond/reference.json")
                or not path.is_file()
                or hashlib.sha256(path.read_bytes()).hexdigest() != pinned.get(name)
            ):
                found.append(f"{name} is not the pinned file")
    return found


def write() -> None:
    reviewed = PINS["revisions"]["reviewed"]
    packed = io.BytesIO()
    with tarfile.open(fileobj=packed, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, data in sorted(history(reviewed["id"], *reviewed["paths"]).items()):
            member = tarfile.TarInfo(name)
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))
    COPY.parent.mkdir(exist_ok=True)
    COPY.write_bytes(lzma.compress(packed.getvalue(), preset=9 | lzma.PRESET_EXTREME))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--inventories", action="store_true")
    options = parser.parse_args()
    if options.write:
        write()
    found = [*([] if options.inventories else problems()), *inventories()]
    for problem in found:
        print(f"frozen: {problem}")
    others = "" if options.inventories else f"{len(PINS['files'])} pinned files, {len(PINS['revisions'])} revisions, "
    count = len(PINS.get("published", {})) + ("attempts" in PINS) + len(PINS.get("inventory", {}))
    print(f"frozen: {others}{count} inventories, {len(found)} problems")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
