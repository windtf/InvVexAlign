#!/usr/bin/env python3
"""Take the benchmarks out of the PLDI 2019 artifact.

    python3 parity/importer.py ARTIFACT            write sources/, archive/ and tests/
    python3 parity/importer.py ARTIFACT --check    compare them with a fresh import

ARTIFACT is a checkout of bchurchill/pldi19-equivalence-checker at the pinned
revision. Three things come out of it:

    sources/   the C files, linker scripts, read-only data and run scripts, unchanged
    archive/   from each of the 56 archived runs, the assembly listing of both
               functions, how the run ended, and the final alignment automaton
    tests/     the test cases that came with the three examples, in a short form

The archived runs are 4 GB of text in a 99 MB file. Reading them takes about three
minutes. Only the standard library is needed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Iterable, Iterator
from typing import IO

HERE = pathlib.Path(__file__).resolve().parent
REPOSITORY = "https://github.com/bchurchill/pldi19-equivalence-checker"
REVISION = "2e7707be99c10828970f1d96c2bcbb058936cbdc"
TRACES = "pldi19-traces.tar.xz"
SEED = json.loads((HERE / "benchmarks.json").read_text())

SOURCES = {
    "TSVC": ("clean.c", "Makefile", "demo.rb", "rodata", "static_segments.ld", "static_segments_llvm.ld", "benchmarks"),
    "strlen": ("source.c", "Makefile", "demo.sh", "variables"),
    "aplas17": ("source.c", "Makefile", "demo.sh", "variables"),
    "paper_example": ("source.c", "Makefile", "demo.sh", "variables"),
}
#: The test file that each example's run script names, and the registers it defines.
TESTS = {
    "paper_example": ("testcases", ("rdi", "rsi")),
    "strlen": ("testcases.good", ("rdi",)),
    "aplas17": ("testcases.good", ("rdi", "rsp", "rbp")),
}


def pairs() -> list[str]:
    return [f"{kernel}-{target}" for kernel in SEED["kernels"] for target in SEED["targets"]]


# ------------------------------------------------------------------- listings


def _is_code(row: str) -> bool:
    """A label or an instruction. The logs mix a few progress messages in."""
    return bool(re.fullmatch(r"\.\w+:|[a-z]\w*( \S.*)?", row))


def _columns(rows: Iterable[str], split: int) -> tuple[list[str], list[str]]:
    sides: tuple[list[str], list[str]] = ([], [])
    for row in rows:
        for side, text in zip(sides, (row[:split].rstrip(), row[split:].rstrip()), strict=True):
            if _is_code(text):
                side.append(text)
    return sides


def read_log(log: Iterable[str]) -> dict:
    """What one archived run says about itself."""
    found: dict = {"outcome": "none recorded"}
    listing: list[str] = []
    split = None
    edges: list[tuple[str, str]] = []
    node = ""
    for row in log:
        row = row.rstrip("\n")
        if split is None:
            if match := re.match(r"VERSION: (\S+)", row):
                found["checker revision"] = match[1]
            if re.fullmatch(r"Target\s+Rewrite\s*", row):
                split = row.index("Rewrite")
        elif "left" not in found:
            if row.startswith("COLLECTING DATA"):
                found["left"], found["right"] = _columns(listing, split)
            else:
                listing.append(row)
        if match := re.match(r"\[benchmark\] STARTTIME=(.*)", row):
            found.setdefault("started", match[1].strip())
        elif "PROOF COMPLETE" in row:
            edges = []
        elif row.startswith("STATE "):
            node = row.removeprefix("STATE ")
        elif match := re.match(r"\s+to (\(\d+, \d+\)) via target:", row):
            edges.append((node, match[1]))
        elif row.startswith("Equivalent: "):
            found["outcome"] = row
    if found["outcome"] == "Equivalent: yes":
        found["automaton"] = {"nodes": len({n for edge in edges for n in edge}), "edges": len(edges)}
    return found


class _Hashing:
    """Reads a file as text and keeps the hash of its bytes."""

    def __init__(self, file: IO[bytes]):
        self.file = file
        self.digest = hashlib.sha256()

    def __iter__(self) -> Iterator[str]:
        for line in self.file:
            self.digest.update(line)
            yield line.decode(errors="replace")


def archive(artifact: pathlib.Path, output: pathlib.Path) -> None:
    folder = output / "archive"
    folder.mkdir()
    index = {}
    with tarfile.open(artifact / TRACES, "r|xz") as runs:
        for member in runs:
            if not member.isfile():
                continue
            kernel, _, target = pathlib.PurePosixPath(member.name).name.split("_")
            log = _Hashing(runs.extractfile(member))  # type: ignore[arg-type]
            found = read_log(log)
            name = f"{kernel}-{target}"
            text = "".join(f"; {side}\n" + "".join(f"{row}\n" for row in found.pop(side)) for side in ("left", "right"))
            (folder / f"{name}.lst").write_text(text)
            index[name] = {"member": member.name, "bytes": member.size, "sha256": log.digest.hexdigest(), **found}
    if missing := set(pairs()) - index.keys():
        sys.exit(f"importer: the archive has no run of {', '.join(sorted(missing))}")
    ordered = {name: index[name] for name in pairs()}
    source = {"file": TRACES, "sha256": hashlib.sha256((artifact / TRACES).read_bytes()).hexdigest()}
    (folder / "index.json").write_text(json.dumps({"source": source, "runs": ordered}, indent=2) + "\n")


def listings(name: str) -> tuple[list[str], list[str]]:
    """Both archived listings of a pair, as rows."""
    left, right = (HERE / "archive" / f"{name}.lst").read_text().removeprefix("; left\n").split("; right\n")
    return left.splitlines(), right.splitlines()


# ---------------------------------------------------------------------- tests


def read_tests(text: Iterable[str], registers: tuple[str, ...]) -> Iterator[dict]:
    """Test cases in the authors' notation: registers, then rows of eight bytes.

    A row shows an address, eight marks and eight bytes, highest address first.
    A byte counts only if its mark is ``v``.
    """
    test: dict | None = None
    memory: dict[int, int] = {}

    def finished() -> dict:
        assert test is not None
        spans: list[tuple[int, bytearray]] = []
        for address in sorted(memory):
            if not spans or spans[-1][0] + len(spans[-1][1]) != address:
                spans.append((address, bytearray()))
            spans[-1][1].append(memory[address])
        return {**test, "memory": {hex(first): data.hex() for first, data in spans}}

    for row in text:
        if row.startswith("Testcase "):
            if test is not None:
                yield finished()
            test, memory = {}, {}
        elif test is not None and (match := re.match(r"%(\w+)\s+((?:[0-9a-f]{2} ?){8})\s*$", row)) and match[1] in registers:
            test[match[1]] = "0x" + match[2].replace(" ", "")
        elif match := re.match(r"([0-9a-f]{8}) ([0-9a-f]{8})   ((?:[a-z.] ){8})\s*((?:[0-9a-f]{2} ?){8})", row):
            first = int(match[1] + match[2], 16)
            for n, (mark, byte) in enumerate(zip(match[3].split(), match[4].split(), strict=True)):
                if mark == "v":
                    memory[first + 7 - n] = int(byte, 16)
    if test is not None:
        yield finished()


def tests(artifact: pathlib.Path, output: pathlib.Path) -> None:
    folder = output / "tests"
    folder.mkdir()
    index = {}
    for name, (file, registers) in TESTS.items():
        path = artifact / "pldi19" / name / file
        with open(path) as text:
            rows = [json.dumps(test) for test in read_tests(text, registers)]
        contents = "".join(f"{row}\n" for row in rows).encode()
        (folder / f"{name}.jsonl.xz").write_bytes(lzma.compress(contents, preset=9))
        index[name] = {
            "source": f"pldi19/{name}/{file}",
            "source sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "tests": len(rows),
            "sha256": hashlib.sha256(contents).hexdigest(),
        }
    (folder / "index.json").write_text(json.dumps(index, indent=2) + "\n")


def load_tests(name: str) -> list[dict]:
    """The imported tests of one example."""
    text = lzma.decompress((HERE / "tests" / f"{name}.jsonl.xz").read_bytes()).decode()
    return [json.loads(row) for row in text.splitlines()]


# -------------------------------------------------------------------- sources


def sources(artifact: pathlib.Path, output: pathlib.Path) -> None:
    for name, files in SOURCES.items():
        folder = output / "sources" / name
        folder.mkdir(parents=True)
        for file in files:
            shutil.copyfile(artifact / "pldi19" / name / file, folder / file)
    shutil.copyfile(artifact / "LICENSE", output / "sources" / "LICENSE")
    shutil.copyfile(artifact / "COPYRIGHT", output / "sources" / "COPYRIGHT")


def _digests(folder: pathlib.Path) -> dict[str, str]:
    parts = ("sources", "archive", "tests")
    files = [path for part in parts for path in sorted((folder / part).rglob("*")) if path.is_file()]
    # How well a test file is compressed may depend on the library, what is in it may not.
    return {str(p.relative_to(folder)): hashlib.sha256(_contents(p)).hexdigest() for p in files}


def _contents(path: pathlib.Path) -> bytes:
    return lzma.decompress(path.read_bytes()) if path.suffix == ".xz" else path.read_bytes()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("artifact", type=pathlib.Path, help="a checkout of the authors' repository")
    parser.add_argument("--check", action="store_true", help="change nothing, fail if the import would differ")
    arguments = parser.parse_args()
    head = subprocess.run(["git", "-C", str(arguments.artifact), "rev-parse", "HEAD"], capture_output=True, text=True)
    if head.stdout.strip() != REVISION:
        sys.exit(f"importer: {arguments.artifact} is not at revision {REVISION}")
    with tempfile.TemporaryDirectory(dir=HERE) as scratch:
        fresh = pathlib.Path(scratch)
        sources(arguments.artifact, fresh)
        tests(arguments.artifact, fresh)
        archive(arguments.artifact, fresh)
        new, old = _digests(fresh), _digests(HERE)
        changed = sorted(name for name in new.keys() | old.keys() if new.get(name) != old.get(name))
        if not arguments.check:
            for part in ("sources", "archive", "tests"):
                shutil.rmtree(HERE / part, ignore_errors=True)
                shutil.move(fresh / part, HERE / part)
    print(f"importer: {len(new)} files, {len(changed)} {'differ' if arguments.check else 'new or changed'}")
    for name in changed if arguments.check else ():
        print(f"importer: {name} differs")
    return 1 if changed and arguments.check else 0


if __name__ == "__main__":
    sys.exit(main())
